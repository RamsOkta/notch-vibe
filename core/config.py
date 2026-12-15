import sys
import os

IS_WINDOWS = sys.platform == "win32"

# =============================================================================
# Dimensi MacBook Pro Dynamic Notch — Geds N&D (Notch & Dock)
# =============================================================================
COMPACT_W, COMPACT_H = 268.0, 32.0          # Idle / Compact Notch (anti-clipping baterai 100% di HiDPI)
COMPACT_MUSIC_W, COMPACT_MUSIC_H = 324.0, 34.0  # Compact saat musik berputar (Dynamic Island)
COMPACT_ACTIVITY_W, COMPACT_ACTIVITY_H = 356.0, 34.0  # Compact dengan Live Activity (Timer/Stopwatch/Caps/USB)
HUD_W, HUD_H = 328.0, 40.0                  # Hardware HUD (Volume / Brightness / Battery / Caps / Alert)
MUSIC_W, MUSIC_H = 532.0, 198.0             # Tab 1: Music Player Dashboard
MIXER_W, MIXER_H = 548.0, 226.0             # Tab 1 (Submode Sound Mixer Per-App)
LYRICS_W, LYRICS_H = 612.0, 198.0           # Tab 1 (Submode Lirik): Side-by-Side Live Karaoke
TRAY_W, TRAY_H = 544.0, 212.0               # Tab 2: Super File Shelf + Image Converter + Zip + Capture
CLIP_W, CLIP_H = 548.0, 226.0               # Tab 3: Smart Clipboard + Snippets + Quick Search/Translate
FOCUS_W, FOCUS_H = 548.0, 226.0             # Tab 4: Pomodoro + Stopwatch + Notes + Reminders + Keep Awake
UTILITY_W, UTILITY_H = 576.0, 238.0         # Tab 5: Kalender + Stats + Camera + Snap + Terminal + AI

# Kanvas Tetap Notch (Zero Window-Resize Jitter)
CANVAS_W = 668
CANVAS_H = 264
EAR_RADIUS = 12.0

# =============================================================================
# Dimensi & Konfigurasi macOS Sequoia Dock
# =============================================================================
DOCK_BASE_ICON_SIZE = 46.0      # Ukuran standar ikon saat idle
DOCK_MAX_ICON_SIZE = 66.0       # Ukuran puncak ikon saat hover (efek magnifikasi macOS)
DOCK_MAGNIFY_RADIUS = 118.0     # Jangkauan kurva magnifikasi ke ikon tetangga
DOCK_SPACING = 7.0              # Jarak antar ikon
DOCK_PADDING_H = 12.0           # Padding horizontal dock
DOCK_PADDING_V = 7.0            # Padding vertikal dock
DOCK_BOTTOM_MARGIN = 8.0        # Jarak mengambang dari tepi bawah layar (khas macOS)
DOCK_CANVAS_H = 152.0           # Tinggi kanvas dock (menampung ikon membesar + speech bubble tooltip)

# =============================================================================
# Palet Tema Autentik macOS (Dark Glass, Frosted Light, Pure OLED)
# =============================================================================
MACOS_THEMES = {
    "dark_glass": {
        "name": "macOS Dark Glass",
        "dock_bg_top": (42, 45, 56, 192),
        "dock_bg_bottom": (22, 24, 32, 212),
        "dock_border_outer": (0, 0, 0, 125),
        "dock_border_inner_top": (255, 255, 255, 76),
        "dock_border_inner_bottom": (255, 255, 255, 24),
        "dock_divider": (255, 255, 255, 56),
        "dock_dot": (255, 255, 255, 235),
        "tooltip_bg": (26, 28, 36, 238),
        "tooltip_border": (255, 255, 255, 48),
        "tooltip_text": (255, 255, 255, 248),
        "panel_bg": "rgba(24, 26, 34, 0.92)",
        "panel_card": "rgba(255, 255, 255, 0.08)",
        "panel_border": "rgba(255, 255, 255, 0.14)",
        "panel_text": "#FFFFFF",
        "panel_subtext": "rgba(255, 255, 255, 0.56)",
        "accent": "#0A84FF",
    },
    "light_glass": {
        "name": "macOS Frosted Light",
        "dock_bg_top": (245, 247, 252, 185),
        "dock_bg_bottom": (224, 228, 238, 198),
        "dock_border_outer": (0, 0, 0, 48),
        "dock_border_inner_top": (255, 255, 255, 215),
        "dock_border_inner_bottom": (255, 255, 255, 110),
        "dock_divider": (0, 0, 0, 52),
        "dock_dot": (30, 32, 40, 215),
        "tooltip_bg": (245, 247, 252, 242),
        "tooltip_border": (0, 0, 0, 32),
        "tooltip_text": (20, 22, 28, 245),
        "panel_bg": "rgba(242, 244, 248, 0.94)",
        "panel_card": "rgba(0, 0, 0, 0.055)",
        "panel_border": "rgba(0, 0, 0, 0.12)",
        "panel_text": "#111318",
        "panel_subtext": "rgba(17, 19, 24, 0.58)",
        "accent": "#007AFF",
    },
    "oled_black": {
        "name": "Pure OLED Black",
        "dock_bg_top": (14, 15, 20, 235),
        "dock_bg_bottom": (4, 5, 8, 246),
        "dock_border_outer": (0, 0, 0, 180),
        "dock_border_inner_top": (255, 255, 255, 50),
        "dock_border_inner_bottom": (255, 255, 255, 16),
        "dock_divider": (255, 255, 255, 44),
        "dock_dot": (255, 255, 255, 240),
        "tooltip_bg": (10, 12, 16, 245),
        "tooltip_border": (255, 255, 255, 42),
        "tooltip_text": (255, 255, 255, 248),
        "panel_bg": "rgba(10, 11, 15, 0.96)",
        "panel_card": "rgba(255, 255, 255, 0.06)",
        "panel_border": "rgba(255, 255, 255, 0.12)",
        "panel_text": "#FFFFFF",
        "panel_subtext": "rgba(255, 255, 255, 0.50)",
        "accent": "#0A84FF",
    },
}


def get_theme(theme_key: str) -> dict:
    return MACOS_THEMES.get(theme_key, MACOS_THEMES["dark_glass"])


# Tipografi
FONT_FAMILY = "'SF Pro Display', 'SF Pro Text', 'Segoe UI Variable', 'Segoe UI', sans-serif"
UI_FONT = "Segoe UI"

# Jalur Konfigurasi Terpadu (Root Workspace)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GEDS_CONFIG_FILE = os.path.join(BASE_DIR, "geds_config.json")
LEGACY_NUSA_CONFIG_FILE = os.path.join(BASE_DIR, "nusa_config.json")
LEGACY_DOCK_CONFIG_FILE = os.path.join(BASE_DIR, "dock_config.json")
NUSA_CONFIG_FILE = GEDS_CONFIG_FILE  # Alias kompatibilitas mundur

# Win32 Virtual Key Codes
if IS_WINDOWS:
    VK_MEDIA_NEXT_TRACK = 0xB0
    VK_MEDIA_PREV_TRACK = 0xB1
    VK_MEDIA_STOP = 0xB2
    VK_MEDIA_PLAY_PAUSE = 0xB3
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
