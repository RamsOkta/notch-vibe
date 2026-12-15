import json
import time
import threading
import subprocess
from PyQt6.QtCore import QObject, pyqtSignal

from core.config import (
    IS_WINDOWS,
    VK_MEDIA_NEXT_TRACK,
    VK_MEDIA_PREV_TRACK,
    VK_MEDIA_PLAY_PAUSE,
)
from media.win32_api import (
    send_windows_media_key,
    clean_song_metadata,
    detect_playing_media_win32_fallback,
)
from media.lyrics import fetch_lyrics_from_lrclib
from media.artwork import fetch_artwork_url, download_artwork_bytes

# Script PowerShell GSMTC hemat RAM dengan kalkulasi posisi presisi tinggi
POWERSHELL_GSMTC_SCRIPT = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]
$null = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties,Windows.Media.Control,ContentType=WindowsRuntime]

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]

function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(1500) | Out-Null
    return $netTask.Result
}

$mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager]
$propType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties]
$mgr = Await ($mgrType::RequestAsync()) $mgrType
$tick = 0

while ($true) {
    try {
        if ($null -eq $mgr) {
            $mgr = Await ($mgrType::RequestAsync()) $mgrType
        }
        $sessions = $mgr.GetSessions()
        $chosen = $null
        foreach ($s in $sessions) {
            $pb = $s.GetPlaybackInfo()
            if ($pb -and $pb.PlaybackStatus.ToString() -eq 'Playing') {
                $chosen = $s
                break
            }
        }
        if ($null -eq $chosen) {
            $chosen = $mgr.GetCurrentSession()
        }
        if ($null -ne $chosen) {
            $props = Await ($chosen.TryGetMediaPropertiesAsync()) $propType
            $pb = $chosen.GetPlaybackInfo()
            $tl = $chosen.GetTimelineProperties()
            $isPlaying = ($pb.PlaybackStatus.ToString() -eq 'Playing')
            $pos = 0.0
            $dur = 0.0
            if ($null -ne $tl) {
                $pos = [double]$tl.Position.TotalSeconds
                $dur = [double]$tl.EndTime.TotalSeconds
                if ($isPlaying -and $null -ne $tl.LastUpdatedTime -and $tl.LastUpdatedTime.Ticks -gt 0) {
                    $now = [DateTimeOffset]::UtcNow
                    $diff = ($now - $tl.LastUpdatedTime.ToUniversalTime()).TotalSeconds
                    if ($diff -gt 0 -and $diff -lt 86400) {
                        $rate = 1.0
                        if ($pb.PlaybackRate) { $rate = [double]$pb.PlaybackRate }
                        $pos += ($diff * $rate)
                    }
                }
            }
            $out = @{
                has_media  = $true
                title      = [string]$props.Title
                artist     = [string]$props.Artist
                is_playing = $isPlaying
                position   = [double]$pos
                duration   = [double]$dur
            }
            Write-Output ($out | ConvertTo-Json -Compress)
        } else {
            Write-Output '{"has_media":false}'
        }
    } catch {
        Write-Output '{"has_media":false}'
    }
    $tick++
    if ($tick -ge 90) {
        $tick = 0
        [System.GC]::Collect()
    }
    Start-Sleep -Milliseconds 850
}
"""


class MediaWorker(QObject):
    """
    Worker background Dual-Engine (GSMTC + Win32 Fallback) yang sangat hemat CPU/RAM:
    - Tidak memancarkan sinyal Qt berulang saat lagu dijeda / idle (0% CPU saat diam).
    - Mempertahankan kapitalisasi asli judul & artis lagu.
    - Pencari Lirik Tersinkronisasi LRCLIB & Cover Art Resmi iTunes.
    """
    media_updated = pyqtSignal(dict)
    lyrics_updated = pyqtSignal(list, str)
    artwork_updated = pyqtSignal(bytes)

    def __init__(self):
        super().__init__()
        self.running = True
        self.current_track_key = ""
        self.display_title = "Tidak ada musik"
        self.display_artist = "Putar Spotify / YouTube"
        self.track_duration = 210.0
        self.current_position = 0.0
        self.local_anchor_time = time.monotonic()
        self.is_playing = False
        self.manual_offset = 0.0
        self.current_art_key = ""
        self.ps_process = None
        self._last_emitted_state = None
        self._last_art_bytes = b""

    def start_worker(self):
        threading.Thread(target=self._run_media_listener, daemon=True).start()
        threading.Thread(target=self._run_clock_emitter, daemon=True).start()

    def get_snapshot(self) -> dict:
        """Snapshot status media saat ini untuk Control Center / widget lain."""
        if self.is_playing:
            live_pos = self.current_position + (time.monotonic() - self.local_anchor_time) + self.manual_offset
        else:
            live_pos = self.current_position + self.manual_offset
        return {
            "has_media": bool(self.current_track_key),
            "title": self.display_title,
            "artist": self.display_artist,
            "is_playing": self.is_playing,
            "position": max(0.0, min(live_pos, self.track_duration)),
            "duration": max(1.0, self.track_duration),
            "art_bytes": self._last_art_bytes,
        }

    def _run_media_listener(self):
        if not IS_WINDOWS:
            return

        creation_flags = 0x08000000  # CREATE_NO_WINDOW
        try:
            self.ps_process = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-NoLogo",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    POWERSHELL_GSMTC_SCRIPT,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=creation_flags,
            )

            for line in self.ps_process.stdout:
                if not self.running:
                    break
                line = line.strip()
                if not line or not line.startswith("{"):
                    continue
                try:
                    data = json.loads(line)
                    if not data.get("has_media") or not data.get("title"):
                        data = detect_playing_media_win32_fallback()
                    self._process_media_data(data)
                except Exception:
                    pass
        except Exception:
            while self.running:
                data = detect_playing_media_win32_fallback()
                self._process_media_data(data)
                time.sleep(1.2)

    def _emit_if_changed(self, payload: dict, force: bool = False):
        if not self.running:
            return
        sig = (
            payload.get("title"),
            payload.get("artist"),
            payload.get("is_playing"),
            round(payload.get("position", 0.0), 1),
            round(payload.get("duration", 0.0), 1),
        )
        if force or sig != self._last_emitted_state:
            self._last_emitted_state = sig
            self.media_updated.emit(payload)

    def _process_media_data(self, data: dict):
        if not data.get("has_media") or not data.get("title"):
            was_active = bool(self.current_track_key) or self.is_playing
            self.is_playing = False
            self.current_position = 0.0
            self.current_track_key = ""
            self.display_title = "Tidak ada musik"
            self.display_artist = "Putar Spotify / YouTube"
            if was_active or self._last_emitted_state is None:
                self._emit_if_changed({
                    "has_media": False,
                    "title": self.display_title,
                    "artist": self.display_artist,
                    "is_playing": False,
                    "position": 0.0,
                    "duration": 0.0,
                }, force=True)
            return

        raw_title = data.get("title", "")
        raw_artist = data.get("artist", "")
        is_playing = bool(data.get("is_playing", False))
        reported_pos = float(data.get("position", 0.0))
        reported_dur = float(data.get("duration", 0.0))

        clean_title, clean_artist = clean_song_metadata(raw_title, raw_artist)
        track_key = f"{clean_artist.lower()}|{clean_title.lower()}"

        if reported_dur > 5.0:
            self.track_duration = reported_dur

        # Lagu baru terdeteksi
        if track_key != self.current_track_key and clean_title:
            self.current_track_key = track_key
            self.display_title = clean_title
            self.display_artist = clean_artist or "Artis Tidak Diketahui"
            self.is_playing = is_playing
            self.current_position = max(0.0, reported_pos)
            self.local_anchor_time = time.monotonic()
            self.manual_offset = 0.0
            if reported_dur <= 5.0:
                self.track_duration = 210.0

            self._emit_if_changed({
                "has_media": True,
                "title": self.display_title,
                "artist": self.display_artist,
                "is_playing": self.is_playing,
                "position": self.current_position,
                "duration": max(1.0, self.track_duration),
            }, force=True)

            threading.Thread(
                target=self._fetch_lyrics_and_art,
                args=(clean_title, clean_artist, raw_title, self.track_duration),
                daemon=True,
            ).start()
        else:
            prev_playing = self.is_playing
            self.is_playing = is_playing
            if is_playing:
                local_elapsed = self.current_position + (time.monotonic() - self.local_anchor_time)
                drift = abs(local_elapsed - reported_pos)
                if drift > 1.8:
                    self.current_position = reported_pos
                    self.local_anchor_time = time.monotonic()
                else:
                    self.current_position += (reported_pos - local_elapsed) * 0.22
            else:
                self.current_position = reported_pos
                self.local_anchor_time = time.monotonic()

            if prev_playing != is_playing:
                self._emit_if_changed({
                    "has_media": True,
                    "title": self.display_title,
                    "artist": self.display_artist,
                    "is_playing": self.is_playing,
                    "position": max(0.0, min(self.current_position, self.track_duration)),
                    "duration": max(1.0, self.track_duration),
                }, force=True)

    def _run_clock_emitter(self):
        """
        Loop pemancar waktu hemat CPU:
        - Saat musik berputar: ~15 FPS halus (cukup presisi untuk scrubber & lirik karaoke).
        - Saat dijeda/idle: Tidur 350ms dan TIDAK memancarkan sinyal duplikat ke UI!
        """
        while self.running:
            try:
                if self.is_playing and self.current_track_key:
                    now_mono = time.monotonic()
                    live_pos = self.current_position + (now_mono - self.local_anchor_time) + self.manual_offset
                    self._emit_if_changed({
                        "has_media": True,
                        "title": self.display_title,
                        "artist": self.display_artist,
                        "is_playing": True,
                        "position": max(0.0, min(live_pos, self.track_duration)),
                        "duration": max(1.0, self.track_duration),
                    })
                    time.sleep(0.066)  # ~15 FPS mulus & 2x lebih hemat CPU
                else:
                    time.sleep(0.35)
            except Exception:
                break

    def _fetch_lyrics_and_art(self, clean_title: str, clean_artist: str, raw_title: str, duration: float):
        try:
            from core.i18n import tr
            if self.running:
                self.lyrics_updated.emit([], tr("lyrics_searching", title=clean_title))
            parsed, sync_type, lrc_dur = fetch_lyrics_from_lrclib(clean_title, clean_artist, raw_title, duration)
            if not self.running:
                return

            if parsed:
                if lrc_dur > 10.0:
                    self.track_duration = lrc_dur
                self.lyrics_updated.emit(parsed, sync_type)
            else:
                self.lyrics_updated.emit([], tr("lyrics_unavailable_track", title=clean_title))

            art_key = f"{clean_artist.lower()}|{clean_title.lower()}"
            if art_key != self.current_art_key:
                self.current_art_key = art_key
                art_url = fetch_artwork_url(clean_title, clean_artist)
                if not self.running:
                    return
                img_bytes = download_artwork_bytes(art_url) if art_url else b""
                self._last_art_bytes = img_bytes if img_bytes else b""
                if self.running:
                    self.artwork_updated.emit(self._last_art_bytes)
        except Exception:
            pass

    def seek_to_ratio(self, ratio: float):
        """Mengatur offset posisi tampilan lokal saat user menggeser scrubber."""
        ratio = max(0.0, min(1.0, float(ratio)))
        target_sec = ratio * max(1.0, self.track_duration)
        self.current_position = target_sec
        self.local_anchor_time = time.monotonic()

    def adjust_lyric_offset(self, delta_seconds: float):
        self.manual_offset += delta_seconds

    def reset_lyric_timer(self):
        self.manual_offset = 0.0

    def send_command(self, cmd: str):
        if not IS_WINDOWS:
            return
        if cmd == "play_pause":
            send_windows_media_key(VK_MEDIA_PLAY_PAUSE)
        elif cmd == "next":
            send_windows_media_key(VK_MEDIA_NEXT_TRACK)
            self.reset_lyric_timer()
        elif cmd == "prev":
            send_windows_media_key(VK_MEDIA_PREV_TRACK)
            self.reset_lyric_timer()

    def stop_worker(self):
        self.running = False
        if self.ps_process:
            try:
                self.ps_process.terminate()
                self.ps_process.wait(timeout=0.6)
            except Exception:
                try:
                    self.ps_process.kill()
                except Exception:
                    pass
            self.ps_process = None
