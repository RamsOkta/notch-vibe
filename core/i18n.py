"""
Geds N&D (Notch & Dock) — Multi-Language & System Locale Engine
================================================================
Mendukung:
- 'auto': Deteksi otomatis bahasa sistem Windows / OS laptop (GetUserDefaultUILanguage / QLocale).
- 'id': Bahasa Indonesia
- 'en': English
- 'ja': 日本語
"""

import locale
from core.config import IS_WINDOWS


LANGUAGE_OPTIONS = [
    ("auto", "Otomatis (Ikuti Bahasa Laptop)", "Auto (Follow System Language)"),
    ("id", "Bahasa Indonesia", "Bahasa Indonesia"),
    ("en", "English", "English"),
    ("ja", "日本語 (Japanese)", "日本語 (Japanese)"),
]

_TRANSLATIONS: dict[str, dict[str, str]] = {
    # --- Brand & Tray ---
    "app_name": {
        "id": "Geds N&D (Notch & Dock)",
        "en": "Geds N&D (Notch & Dock)",
        "ja": "Geds N&D (Notch & Dock)",
    },
    "tray_tooltip": {
        "id": "Geds N&D (Notch & Dock) • Alt+Space Spotlight • Ctrl+Shift+K Palette",
        "en": "Geds N&D (Notch & Dock) • Alt+Space Spotlight • Ctrl+Shift+K Palette",
        "ja": "Geds N&D (Notch & Dock) • Alt+Space 検索 • Ctrl+Shift+K パレット",
    },
    "tray_open_spotlight": {
        "id": "Buka Spotlight Search (Alt + Space)",
        "en": "Open Spotlight Search (Alt + Space)",
        "ja": "Spotlight検索を開く (Alt + Space)",
    },
    "tray_open_palette": {
        "id": "Buka Command Palette (Ctrl + Shift + K)",
        "en": "Open Command Palette (Ctrl + Shift + K)",
        "ja": "コマンドパレットを開く (Ctrl + Shift + K)",
    },
    "tray_settings": {
        "id": "Pengaturan Geds N&D...",
        "en": "Geds N&D Settings...",
        "ja": "Geds N&D 設定...",
    },
    "tray_restore_taskbar": {
        "id": "Pulihkan Taskbar Windows",
        "en": "Restore Windows Taskbar",
        "ja": "Windowsタスクバーを復元",
    },
    "tray_quit": {
        "id": "Keluar dari Geds N&D",
        "en": "Quit Geds N&D",
        "ja": "Geds N&D を終了",
    },

    # --- Notch Tabs & Header ---
    "tab_music": {"id": "Musik", "en": "Music", "ja": "音楽"},
    "tab_shelf": {"id": "Shelf", "en": "Shelf", "ja": "シェルフ"},
    "tab_clip": {"id": "Klip", "en": "Clips", "ja": "クリップ"},
    "tab_focus": {"id": "Fokus", "en": "Focus", "ja": "集中"},
    "tab_tools": {"id": "Alat", "en": "Tools", "ja": "ツール"},
    "no_music": {"id": "Tidak ada musik", "en": "No Media Playing", "ja": "再生中のメディアなし"},
    "play_hint": {"id": "Putar Spotify / YouTube", "en": "Play Spotify / YouTube", "ja": "Spotify / YouTube を再生"},
    "waiting_song": {"id": "Menunggu lagu...", "en": "Waiting for track...", "ja": "待機中..."},
    "open_btn": {"id": "Buka", "en": "Open", "ja": "開く"},
    "pin_tooltip": {"id": "Kunci Notch Tetap Terbuka (Stay Open)", "en": "Pin Notch Open (Stay Open)", "ja": "ノッチを固定表示"},
    "palette_tooltip": {"id": "Command Palette (Ctrl+Shift+K)", "en": "Command Palette (Ctrl+Shift+K)", "ja": "コマンドパレット (Ctrl+Shift+K)"},
    "settings_tooltip": {"id": "Pengaturan Geds N&D (Notch & Dock)", "en": "Geds N&D Settings", "ja": "Geds N&D 設定"},
    "mixer_tooltip": {"id": "Sound Mixer Per-Aplikasi & Output Audio", "en": "Per-App Sound Mixer & Audio Output", "ja": "アプリ別音量ミキサー"},
    "lyrics_tooltip": {"id": "Buka Mode Lirik Karaoke", "en": "Open Synced Lyrics View", "ja": "同期歌詞を表示"},
    "mic_tooltip": {"id": "Bisukan / Aktifkan Mikrofon Global", "en": "Global Microphone Mute Toggle", "ja": "マイクのミュート切替"},
    "mute_tooltip": {"id": "Bisukan / Bunyikan Audio", "en": "Mute / Unmute Audio", "ja": "音量ミュート切替"},

    # --- Hardware HUDs & Islands ---
    "hud_volume": {"id": "Volume", "en": "Volume", "ja": "音量"},
    "hud_muted": {"id": "Bisukan", "en": "Muted", "ja": "消音"},
    "hud_brightness": {"id": "Layar", "en": "Display", "ja": "明るさ"},
    "hud_charging": {"id": "Mengisi Daya", "en": "Charging", "ja": "充電中"},
    "hud_battery_mode": {"id": "Mode Baterai", "en": "On Battery", "ja": "バッテリー"},
    "hud_full_bat": {"id": "Baterai Penuh ({pct}%)", "en": "Battery Charged ({pct}%)", "ja": "充電完了 ({pct}%)"},
    "hud_unplug": {"id": "Cabut", "en": "Unplug", "ja": "抜く"},
    "hud_caps_on": {"id": "Caps Lock AKTIF", "en": "Caps Lock ON", "ja": "Caps Lock オン"},
    "hud_caps_off": {"id": "Caps Lock MATI", "en": "Caps Lock OFF", "ja": "Caps Lock オフ"},
    "hud_download": {"id": "Unduhan: {name}", "en": "Downloaded: {name}", "ja": "完了: {name}"},
    "hud_done": {"id": "Selesai", "en": "Done", "ja": "完了"},
    "hud_mic_muted": {"id": "Mikrofon DIBISUKAN", "en": "Microphone MUTED", "ja": "マイク ミュート"},
    "hud_mic_active": {"id": "Mikrofon AKTIF", "en": "Microphone LIVE", "ja": "マイク オン"},
    "hud_timer_done": {"id": "Timer Fokus Selesai!", "en": "Focus Timer Finished!", "ja": "タイマー終了！"},
    "hud_capture_saved": {"id": "Tangkapan Disimpan ke Shelf", "en": "Capture Staged to Shelf", "ja": "シェルフに保存"},
    "hud_color_copied": {"id": "Warna Disalin: {hex}", "en": "Color Copied: {hex}", "ja": "カラーコピー: {hex}"},

    # --- Sound Mixer ---
    "back_music": {"id": "← Musik", "en": "← Music", "ja": "← 音楽"},
    "mixer_title": {"id": "Sound Mixer & Audio Switcher", "en": "Sound Mixer & Audio Switcher", "ja": "音量ミキサー・出力切替"},
    "switch_output": {"id": "Ganti Output (Win+A)", "en": "Switch Output (Win+A)", "ja": "出力切替 (Win+A)"},
    "no_audio_apps": {
        "id": "Belum ada aplikasi pemutar audio aktif.\nPutar Spotify, Browser, atau Discord lalu tekan ↻.",
        "en": "No active audio sessions found.\nPlay Spotify, Browser, or Discord then tap ↻.",
        "ja": "再生中のオーディオアプリがありません。\nSpotifyやブラウザを再生して↻を押してください。",
    },

    # --- File Shelf ---
    "shelf_header": {
        "id": "Shelf  •  Seret file atau klik kanan konversi/zip",
        "en": "Shelf  •  Drop files or right-click to convert/zip",
        "ja": "シェルフ • ドラッグまたは右クリックで変換/ZIP",
    },
    "shelf_count": {
        "id": "Shelf  •  {n} file siap ditarik / dikonversi",
        "en": "Shelf  •  {n} files ready to drag / convert",
        "ja": "シェルフ • {n} 個のファイル",
    },
    "shelf_empty": {
        "id": "Taruh file di sini untuk dipindahkan antar aplikasi\n(Klik 2x buka  •  Seret keluar untuk kirim ke WhatsApp / Browser)",
        "en": "Drop files here to move between apps\n(Double-click open  •  Drag out to WhatsApp / Browser)",
        "ja": "ここにファイルをドロップ\n（ダブルクリックで開く・ドラッグで共有）",
    },
    "btn_capture": {"id": "Capture", "en": "Capture", "ja": "キャプチャ"},
    "btn_eyedrop": {"id": "Warna Hex", "en": "Color Pick", "ja": "色抽出"},
    "btn_zip_all": {"id": "Zip Semua", "en": "Zip All", "ja": "すべてZIP"},
    "btn_clear": {"id": "Bersihkan", "en": "Clear", "ja": "クリア"},

    # --- Clipboard / Snippets / Search ---
    "sub_clipboard": {"id": "Clipboard", "en": "Clipboard", "ja": "履歴"},
    "sub_snippets": {"id": "Snippets", "en": "Snippets", "ja": "スニペット"},
    "sub_translate": {"id": "Cari / Translate", "en": "Search / Translate", "ja": "検索・翻訳"},
    "ph_clip_filter": {"id": "Filter klip...", "en": "Filter clips...", "ja": "履歴を検索..."},
    "btn_clear_short": {"id": "Bersih", "en": "Clear", "ja": "消去"},
    "btn_copy": {"id": "Salin", "en": "Copy", "ja": "コピー"},
    "btn_open_url": {"id": "Buka URL", "en": "Open URL", "ja": "URLを開く"},
    "btn_send_email": {"id": "Kirim Email", "en": "Email", "ja": "メール"},
    "clip_empty": {
        "id": "Riwayat clipboard kosong — Salin teks apa saja untuk muncul otomatis di sini.",
        "en": "Clipboard history is empty — Copy any text to capture it here.",
        "ja": "クリップボード履歴は空です。テキストをコピーすると表示されます。",
    },

    # --- Focus Tab ---
    "mode_pomodoro": {"id": "Pomodoro", "en": "Pomodoro", "ja": "ポモドーロ"},
    "mode_stopwatch": {"id": "Stopwatch", "en": "Stopwatch", "ja": "ストップウォッチ"},
    "btn_start": {"id": "Mulai", "en": "Start", "ja": "開始"},
    "btn_pause": {"id": "Jeda", "en": "Pause", "ja": "一時停止"},
    "btn_resume": {"id": "Lanjut", "en": "Resume", "ja": "再開"},
    "btn_reset": {"id": "Reset", "en": "Reset", "ja": "リセット"},
    "btn_keep_awake": {"id": "Keep Awake", "en": "Keep Awake", "ja": "スリープ防止"},
    "btn_mic_active": {"id": "Mic Aktif", "en": "Mic Live", "ja": "マイクオン"},
    "btn_mic_muted": {"id": "Mic Bisukan", "en": "Mic Muted", "ja": "マイク消音"},
    "btn_dnd": {"id": "Fokus DND", "en": "Focus DND", "ja": "集中モード"},
    "btn_tele": {"id": "Teleprompter", "en": "Teleprompter", "ja": "プロンプター"},
    "tab_notes": {"id": "Catatan / Skrip", "en": "Notes / Script", "ja": "メモ・台本"},
    "tab_reminders": {"id": "Pengingat", "en": "Reminders", "ja": "リマインダー"},

    # --- Tools Tab ---
    "snap_lbl": {"id": "Snap:", "en": "Snap:", "ja": "配置:"},
    "snap_left": {"id": "Kiri", "en": "Left", "ja": "左"},
    "snap_right": {"id": "Kanan", "en": "Right", "ja": "右"},
    "snap_top": {"id": "Atas", "en": "Top", "ja": "上"},
    "snap_center": {"id": "Tengah", "en": "Center", "ja": "中央"},
    "snap_max": {"id": "Penuh", "en": "Max", "ja": "最大化"},
    "tool_camera": {"id": "Kamera", "en": "Camera", "ja": "カメラ"},
    "tool_clean": {"id": "Lap Layar", "en": "Clean Lock", "ja": "画面ロック"},
    "tool_terminal": {"id": "Terminal", "en": "Terminal", "ja": "端末"},
    "tool_palette": {"id": "Palet", "en": "Palette", "ja": "パレット"},
    "weather_offline": {"id": "Cuaca: Offline", "en": "Weather: Offline", "ja": "天気: オフライン"},
    "weather_local": {"id": "Cuaca: Lokal", "en": "Weather: Local", "ja": "天気: ローカル"},

    # --- Command Palette & Spotlight ---
    "palette_placeholder": {
        "id": "Command Palette  •  Ketik aplikasi, aksi, klip, snippet, file, hitungan (25*4), atau ?web...",
        "en": "Command Palette  •  Search apps, actions, clips, snippets, files, math (25*4), or ?web...",
        "ja": "コマンドパレット • アプリ、機能、履歴、ファイル、計算、または ?検索...",
    },
    "palette_empty": {
        "id": "Tidak ada hasil cocok — ketik ?kata untuk mencari di web.",
        "en": "No matching items — type ?query to search the web.",
        "ja": "一致する項目がありません — ?キーワード でWeb検索",
    },
    "spotlight_placeholder": {
        "id": "Spotlight Search  •  Cari aplikasi, hitung (25*4), atau buka web...",
        "en": "Spotlight Search  •  Find apps, calculate (25*4), or open URL...",
        "ja": "Spotlight検索 • アプリ検索、計算 (25*4)、URLを開く...",
    },
    "spotlight_nav": {
        "id": "↑ ↓ Navigasi   •   ↵ Buka / Salin   •   esc Tutup",
        "en": "↑ ↓ Navigate   •   ↵ Open / Copy   •   esc Close",
        "ja": "↑ ↓ 移動   •   ↵ 開く・コピー   •   esc 閉じる",
    },

    # --- Control Center & Stack ---
    "cc_title": {"id": "Control Center", "en": "Control Center", "ja": "コントロールセンター"},
    "cc_display": {"id": "Tampilan", "en": "Display", "ja": "ディスプレイ"},
    "cc_sound": {"id": "Suara", "en": "Sound", "ja": "サウンド"},
    "cc_snip": {"id": "Tangkapan Layar", "en": "Screenshot", "ja": "スクリーンショット"},
    "cc_lock": {"id": "Kunci Layar", "en": "Lock Screen", "ja": "画面をロック"},
    "cc_settings": {"id": "Setelan", "en": "Settings", "ja": "設定"},
    "stack_title": {"id": "Unduhan (Downloads)", "en": "Downloads", "ja": "ダウンロード"},
    "stack_open": {"id": "Buka di File Explorer  →", "en": "Open in File Explorer  →", "ja": "エクスプローラーで開く →"},

    # --- Settings Dialog ---
    "set_title": {
        "id": "Pengaturan Geds N&D (Notch & Dock)",
        "en": "Geds N&D (Notch & Dock) Settings",
        "ja": "Geds N&D (Notch & Dock) 設定",
    },
    "set_nav_dock": {"id": "Desktop & Dock", "en": "Desktop & Dock", "ja": "デスクトップとDock"},
    "set_nav_apps": {"id": "Aplikasi Tersemat", "en": "Pinned Apps", "ja": "固定アプリ"},
    "set_nav_notch": {"id": "Dynamic Notch", "en": "Dynamic Notch", "ja": "ダイナミックノッチ"},
    "set_nav_perf": {"id": "Performa, Bahasa & Layar", "en": "Performance, Language & Display", "ja": "パフォーマンス・言語・画面"},
    "set_reset": {"id": "Reset Default", "en": "Reset Defaults", "ja": "初期設定に戻す"},
    "set_cancel": {"id": "Batal", "en": "Cancel", "ja": "キャンセル"},
    "set_save": {"id": "Simpan && Terapkan", "en": "Save && Apply", "ja": "保存して適用"},
    "set_lang_label": {"id": "Bahasa Aplikasi (Language)", "en": "App Language", "ja": "表示言語 (Language)"},
    "set_lang_sub": {
        "id": "Pilih Otomatis untuk mengikuti bahasa Windows/laptop Anda, atau pilih bahasa kustom.",
        "en": "Choose Auto to follow your laptop's OS language, or pick a custom language.",
        "ja": "「自動」でWindowsの言語に合わせるか、任意の言語を選択できます。",
    },
    "set_detected_hw": {
        "id": "Perangkat Terdeteksi:\n{threads} Thread CPU • {ram} GB RAM\nBahasa OS: {os_lang}",
        "en": "Detected Hardware:\n{threads} CPU Threads • {ram} GB RAM\nSystem OS: {os_lang}",
        "ja": "検出デバイス:\n{threads} スレッド CPU • {ram} GB RAM\nOS言語: {os_lang}",
    },
}

_ACTIVE_LANG: str = "id"


def detect_system_language() -> str:
    """Mendeteksi bahasa UI Windows/OS laptop pengguna ('id', 'en', atau 'ja')."""
    if IS_WINDOWS:
        try:
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            primary = lang_id & 0x3FF
            # 0x21 = Indonesian, 0x3E = Malay, 0x11 = Japanese, 0x09 = English
            if primary in (0x21, 0x3E):
                return "id"
            if primary == 0x11:
                return "ja"
            if primary == 0x09:
                return "en"
        except Exception:
            pass
    try:
        loc = (locale.getdefaultlocale()[0] or "").lower()
        if loc.startswith(("id", "ms")):
            return "id"
        if loc.startswith("ja"):
            return "ja"
        if loc.startswith("en"):
            return "en"
    except Exception:
        pass
    return "en"


def resolve_language_code(pref: str | None) -> str:
    p = (pref or "auto").strip().lower()
    if p == "auto" or p not in ("id", "en", "ja"):
        return detect_system_language()
    return p


def set_app_language(pref: str | None) -> str:
    global _ACTIVE_LANG
    _ACTIVE_LANG = resolve_language_code(pref)
    return _ACTIVE_LANG


def get_app_language() -> str:
    return _ACTIVE_LANG


def tr(key: str, **kwargs) -> str:
    """Mengambil teks terjemahan sesuai bahasa aktif dengan fallback aman."""
    entry = _TRANSLATIONS.get(key)
    if not entry:
        return key
    txt = entry.get(_ACTIVE_LANG) or entry.get("en") or entry.get("id") or key
    if kwargs:
        try:
            return txt.format(**kwargs)
        except Exception:
            return txt
    return txt
