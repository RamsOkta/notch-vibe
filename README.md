# Geds N&D (Notch & Dock)

Suite desktop bergaya macOS Sequoia & Dynamic Notch ringan dan native untuk Windows 10/11 (dibangun dengan PyQt6 + Win32/CoreAudio COM murni).

## Struktur Proyek

```text
├── main.py                  # Entry point utama Geds N&D (Notch & Dock)
├── geds_config.json         # Konfigurasi & aplikasi tersemat (termasuk migrasi otomatis)
├── core/
│   ├── config.py            # Konstanta layout, tema kaca macOS, & virtual keycodes
│   └── system_api.py        # Mesin Win32, CoreAudio COM, Taskbar guard, & utilitas sistem
├── ui/
│   ├── notch_window.py      # Geds Dynamic Notch (Musik, Shelf, Klip, Fokus, Alat)
│   ├── dock_window.py       # Geds Dynamic Dock + Magnifikasi + Intellihide per-monitor
│   ├── search_window.py     # Geds Spotlight Search
│   ├── control_center.py    # Geds Control Center (Wi-Fi, Volume, Brightness, Now Playing)
│   ├── stack_popup.py       # Stack folder Unduhan (Downloads) + drag-out
│   └── settings_dialog.py   # Pengaturan terpadu Geds N&D
├── widgets/                 # Komponen UI custom (Waveform, Lyrics, Vinyl, Shelf, Overlays)
└── media/                   # Worker GSMTC media Windows, Lirik LRCLIB, & Artwork
```

## Shortcut Utama

- `Alt + Space` atau `Ctrl + Space`: Buka **Geds Spotlight Search**
- `Ctrl + Shift + K`: Buka **Geds Command Palette**

## Cara Menjalankan

```powershell
python main.py
```
