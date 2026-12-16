"""
Geds N&D (Notch & Dock) — Native Win32 System Engine & Adaptive Performance Core
=================================================================================
Mesin sistem murni Win32/ctypes tanpa dependensi pihak ketiga berat:
- Adaptive Performance Profile: Otomatis menyesuaikan FPS, interval polling, & efek
  agar mulus di laptop spek ringan (4GB/8GB, dual-core) hingga layar 144Hz.
- CoreAudio COM Master Volume Controller (0ms latency, tanpa subprocess).
- Kernel LCD Display Brightness Controller via \\\\.\\LCD IOCTL (0ms latency).
- System Monitor (CPU, RAM, Baterai) murni Win32 API.
- Recycle Bin Manager (deteksi isi kosong/penuh, Empty Trash, Drag-to-Trash).
- DWM-Cloak Aware Window Manager (bebas ghost UWP apps, mendukung multi-window).
- Native Wi-Fi SSID Detector (wlanapi.dll, tanpa subprocess).
- Unified Config Manager (geds_config.json + migrasi otomatis konfigurasi lama).
"""

import os
import sys
import re
import ast
import math
import time
import json
import uuid
import threading
import subprocess
import ctypes
from ctypes import wintypes

from core.config import (
    IS_WINDOWS,
    BASE_DIR,
    GEDS_CONFIG_FILE,
    LEGACY_NUSA_CONFIG_FILE,
    LEGACY_DOCK_CONFIG_FILE,
    DOCK_BASE_ICON_SIZE,
)
from core.i18n import set_app_language

if IS_WINDOWS:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    shell32 = ctypes.windll.shell32
    ole32 = ctypes.windll.ole32
    try:
        dwmapi = ctypes.windll.dwmapi
        dwmapi.DwmGetWindowAttribute.argtypes = [
            wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
        ]
        dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long
    except Exception:
        dwmapi = None

    # Deklarasi tipe argumen & return 64-bit presisi (anti-OverflowError di x64 Windows)
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    user32.EnumDesktopWindows.argtypes = [wintypes.HANDLE, WNDENUMPROC, wintypes.LPARAM]
    user32.EnumDesktopWindows.restype = wintypes.BOOL
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    user32.CloseDesktop.restype = wintypes.BOOL

    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    user32.FindWindowExW.restype = wintypes.HWND
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND

    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.IsIconic.argtypes = [wintypes.HWND]
    user32.IsIconic.restype = wintypes.BOOL
    user32.IsZoomed.argtypes = [wintypes.HWND]
    user32.IsZoomed.restype = wintypes.BOOL

    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wintypes.LONG
    user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
    user32.SetWindowLongW.restype = wintypes.LONG
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.restype = ctypes.c_int
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL

    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    user32.SetForegroundWindow.restype = wintypes.BOOL
    user32.BringWindowToTop.argtypes = [wintypes.HWND]
    user32.BringWindowToTop.restype = wintypes.BOOL
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.GetKeyState.argtypes = [ctypes.c_int]
    user32.GetKeyState.restype = ctypes.c_short
    user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT
    ]
    user32.SetWindowPos.restype = wintypes.BOOL
    try:
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    except Exception:
        pass

    kernel32.GetLogicalDrives.argtypes = []
    kernel32.GetLogicalDrives.restype = wintypes.DWORD
    kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetDriveTypeW.restype = wintypes.UINT
    kernel32.SetThreadExecutionState.argtypes = [wintypes.DWORD]
    kernel32.SetThreadExecutionState.restype = wintypes.DWORD
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    ole32.CoTaskMemFree.restype = None

    user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    user32.MonitorFromWindow.restype = wintypes.HANDLE
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HANDLE
    user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
    user32.SystemParametersInfoW.restype = wintypes.BOOL

    shell32.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.c_void_p]
    shell32.SHAppBarMessage.restype = ctypes.c_size_t

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


# =============================================================================
# 1. Adaptive Hardware & Performance Profile
# =============================================================================

def detect_hardware_specs() -> dict:
    """Mendeteksi spek CPU & RAM perangkat secara instan tanpa dependensi luar."""
    cpu_threads = os.cpu_count() or 4
    total_ram_gb = 8.0
    if IS_WINDOWS:
        try:
            class _MEMSTAT(ctypes.Structure):
                _fields_ = [
                    ("dwLength", wintypes.DWORD),
                    ("dwMemoryLoad", wintypes.DWORD),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            ms = _MEMSTAT()
            ms.dwLength = ctypes.sizeof(_MEMSTAT)
            if kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                total_ram_gb = round(ms.ullTotalPhys / (1024 ** 3), 1)
        except Exception:
            pass
    return {"cpu_threads": cpu_threads, "ram_gb": total_ram_gb}


def compute_performance_profile(mode: str = "auto", refresh_hz: float = 60.0) -> dict:
    """
    Menghitung parameter FPS & polling optimal agar berjalan mulus di laptop mana pun:
    - 'auto': Adaptif terhadap jumlah thread CPU, kapasitas RAM, & refresh rate monitor.
    - 'battery': Hemat daya & super ringan untuk laptop lama/RAM 4GB.
    - 'ultra': Full monitor refresh rate (60–144 FPS) untuk respon paling instan.
    """
    specs = detect_hardware_specs()
    hz = max(30.0, min(144.0, float(refresh_hz or 60.0)))
    is_modest_hw = (specs["cpu_threads"] <= 4) or (specs["ram_gb"] <= 8.5)

    if mode == "battery":
        return {
            "mode": "battery",
            "anim_ms": 22,          # ~45 FPS mulus & hemat CPU
            "waveform_ms": 50,      # ~20 FPS
            "hud_poll_ms": 380,
            "fg_poll_ms": 350,
            "win_scan_ms": 1400,
            "trash_poll_ms": 6000,
            "shadow_layers": 2,
            "ambient_glow": False,
        }
    elif mode == "ultra":
        frame_ms = max(7, int(round(1000.0 / hz)))
        return {
            "mode": "ultra",
            "anim_ms": frame_ms,    # Native 60Hz/120Hz/144Hz
            "waveform_ms": 28,      # ~35 FPS
            "hud_poll_ms": 180,
            "fg_poll_ms": 200,
            "win_scan_ms": 800,
            "trash_poll_ms": 3500,
            "shadow_layers": 4,
            "ambient_glow": True,
        }
    else:
        # Mode Otomatis (Adaptif)
        if is_modest_hw:
            # Ideal untuk laptop 4-thread / 8GB RAM: 60 FPS halus tanpa membebani CPU/DWM
            return {
                "mode": "auto",
                "anim_ms": 16,      # 60 FPS presisi
                "waveform_ms": 36,  # ~28 FPS (dan berhenti total 0% CPU saat pause!)
                "hud_poll_ms": 260,
                "fg_poll_ms": 250,
                "win_scan_ms": 1000,
                "trash_poll_ms": 4500,
                "shadow_layers": 3,
                "ambient_glow": True,
            }
        else:
            target_hz = min(120.0, hz)
            frame_ms = max(8, int(round(1000.0 / target_hz)))
            return {
                "mode": "auto",
                "anim_ms": frame_ms,
                "waveform_ms": 30,
                "hud_poll_ms": 200,
                "fg_poll_ms": 220,
                "win_scan_ms": 850,
                "trash_poll_ms": 4000,
                "shadow_layers": 4,
                "ambient_glow": True,
            }


# =============================================================================
# 2. Native CoreAudio Master Volume Controller (Pure ctypes COM)
# =============================================================================

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    def __init__(self, guid_str: str):
        u = uuid.UUID(guid_str)
        self.Data1 = u.fields[0]
        self.Data2 = u.fields[1]
        self.Data3 = u.fields[2]
        self.Data4 = (ctypes.c_ubyte * 8)(*u.bytes[8:])


if IS_WINDOWS:
    _CLSID_MMDeviceEnumerator = _GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")
    _IID_IMMDeviceEnumerator = _GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _IID_IAudioEndpointVolume = _GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _IID_IAudioMeterInformation = _GUID("{C02216F6-8C67-4B5B-9D00-D008E73E0064}")
    _IID_IAudioSessionManager2 = _GUID("{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}")
    _IID_IAudioSessionControl2 = _GUID("{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}")
    _IID_ISimpleAudioVolume = _GUID("{87CE5498-68D6-44E5-9215-6DA47EF883D8}")

    _FT_QueryInterface = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)
    )
    _FT_Release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
    _FT_GetDefaultEndpoint = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
    )
    _FT_Activate = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_GUID), wintypes.DWORD,
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    )
    _FT_SetVolScalar = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.c_float, ctypes.c_void_p
    )
    _FT_GetVolScalar = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float)
    )
    _FT_SetMute = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, wintypes.BOOL, ctypes.c_void_p
    )
    _FT_GetMute = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wintypes.BOOL)
    )
    _FT_GetPeakValue = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_float)
    )
    _FT_GetSessionEnumerator = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    )
    _FT_GetSessionCount = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
    )
    _FT_GetSessionAt = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)
    )
    _FT_GetSessionState = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)
    )
    _FT_GetSessionDisplayName = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    )
    _FT_GetSessionProcessId = ctypes.WINFUNCTYPE(
        ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)
    )


class SystemAudioController:
    """Pengontrol Volume Speaker (data_flow=0) & Mikrofon (data_flow=1) murni via CoreAudio COM."""

    def __init__(self, data_flow: int = 0):
        self._data_flow = int(data_flow)  # 0 = eRender (Speaker), 1 = eCapture (Mic)
        self._vol_ptr = None
        self._vtable = None
        self._com_init = False
        if IS_WINDOWS:
            try:
                ole32.CoInitializeEx(None, 0x2)
                self._com_init = True
            except Exception:
                pass
            self._acquire()

    @staticmethod
    def _release_com(ptr):
        if ptr and ptr.value:
            try:
                vt = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                _FT_Release(vt[2])(ptr)
            except Exception:
                pass

    def _acquire(self) -> bool:
        self.close()
        if not IS_WINDOWS:
            return False
        enum_ptr = ctypes.c_void_p()
        dev_ptr = ctypes.c_void_p()
        vol_ptr = ctypes.c_void_p()
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(_CLSID_MMDeviceEnumerator), None, 23,
                ctypes.byref(_IID_IMMDeviceEnumerator), ctypes.byref(enum_ptr)
            )
            if hr != 0 or not enum_ptr.value:
                return False

            evt = ctypes.cast(enum_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            hr2 = _FT_GetDefaultEndpoint(evt[4])(enum_ptr, self._data_flow, 1, ctypes.byref(dev_ptr))
            if hr2 != 0 or not dev_ptr.value:
                return False

            dvt = ctypes.cast(dev_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            hr3 = _FT_Activate(dvt[3])(dev_ptr, ctypes.byref(_IID_IAudioEndpointVolume), 23, None, ctypes.byref(vol_ptr))
            if hr3 != 0 or not vol_ptr.value:
                return False

            self._vol_ptr = vol_ptr
            self._vtable = ctypes.cast(vol_ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            return True
        except Exception:
            self._release_com(vol_ptr)
            return False
        finally:
            self._release_com(dev_ptr)
            self._release_com(enum_ptr)

    def get_volume(self) -> tuple[int, bool]:
        """Mengembalikan (persen_volume 0..100, is_muted)."""
        if not IS_WINDOWS:
            return 50, False
        for attempt in range(2):
            if not self._vol_ptr or not self._vtable:
                if not self._acquire():
                    return 50, False
            try:
                level = ctypes.c_float(0.0)
                muted = wintypes.BOOL(0)
                hr1 = _FT_GetVolScalar(self._vtable[9])(self._vol_ptr, ctypes.byref(level))
                hr2 = _FT_GetMute(self._vtable[15])(self._vol_ptr, ctypes.byref(muted))
                if hr1 == 0 and hr2 == 0:
                    return max(0, min(100, int(round(level.value * 100.0)))), bool(muted.value)
            except Exception:
                pass
            # Perangkat audio mungkin berubah (headset dicabut/dicolok) -> re-acquire
            if attempt == 0:
                self._acquire()
        return 50, False

    def set_volume(self, percent: int) -> bool:
        if not IS_WINDOWS:
            return False
        pct = max(0, min(100, int(percent)))
        scalar = float(pct) / 100.0
        for attempt in range(2):
            if not self._vol_ptr or not self._vtable:
                if not self._acquire():
                    return False
            try:
                hr = _FT_SetVolScalar(self._vtable[7])(self._vol_ptr, scalar, None)
                if hr == 0:
                    if pct > 0:
                        _FT_SetMute(self._vtable[14])(self._vol_ptr, 0, None)
                    return True
            except Exception:
                pass
            if attempt == 0:
                self._acquire()
        return False

    def set_mute(self, mute: bool) -> bool:
        if not IS_WINDOWS:
            return False
        if not self._vol_ptr or not self._vtable:
            if not self._acquire():
                return False
        try:
            hr = _FT_SetMute(self._vtable[14])(self._vol_ptr, 1 if mute else 0, None)
            return hr == 0
        except Exception:
            return False

    def toggle_mute(self) -> tuple[int, bool]:
        vol, muted = self.get_volume()
        self.set_mute(not muted)
        return self.get_volume()

    def close(self):
        if self._vol_ptr:
            self._release_com(self._vol_ptr)
            self._vol_ptr = None
            self._vtable = None


# =============================================================================
# 3. Kernel LCD Display Brightness Controller (Pure Win32 IOCTL)
# =============================================================================

class _DISPLAY_BRIGHTNESS(ctypes.Structure):
    _fields_ = [
        ("ucDisplayPolicy", ctypes.c_ubyte),
        ("ucACBrightness", ctypes.c_ubyte),
        ("ucDCBrightness", ctypes.c_ubyte),
    ]


class SystemBrightnessController:
    """Membaca & mengatur kecerahan layar laptop langsung via \\\\.\\LCD IOCTL (0.1ms)."""

    IOCTL_QUERY = 0x00230498
    IOCTL_SET = 0x0023049C

    def __init__(self):
        self._supported: bool | None = None

    def _open_lcd(self):
        if not IS_WINDOWS:
            return None
        h = kernel32.CreateFileW(r"\\.\LCD", 0xC0000000, 3, None, 3, 0, None)
        if not h or h == INVALID_HANDLE_VALUE:
            # Coba read-only fallback
            h = kernel32.CreateFileW(r"\\.\LCD", 0x80000000, 3, None, 3, 0, None)
            if not h or h == INVALID_HANDLE_VALUE:
                return None
        return h

    def is_supported(self) -> bool:
        if self._supported is None:
            self._supported = self.get_brightness() is not None
        return self._supported

    def get_brightness(self) -> int | None:
        if not IS_WINDOWS:
            return None
        h = self._open_lcd()
        if not h:
            self._supported = False
            return None
        try:
            db = _DISPLAY_BRIGHTNESS()
            br = wintypes.DWORD(0)
            ok = kernel32.DeviceIoControl(
                h, self.IOCTL_QUERY, None, 0,
                ctypes.byref(db), ctypes.sizeof(db), ctypes.byref(br), None
            )
            if ok:
                self._supported = True
                # Cek status AC vs Baterai untuk memilih nilai aktif
                _, is_ac, _ = get_battery_details()
                val = int(db.ucACBrightness if is_ac else db.ucDCBrightness)
                return max(0, min(100, val))
        except Exception:
            pass
        finally:
            kernel32.CloseHandle(h)
        return None

    def set_brightness(self, percent: int) -> bool:
        if not IS_WINDOWS:
            return False
        pct = max(0, min(100, int(percent)))
        h = self._open_lcd()
        if not h:
            return False
        try:
            db = _DISPLAY_BRIGHTNESS()
            db.ucDisplayPolicy = 3  # DISPLAYPOLICY_BOTH (AC & DC)
            db.ucACBrightness = pct
            db.ucDCBrightness = pct
            br = wintypes.DWORD(0)
            ok = kernel32.DeviceIoControl(
                h, self.IOCTL_SET, ctypes.byref(db), ctypes.sizeof(db),
                None, 0, ctypes.byref(br), None
            )
            return bool(ok)
        except Exception:
            return False
        finally:
            kernel32.CloseHandle(h)


# =============================================================================
# 4. System Monitor (CPU, RAM, Baterai) & Wi-Fi SSID (Pure Win32)
# =============================================================================

class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def get_battery_details() -> tuple[int, bool, bool]:
    """Mengembalikan (percent 0..100, is_charging, has_battery)."""
    if not IS_WINDOWS:
        return 100, False, False
    sps = _SYSTEM_POWER_STATUS()
    try:
        if kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
            pct = int(sps.BatteryLifePercent)
            is_ac = sps.ACLineStatus == 1
            has_bat = (pct <= 100) and not (sps.BatteryFlag & 128)
            return (pct if pct <= 100 else 100), is_ac, has_bat
    except Exception:
        pass
    return 100, False, False


class SystemStatsMonitor:
    """Penghitung CPU% dan RAM% real-time murni Win32 tanpa dependensi psutil."""

    def __init__(self):
        self._prev_idle = 0
        self._prev_kernel = 0
        self._prev_user = 0
        self._read_cpu_raw()

    @staticmethod
    def _ft_to_int(ft: wintypes.FILETIME) -> int:
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

    def _read_cpu_raw(self) -> tuple[int, int, int]:
        if not IS_WINDOWS:
            return 0, 0, 0
        idle, kern, usr = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(usr)):
            return self._ft_to_int(idle), self._ft_to_int(kern), self._ft_to_int(usr)
        return 0, 0, 0

    def sample(self) -> dict:
        cpu_pct = 0
        ram_pct = 0
        ram_used_gb = 0.0
        ram_total_gb = 0.0

        if IS_WINDOWS:
            try:
                idle, kern, usr = self._read_cpu_raw()
                d_idle = idle - self._prev_idle
                d_kern = kern - self._prev_kernel
                d_usr = usr - self._prev_user
                self._prev_idle, self._prev_kernel, self._prev_user = idle, kern, usr
                total = d_kern + d_usr
                if total > 0:
                    cpu_pct = max(0, min(100, int(round((1.0 - (d_idle / float(total))) * 100.0))))
            except Exception:
                pass

            try:
                class _MS(ctypes.Structure):
                    _fields_ = [
                        ("dwLength", wintypes.DWORD),
                        ("dwMemoryLoad", wintypes.DWORD),
                        ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                    ]
                ms = _MS()
                ms.dwLength = ctypes.sizeof(_MS)
                if kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                    ram_pct = int(ms.dwMemoryLoad)
                    ram_total_gb = ms.ullTotalPhys / (1024 ** 3)
                    ram_used_gb = (ms.ullTotalPhys - ms.ullAvailPhys) / (1024 ** 3)
            except Exception:
                pass

        return {
            "cpu_pct": cpu_pct,
            "ram_pct": ram_pct,
            "ram_used_gb": ram_used_gb,
            "ram_total_gb": ram_total_gb,
        }


def get_wifi_ssid() -> tuple[str, bool]:
    """Membaca nama SSID Wi-Fi yang sedang tersambung via native wlanapi.dll."""
    if not IS_WINDOWS:
        return "Wi-Fi", True
    try:
        wlan = ctypes.windll.wlanapi
        neg_ver = wintypes.DWORD()
        h_client = wintypes.HANDLE()
        if wlan.WlanOpenHandle(2, None, ctypes.byref(neg_ver), ctypes.byref(h_client)) != 0:
            from core.i18n import tr
            return tr("wifi_disconnected"), False
        try:
            class _WLAN_IF_INFO(ctypes.Structure):
                _fields_ = [
                    ("InterfaceGuid", _GUID),
                    ("strInterfaceDescription", wintypes.WCHAR * 256),
                    ("isState", ctypes.c_int),
                ]

            class _WLAN_IF_LIST(ctypes.Structure):
                _fields_ = [
                    ("dwNumberOfItems", wintypes.DWORD),
                    ("dwIndex", wintypes.DWORD),
                    ("InterfaceInfo", _WLAN_IF_INFO * 1),
                ]

            class _DOT11_SSID(ctypes.Structure):
                _fields_ = [
                    ("uSSIDLength", wintypes.ULONG),
                    ("ucSSID", ctypes.c_char * 32),
                ]

            class _WLAN_ASSOC_ATTR(ctypes.Structure):
                _fields_ = [
                    ("dot11Ssid", _DOT11_SSID),
                    ("dot11BssType", ctypes.c_int),
                    ("dot11Bssid", ctypes.c_ubyte * 6),
                    ("dot11PhyType", ctypes.c_int),
                    ("uDot11PhyIndex", wintypes.ULONG),
                    ("wlanSignalQuality", wintypes.ULONG),
                    ("ulRxRate", wintypes.ULONG),
                    ("ulTxRate", wintypes.ULONG),
                ]

            class _WLAN_CONN_ATTR(ctypes.Structure):
                _fields_ = [
                    ("isState", ctypes.c_int),
                    ("wlanConnectionMode", ctypes.c_int),
                    ("strProfileName", wintypes.WCHAR * 256),
                    ("wlanAssociationAttributes", _WLAN_ASSOC_ATTR),
                ]

            p_list = ctypes.c_void_p()
            if wlan.WlanEnumInterfaces(h_client, None, ctypes.byref(p_list)) != 0 or not p_list.value:
                from core.i18n import tr
                return tr("wifi_unavailable"), False
            try:
                if_list = ctypes.cast(p_list, ctypes.POINTER(_WLAN_IF_LIST)).contents
                count = int(if_list.dwNumberOfItems)
                arr_type = _WLAN_IF_INFO * max(1, count)
                base_addr = p_list.value + _WLAN_IF_LIST.InterfaceInfo.offset
                infos = arr_type.from_address(base_addr)

                for i in range(count):
                    info = infos[i]
                    if info.isState == 1:  # wlan_interface_state_connected
                        data_size = wintypes.DWORD()
                        p_data = ctypes.c_void_p()
                        opcode_type = ctypes.c_int()
                        res = wlan.WlanQueryInterface(
                            h_client, ctypes.byref(info.InterfaceGuid),
                            7, None, ctypes.byref(data_size),
                            ctypes.byref(p_data), ctypes.byref(opcode_type)
                        )
                        if res == 0 and p_data.value:
                            try:
                                conn = ctypes.cast(p_data, ctypes.POINTER(_WLAN_CONN_ATTR)).contents
                                raw_len = int(conn.wlanAssociationAttributes.dot11Ssid.uSSIDLength)
                                raw_bytes = conn.wlanAssociationAttributes.dot11Ssid.ucSSID[:min(32, raw_len)]
                                ssid = raw_bytes.decode("utf-8", errors="replace").strip()
                                if ssid:
                                    return ssid, True
                                if conn.strProfileName:
                                    return conn.strProfileName, True
                                from core.i18n import tr
                                return tr("wifi_connected"), True
                            finally:
                                wlan.WlanFreeMemory(p_data)
                from core.i18n import tr
                return tr("wifi_disconnected"), False
            finally:
                wlan.WlanFreeMemory(p_list)
        finally:
            wlan.WlanCloseHandle(h_client, None)
    except Exception:
        return "Wi-Fi", False


# =============================================================================
# 5. Recycle Bin Manager (Query, Empty, Drag-to-Trash)
# =============================================================================

class _SHQUERYRBINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("i64Size", ctypes.c_longlong),
        ("i64NumItems", ctypes.c_longlong),
    ]


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", wintypes.WORD),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def get_recycle_bin_info() -> tuple[int, int]:
    """Mengembalikan (jumlah_item, total_bytes) di Tempat Sampah Windows."""
    if not IS_WINDOWS:
        return 0, 0
    try:
        rb = _SHQUERYRBINFO()
        rb.cbSize = ctypes.sizeof(_SHQUERYRBINFO)
        hr = shell32.SHQueryRecycleBinW(None, ctypes.byref(rb))
        if hr == 0:
            return int(rb.i64NumItems), int(rb.i64Size)
    except Exception:
        pass
    return 0, 0


def empty_recycle_bin(hwnd: int = 0) -> bool:
    """Mengosongkan Tempat Sampah Windows (dengan dialog konfirmasi aman bawaan OS)."""
    if not IS_WINDOWS:
        return False
    try:
        # Flags = 0 -> menampilkan konfirmasi aman khas macOS/Windows agar tidak salah hapus
        hr = shell32.SHEmptyRecycleBinW(wintypes.HWND(hwnd), None, 0)
        return hr == 0
    except Exception:
        return False


def send_files_to_recycle_bin(paths: list[str]) -> bool:
    """Memindahkan file yang diseret ke ikon Trash Dock masuk ke Tempat Sampah Windows."""
    if not IS_WINDOWS or not paths:
        return False
    valid = [os.path.abspath(p) for p in paths if p and os.path.exists(p)]
    if not valid:
        return False
    try:
        # Double-null terminated string
        from_buf = "\0".join(valid) + "\0\0"
        op = _SHFILEOPSTRUCTW()
        op.hwnd = 0
        op.wFunc = 3  # FO_DELETE
        op.pFrom = from_buf
        op.pTo = None
        op.fFlags = 0x0040 | 0x0010  # FOF_ALLOWUNDO | FOF_NOCONFIRMATION
        res = shell32.SHFileOperationW(ctypes.byref(op))
        return res == 0 and not op.fAnyOperationsAborted
    except Exception:
        return False


# =============================================================================
# 6. DWM-Cloak Aware Window Manager & Multi-Monitor Taskbar Control
# =============================================================================

class WindowManagerWin32:
    """Manajer jendela Windows presisi tinggi (bebas ghost UWP, cache PID->exe hemat CPU)."""

    IGNORED_CLASSES = {
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow", "NotifyIconOverflowWindow",
        "DV2ControlHost", "MultitaskingViewFrame", "ForegroundStaging",
    }
    IGNORED_EXES = {
        "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
        "widgets.exe", "textinputhost.exe", "lockapp.exe", "applicationframehost.exe",
        "systemsettings.exe",
    }

    def __init__(self):
        self._pid_exe_cache: dict[int, tuple[str, str]] = {}

    @staticmethod
    def is_window_cloaked(hwnd: int) -> bool:
        """Memeriksa apakah jendela UWP sedang di-cloak (tersembunyi/suspended oleh DWM)."""
        if not IS_WINDOWS or not dwmapi or not hwnd:
            return False
        try:
            cloaked = wintypes.DWORD(0)
            hr = dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            return (hr == 0) and (cloaked.value != 0)
        except Exception:
            return False

    def _get_exe_info_cached(self, pid_val: int) -> tuple[str, str]:
        """Mengambil (exe_name_lower, full_path) dengan caching per PID untuk menghemat CPU."""
        if pid_val in self._pid_exe_cache:
            return self._pid_exe_cache[pid_val]

        h_proc = kernel32.OpenProcess(0x1000, False, pid_val)
        if not h_proc:
            return "", ""
        try:
            pbuf = ctypes.create_unicode_buffer(512)
            psize = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(h_proc, 0, pbuf, ctypes.byref(psize)):
                full_path = pbuf.value
                exe_name = os.path.basename(full_path).lower()
                self._pid_exe_cache[pid_val] = (exe_name, full_path)
                return exe_name, full_path
        finally:
            kernel32.CloseHandle(h_proc)
        return "", ""

    def scan_running_apps(self, my_pid: int) -> dict:
        """
        Memindai seluruh aplikasi berjalan (termasuk yang di-minimize/di-hide).
        Mengelompokkan multi-jendela per executable & menyingkirkan jendela UWP ghost (cloaked).
        Return: { exe_name: { "path": str, "hwnd": int, "title": str, "windows": [...] } }
        """
        if not IS_WINDOWS:
            return {}

        found: dict[str, dict] = {}
        seen_pids: set[int] = set()

        def enum_cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd):
                return True

            ex_style = user32.GetWindowLongW(hwnd, -20)
            if ex_style & 0x00000080:  # WS_EX_TOOLWINDOW
                return True
            owner = user32.GetWindow(hwnd, 4)  # GW_OWNER
            if owner and not (ex_style & 0x00040000):  # WS_EX_APPWINDOW
                return True

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pid_val = pid.value
            if pid_val == my_pid or pid_val == 0:
                return True

            cbuf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, cbuf, 128)
            cls_name = cbuf.value
            if cls_name in self.IGNORED_CLASSES:
                return True

            # Singkirkan jendela ghost UWP (suspended/virtual desktop lain)
            if self.is_window_cloaked(hwnd):
                return True

            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True

            tbuf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, tbuf, length + 1)
            title = tbuf.value.strip()
            if not title or title in ("Microsoft Text Input Application", "Program Manager"):
                return True

            seen_pids.add(pid_val)
            exe_name, full_path = self._get_exe_info_cached(pid_val)

            # Khusus jendela UWP yang dibungkus ApplicationFrameHost (misal Settings/WhatsApp UWP)
            if exe_name == "applicationframehost.exe":
                exe_name = f"uwp_{title.lower().replace(' ', '_')[:24]}"
                full_path = ""

            if not exe_name or exe_name in self.IGNORED_EXES:
                return True

            win_entry = {
                "hwnd": hwnd,
                "title": title,
                "minimized": bool(user32.IsIconic(hwnd)),
                "z_order": len(seen_pids),
            }

            if exe_name not in found:
                found[exe_name] = {
                    "hwnd": hwnd,
                    "path": full_path,
                    "title": title,
                    "windows": [win_entry],
                }
            else:
                found[exe_name]["windows"].append(win_entry)

            return True

        try:
            hdesk = user32.OpenInputDesktop(0, False, 0x01FF)
            if hdesk:
                user32.EnumDesktopWindows(hdesk, WNDENUMPROC(enum_cb), 0)
                user32.CloseDesktop(hdesk)
            else:
                user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        except Exception:
            pass

        # Urutkan jendela tiap aplikasi secara stabil berdasar HWND agar cycling tidak berbalik arah tiap refresh Z-order!
        for data in found.values():
            wins = data.get("windows", [])
            if len(wins) > 1:
                wins.sort(key=lambda w: w["hwnd"])
                top_w = min(wins, key=lambda w: w.get("z_order", 0))
                data["hwnd"] = top_w["hwnd"]
                data["title"] = top_w["title"]

        # Bersihkan cache PID yang sudah mati agar RAM tetap nol-leak
        if len(self._pid_exe_cache) > 64:
            stale = [p for p in self._pid_exe_cache if p not in seen_pids]
            for p in stale:
                self._pid_exe_cache.pop(p, None)

        return found

    def check_monitor_window_state(
        self,
        host_hwnd: int,
        my_pid: int,
        notch_w_phys: int = 440,
        notch_h_phys: int = 56,
    ) -> dict:
        """
        Evaluasi Z-order jendela KHUSUS pada monitor tempat Dock/Notch berada (100% physical pixels):
        - Anti-bug Multi-Monitor: Klik di Monitor 2 tidak akan mengganggu status Fullscreen di Monitor 1!
        - Anti-bug HiDPI (125%/150%/200%): Seluruh perbandingan memakai koordinat fisik HMONITOR yang sama.
        Return: {
            "dock_fullscreen_active": bool,   # Jendela teratas di monitor ini sedang Fullscreen/Maximized
            "notch_area_covered": bool,       # Ada tab browser / titlebar jendela di area tengah-atas Notch
            "is_exclusive_fullscreen": bool,  # Game / Video F11 borderless penuh
        }
        """
        res = {
            "dock_fullscreen_active": False,
            "notch_area_covered": False,
            "is_exclusive_fullscreen": False,
        }
        if not IS_WINDOWS:
            return res

        class _MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        target_hmon = user32.MonitorFromWindow(wintypes.HWND(host_hwnd), 2) if host_hwnd else 0
        if not target_hmon:
            fg_tmp = user32.GetForegroundWindow()
            target_hmon = user32.MonitorFromWindow(fg_tmp, 1) if fg_tmp else 0
        if not target_hmon:
            return res

        mi = _MONITORINFO()
        mi.cbSize = ctypes.sizeof(_MONITORINFO)
        if not user32.GetMonitorInfoW(target_hmon, ctypes.byref(mi)):
            return res

        mon_left = mi.rcMonitor.left
        mon_top = mi.rcMonitor.top
        mon_right = mi.rcMonitor.right
        mon_bottom = mi.rcMonitor.bottom
        mon_w = max(1, mon_right - mon_left)
        mon_h = max(1, mon_bottom - mon_top)

        work_w = max(1, mi.rcWork.right - mi.rcWork.left)
        work_h = max(1, mi.rcWork.bottom - mi.rcWork.top)

        # Zona tab tengah-atas tempat Notch berada (dalam piksel fisik monitor tersebut)
        mon_cx = mon_left + mon_w // 2
        notch_x1 = mon_cx - (notch_w_phys // 2) - 18
        notch_x2 = mon_cx + (notch_w_phys // 2) + 18
        notch_y2 = mon_top + notch_h_phys

        top_app_checked = [False]

        def enum_z_cb(hwnd, _):
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True

            ex_style = user32.GetWindowLongW(hwnd, -20)
            if ex_style & 0x00000080:  # WS_EX_TOOLWINDOW
                return True
            owner = user32.GetWindow(hwnd, 4)
            if owner and not (ex_style & 0x00040000):
                return True

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == my_pid or pid.value == 0:
                return True

            cbuf = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, cbuf, 128)
            cls_name = cbuf.value
            if cls_name in self.IGNORED_CLASSES:
                return True

            if self.is_window_cloaked(hwnd):
                return True

            if user32.GetWindowTextLengthW(hwnd) <= 0:
                return True

            # Pastikan jendela ini berada di MONITOR YANG SAMA dengan Dock/Notch!
            win_hmon = user32.MonitorFromWindow(hwnd, 2)
            if win_hmon != target_hmon:
                return True

            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return True

            win_w = rect.right - rect.left
            win_h = rect.bottom - rect.top
            if win_w < 80 or win_h < 60:
                return True

            exe_name, _ = self._get_exe_info_cached(pid.value)
            if exe_name in self.IGNORED_EXES and exe_name != "applicationframehost.exe":
                return True

            is_zoomed = bool(user32.IsZoomed(hwnd))
            covers_work = (win_w >= int(work_w * 0.93)) and (win_h >= int(work_h * 0.91))
            covers_mon = (win_w >= int(mon_w * 0.92)) and (win_h >= int(mon_h * 0.90))
            is_max_full = is_zoomed and (win_w >= int(work_w * 0.82)) and (win_h >= int(work_h * 0.82))
            is_fs = is_max_full or covers_work or covers_mon

            # 1. Cek apakah jendela ini menutupi area tab tengah-atas Notch
            overlaps_notch_x = (rect.right > notch_x1) and (rect.left < notch_x2)
            overlaps_notch_y = (rect.top < notch_y2) and (rect.bottom > mon_top + 8)
            if is_fs or (overlaps_notch_x and overlaps_notch_y):
                res["notch_area_covered"] = True

            # Abaikan widget melayang mini Always-On-Top (misal Picture-in-Picture video) saat cek status Dock
            is_tiny_topmost = bool(ex_style & 0x00000008) and (win_w < int(work_w * 0.45)) and (win_h < int(work_h * 0.45))

            # 2. Jendela aplikasi utama PALING ATAS (topmost Z-order) di monitor ini menentukan Intellihide Dock!
            if not top_app_checked[0] and not is_tiny_topmost:
                top_app_checked[0] = True
                res["dock_fullscreen_active"] = is_fs
                style = user32.GetWindowLongW(hwnd, -16)
                has_caption = bool(style & 0x00C00000)
                res["is_exclusive_fullscreen"] = (not has_caption) and (win_w >= int(mon_w * 0.98)) and (win_h >= int(mon_h * 0.98))

            # Jika keduanya sudah terjawab, hentikan enumerasi lebih awal (hemat CPU!)
            if top_app_checked[0] and res["notch_area_covered"]:
                return False
            return True

        try:
            user32.EnumWindows(WNDENUMPROC(enum_z_cb), 0)
        except Exception:
            pass

        return res

    def check_foreground_state(self, screen_geom, my_pid: int) -> dict:
        """Wrapper kompatibilitas yang mendelegasikan ke evaluasi per-monitor."""
        st = self.check_monitor_window_state(0, my_pid)
        return {
            "is_nusa": False,
            "is_desktop": not st["dock_fullscreen_active"],
            "is_maximized_or_fullscreen": st["dock_fullscreen_active"],
            "is_exclusive_fullscreen": st["is_exclusive_fullscreen"],
            "overlaps_dock_y": st["dock_fullscreen_active"],
            "notch_area_covered": st["notch_area_covered"],
        }

    @staticmethod
    def focus_window(hwnd: int, toggle_minimize: bool = True) -> bool:
        """Membawa jendela ke depan, memulihkan jika minimized, atau minimize jika sudah fokus."""
        if not IS_WINDOWS or not hwnd:
            return False
        try:
            fg_hwnd = user32.GetForegroundWindow()
            if toggle_minimize and fg_hwnd == hwnd and not user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
                return True

            if user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            else:
                user32.ShowWindow(hwnd, 5)  # SW_SHOW

            fore_thread = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
            app_thread = kernel32.GetCurrentThreadId()
            if fore_thread and fore_thread != app_thread:
                user32.AttachThreadInput(fore_thread, app_thread, True)
                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
                user32.AttachThreadInput(fore_thread, app_thread, False)
            else:
                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
            return True
        except Exception:
            return False

    @staticmethod
    def bring_app_windows_to_front(windows: list[dict], restore_minimized: bool = False) -> bool:
        """
        Logika macOS Dock: saat berpindah ke aplikasi yang memiliki banyak jendela,
        angkat SELURUH jendela terbuka aplikasi tersebut ke depan secara serentak (atau pulihkan jika semuanya minimized).
        """
        if not IS_WINDOWS or not windows:
            return False
        try:
            non_min = [w for w in windows if not user32.IsIconic(w["hwnd"])]
            targets = non_min if (non_min and not restore_minimized) else list(windows)
            # Urutkan dari belakang ke depan (z_order terbesar -> terkecil) sehingga jendela terakhir aktif berada paling atas
            targets.sort(key=lambda w: w.get("z_order", 0), reverse=True)
            fg_hwnd = user32.GetForegroundWindow()
            fore_thread = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
            app_thread = kernel32.GetCurrentThreadId()
            attached = False
            if fore_thread and fore_thread != app_thread:
                attached = bool(user32.AttachThreadInput(fore_thread, app_thread, True))
            try:
                for idx, w in enumerate(targets):
                    h = w["hwnd"]
                    if not h:
                        continue
                    if user32.IsIconic(h):
                        user32.ShowWindow(h, 9)  # SW_RESTORE
                    else:
                        user32.ShowWindow(h, 5)  # SW_SHOW
                    if idx < len(targets) - 1:
                        # SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
                        user32.SetWindowPos(wintypes.HWND(h), 0, 0, 0, 0, 0, 0x0013)
                top_h = targets[-1]["hwnd"]
                if top_h:
                    user32.SetForegroundWindow(top_h)
                    user32.BringWindowToTop(top_h)
            finally:
                if attached:
                    user32.AttachThreadInput(fore_thread, app_thread, False)
            return True
        except Exception:
            return False

    @staticmethod
    def close_window(hwnd: int):
        if IS_WINDOWS and hwnd:
            try:
                user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:
                pass


class _APPBARDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uCallbackMessage", wintypes.UINT),
        ("uEdge", wintypes.UINT),
        ("rc", wintypes.RECT),
        ("lParam", wintypes.LPARAM),
    ]


class WindowsTaskbarController:
    """
    Pengontrol Taskbar Windows & WorkArea Anti-Bug:
    - Mengatur ABM_SETSTATE = ABS_AUTOHIDE + SW_HIDE agar ruang 40px bawah layar dikembalikan penuh
      dan Taskbar Windows TIDAK PERNAH bocor muncul kembali di belakang Dock!
    - Mendukung 'MacBook Bezel Mode' (menahan batas atas WorkArea 36px agar tab browser yang
      di-maximize otomatis berada tepat di bawah Notch!).
    - Menyimpan & memulihkan 100% state asli pengguna saat Geds N&D ditutup.
    """

    ABM_GETSTATE = 0x00000004
    ABM_SETSTATE = 0x0000000A
    ABS_AUTOHIDE = 0x00000001
    SPI_GETWORKAREA = 0x0030
    SPI_SETWORKAREA = 0x002F

    def __init__(self):
        self._captured = False
        self._orig_abm_state: int | None = None
        self._orig_work_area: tuple[int, int, int, int] | None = None
        self._native_tb_height: int = 60
        self._hide_active = False
        self._reserve_top_px = 0

    @staticmethod
    def _get_primary_monitor_rect() -> tuple[int, int, int, int] | None:
        if not IS_WINDOWS:
            return None

        class _MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        hmon = user32.MonitorFromPoint(wintypes.POINT(0, 0), 1)
        if hmon:
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                return (mi.rcMonitor.left, mi.rcMonitor.top, mi.rcMonitor.right, mi.rcMonitor.bottom)

        cx = user32.GetSystemMetrics(0)
        cy = user32.GetSystemMetrics(1)
        if cx > 0 and cy > 0:
            return (0, 0, cx, cy)
        return None

    def _ensure_captured(self):
        """Dipanggil setelah QApplication aktif (Per-Monitor HiDPI Aware) agar koordinat fisik 100% akurat!"""
        if self._captured or not IS_WINDOWS:
            return
        self._captured = True
        try:
            hwnd_main = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd_main:
                abd = _APPBARDATA()
                abd.cbSize = ctypes.sizeof(_APPBARDATA)
                abd.hWnd = hwnd_main
                self._orig_abm_state = int(shell32.SHAppBarMessage(self.ABM_GETSTATE, ctypes.byref(abd)))
                tb_rc = wintypes.RECT()
                if user32.GetWindowRect(hwnd_main, ctypes.byref(tb_rc)):
                    h = tb_rc.bottom - tb_rc.top
                    if 24 <= h <= 160:
                        self._native_tb_height = h
        except Exception:
            pass
        try:
            rc = wintypes.RECT()
            if user32.SystemParametersInfoW(self.SPI_GETWORKAREA, 0, ctypes.byref(rc), 0):
                self._orig_work_area = (rc.left, rc.top, rc.right, rc.bottom)
        except Exception:
            pass

    def _set_abm_autohide(self, enable_autohide: bool):
        if not IS_WINDOWS:
            return
        try:
            hwnd_main = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd_main:
                abd = _APPBARDATA()
                abd.cbSize = ctypes.sizeof(_APPBARDATA)
                abd.hWnd = hwnd_main
                abd.lParam = self.ABS_AUTOHIDE if enable_autohide else 0
                shell32.SHAppBarMessage(self.ABM_SETSTATE, ctypes.byref(abd))
        except Exception:
            pass

    def _apply_work_area(self, hide_taskbar: bool, reserve_top_px: int):
        if not IS_WINDOWS:
            return
        try:
            mon_rc = self._get_primary_monitor_rect()
            if not mon_rc:
                return
            m_left, m_top, m_right, m_bottom = mon_rc

            cur_rc = wintypes.RECT()
            user32.SystemParametersInfoW(self.SPI_GETWORKAREA, 0, ctypes.byref(cur_rc), 0)

            target_left = m_left if hide_taskbar else (self._orig_work_area[0] if self._orig_work_area else cur_rc.left)
            target_right = m_right if hide_taskbar else (self._orig_work_area[2] if self._orig_work_area else cur_rc.right)
            target_top = m_top + max(0, int(reserve_top_px))

            if hide_taskbar:
                target_bottom = m_bottom
            else:
                target_bottom = self._orig_work_area[3] if self._orig_work_area else cur_rc.bottom
                if target_bottom >= m_bottom:
                    target_bottom = m_bottom - self._native_tb_height

            if (
                cur_rc.left != target_left
                or cur_rc.top != target_top
                or cur_rc.right != target_right
                or cur_rc.bottom != target_bottom
            ):
                new_rc = wintypes.RECT(target_left, target_top, target_right, target_bottom)
                # Flag 0 (tanpa SPIF_SENDCHANGE berat agar tidak bikin layar berkedip!)
                user32.SystemParametersInfoW(self.SPI_SETWORKAREA, 0, ctypes.byref(new_rc), 0)
        except Exception:
            pass

    def configure(self, hide_taskbar: bool, reserve_top_px: int = 0):
        self._ensure_captured()
        self._hide_active = bool(hide_taskbar)
        self._reserve_top_px = max(0, int(reserve_top_px))
        if not IS_WINDOWS:
            return

        if self._hide_active:
            self._set_abm_autohide(True)
            self._show_tray_windows(False)
        else:
            restore_autohide = bool(self._orig_abm_state and (self._orig_abm_state & self.ABS_AUTOHIDE))
            self._set_abm_autohide(restore_autohide)
            self._show_tray_windows(True)

        self._apply_work_area(self._hide_active, self._reserve_top_px)

    @staticmethod
    def _is_native_start_or_flyout_active() -> bool:
        """Jangan ganggu jika user memang sedang membuka Start Menu bawaan Windows."""
        if not IS_WINDOWS:
            return False
        fg = user32.GetForegroundWindow()
        if not fg:
            return False
        cbuf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(fg, cbuf, 128)
        return cbuf.value in ("Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow")

    @staticmethod
    def _show_tray_windows(visible: bool):
        if not IS_WINDOWS:
            return
        cmd = 5 if visible else 0
        try:
            hwnd_main = user32.FindWindowW("Shell_TrayWnd", None)
            if hwnd_main and (bool(user32.IsWindowVisible(hwnd_main)) != visible):
                user32.ShowWindow(hwnd_main, cmd)

            hwnd_btn = user32.FindWindowW("Button", "Start")
            if hwnd_btn and (bool(user32.IsWindowVisible(hwnd_btn)) != visible):
                user32.ShowWindow(hwnd_btn, cmd)

            hwnd_sec = user32.FindWindowExW(0, 0, "Shell_SecondaryTrayWnd", None)
            while hwnd_sec:
                if bool(user32.IsWindowVisible(hwnd_sec)) != visible:
                    user32.ShowWindow(hwnd_sec, cmd)
                hwnd_sec = user32.FindWindowExW(0, hwnd_sec, "Shell_SecondaryTrayWnd", None)
        except Exception:
            pass

    def enforce_periodic(self):
        """Dipanggil berkala (<0.01ms): menjamin Taskbar Windows tidak pernah bocor muncul kembali!"""
        if not IS_WINDOWS or not self._hide_active:
            return
        if self._is_native_start_or_flyout_active():
            return
        self._show_tray_windows(False)

    def restore_all(self):
        """Memulihkan 100% Taskbar Windows & WorkArea asli saat aplikasi keluar."""
        if not IS_WINDOWS:
            return
        was_configured = self._captured
        self._hide_active = False
        self._reserve_top_px = 0
        restore_autohide = bool(self._orig_abm_state and (self._orig_abm_state & self.ABS_AUTOHIDE))
        if was_configured:
            self._set_abm_autohide(restore_autohide)
        self._show_tray_windows(True)
        try:
            if was_configured and self._orig_work_area:
                mon_rc = self._get_primary_monitor_rect()
                rc = wintypes.RECT(*self._orig_work_area)
                if mon_rc and rc.bottom >= mon_rc[3] and not restore_autohide:
                    rc.bottom = mon_rc[3] - self._native_tb_height
                user32.SystemParametersInfoW(self.SPI_SETWORKAREA, 0, ctypes.byref(rc), 0)
        except Exception:
            pass


TASKBAR_CONTROLLER = WindowsTaskbarController()


def set_window_click_through(hwnd: int, click_through: bool):
    """
    Mengaktifkan/menonaktifkan WS_EX_TRANSPARENT pada jendela overlay Qt:
    Saat tersembunyi (Notch tucked-up atau Dock hidden), 100% klik mouse di setiap piksel
    tembus sempurna ke tab browser / status bar aplikasi di bawahnya!
    """
    if not IS_WINDOWS or not hwnd:
        return
    try:
        WS_EX_TRANSPARENT = 0x00000020
        WS_EX_LAYERED = 0x00080000
        ex = user32.GetWindowLongW(wintypes.HWND(hwnd), -20)
        has_flag = bool(ex & WS_EX_TRANSPARENT)
        if click_through and not has_flag:
            user32.SetWindowLongW(wintypes.HWND(hwnd), -20, ex | WS_EX_LAYERED | WS_EX_TRANSPARENT)
        elif (not click_through) and has_flag:
            user32.SetWindowLongW(wintypes.HWND(hwnd), -20, ex & ~WS_EX_TRANSPARENT)
    except Exception:
        pass


def set_windows_taskbar_visible(visible: bool, reserve_top_px: int = 0):
    """Fungsi helper global untuk menyembunyikan/memulihkan Taskbar Windows secara aman."""
    if visible and reserve_top_px == 0:
        TASKBAR_CONTROLLER.restore_all()
    else:
        TASKBAR_CONTROLLER.configure(hide_taskbar=(not visible), reserve_top_px=reserve_top_px)


def resolve_exe_from_path(fpath: str) -> str:
    """
    Mengekstrak nama executable (.exe) dari file .exe langsung MAUPUN shortcut .lnk Windows!
    Mencegah ikon aplikasi ganda di Dock saat user menyematkan shortcut .lnk.
    """
    if not fpath:
        return ""
    ext = os.path.splitext(fpath)[1].lower()
    if ext == ".exe":
        return os.path.basename(fpath).lower()
    if ext == ".lnk":
        try:
            from PyQt6.QtCore import QFileInfo
            target = QFileInfo(fpath).symLinkTarget()
            if target and target.lower().endswith(".exe"):
                return os.path.basename(target).lower()
        except Exception:
            pass
    return ""


# =============================================================================
# 7. Windows Startup Registry Manager (HKCU Safe Toggle)
# =============================================================================

def is_autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as key:
            for val_name in ("GedsND_NotchAndDock", "NusaMacOS"):
                try:
                    winreg.QueryValueEx(key, val_name)
                    return True
                except FileNotFoundError:
                    pass
            return False
    except Exception:
        return False


def set_autostart_enabled(enabled: bool) -> bool:
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        main_py = os.path.join(BASE_DIR, "main.py")
        pythonw = sys.executable.replace("python.exe", "pythonw.exe")
        if not os.path.exists(pythonw):
            pythonw = sys.executable
        cmd = f'"{pythonw}" "{main_py}"'

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            try:
                winreg.DeleteValue(key, "NusaMacOS")
            except FileNotFoundError:
                pass
            if enabled:
                winreg.SetValueEx(key, "GedsND_NotchAndDock", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "GedsND_NotchAndDock")
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


# =============================================================================
# 7B. Notchy Windows-Native Hardware, Privacy, USB, Snap, & AI Engines
# =============================================================================

class AudioPeakAndMixerController:
    """
    CoreAudio COM Engine tambahan untuk fitur Notchy:
    - Live Audio Spectrum: membaca puncak amplitudo suara sistem (IAudioMeterInformation).
    - Sound Mixer Per-Aplikasi: membaca/mengatur volume & mute tiap aplikasi (Spotify, Chrome, Discord, dll).
    """

    def __init__(self):
        self._meter_ptr = None
        self._meter_vt = None
        if IS_WINDOWS:
            try:
                ole32.CoInitializeEx(None, 0x2)
            except Exception:
                pass

    @staticmethod
    def _rel(ptr):
        SystemAudioController._release_com(ptr)

    def _acquire_meter(self) -> bool:
        self.close()
        if not IS_WINDOWS:
            return False
        enum_p, dev_p, meter_p = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        try:
            if ole32.CoCreateInstance(
                ctypes.byref(_CLSID_MMDeviceEnumerator), None, 23,
                ctypes.byref(_IID_IMMDeviceEnumerator), ctypes.byref(enum_p)
            ) != 0 or not enum_p.value:
                return False
            evt = ctypes.cast(enum_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            if _FT_GetDefaultEndpoint(evt[4])(enum_p, 0, 1, ctypes.byref(dev_p)) != 0 or not dev_p.value:
                return False
            dvt = ctypes.cast(dev_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            if _FT_Activate(dvt[3])(dev_p, ctypes.byref(_IID_IAudioMeterInformation), 23, None, ctypes.byref(meter_p)) != 0 or not meter_p.value:
                return False
            self._meter_ptr = meter_p
            self._meter_vt = ctypes.cast(meter_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            return True
        except Exception:
            self._rel(meter_p)
            return False
        finally:
            self._rel(dev_p)
            self._rel(enum_p)

    def get_master_peak(self) -> float | None:
        """Mengembalikan puncak amplitudo output sistem (0.0 .. 1.0) untuk Live Audio Spectrum."""
        if not IS_WINDOWS:
            return None
        for attempt in range(2):
            if not self._meter_ptr or not self._meter_vt:
                if not self._acquire_meter():
                    return None
            try:
                pk = ctypes.c_float(0.0)
                hr = _FT_GetPeakValue(self._meter_vt[3])(self._meter_ptr, ctypes.byref(pk))
                if hr == 0:
                    return max(0.0, min(1.0, float(pk.value)))
            except Exception:
                pass
            if attempt == 0:
                self._acquire_meter()
        return None

    def _iterate_sessions(self, wm: "WindowManagerWin32", target_pid: int | None = None, new_vol: float | None = None, new_mute: bool | None = None) -> list[dict]:
        """Menjelajahi seluruh sesi audio aktif/idle per aplikasi via IAudioSessionManager2."""
        results: list[dict] = []
        if not IS_WINDOWS:
            return results

        enum_p, dev_p, mgr_p, s_enum_p = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        seen_pids: set[int] = set()
        try:
            if ole32.CoCreateInstance(
                ctypes.byref(_CLSID_MMDeviceEnumerator), None, 23,
                ctypes.byref(_IID_IMMDeviceEnumerator), ctypes.byref(enum_p)
            ) != 0 or not enum_p.value:
                return results
            evt = ctypes.cast(enum_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            if _FT_GetDefaultEndpoint(evt[4])(enum_p, 0, 1, ctypes.byref(dev_p)) != 0 or not dev_p.value:
                return results
            dvt = ctypes.cast(dev_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            if _FT_Activate(dvt[3])(dev_p, ctypes.byref(_IID_IAudioSessionManager2), 23, None, ctypes.byref(mgr_p)) != 0 or not mgr_p.value:
                return results
            mvt = ctypes.cast(mgr_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            if _FT_GetSessionEnumerator(mvt[5])(mgr_p, ctypes.byref(s_enum_p)) != 0 or not s_enum_p.value:
                return results

            se_vt = ctypes.cast(s_enum_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            cnt = ctypes.c_int(0)
            if _FT_GetSessionCount(se_vt[3])(s_enum_p, ctypes.byref(cnt)) != 0:
                return results

            for idx in range(min(32, int(cnt.value))):
                sc_p = ctypes.c_void_p()
                sc2_p = ctypes.c_void_p()
                sav_p = ctypes.c_void_p()
                try:
                    if _FT_GetSessionAt(se_vt[4])(s_enum_p, idx, ctypes.byref(sc_p)) != 0 or not sc_p.value:
                        continue
                    sc_vt = ctypes.cast(sc_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                    state_v = ctypes.c_int(0)
                    _FT_GetSessionState(sc_vt[3])(sc_p, ctypes.byref(state_v))
                    if state_v.value == 2:  # Expired
                        continue

                    if _FT_QueryInterface(sc_vt[0])(sc_p, ctypes.byref(_IID_IAudioSessionControl2), ctypes.byref(sc2_p)) != 0 or not sc2_p.value:
                        continue
                    sc2_vt = ctypes.cast(sc2_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
                    pid = wintypes.DWORD(0)
                    _FT_GetSessionProcessId(sc2_vt[14])(sc2_p, ctypes.byref(pid))
                    pid_val = int(pid.value)
                    if pid_val == 0:
                        continue  # System Sounds handled by master

                    if _FT_QueryInterface(sc_vt[0])(sc_p, ctypes.byref(_IID_ISimpleAudioVolume), ctypes.byref(sav_p)) != 0 or not sav_p.value:
                        continue
                    sav_vt = ctypes.cast(sav_p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

                    if target_pid is not None and pid_val == target_pid:
                        if new_vol is not None:
                            _FT_SetVolScalar(sav_vt[3])(sav_p, float(max(0.0, min(1.0, new_vol))), None)
                        if new_mute is not None:
                            _FT_SetMute(sav_vt[5])(sav_p, 1 if new_mute else 0, None)
                        continue

                    if target_pid is not None or pid_val in seen_pids:
                        continue
                    seen_pids.add(pid_val)

                    vol_f = ctypes.c_float(1.0)
                    mute_b = wintypes.BOOL(0)
                    _FT_GetVolScalar(sav_vt[4])(sav_p, ctypes.byref(vol_f))
                    _FT_GetMute(sav_vt[6])(sav_p, ctypes.byref(mute_b))

                    exe_name, _ = wm._get_exe_info_cached(pid_val)
                    dname = ""
                    p_str = ctypes.c_void_p()
                    if _FT_GetSessionDisplayName(sc_vt[4])(sc_p, ctypes.byref(p_str)) == 0 and p_str.value:
                        try:
                            dname = ctypes.wstring_at(p_str.value)
                        finally:
                            ole32.CoTaskMemFree(p_str)
                    if dname.startswith("@") or not dname:
                        dname = os.path.splitext(exe_name or f"App {pid_val}")[0].replace("-", " ").title()

                    results.append({
                        "pid": pid_val,
                        "exe": exe_name or "app.exe",
                        "name": dname,
                        "volume": max(0, min(100, int(round(vol_f.value * 100.0)))),
                        "muted": bool(mute_b.value),
                        "active": (state_v.value == 1),
                    })
                except Exception:
                    pass
                finally:
                    self._rel(sav_p)
                    self._rel(sc2_p)
                    self._rel(sc_p)
        except Exception:
            pass
        finally:
            self._rel(s_enum_p)
            self._rel(mgr_p)
            self._rel(dev_p)
            self._rel(enum_p)

        results.sort(key=lambda r: (not r["active"], r["name"].lower()))
        return results

    def list_app_sessions(self, wm: "WindowManagerWin32") -> list[dict]:
        return self._iterate_sessions(wm)

    def set_app_volume(self, wm: "WindowManagerWin32", pid: int, percent: int):
        pct = max(0, min(100, int(percent)))
        self._iterate_sessions(wm, target_pid=pid, new_vol=pct / 100.0)

    def set_app_mute(self, wm: "WindowManagerWin32", pid: int, muted: bool):
        self._iterate_sessions(wm, target_pid=pid, new_mute=muted)

    def close(self):
        if self._meter_ptr:
            self._rel(self._meter_ptr)
            self._meter_ptr = None
            self._meter_vt = None


class KeepAwakeController:
    """Pengontrol Caffeine / Keep Awake murni Win32 SetThreadExecutionState."""

    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 0x00000001
    ES_DISPLAY_REQUIRED = 0x00000002

    def __init__(self):
        self.active = False

    def set_active(self, enabled: bool) -> bool:
        self.active = bool(enabled)
        if not IS_WINDOWS:
            return self.active
        try:
            flags = (
                self.ES_CONTINUOUS | self.ES_DISPLAY_REQUIRED | self.ES_SYSTEM_REQUIRED
                if self.active
                else self.ES_CONTINUOUS
            )
            kernel32.SetThreadExecutionState(flags)
        except Exception:
            pass
        return self.active


def get_privacy_indicator_state() -> tuple[bool, bool]:
    """
    Mendeteksi apakah Kamera atau Mikrofon sedang aktif dipakai oleh aplikasi lain
    melalui Windows Registry ConsentStore (0 subprocess, <0.2ms!).
    Return: (mic_active, cam_active)
    """
    if not IS_WINDOWS:
        return False, False
    import winreg
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"

    def _is_in_use(cap_name: str) -> bool:
        sub_path = f"{base}\\{cap_name}"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub_path, 0, winreg.KEY_READ) as root:
                num_sub, _, _ = winreg.QueryInfoKey(root)
                for i in range(num_sub):
                    name = winreg.EnumKey(root, i)
                    try:
                        with winreg.OpenKey(root, name, 0, winreg.KEY_READ) as sk:
                            if name == "NonPackaged":
                                np_cnt, _, _ = winreg.QueryInfoKey(sk)
                                for j in range(np_cnt):
                                    np_name = winreg.EnumKey(sk, j)
                                    try:
                                        with winreg.OpenKey(sk, np_name, 0, winreg.KEY_READ) as npsk:
                                            val, _ = winreg.QueryValueEx(npsk, "LastUsedTimeStop")
                                            if val == 0:
                                                return True
                                    except Exception:
                                        pass
                            else:
                                val, _ = winreg.QueryValueEx(sk, "LastUsedTimeStop")
                                if val == 0:
                                    return True
                    except Exception:
                        pass
        except Exception:
            pass
        return False

    return _is_in_use("microphone"), _is_in_use("webcam")


def get_caps_lock_state() -> bool:
    """Membaca status toggle Caps Lock tanpa keyboard hook."""
    if not IS_WINDOWS:
        return False
    try:
        return bool(user32.GetKeyState(0x14) & 1)
    except Exception:
        return False


def list_removable_drives() -> list[dict]:
    """Mencari drive USB removable yang terhubung (Drive E:, F:, dll)."""
    drives = []
    if not IS_WINDOWS:
        return drives
    try:
        mask = kernel32.GetLogicalDrives()
        for i in range(26):
            if not (mask & (1 << i)):
                continue
            letter = chr(65 + i)
            root = f"{letter}:\\"
            if kernel32.GetDriveTypeW(root) == 2:  # DRIVE_REMOVABLE
                vol_buf = ctypes.create_unicode_buffer(260)
                kernel32.GetVolumeInformationW(root, vol_buf, 260, None, None, None, None, 0)
                label = vol_buf.value.strip() or "USB Drive"
                drives.append({"letter": letter, "root": root, "label": label})
    except Exception:
        pass
    return drives


def eject_removable_drive(letter: str) -> bool:
    """Mengeluarkan (Eject) USB Drive secara aman lewat IOCTL_STORAGE_EJECT_MEDIA."""
    if not IS_WINDOWS or not letter:
        return False
    dev_path = f"\\\\.\\{letter[0].upper()}:"
    h = kernel32.CreateFileW(dev_path, 0xC0000000, 3, None, 3, 0, None)
    if not h or h == INVALID_HANDLE_VALUE:
        h = kernel32.CreateFileW(dev_path, 0x80000000, 3, None, 3, 0, None)
    if not h or h == INVALID_HANDLE_VALUE:
        return False
    try:
        br = wintypes.DWORD(0)
        kernel32.DeviceIoControl(h, 0x00090018, None, 0, None, 0, ctypes.byref(br), None)  # FSCTL_LOCK_VOLUME
        kernel32.DeviceIoControl(h, 0x00090020, None, 0, None, 0, ctypes.byref(br), None)  # FSCTL_DISMOUNT_VOLUME
        ok = kernel32.DeviceIoControl(h, 0x002D4808, None, 0, None, 0, ctypes.byref(br), None)  # IOCTL_STORAGE_EJECT_MEDIA
        return bool(ok)
    except Exception:
        return False
    finally:
        kernel32.CloseHandle(h)


def set_window_exclude_from_capture(hwnd: int, exclude: bool) -> bool:
    """Menyembunyikan/menampilkan jendela dari Screen Recording / Screen Share (WDA_EXCLUDEFROMCAPTURE)."""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        affinity = 0x00000011 if exclude else 0x00000000  # WDA_EXCLUDEFROMCAPTURE : WDA_NONE
        return bool(user32.SetWindowDisplayAffinity(wintypes.HWND(hwnd), affinity))
    except Exception:
        return False


def snap_window(hwnd: int, zone: str) -> bool:
    """Menempelkan jendela ke zona macOS Rectangle/Sequoia Tiling (left, right, top, bottom, max, center)."""
    if not IS_WINDOWS or not hwnd:
        return False

    class _MI(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    try:
        hmon = user32.MonitorFromWindow(wintypes.HWND(hwnd), 2)
        if not hmon:
            return False
        mi = _MI()
        mi.cbSize = ctypes.sizeof(_MI)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return False

        wl, wt, wr, wb = mi.rcWork.left, mi.rcWork.top, mi.rcWork.right, mi.rcWork.bottom
        ww = max(100, wr - wl)
        wh = max(100, wb - wt)

        if zone == "maximize":
            user32.ShowWindow(wintypes.HWND(hwnd), 3)  # SW_MAXIMIZE
            return True

        if user32.IsZoomed(wintypes.HWND(hwnd)) or user32.IsIconic(wintypes.HWND(hwnd)):
            user32.ShowWindow(wintypes.HWND(hwnd), 9)  # SW_RESTORE

        rects = {
            "left": (wl, wt, ww // 2, wh),
            "right": (wl + ww // 2, wt, ww - ww // 2, wh),
            "top": (wl, wt, ww, wh // 2),
            "bottom": (wl, wt + wh // 2, ww, wh - wh // 2),
            "center": (wl + int(ww * 0.12), wt + int(wh * 0.10), int(ww * 0.76), int(wh * 0.80)),
            "top_left": (wl, wt, ww // 2, wh // 2),
            "top_right": (wl + ww // 2, wt, ww - ww // 2, wh // 2),
        }
        tx, ty, tw, th = rects.get(zone, rects["center"])
        user32.SetWindowPos(wintypes.HWND(hwnd), 0, tx, ty, tw, th, 0x0040)
        return True
    except Exception:
        return False


def execute_system_action(action_id: str) -> bool:
    """Menjalankan aksi daya/kunci Windows secara seragam dari Spotlight maupun Command Palette."""
    if not IS_WINDOWS:
        return False
    try:
        if action_id == "cmd_lock":
            user32.LockWorkStation()
            return True
        if action_id == "cmd_shutdown":
            os.system("shutdown /s /t 0")
            return True
        if action_id == "cmd_restart":
            os.system("shutdown /r /t 0")
            return True
        if action_id == "cmd_sleep":
            ctypes.windll.PowrProf.SetSuspendState(0, 1, 0)
            return True
    except Exception:
        pass
    return False


TERMINAL_THEMES: dict[str, dict] = {
    "macos_dark": {
        "name": "macOS Terminal Dark",
        "bg": "#121318",
        "fg": "#F1F5F9",
        "accent": "#38BDF8",
        "alpha": 248,
        # 16 ANSI colors (#00 Black .. #15 Bright White) -> Win32 ColorTable00..15
        "palette": [
            "#121318", "#0A84FF", "#34D399", "#38BDF8",
            "#FF453A", "#BF5AF2", "#FBBF24", "#F1F5F9",
            "#64748B", "#60A5FA", "#6EE7B7", "#7DD3FC",
            "#FCA5A5", "#D8B4FE", "#FDE047", "#FFFFFF",
        ],
    },
    "oled_black": {
        "name": "Pure OLED Midnight",
        "bg": "#06070A",
        "fg": "#F8FAFC",
        "accent": "#38BDF8",
        "alpha": 252,
        "palette": [
            "#06070A", "#3B82F6", "#10B981", "#06B6D4",
            "#EF4444", "#A855F7", "#F59E0B", "#F8FAFC",
            "#64748B", "#60A5FA", "#34D399", "#22D3EE",
            "#F87171", "#C084FC", "#FBBF24", "#FFFFFF",
        ],
    },
    "cyber_dracula": {
        "name": "Dracula Modern",
        "bg": "#1E1F29",
        "fg": "#F8F8F2",
        "accent": "#BD93F9",
        "alpha": 248,
        "palette": [
            "#1E1F29", "#6272A4", "#50FA7B", "#8BE9FD",
            "#FF5555", "#BD93F9", "#FFB86C", "#F8F8F2",
            "#44475A", "#8BE9FD", "#69FF94", "#A4FFFF",
            "#FF6E6E", "#FF79C6", "#F1FA8C", "#FFFFFF",
        ],
    },
    "emerald_matrix": {
        "name": "Emerald Matrix",
        "bg": "#081410",
        "fg": "#A7F3D0",
        "accent": "#10B981",
        "alpha": 248,
        "palette": [
            "#081410", "#059669", "#10B981", "#34D399",
            "#F87171", "#6EE7B7", "#FBBF24", "#D1FAE5",
            "#065F46", "#34D399", "#6EE7B7", "#A7F3D0",
            "#FCA5A5", "#6EE7B7", "#FDE68A", "#ECFDF5",
        ],
    },
    "nord_frost": {
        "name": "Nord Frost",
        "bg": "#242933",
        "fg": "#ECEFF4",
        "accent": "#88C0D0",
        "alpha": 248,
        "palette": [
            "#2E3440", "#5E81AC", "#A3BE8C", "#88C0D0",
            "#BF616A", "#B48EAD", "#EBCB8B", "#E5E9F0",
            "#4C566A", "#81A1C1", "#A3BE8C", "#8FBCBB",
            "#D08770", "#B48EAD", "#EBCB8B", "#ECEFF4",
        ],
    },
    "windows_default": {
        "name": "Windows Default (Reset)",
        "bg": "#0C0C0C",
        "fg": "#CCCCCC",
        "accent": "#38BDF8",
        "alpha": 255,
        "palette": [],
    },
}


def _hex_to_win32_colorref(hex_rgb: str) -> int:
    s = hex_rgb.lstrip("#")
    r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    return (b << 16) | (g << 8) | r


def _detect_console_font() -> str:
    if IS_WINDOWS:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts") as fk:
                i = 0
                while True:
                    try:
                        fname, _, _ = winreg.EnumValue(fk, i)
                        i += 1
                        if "cascadia mono" in fname.lower():
                            return "Cascadia Mono"
                    except OSError:
                        break
        except Exception:
            pass
    return "Consolas"


def detect_terminal_shell_from_path(path: str, name: str = "") -> str | None:
    """Mendeteksi apakah path / shortcut / nama item merujuk ke CMD atau PowerShell."""
    p_low = (path or "").strip().lower()
    n_low = (name or "").strip().lower()
    if p_low.startswith("run_cmd:"):
        return None
    base = os.path.basename(p_low)
    # Cek CMD terlebih dahulu
    if base in ("cmd.exe", "command prompt.lnk") or n_low in ("cmd", "command prompt", "cmd.exe"):
        return "cmd"
    if "command prompt" in base or p_low.endswith("\\cmd.exe"):
        return "cmd"
    # Cek PowerShell / Windows Terminal
    if base in ("powershell.exe", "pwsh.exe", "wt.exe", "windows powershell.lnk", "powershell.lnk", "terminal.lnk"):
        return "powershell"
    if n_low in ("powershell", "windows powershell", "powershell 7", "terminal", "windows terminal"):
        return "powershell"
    if ("windows powershell" in base and "ise" not in base) or p_low.endswith("\\powershell.exe"):
        return "powershell"
    return None


def apply_windows_console_theme(preset_key: str) -> tuple[bool, str]:
    """
    Mengubah tampilan visual PowerShell & CMD (HKCU\\Console + Windows Terminal jika ada)
    SECARA VISUAL SAJA (palet 16-warna, transparansi WindowAlpha, font, ukuran kursor)
    tanpa menyentuh $PROFILE, ExecutionPolicy, alias, atau fungsionalitas shell apa pun.
    """
    preset = TERMINAL_THEMES.get(preset_key, TERMINAL_THEMES["macos_dark"])
    if not IS_WINDOWS:
        return True, preset["name"]

    import winreg
    subkeys = [
        r"Console",
        r"Console\%SystemRoot%_System32_WindowsPowerShell_v1.0_powershell.exe",
        r"Console\%SystemRoot%_System32_cmd.exe",
        r"Console\Windows PowerShell",
        r"Console\Command Prompt",
    ]
    visual_names = [f"ColorTable{i:02d}" for i in range(16)] + [
        "ScreenColors", "PopupColors", "WindowAlpha", "CursorSize", "FaceName", "FontSize", "FontFamily", "FontWeight"
    ]
    backup_path = os.path.join(os.path.dirname(GEDS_CONFIG_FILE), "geds_console_backup.json")

    try:
        # Backup nilai asli sebelum modifikasi pertama kali
        if not os.path.exists(backup_path):
            snap: dict[str, dict] = {}
            for sk in subkeys:
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sk) as k:
                        existed = {}
                        for vn in visual_names:
                            try:
                                val, vtype = winreg.QueryValueEx(k, vn)
                                existed[vn] = [vtype, val]
                            except OSError:
                                pass
                        snap[sk] = existed
                except OSError:
                    snap[sk] = None
            with open(backup_path, "w", encoding="utf-8") as f:
                json.dump(snap, f, indent=2)

        if preset_key == "windows_default":
            if os.path.exists(backup_path):
                with open(backup_path, "r", encoding="utf-8") as f:
                    snap = json.load(f)
                for sk in subkeys:
                    orig = snap.get(sk)
                    try:
                        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sk, 0, winreg.KEY_ALL_ACCESS) as k:
                            for vn in visual_names:
                                if isinstance(orig, dict) and vn in orig:
                                    vtype, val = orig[vn]
                                    winreg.SetValueEx(k, vn, 0, vtype, val)
                                else:
                                    try:
                                        winreg.DeleteValue(k, vn)
                                    except OSError:
                                        pass
                    except OSError:
                        pass
            return True, preset["name"]

        font_name = _detect_console_font()
        palette = preset["palette"]
        for sk in subkeys:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sk) as k:
                for idx, hex_col in enumerate(palette):
                    winreg.SetValueEx(k, f"ColorTable{idx:02d}", 0, winreg.REG_DWORD, _hex_to_win32_colorref(hex_col))
                winreg.SetValueEx(k, "ScreenColors", 0, winreg.REG_DWORD, 0x0007)
                winreg.SetValueEx(k, "PopupColors", 0, winreg.REG_DWORD, 0x00F5)
                winreg.SetValueEx(k, "WindowAlpha", 0, winreg.REG_DWORD, int(preset["alpha"]))
                winreg.SetValueEx(k, "CursorSize", 0, winreg.REG_DWORD, 25)
                winreg.SetValueEx(k, "FaceName", 0, winreg.REG_SZ, font_name)
                winreg.SetValueEx(k, "FontSize", 0, winreg.REG_DWORD, (18 << 16))
                winreg.SetValueEx(k, "FontFamily", 0, winreg.REG_DWORD, 54)
                winreg.SetValueEx(k, "FontWeight", 0, winreg.REG_DWORD, 400)

        # Jika Windows Terminal (wt.exe) terinstal, perbarui visual scheme-nya juga tanpa ubah profil/perintah
        wt_path = os.path.expandvars(r"%LocalAppData%\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe\LocalState\settings.json")
        if os.path.exists(wt_path):
            try:
                wt_bak = wt_path + ".geds.bak"
                with open(wt_path, "r", encoding="utf-8") as f:
                    wt_raw = f.read()
                if not os.path.exists(wt_bak):
                    with open(wt_bak, "w", encoding="utf-8") as bf:
                        bf.write(wt_raw)
                wt_cfg = json.loads(wt_raw)
                scheme = {
                    "name": "Geds Theme",
                    "background": preset["bg"],
                    "foreground": preset["fg"],
                    "cursorColor": preset["accent"],
                    "selectionBackground": preset["accent"],
                    "black": palette[0], "blue": palette[1], "green": palette[2], "cyan": palette[3],
                    "red": palette[4], "purple": palette[5], "yellow": palette[6], "white": palette[7],
                    "brightBlack": palette[8], "brightBlue": palette[9], "brightGreen": palette[10], "brightCyan": palette[11],
                    "brightRed": palette[12], "brightPurple": palette[13], "brightYellow": palette[14], "brightWhite": palette[15],
                }
                schemes = [s for s in wt_cfg.get("schemes", []) if s.get("name") != "Geds Theme"]
                schemes.append(scheme)
                wt_cfg["schemes"] = schemes
                prof = wt_cfg.setdefault("profiles", {}).setdefault("defaults", {})
                prof["colorScheme"] = "Geds Theme"
                prof["opacity"] = int(round((int(preset["alpha"]) / 255.0) * 100))
                prof["useAcrylic"] = True
                with open(wt_path, "w", encoding="utf-8") as wf:
                    json.dump(wt_cfg, wf, indent=4)
            except Exception:
                pass

        return True, preset["name"]
    except Exception as e:
        return False, str(e)


class NetworkSpeedMonitor:
    """Pengukur kecepatan Unduh & Unggah jaringan real-time murni Win32 iphlpapi.dll."""

    def __init__(self):
        self._last_rx = 0
        self._last_tx = 0
        self._last_ts = 0.0
        self._sample_bytes()

    @staticmethod
    def _sample_bytes() -> tuple[int, int]:
        if not IS_WINDOWS:
            return 0, 0
        try:
            iphlp = ctypes.windll.iphlpapi
            # Ambil ukuran buffer terlebih dahulu
            sz = wintypes.ULONG(0)
            iphlp.GetIfTable(None, ctypes.byref(sz), False)
            if sz.value <= 0:
                return 0, 0
            buf = (ctypes.c_ubyte * sz.value)()
            if iphlp.GetIfTable(buf, ctypes.byref(sz), False) != 0:
                return 0, 0

            # MIB_IFROW ukuran standar 860 byte (termasuk wszName[256] + 5 + bPhysAddr[8] + field DWORD)
            class _MIB_IFROW(ctypes.Structure):
                _fields_ = [
                    ("wszName", wintypes.WCHAR * 256),
                    ("dwIndex", wintypes.DWORD),
                    ("dwType", wintypes.DWORD),
                    ("dwMtu", wintypes.DWORD),
                    ("dwSpeed", wintypes.DWORD),
                    ("dwPhysAddrLen", wintypes.DWORD),
                    ("bPhysAddr", ctypes.c_ubyte * 8),
                    ("dwAdminStatus", wintypes.DWORD),
                    ("dwOperStatus", wintypes.DWORD),
                    ("dwLastChange", wintypes.DWORD),
                    ("dwInOctets", wintypes.DWORD),
                    ("dwInUcastPkts", wintypes.DWORD),
                    ("dwInNUcastPkts", wintypes.DWORD),
                    ("dwInDiscards", wintypes.DWORD),
                    ("dwInErrors", wintypes.DWORD),
                    ("dwInUnknownProtos", wintypes.DWORD),
                    ("dwOutOctets", wintypes.DWORD),
                    ("dwOutUcastPkts", wintypes.DWORD),
                    ("dwOutNUcastPkts", wintypes.DWORD),
                    ("dwOutDiscards", wintypes.DWORD),
                    ("dwOutErrors", wintypes.DWORD),
                    ("dwOutQLen", wintypes.DWORD),
                    ("dwDescrLen", wintypes.DWORD),
                    ("bDescr", ctypes.c_ubyte * 256),
                ]

            num_entries = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD)).contents.value
            row_size = ctypes.sizeof(_MIB_IFROW)
            base_ptr = ctypes.addressof(buf) + 4
            rx_tot = 0
            tx_tot = 0
            for idx in range(min(32, num_entries)):
                row_ptr = base_ptr + idx * row_size
                if (row_ptr + row_size) > (ctypes.addressof(buf) + sz.value):
                    break
                row = _MIB_IFROW.from_address(row_ptr)
                if row.dwType != 24:  # Abaikan software loopback
                    rx_tot += row.dwInOctets
                    tx_tot += row.dwOutOctets
            return rx_tot, tx_tot
        except Exception:
            return 0, 0

    def sample_kbps(self) -> tuple[float, float]:
        import time as _t
        now = _t.monotonic()
        rx, tx = self._sample_bytes()
        if self._last_ts <= 0:
            self._last_rx, self._last_tx, self._last_ts = rx, tx, now
            return 0.0, 0.0
        dt = max(0.2, now - self._last_ts)
        drx = max(0, rx - self._last_rx) if rx >= self._last_rx else 0
        dtx = max(0, tx - self._last_tx) if tx >= self._last_tx else 0
        self._last_rx, self._last_tx, self._last_ts = rx, tx, now
        return round((drx / 1024.0) / dt, 1), round((dtx / 1024.0) / dt, 1)


_AI_CACHE: list[dict] = []
_AI_CACHE_TS: float = 0.0
_AI_SCAN_IN_FLIGHT: bool = False


def scan_local_ai_usage() -> list[dict]:
    """
    Memindai statistik log lokal asisten AI yang terinstal di komputer pengguna
    (~/.claude, ~/.codex, ~/.cursor, ~/.gemini) tanpa mengirim data keluar.
    """
    cutoff = time.time() - 86400
    tools = [
        ("Antigravity / Gemini", os.path.expanduser(r"~\.gemini"), "Active"),
        ("Claude Code", os.path.expanduser(r"~\.claude"), "CLI"),
        ("Codex CLI", os.path.expanduser(r"~\.codex"), "CLI"),
        ("Cursor", os.path.expanduser(r"~\.cursor"), "IDE"),
    ]
    summary = []
    for name, folder, kind in tools:
        if not os.path.isdir(folder):
            continue
        today_files = 0
        total_kb = 0.0
        try:
            for root, _, files in os.walk(folder):
                if root.count(os.sep) - folder.count(os.sep) > 2:
                    continue
                for f in files[:150]:
                    fp = os.path.join(root, f)
                    try:
                        st = os.stat(fp)
                        if st.st_mtime >= cutoff:
                            today_files += 1
                            total_kb += st.st_size / 1024.0
                    except Exception:
                        pass
                if today_files >= 300:
                    break
        except Exception:
            pass
        summary.append({
            "name": name,
            "kind": kind,
            "sessions_24h": today_files,
            "kb_24h": round(total_kb, 1),
        })
    return summary


def get_cached_ai_usage(on_ready=None) -> list[dict]:
    """
    Non-blocking (<0.05ms) di thread UI! Mengembalikan hasil cache seketika,
    dan memperbarui di background thread jika cache lebih tua dari 60 detik.
    """
    global _AI_CACHE, _AI_CACHE_TS, _AI_SCAN_IN_FLIGHT
    now = time.monotonic()
    if (now - _AI_CACHE_TS > 60.0) and not _AI_SCAN_IN_FLIGHT:
        _AI_SCAN_IN_FLIGHT = True

        def _bg():
            global _AI_CACHE, _AI_CACHE_TS, _AI_SCAN_IN_FLIGHT
            try:
                res = scan_local_ai_usage()
                _AI_CACHE = res
                _AI_CACHE_TS = time.monotonic()
                if callable(on_ready):
                    on_ready(res)
            finally:
                _AI_SCAN_IN_FLIGHT = False

        threading.Thread(target=_bg, daemon=True).start()
    return list(_AI_CACHE)


# =============================================================================
# 7C. Shared Safe Math Evaluator & App Catalog Indexer (Spotlight + Palette)
# =============================================================================

_SAFE_MATH_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
    "pow": pow,
    "pi": math.pi,
    "e": math.e,
}

URL_PATTERN = re.compile(
    r"^(https?://)?([a-zA-Z0-9-]+\.)+(com|id|org|net|io|dev|ai|co|app|edu|gov|gg|me)(/.*)?$",
    re.IGNORECASE,
)


def try_evaluate_math(expr: str) -> str | None:
    """Mengevaluasi ekspresi matematika sederhana secara aman (bebas eval berbahaya)."""
    clean = expr.strip()
    if not clean or len(clean) > 64:
        return None
    if not re.search(r"\d", clean):
        return None
    if not re.search(r"[\+\-\*\/\%\^\(\)]|\b(sqrt|sin|cos|tan|log|ln)\b", clean):
        return None

    clean = clean.replace("^", "**").replace("×", "*").replace("÷", "/").replace(",", ".")
    try:
        tree = ast.parse(clean, mode="eval")
    except Exception:
        return None

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp):
            val = _eval(node.operand)
            return +val if isinstance(node.op, ast.UAdd) else -val if isinstance(node.op, ast.USub) else 0.0
        if isinstance(node, ast.BinOp):
            left, right = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                return left / right
            if isinstance(node.op, ast.FloorDiv):
                return left // right
            if isinstance(node.op, ast.Mod):
                return left % right
            if isinstance(node.op, ast.Pow):
                if abs(right) > 1000:
                    raise ValueError("Exponent too large")
                return left ** right
        if isinstance(node, ast.Name) and node.id in _SAFE_MATH_FUNCS:
            val = _SAFE_MATH_FUNCS[node.id]
            if isinstance(val, (int, float)):
                return float(val)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fn = _SAFE_MATH_FUNCS.get(node.func.id)
            if callable(fn):
                return float(fn(*[_eval(a) for a in node.args]))
        raise ValueError("Unsupported expression")

    try:
        res = _eval(tree)
        if math.isnan(res) or math.isinf(res):
            return None
        if abs(res - round(res)) < 1e-9:
            return f"{int(round(res)):,}"
        return f"{res:,.6f}".rstrip("0").rstrip(".")
    except Exception:
        return None


def score_search_match(query: str, name: str, category: str = "", extra: str = "") -> int | None:
    """Memberi skor kecocokan cerdas (exact, prefix, akronim/kata, substring, multi-token, & subsequence)."""
    q = (query or "").strip().lower()
    if not q:
        return 3
    nl = (name or "").lower()
    if not nl:
        return None
    if nl == q:
        return 0
    if nl.startswith(q):
        return 1
    words = [w for w in nl.replace("-", " ").replace("_", " ").replace(".", " ").split() if w]
    acronym = "".join(w[0] for w in words if w)
    if any(w.startswith(q) for w in words):
        return 2
    if len(q) >= 2 and q.isalnum() and q in acronym:
        return 2
    if q in nl:
        return 3
    tokens = q.split()
    if len(tokens) > 1 and all((tok in nl or (len(tok) >= 2 and tok in acronym)) for tok in tokens):
        return 4
    hay = f"{nl} {(category or '').lower()} {(extra or '').lower()}"
    if all((tok in hay or (len(tok) >= 2 and tok in acronym)) for tok in tokens):
        return 5
    # Compact check tanpa spasi (mis. "gedsnd" atau "taskmgr")
    compact_q = q.replace(" ", "")
    if len(compact_q) >= 3 and compact_q in nl.replace(" ", "").replace("-", "").replace("_", ""):
        return 4
    return None


def launch_catalog_item(path: str, reveal: bool = False) -> bool:
    """Membuka aplikasi (Win32 / .lnk / UWP shell:AppsFolder), file, folder, URL, atau perintah terminal."""
    if not path:
        return False
    try:
        if path.startswith("appsfolder:"):
            app_id = path[11:]
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app_id}"])
            return True
        if path.startswith("run_cmd:"):
            cmd = path[8:].strip()
            if IS_WINDOWS:
                subprocess.Popen(["powershell.exe", "-NoExit", "-Command", cmd])
            else:
                subprocess.Popen(cmd, shell=True)
            return True
        if reveal and os.path.exists(path):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            return True
        os.startfile(path)
        return True
    except Exception:
        try:
            subprocess.Popen(path, shell=True)
            return True
        except Exception:
            return False


class SharedAppCatalog:
    """
    Pengindeks Aplikasi & File Windows Terpadu (2-Fase Background Scan untuk Spotlight & Command Palette):
    - Fase 1 (<200ms): Start Menu, Desktop, Registry App Paths, %LocalAppData%\\Programs, Recent & User Top-Level.
    - Fase 2 (Daemon): Microsoft Store / UWP Apps (shell:AppsFolder) + File/Folder User Libraries & Drive D:/E:.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._discovered_apps: list[dict] = []
        self._discovered_files: list[dict] = []
        self._started = False
        self._scanning = False
        self._last_scan_ts = 0.0

    @staticmethod
    def get_builtin_commands() -> list[dict]:
        from core.i18n import get_app_language
        lang = get_app_language()
        if lang == "id":
            return [
                {"name": "Pengaturan Windows (Settings)", "path": "ms-settings:", "type": "settings", "category": "Pengaturan Sistem", "desc": "Pusat pengaturan utama Windows"},
                {"name": "Wi-Fi & Jaringan Internet", "path": "ms-settings:network-wifi", "type": "settings", "category": "Jaringan", "desc": "Kelola koneksi Wi-Fi dan adapter"},
                {"name": "Bluetooth & Perangkat", "path": "ms-settings:bluetooth", "type": "settings", "category": "Perangkat", "desc": "Hubungkan headphone, mouse, dan printer"},
                {"name": "Tampilan & Layar (Display)", "path": "ms-settings:display", "type": "settings", "category": "Tampilan", "desc": "Resolusi layar, refresh rate, kecerahan"},
                {"name": "Suara & Volume (Sound)", "path": "ms-settings:sound", "type": "settings", "category": "Audio", "desc": "Pengaturan speaker dan mikrofon"},
                {"name": "Baterai & Mode Hemat Daya", "path": "ms-settings:powersleep", "type": "settings", "category": "Daya", "desc": "Status baterai, tidur, dan layar mati"},
                {"name": "Penyimpanan (Storage Sense)", "path": "ms-settings:storagesense", "type": "settings", "category": "Sistem", "desc": "Pembersihan disk dan file sementara"},
                {"name": "Personalisasi & Tema", "path": "ms-settings:personalization", "type": "settings", "category": "Personalisasi", "desc": "Ganti wallpaper, warna aksen, tema"},
                {"name": "Mode Gelap / Terang (Colors)", "path": "ms-settings:personalization-colors", "type": "settings", "category": "Personalisasi", "desc": "Pilih mode warna gelap atau terang"},
                {"name": "Aplikasi Terinstal (Installed Apps)", "path": "ms-settings:appsfeatures", "type": "settings", "category": "Aplikasi", "desc": "Hapus atau kelola aplikasi Windows"},
                {"name": "Windows Update", "path": "ms-settings:windowsupdate", "type": "settings", "category": "Pembaruan", "desc": "Periksa dan instal pembaruan keamanan"},
                {"name": "Keamanan Windows (Defender)", "path": "windowsdefender:", "type": "settings", "category": "Keamanan", "desc": "Perlindungan virus dan firewall"},
                {"name": "Activity Monitor / Task Manager", "path": "taskmgr.exe", "type": "cmd", "category": "Alat Sistem", "desc": "Pantau CPU, RAM, disk, dan proses berjalan"},
                {"name": "Terminal / PowerShell", "path": "powershell.exe", "type": "cmd", "category": "Terminal", "desc": "Konsol baris perintah PowerShell"},
                {"name": "Command Prompt (CMD)", "path": "cmd.exe", "type": "cmd", "category": "Terminal", "desc": "Windows Command Processor klasik"},
                {"name": "Control Panel", "path": "control.exe", "type": "cmd", "category": "Panel Kontrol", "desc": "Panel kontrol klasik Windows"},
                {"name": "Registry Editor (Regedit)", "path": "regedit.exe", "type": "cmd", "category": "Alat Admin", "desc": "Konfigurasi registry sistem Windows"},
                {"name": "Device Manager", "path": "devmgmt.msc", "type": "cmd", "category": "Hardware", "desc": "Kelola driver dan perangkat keras PC"},
                {"name": "Disk Management", "path": "diskmgmt.msc", "type": "cmd", "category": "Penyimpanan", "desc": "Kelola partisi SSD/HDD"},
                {"name": "Services (Layanan Windows)", "path": "services.msc", "type": "cmd", "category": "Alat Admin", "desc": "Kelola layanan latar belakang Windows"},
                {"name": "Kalkulator (Calculator)", "path": "calc.exe", "type": "cmd", "category": "Utilitas", "desc": "Kalkulator standar & ilmiah"},
                {"name": "Notepad", "path": "notepad.exe", "type": "cmd", "category": "Utilitas", "desc": "Editor teks cepat"},
                {"name": "Snipping Tool (Tangkapan Layar)", "path": "ms-screenclip:", "type": "cmd", "category": "Utilitas", "desc": "Ambil screenshot layar"},
                {"name": "Paint", "path": "mspaint.exe", "type": "cmd", "category": "Utilitas", "desc": "Edit gambar sederhana"},
                {"name": "Disk Cleanup (Pembersih Disk)", "path": "cleanmgr.exe", "type": "cmd", "category": "Pemeliharaan", "desc": "Hapus file sampah sistem"},
                {"name": "Finder / File Explorer", "path": "explorer.exe", "type": "cmd", "category": "Folder", "desc": "Jelajahi file dan folder Anda"},
                {"name": "Folder Unduhan (Downloads)", "path": "shell:Downloads", "type": "shell", "category": "Folder", "desc": "Buka folder unduhan browser"},
                {"name": "Folder Dokumen (Documents)", "path": "shell:Personal", "type": "shell", "category": "Folder", "desc": "Buka folder dokumen pribadi"},
                {"name": "Folder Gambar (Pictures)", "path": "shell:My Pictures", "type": "shell", "category": "Folder", "desc": "Buka koleksi foto dan gambar"},
                {"name": "Tempat Sampah (Trash / Recycle Bin)", "path": "shell:RecycleBinFolder", "type": "shell", "category": "Folder", "desc": "Lihat atau kosongkan file terhapus"},
                {"name": "Kunci Komputer (Lock PC)", "path": "cmd_lock", "type": "action", "category": "Daya & Akun", "desc": "Kunci layar seketika (Win + L)"},
                {"name": "Tidur (Sleep)", "path": "cmd_sleep", "type": "action", "category": "Daya", "desc": "Hemat baterai tanpa menutup aplikasi"},
                {"name": "Muat Ulang (Restart PC)", "path": "cmd_restart", "type": "action", "category": "Daya", "desc": "Nyalakan ulang komputer"},
                {"name": "Matikan Laptop (Shut Down)", "path": "cmd_shutdown", "type": "action", "category": "Daya", "desc": "Matikan daya komputer secara aman"},
            ]
        if lang == "ja":
            return [
                {"name": "Windows 設定 (Settings)", "path": "ms-settings:", "type": "settings", "category": "システム設定", "desc": "Windows メイン設定画面を開く"},
                {"name": "Wi-Fi & ネットワーク", "path": "ms-settings:network-wifi", "type": "settings", "category": "ネットワーク", "desc": "Wi-Fi 接続とアダプターの管理"},
                {"name": "Bluetooth とデバイス", "path": "ms-settings:bluetooth", "type": "settings", "category": "デバイス", "desc": "ヘッドホン・マウス・プリンター接続"},
                {"name": "ディスプレイ設定 (Display)", "path": "ms-settings:display", "type": "settings", "category": "ディスプレイ", "desc": "解像度・リフレッシュレート・明るさ"},
                {"name": "サウンド設定 (Sound)", "path": "ms-settings:sound", "type": "settings", "category": "オーディオ", "desc": "スピーカーとマイクの設定"},
                {"name": "バッテリーと省電力", "path": "ms-settings:powersleep", "type": "settings", "category": "電源", "desc": "バッテリー残量とスリープ設定"},
                {"name": "ストレージ設定", "path": "ms-settings:storagesense", "type": "settings", "category": "システム", "desc": "ディスクと一時ファイルの整理"},
                {"name": "個人用設定・テーマ", "path": "ms-settings:personalization", "type": "settings", "category": "個人用設定", "desc": "壁紙・アクセントカラー・テーマ変更"},
                {"name": "ダーク / ライトモード", "path": "ms-settings:personalization-colors", "type": "settings", "category": "個人用設定", "desc": "配色テーマを切り替え"},
                {"name": "インストール済みアプリ", "path": "ms-settings:appsfeatures", "type": "settings", "category": "アプリ", "desc": "アプリの管理とアンインストール"},
                {"name": "Windows Update", "path": "ms-settings:windowsupdate", "type": "settings", "category": "更新", "desc": "セキュリティ更新を確認"},
                {"name": "Windows セキュリティ", "path": "windowsdefender:", "type": "settings", "category": "セキュリティ", "desc": "ウイルスとファイアウォール保護"},
                {"name": "タスクマネージャー", "path": "taskmgr.exe", "type": "cmd", "category": "システムツール", "desc": "CPU・RAM・実行中プロセスを確認"},
                {"name": "Terminal / PowerShell", "path": "powershell.exe", "type": "cmd", "category": "端末", "desc": "PowerShell コマンドコンソール"},
                {"name": "Command Prompt (CMD)", "path": "cmd.exe", "type": "cmd", "category": "端末", "desc": "Windows コマンドプロンプト"},
                {"name": "コントロール パネル", "path": "control.exe", "type": "cmd", "category": "管理", "desc": "クラシック Windows コントロールパネル"},
                {"name": "レジストリ エディター (Regedit)", "path": "regedit.exe", "type": "cmd", "category": "管理ツール", "desc": "Windows レジストリ設定"},
                {"name": "デバイスマネージャー", "path": "devmgmt.msc", "type": "cmd", "category": "ハードウェア", "desc": "ドライバーとハードウェア管理"},
                {"name": "ディスクの管理", "path": "diskmgmt.msc", "type": "cmd", "category": "ストレージ", "desc": "SSD/HDD パーティション管理"},
                {"name": "サービス管理", "path": "services.msc", "type": "cmd", "category": "管理ツール", "desc": "バックグラウンドサービスの管理"},
                {"name": "電卓 (Calculator)", "path": "calc.exe", "type": "cmd", "category": "ユーティリティ", "desc": "関数・標準電卓を開く"},
                {"name": "メモ帳 (Notepad)", "path": "notepad.exe", "type": "cmd", "category": "ユーティリティ", "desc": "軽量テキストエディター"},
                {"name": "Snipping Tool (画面キャプチャ)", "path": "ms-screenclip:", "type": "cmd", "category": "ユーティリティ", "desc": "画面をスクリーンショット"},
                {"name": "ペイント (Paint)", "path": "mspaint.exe", "type": "cmd", "category": "ユーティリティ", "desc": "簡易画像編集"},
                {"name": "ディスク クリーンアップ", "path": "cleanmgr.exe", "type": "cmd", "category": "メンテナンス", "desc": "不要なシステムファイルを削除"},
                {"name": "エクスプローラー", "path": "explorer.exe", "type": "cmd", "category": "フォルダ", "desc": "ファイルとフォルダを参照"},
                {"name": "ダウンロード フォルダ", "path": "shell:Downloads", "type": "shell", "category": "フォルダ", "desc": "ブラウザのダウンロード先を開く"},
                {"name": "ドキュメント フォルダ", "path": "shell:Personal", "type": "shell", "category": "フォルダ", "desc": "個人ドキュメントを開く"},
                {"name": "ピクチャ フォルダ", "path": "shell:My Pictures", "type": "shell", "category": "フォルダ", "desc": "写真と画像フォルダを開く"},
                {"name": "ゴミ箱 (Trash / Recycle Bin)", "path": "shell:RecycleBinFolder", "type": "shell", "category": "フォルダ", "desc": "削除済みファイルを確認"},
                {"name": "画面をロック (Lock PC)", "path": "cmd_lock", "type": "action", "category": "電源・アカウント", "desc": "すぐにロック画面へ (Win + L)"},
                {"name": "スリープ (Sleep)", "path": "cmd_sleep", "type": "action", "category": "電源", "desc": "アプリを保ったまま省電力スリープ"},
                {"name": "再起動 (Restart PC)", "path": "cmd_restart", "type": "action", "category": "電源", "desc": "コンピューターを再起動"},
                {"name": "シャットダウン (Shut Down)", "path": "cmd_shutdown", "type": "action", "category": "電源", "desc": "コンピューターの電源を安全に切る"},
            ]
        return [
            {"name": "Windows Settings", "path": "ms-settings:", "type": "settings", "category": "System Settings", "desc": "Main Windows configuration center"},
            {"name": "Wi-Fi & Network", "path": "ms-settings:network-wifi", "type": "settings", "category": "Network", "desc": "Manage Wi-Fi connections and adapters"},
            {"name": "Bluetooth & Devices", "path": "ms-settings:bluetooth", "type": "settings", "category": "Devices", "desc": "Connect headphones, mice, and printers"},
            {"name": "Display & Screen", "path": "ms-settings:display", "type": "settings", "category": "Display", "desc": "Resolution, refresh rate, and brightness"},
            {"name": "Sound & Volume", "path": "ms-settings:sound", "type": "settings", "category": "Audio", "desc": "Speaker and microphone settings"},
            {"name": "Battery & Power Saver", "path": "ms-settings:powersleep", "type": "settings", "category": "Power", "desc": "Battery health, sleep, and screen timeouts"},
            {"name": "Storage Sense", "path": "ms-settings:storagesense", "type": "settings", "category": "System", "desc": "Disk cleanup and temporary files"},
            {"name": "Personalization & Themes", "path": "ms-settings:personalization", "type": "settings", "category": "Personalization", "desc": "Wallpaper, accent colors, and themes"},
            {"name": "Dark / Light Mode (Colors)", "path": "ms-settings:personalization-colors", "type": "settings", "category": "Personalization", "desc": "Switch between dark and light color modes"},
            {"name": "Installed Apps", "path": "ms-settings:appsfeatures", "type": "settings", "category": "Apps", "desc": "Manage or uninstall Windows apps"},
            {"name": "Windows Update", "path": "ms-settings:windowsupdate", "type": "settings", "category": "Updates", "desc": "Check and install security updates"},
            {"name": "Windows Security (Defender)", "path": "windowsdefender:", "type": "settings", "category": "Security", "desc": "Virus & firewall protection"},
            {"name": "Activity Monitor / Task Manager", "path": "taskmgr.exe", "type": "cmd", "category": "System Tools", "desc": "Monitor CPU, RAM, disk, and running processes"},
            {"name": "Terminal / PowerShell", "path": "powershell.exe", "type": "cmd", "category": "Terminal", "desc": "PowerShell command console"},
            {"name": "Command Prompt (CMD)", "path": "cmd.exe", "type": "cmd", "category": "Terminal", "desc": "Classic Windows command processor"},
            {"name": "Control Panel", "path": "control.exe", "type": "cmd", "category": "Control Panel", "desc": "Classic Windows control panel"},
            {"name": "Registry Editor (Regedit)", "path": "regedit.exe", "type": "cmd", "category": "Admin Tools", "desc": "Edit Windows system registry"},
            {"name": "Device Manager", "path": "devmgmt.msc", "type": "cmd", "category": "Hardware", "desc": "Manage drivers and hardware devices"},
            {"name": "Disk Management", "path": "diskmgmt.msc", "type": "cmd", "category": "Storage", "desc": "Manage SSD and HDD partitions"},
            {"name": "Services", "path": "services.msc", "type": "cmd", "category": "Admin Tools", "desc": "Manage Windows background services"},
            {"name": "Calculator", "path": "calc.exe", "type": "cmd", "category": "Utilities", "desc": "Standard and scientific calculator"},
            {"name": "Notepad", "path": "notepad.exe", "type": "cmd", "category": "Utilities", "desc": "Lightweight text editor"},
            {"name": "Snipping Tool (Screenshot)", "path": "ms-screenclip:", "type": "cmd", "category": "Utilities", "desc": "Capture a region of your screen"},
            {"name": "Paint", "path": "mspaint.exe", "type": "cmd", "category": "Utilities", "desc": "Simple image editor"},
            {"name": "Disk Cleanup", "path": "cleanmgr.exe", "type": "cmd", "category": "Maintenance", "desc": "Clean up system junk files"},
            {"name": "Finder / File Explorer", "path": "explorer.exe", "type": "cmd", "category": "Folders", "desc": "Browse your files and folders"},
            {"name": "Downloads Folder", "path": "shell:Downloads", "type": "shell", "category": "Folders", "desc": "Open your browser downloads folder"},
            {"name": "Documents Folder", "path": "shell:Personal", "type": "shell", "category": "Folders", "desc": "Open your personal documents folder"},
            {"name": "Pictures Folder", "path": "shell:My Pictures", "type": "shell", "category": "Folders", "desc": "Open your photos & pictures folder"},
            {"name": "Trash / Recycle Bin", "path": "shell:RecycleBinFolder", "type": "shell", "category": "Folders", "desc": "Inspect or empty deleted files"},
            {"name": "Lock PC", "path": "cmd_lock", "type": "action", "category": "Power & Account", "desc": "Lock screen immediately (Win + L)"},
            {"name": "Sleep", "path": "cmd_sleep", "type": "action", "category": "Power", "desc": "Save power without closing open apps"},
            {"name": "Restart PC", "path": "cmd_restart", "type": "action", "category": "Power", "desc": "Reboot your computer"},
            {"name": "Shut Down PC", "path": "cmd_shutdown", "type": "action", "category": "Power", "desc": "Power off your computer safely"},
        ]

    def ensure_indexed_async(self):
        if self._started:
            return
        self._started = True
        self._scanning = True
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def refresh_if_stale_async(self, max_age_sec: float = 90.0):
        self.ensure_indexed_async()
        if not self._scanning and self._last_scan_ts > 0 and (time.monotonic() - self._last_scan_ts) >= max_age_sec:
            self._scanning = True
            threading.Thread(target=self._scan_worker, daemon=True).start()

    @staticmethod
    def _clean_app_name(raw_name: str) -> str:
        return raw_name.replace("-", " ").strip()

    @staticmethod
    def _is_ignored_app(lower_name: str) -> bool:
        return (
            not lower_name
            or "uninstall" in lower_name
            or lower_name in ("help", "readme", "documentation", "release notes")
            or lower_name.startswith(("unins", "setup", "update "))
        )

    def _scan_phase1_fast(self, seen_names: set[str]) -> tuple[list[dict], list[dict]]:
        apps: list[dict] = []
        files: list[dict] = []

        # 1. Start Menu & Desktop Shortcuts
        scan_folders = [
            r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
            os.path.expanduser(r"~\AppData\Roaming\Microsoft\Windows\Start Menu\Programs"),
            os.path.expanduser(r"~\Desktop"),
        ]
        for folder in scan_folders:
            if not os.path.exists(folder):
                continue
            try:
                for root, _, fnames in os.walk(folder):
                    for f in fnames:
                        if f.lower().endswith((".lnk", ".url", ".exe")):
                            clean_name = self._clean_app_name(os.path.splitext(f)[0])
                            ln = clean_name.lower()
                            if ln in seen_names or self._is_ignored_app(ln):
                                continue
                            seen_names.add(ln)
                            full_path = os.path.join(root, f)
                            apps.append({
                                "name": clean_name,
                                "path": full_path,
                                "type": "lnk",
                                "category": "Aplikasi",
                                "desc": full_path,
                            })
            except Exception:
                pass

        # 2. Windows Registry App Paths & %LocalAppData%\Programs
        if IS_WINDOWS:
            try:
                import winreg
                for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths") as key:
                            idx = 0
                            while True:
                                try:
                                    sub = winreg.EnumKey(key, idx)
                                    idx += 1
                                except OSError:
                                    break
                                try:
                                    with winreg.OpenKey(key, sub) as sk:
                                        val, _ = winreg.QueryValueEx(sk, "")
                                    exe_path = str(val).strip().strip('"')
                                    if exe_path and os.path.exists(exe_path):
                                        app_name = self._clean_app_name(os.path.splitext(sub)[0]).title()
                                        ln = app_name.lower()
                                        if ln not in seen_names and not self._is_ignored_app(ln):
                                            seen_names.add(ln)
                                            apps.append({
                                                "name": app_name,
                                                "path": exe_path,
                                                "type": "app",
                                                "category": "Aplikasi",
                                                "desc": exe_path,
                                            })
                                except Exception:
                                    pass
                    except OSError:
                        pass
            except Exception:
                pass

            local_progs = os.path.expanduser(r"~\AppData\Local\Programs")
            if os.path.isdir(local_progs):
                try:
                    with os.scandir(local_progs) as entries:
                        for ent in entries:
                            if ent.is_dir():
                                try:
                                    with os.scandir(ent.path) as sub_ents:
                                        for se in sub_ents:
                                            if se.is_file() and se.name.lower().endswith(".exe"):
                                                cname = self._clean_app_name(os.path.splitext(se.name)[0])
                                                ln = cname.lower()
                                                if ln not in seen_names and not self._is_ignored_app(ln):
                                                    seen_names.add(ln)
                                                    apps.append({
                                                        "name": cname,
                                                        "path": se.path,
                                                        "type": "app",
                                                        "category": "Aplikasi",
                                                        "desc": se.path,
                                                    })
                                except Exception:
                                    pass
                except Exception:
                    pass

        # 3. Quick User Libraries (depth <= 2) + Windows Recent
        seen_paths: set[str] = set()
        recent_dir = os.path.expanduser(r"~\AppData\Roaming\Microsoft\Windows\Recent")
        if os.path.isdir(recent_dir):
            try:
                rec_list = []
                with os.scandir(recent_dir) as it:
                    for e in it:
                        if e.name.lower().endswith(".lnk") and not e.name.startswith("."):
                            try:
                                rec_list.append((e.stat().st_mtime, e.name[:-4], e.path))
                            except OSError:
                                pass
                rec_list.sort(key=lambda x: x[0], reverse=True)
                for _, rname, rpath in rec_list[:100]:
                    lp = rpath.lower()
                    if lp not in seen_paths:
                        seen_paths.add(lp)
                        files.append({"name": rname, "path": rpath, "type": "file", "category": "Recent", "desc": rpath})
            except Exception:
                pass

        self._collect_files_and_folders(
            [os.path.expanduser(r"~\\" + d) for d in ("Desktop", "Downloads", "Documents", "Pictures", "Videos", "Music")],
            max_depth=2,
            limit=1200,
            seen_paths=seen_paths,
            out_files=files,
        )
        return apps, files

    @staticmethod
    def _collect_files_and_folders(
        roots: list[str],
        max_depth: int,
        limit: int,
        seen_paths: set[str],
        out_files: list[dict],
    ):
        skip_dirs = {
            ".git", "node_modules", "__pycache__", ".venv", "venv", "appdata",
            "$recycle.bin", "system volume information", "windows",
            "program files", "program files (x86)", "programdata", "recovery",
        }
        collected: list[tuple[float, dict]] = []
        for rt in roots:
            if not rt or not os.path.isdir(rt):
                continue
            norm_rt = os.path.normpath(rt)
            base_depth = norm_rt.rstrip("\\").count("\\")
            try:
                for dirpath, dirnames, filenames in os.walk(norm_rt):
                    depth = dirpath.rstrip("\\").count("\\") - base_depth
                    filtered_dirs = []
                    for dn in dirnames:
                        if dn.startswith(".") or dn.lower() in skip_dirs:
                            continue
                        filtered_dirs.append(dn)
                        full_d = os.path.join(dirpath, dn)
                        lp = full_d.lower()
                        if lp not in seen_paths:
                            seen_paths.add(lp)
                            collected.append((0.0, {
                                "name": dn,
                                "path": full_d,
                                "type": "folder",
                                "category": "Folder",
                                "desc": full_d,
                            }))
                    dirnames[:] = [] if depth >= max_depth else filtered_dirs
                    for fn in filenames:
                        if fn.startswith(".") or fn.lower() in ("desktop.ini", "thumbs.db"):
                            continue
                        full_f = os.path.join(dirpath, fn)
                        lp = full_f.lower()
                        if lp not in seen_paths:
                            seen_paths.add(lp)
                            try:
                                mtime = os.stat(full_f).st_mtime
                            except OSError:
                                mtime = 0.0
                            collected.append((mtime, {
                                "name": fn,
                                "path": full_f,
                                "type": "file",
                                "category": "File",
                                "desc": full_f,
                            }))
                    if len(out_files) + len(collected) >= limit:
                        break
            except Exception:
                pass
            if len(out_files) + len(collected) >= limit:
                break

        collected.sort(key=lambda x: x[0], reverse=True)
        for _, item in collected[:max(0, limit - len(out_files))]:
            out_files.append(item)

    def _scan_worker(self):
        try:
            builtins = self.get_builtin_commands()
            seen_names = {it["name"].lower() for it in builtins}

            # --- FASE 1: Indeks Cepat (<200ms) ---
            fast_apps, fast_files = self._scan_phase1_fast(seen_names)
            with self._lock:
                self._discovered_apps = list(fast_apps)
                self._discovered_files = list(fast_files)

            # --- FASE 2: Store Apps (Get-StartApps) & Deep File/Folder Index ---
            full_apps = list(fast_apps)
            if IS_WINDOWS:
                try:
                    cflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                    res = subprocess.run(
                        ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
                        capture_output=True, text=True, timeout=8, creationflags=cflags,
                    )
                    if res.returncode == 0 and res.stdout.strip():
                        parsed = json.loads(res.stdout)
                        if isinstance(parsed, dict):
                            parsed = [parsed]
                        for row in parsed:
                            aname = str(row.get("Name", "")).strip()
                            appid = str(row.get("AppID", "")).strip()
                            ln = aname.lower()
                            if not aname or not appid or ln in seen_names or self._is_ignored_app(ln):
                                continue
                            seen_names.add(ln)
                            full_apps.append({
                                "name": aname,
                                "path": f"appsfolder:{appid}",
                                "type": "uwp",
                                "category": "Store App",
                                "desc": appid,
                            })
                except Exception:
                    pass

            deep_files = list(fast_files)
            seen_paths = {it["path"].lower() for it in deep_files}
            deep_roots = [os.path.expanduser(r"~\\" + d) for d in ("Desktop", "Downloads", "Documents", "Pictures", "Videos", "Music")]
            try:
                cwd = os.getcwd()
                if cwd and cwd not in deep_roots:
                    deep_roots.append(cwd)
            except Exception:
                pass
            for drv in ("D:\\", "E:\\", "F:\\"):
                if os.path.isdir(drv):
                    deep_roots.append(drv)

            self._collect_files_and_folders(
                deep_roots,
                max_depth=3,
                limit=5500,
                seen_paths=seen_paths,
                out_files=deep_files,
            )

            with self._lock:
                self._discovered_apps = full_apps
                self._discovered_files = deep_files
                self._last_scan_ts = time.monotonic()
        finally:
            self._scanning = False

    def get_items(self) -> list[dict]:
        from core.i18n import tr
        self.ensure_indexed_async()
        builtins = self.get_builtin_commands()
        app_cat = tr("spot_app")
        uwp_cat = tr("spot_uwp")
        with self._lock:
            disc = [
                {**it, "category": (uwp_cat if it.get("type") == "uwp" else app_cat)}
                for it in self._discovered_apps
            ]
        return builtins + disc

    def get_files(self, limit: int | None = None) -> list[dict]:
        from core.i18n import tr
        self.ensure_indexed_async()
        file_cat = tr("spot_file")
        folder_cat = tr("spot_folder")
        with self._lock:
            src = self._discovered_files[:limit] if limit else self._discovered_files
            return [
                {**it, "category": (folder_cat if it.get("type") == "folder" else file_cat)}
                for it in src
            ]

    def search(self, query: str, include_files: bool = True, limit: int = 36) -> list[dict]:
        apps = self.get_items()
        q = (query or "").strip()
        if not q:
            return apps[:limit]

        scored: list[tuple[int, int, int, dict]] = []
        for idx, item in enumerate(apps):
            sc = score_search_match(q, item.get("name", ""), item.get("category", ""), item.get("path", ""))
            if sc is not None:
                scored.append((sc, 0, len(item.get("name", "")), item))

        if include_files:
            for item in self.get_files():
                sc = score_search_match(q, item.get("name", ""), item.get("category", ""), item.get("path", ""))
                if sc is not None:
                    type_rank = 1 if item.get("type") == "folder" else 2
                    scored.append((sc, type_rank, len(item.get("name", "")), item))

        scored.sort(key=lambda x: (x[0], x[1], x[2]))
        return [x[3] for x in scored[:limit]]


APP_CATALOG = SharedAppCatalog()


# =============================================================================
# 8. Unified Geds N&D Configuration Manager
# =============================================================================

DEFAULT_GEDS_CONFIG = {
    "theme": "dark_glass",                  # 'dark_glass', 'light_glass', 'oled_black'
    "language": "auto",                     # 'auto', 'id', 'en', 'ja'
    "terminal_theme": "macos_dark",         # Tema visual Notch Terminal + PowerShell/CMD Windows
    "use_macos_terminal": True,             # Buka Geds macOS Terminal App saat klik PowerShell/CMD di Dock
    "performance_mode": "auto",             # 'auto', 'battery', 'ultra'
    "monitor_index": 0,                     # 0 = Primary monitor
    "dock": {
        "auto_hide_mode": "intellihide",    # 'intellihide', 'always_hide', 'always_show'
        "hide_windows_taskbar": True,
        "magnification": True,
        "magnify_strength": 1.42,           # 1.20 .. 1.60
        "show_running_apps": True,
        "show_downloads_stack": True,
        "base_size": DOCK_BASE_ICON_SIZE,
        "items": [],
    },
    "notch": {
        "enabled": True,
        "auto_hide_mode": "intellihide",    # 'intellihide' (anti-tutupi tab browser), 'bezel_reserve', 'always_show'
        "hud_style": "in_notch",            # 'in_notch', 'edge_pill', 'circular_gauge'
        "idle_style": "minimal",            # 'minimal', 'breathing_orb', 'waveform_glow'
        "peek_on_hover": True,              # Tampilkan kontrol ringkas saat hover / buka cepat
        "show_hud_popups": True,            # Volume, Brightness, Battery HUD
        "caps_lock_hud": True,              # HUD konfirmasi tombol Caps Lock
        "full_charge_target": 95,           # Notifikasi baterai penuh (80-100%)
        "download_alerts": True,            # Pop-up island saat file selesai diunduh
        "usb_eject_alerts": True,           # Pop-up USB Drive Eject cepat
        "hide_in_fullscreen": True,         # Sembunyi otomatis saat game/video F11
        "hide_from_capture": False,         # Sembunyikan Notch dari screen recording / share screen
        "enable_file_shelf": True,          # AirDrop-like Drop Zone Tray + Image/Zip tools
        "ambient_album_glow": True,         # Dynamic Apple Music glow
        "live_audio_spectrum": True,        # Spektrum audio real-time via CoreAudio Peak Meter
        "dev_api_enabled": False,           # Local Developer HTTP API 127.0.0.1:9999
        "dev_api_token": "geds-local-dev",
        "timer_mascot": "orb",              # 'orb', 'cat', 'rocket', 'spark'
        "notes": "",
        "reminders": [],
        "snippets": [
            {"title": "Salam Email", "text": "Halo, terima kasih atas informasinya. Akan segera saya tindak lanjuti."},
            {"title": "Terminal venv", "text": "python -m venv .venv; .\\.venv\\Scripts\\Activate.ps1"},
        ],
        "shelf_files": [],
        "launcher_apps": [],
    },
}


def find_default_pinned_apps() -> list[dict]:
    """Mendeteksi aplikasi standar di komputer Windows pengguna."""
    items = []

    chrome_path = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), r"Google\Chrome\Application\chrome.exe")
    brave_path = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), r"BraveSoftware\Brave-Browser\Application\brave.exe")
    edge_path = os.path.join(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), r"Microsoft\Edge\Application\msedge.exe")

    if os.path.exists(chrome_path):
        items.append({"id": "chrome", "name": "Google Chrome", "path": chrome_path, "match_exe": "chrome.exe", "type": "app"})
    elif os.path.exists(brave_path):
        items.append({"id": "brave", "name": "Brave Browser", "path": brave_path, "match_exe": "brave.exe", "type": "app"})
    elif os.path.exists(edge_path):
        items.append({"id": "edge", "name": "Microsoft Edge", "path": edge_path, "match_exe": "msedge.exe", "type": "app"})

    vscode_candidates = [
        os.path.join(os.environ.get("LocalAppData", ""), r"Programs\Microsoft VS Code\Code.exe"),
        os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), r"Microsoft VS Code\Code.exe"),
    ]
    for p in vscode_candidates:
        if p and os.path.exists(p):
            items.append({"id": "vscode", "name": "Visual Studio Code", "path": p, "match_exe": "code.exe", "type": "app"})
            break

    ps_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
    if os.path.exists(ps_path):
        items.append({"id": "terminal", "name": "Terminal", "path": ps_path, "match_exe": "powershell.exe", "type": "app"})

    taskmgr_path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\Taskmgr.exe")
    if os.path.exists(taskmgr_path):
        items.append({"id": "taskmgr", "name": "Activity Monitor", "path": taskmgr_path, "match_exe": "taskmgr.exe", "type": "app"})

    return items


def _deep_merge(base: dict, override: dict) -> dict:
    result = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def load_config() -> dict:
    """Memuat geds_config.json dengan migrasi otomatis dari nusa_config.json / dock_config.json lama."""
    cfg = json.loads(json.dumps(DEFAULT_GEDS_CONFIG))

    if os.path.exists(GEDS_CONFIG_FILE):
        try:
            with open(GEDS_CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            cfg = _deep_merge(cfg, saved)
        except Exception as e:
            print(f"[GedsConfig] Gagal baca geds_config.json: {e}")
    elif os.path.exists(LEGACY_NUSA_CONFIG_FILE):
        try:
            with open(LEGACY_NUSA_CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            cfg = _deep_merge(cfg, saved)
            save_config(cfg)
        except Exception as e:
            print(f"[GedsConfig] Migrasi nusa_config.json: {e}")
    elif os.path.exists(LEGACY_DOCK_CONFIG_FILE):
        try:
            with open(LEGACY_DOCK_CONFIG_FILE, "r", encoding="utf-8") as f:
                old = json.load(f)
            dock = cfg["dock"]
            dock["auto_hide_mode"] = "intellihide" if old.get("auto_hide", True) else "always_show"
            dock["hide_windows_taskbar"] = bool(old.get("hide_windows_taskbar", True))
            dock["magnification"] = bool(old.get("magnification", True))
            dock["show_running_apps"] = bool(old.get("show_running_apps", True))
            dock["base_size"] = float(old.get("base_size", DOCK_BASE_ICON_SIZE))
            raw_items = [
                it for it in old.get("items", [])
                if it.get("type") == "app" and it.get("match_exe", "").lower() != "explorer.exe"
            ]
            if raw_items:
                dock["items"] = raw_items
        except Exception as e:
            print(f"[GedsConfig] Migrasi dock_config.json: {e}")

    if not cfg["dock"].get("items"):
        cfg["dock"]["items"] = find_default_pinned_apps()
        save_config(cfg)
    else:
        for it in cfg["dock"]["items"]:
            if it.get("type") == "app" and not it.get("match_exe") and it.get("path"):
                resolved = resolve_exe_from_path(it["path"])
                if resolved:
                    it["match_exe"] = resolved

    set_app_language(cfg.get("language", "auto"))
    return cfg


def save_config(cfg: dict):
    """Menyimpan konfigurasi terpadu ke geds_config.json."""
    try:
        clean_cfg = json.loads(json.dumps(cfg))
        clean_items = []
        for it in clean_cfg.get("dock", {}).get("items", []):
            if it.get("type") == "app":
                clean_items.append({
                    "id": it.get("id", ""),
                    "name": it.get("name", ""),
                    "path": it.get("path", ""),
                    "match_exe": it.get("match_exe", ""),
                    "type": "app",
                })
        clean_cfg["dock"]["items"] = clean_items

        with open(GEDS_CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(clean_cfg, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[GedsConfig] Gagal simpan konfigurasi: {e}")


# Alias kompatibilitas mundur
DEFAULT_NUSA_CONFIG = DEFAULT_GEDS_CONFIG
load_nusa_config = load_config
save_nusa_config = save_config
