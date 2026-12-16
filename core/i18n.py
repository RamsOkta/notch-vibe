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
    # Settings Page 0: Dock
    "set_dock_size": {"id": "Ukuran Ikon Dock", "en": "Dock Icon Size", "ja": "Dock アイコンサイズ"},
    "set_dock_size_sub": {
        "id": "Skala otomatis jika aplikasi terlalu banyak agar tidak keluar layar.",
        "en": "Auto-scales down if too many apps are open so icons stay on screen.",
        "ja": "アプリが多い場合、画面に収まるよう自動でサイズ調整します。",
    },
    "set_dock_mag": {"id": "Efek Magnifikasi Hover", "en": "Hover Magnification", "ja": "ホバー拡大効果"},
    "set_dock_mag_sub": {
        "id": "Memperbesar ikon secara organik saat kursor melintas.",
        "en": "Smoothly enlarges icons organically as your cursor glides across.",
        "ja": "カーソルを重ねるとアイコンが滑らかに拡大します。",
    },
    "set_dock_autohide": {"id": "Mode Auto-Hide Dock", "en": "Dock Auto-Hide Mode", "ja": "Dock 自動非表示モード"},
    "set_dock_autohide_sub": {
        "id": "Pilih kapan Dock bersembunyi dan muncul otomatis.",
        "en": "Choose when the Dock hides and reveals automatically.",
        "ja": "Dock の表示・非表示のタイミングを選択します。",
    },
    "set_ah_intel": {"id": "Intellihide Cerdas (Fullscreen)", "en": "Smart Intellihide (Fullscreen)", "ja": "スマート自動非表示 (全画面)"},
    "set_ah_hide": {"id": "Selalu Auto-Hide (Khas macOS)", "en": "Always Auto-Hide (macOS Style)", "ja": "常に自動的に隠す (macOS風)"},
    "set_ah_show": {"id": "Selalu Tampil", "en": "Always Show", "ja": "常に表示"},
    "set_dock_hidetb": {"id": "Sembunyikan Taskbar Bawaan Windows", "en": "Hide Windows Taskbar", "ja": "Windows タスクバーを隠す"},
    "set_dock_hidetb_sub": {
        "id": "Gantikan penuh Taskbar Windows (otomatis pulih saat keluar).",
        "en": "Fully replace the Windows Taskbar (automatically restored on exit).",
        "ja": "Windows タスクバーを置き換えます（終了時に自動で復元）。",
    },
    "set_dock_running": {"id": "Tampilkan Aplikasi yang Sedang Berjalan", "en": "Show Running Applications", "ja": "起動中のアプリを表示"},
    "set_dock_running_sub": {
        "id": "Deteksi otomatis jendela aktif & minimized dengan titik putih.",
        "en": "Auto-detect active & minimized windows with indicator dots.",
        "ja": "アクティブおよび最小化ウィンドウをインジケーター付きで表示します。",
    },
    "set_dock_stack": {"id": "Tampilkan Folder Stack Unduhan (Downloads)", "en": "Show Downloads Stack Folder", "ja": "ダウンロードスタックを表示"},
    "set_dock_stack_sub": {
        "id": "Akses cepat 14 file terbaru & drag-out dari Dock.",
        "en": "Quick access & drag-out for your 14 newest Downloads right from the Dock.",
        "ja": "最新14件のダウンロードファイルにDockから直接アクセスできます。",
    },
    # Settings Page 1: Pinned Apps
    "set_pin_tip": {
        "id": "Tip: Anda juga bisa menyeret ikon langsung di Dock untuk mengurutkan, atau menyeret ke atas untuk melepas (Unpin).",
        "en": "Tip: You can also drag icons directly on the Dock to reorder, or drag upward off the Dock to unpin.",
        "ja": "ヒント: Dock 上でアイコンをドラッグして並べ替えたり、上にドラッグしてピン留め解除できます。",
    },
    "set_pin_add": {"id": "+ Tambah Aplikasi...", "en": "+ Add App...", "ja": "+ アプリを追加..."},
    "set_pin_del": {"id": "Hapus", "en": "Remove", "ja": "削除"},
    "set_pin_up": {"id": "▲ Geser Kiri/Atas", "en": "▲ Move Up / Left", "ja": "▲ 上・左へ移動"},
    "set_pin_dn": {"id": "▼ Geser Kanan/Bawah", "en": "▼ Move Down / Right", "ja": "▼ 下・右へ移動"},
    "set_pin_dlg_title": {"id": "Pilih Aplikasi untuk Disematkan", "en": "Select Application to Pin", "ja": "固定するアプリを選択"},
    "set_pin_dlg_filter": {
        "id": "Aplikasi / Shortcut (*.exe *.lnk);;Semua File (*.*)",
        "en": "Apps / Shortcuts (*.exe *.lnk);;All Files (*.*)",
        "ja": "アプリ / ショートカット (*.exe *.lnk);;すべてのファイル (*.*)",
    },
    "set_reset_title": {"id": "Reset Konfigurasi", "en": "Reset Configuration", "ja": "設定のリセット"},
    "set_reset_msg": {
        "id": "Kembalikan seluruh pengaturan Dock, Notch, & Performa ke standar awal?",
        "en": "Restore all Dock, Notch, & Performance settings to defaults?",
        "ja": "Dock・ノッチ・パフォーマンスの全設定を初期値に戻しますか？",
    },
    # Settings Page 2: Dynamic Notch
    "set_notch_en": {"id": "Aktifkan MacBook Dynamic Notch", "en": "Enable MacBook Dynamic Notch", "ja": "MacBook ダイナミックノッチを有効化"},
    "set_notch_en_sub": {
        "id": "Tampilkan Dynamic Notch di bagian atas tengah layar.",
        "en": "Display the Dynamic Notch pill at the top-center of your screen.",
        "ja": "画面上部の真ん中にダイナミックノッチを表示します。",
    },
    "set_notch_mode": {"id": "Perilaku Notch terhadap Tab Aplikasi", "en": "Notch Overlap Behavior", "ja": "ウィンドウとの重なり動作"},
    "set_notch_mode_sub": {
        "id": "Intellihide naik saat browser fullscreen agar tab bebas diklik (tahan kursor di garis atas untuk panggil).",
        "en": "Intellihide tucks upward when apps are fullscreen so tabs remain clickable (dwell at top edge to summon).",
        "ja": "全画面時に自動で隠れてタブ操作を妨げません（上端ホバーで再表示）。",
    },
    "set_nm_intel": {"id": "Intellihide Cerdas (Anti-Tutupi Tab)", "en": "Smart Intellihide (Tab-Safe)", "ja": "スマート自動非表示 (タブ保護)"},
    "set_nm_bezel": {"id": "MacBook Bezel (Turunkan Batas Layar)", "en": "MacBook Bezel (Reserve Top Area)", "ja": "MacBook ベゼル (上部領域を確保)"},
    "set_nm_always": {"id": "Selalu Tampil di Atas", "en": "Always Visible on Top", "ja": "常に最前面に表示"},
    "set_hud_style": {"id": "Gaya Tampilan HUD (Alt HUD Styles)", "en": "HUD Display Style", "ja": "HUD 表示スタイル"},
    "set_hud_style_sub": {
        "id": "Pilih HUD menyatu di Notch, kapsul melayang di pojok, atau gauge melingkar.",
        "en": "Choose in-notch HUD, corner floating edge pill, or circular gauge.",
        "ja": "ノッチ統合型、角のフローティングピル、円形ゲージから選択できます。",
    },
    "set_hs_in": {"id": "Di Dalam Notch (Standar)", "en": "Inside Notch (Standard)", "ja": "ノッチ内部 (標準)"},
    "set_hs_edge": {"id": "Kapsul Tepi Layar (Edge Pill)", "en": "Floating Edge Pill", "ja": "画面端カプセル (Edge Pill)"},
    "set_hs_circ": {"id": "Gauge Melingkar (Circular)", "en": "Circular Gauge", "ja": "円形ゲージ (Circular)"},
    "set_idle_style": {"id": "Animasi Saat Idle (Custom Idle)", "en": "Idle Animation Style", "ja": "待機中アニメーション"},
    "set_idle_style_sub": {
        "id": "Pilih efek visual ketika musik tidak sedang berputar.",
        "en": "Choose the ambient visual animation when no music is playing.",
        "ja": "音楽が再生されていない時の待機アニメーションを選択します。",
    },
    "set_is_min": {"id": "Minimalis (Hemat Daya 0% CPU)", "en": "Minimalist (0% CPU Power Saver)", "ja": "ミニマル (省電力 0% CPU)"},
    "set_is_orb": {"id": "Bola Berdenyut (Breathing Orb)", "en": "Breathing Orb", "ja": "ブリージングオーブ"},
    "set_is_wave": {"id": "Kilau Spektrum (Waveform Glow)", "en": "Waveform Glow", "ja": "波形グロー"},
    "set_notch_peek": {"id": "Peek on Hover (Kontrol Ringkas Saat Hover)", "en": "Peek on Hover (Quick Media Controls)", "ja": "ホバー時クイック操作"},
    "set_notch_peek_sub": {
        "id": "Arahkan kursor ke pill untuk kontrol musik cepat tanpa membuka laci penuh.",
        "en": "Hover over the notch pill for compact playback controls without expanding fully.",
        "ja": "ノッチにカーソルを合わせるだけで簡易再生コントロールを表示します。",
    },
    "set_notch_hud": {"id": "Hardware HUD Pop-up (Volume & Layar)", "en": "Hardware HUD Pop-ups (Volume & Display)", "ja": "ハードウェアHUD (音量・明るさ)"},
    "set_notch_hud_sub": {
        "id": "Muncul otomatis saat mengubah volume, kecerahan, atau mencolok charger.",
        "en": "Appears automatically when changing volume, brightness, or plugging in power.",
        "ja": "音量・明るさ調整や充電開始時に自動でノッチに通知します。",
    },
    "set_notch_caps": {"id": "Caps Lock HUD", "en": "Caps Lock HUD", "ja": "Caps Lock HUD"},
    "set_notch_caps_sub": {
        "id": "Tampilkan konfirmasi singkat saat tombol Caps Lock aktif/mati.",
        "en": "Show a brief island alert whenever Caps Lock is toggled on or off.",
        "ja": "Caps Lock のオン・オフを簡潔に表示します。",
    },
    "set_notch_bat": {"id": "Target Notifikasi Baterai Penuh", "en": "Full Battery Alert Threshold", "ja": "満充電通知のしきい値"},
    "set_notch_bat_sub": {
        "id": "Peringatan saat daya mencapai batas untuk mencabut charger.",
        "en": "Alert island when battery reaches this charge percentage to unplug.",
        "ja": "指定の充電率に達したら充電器を抜くよう通知します。",
    },
    "set_notch_dl": {"id": "Download & USB Eject Alerts", "en": "Download & USB Alerts", "ja": "ダウンロード・USB通知"},
    "set_notch_dl_sub": {
        "id": "Island instan saat unduhan selesai atau USB Drive dicolokkan.",
        "en": "Instant notch alert when a download completes or a USB drive connects.",
        "ja": "ダウンロード完了やUSBドライブ接続時に即座に通知します。",
    },
    "set_notch_usb": {"id": "USB One-Tap Eject", "en": "USB One-Tap Eject", "ja": "USB ワンタップ取り出し"},
    "set_notch_usb_sub": {
        "id": "Munculkan tombol cepat Eject aman saat flashdisk terdeteksi.",
        "en": "Show a quick safe-eject action button when a USB drive is detected.",
        "ja": "USBメモリ検出時に安全な取り出しボタンを表示します。",
    },
    "set_notch_spec": {"id": "Spektrum Audio Live (CoreAudio Peak)", "en": "Live Audio Spectrum (CoreAudio Peak)", "ja": "ライブオーディオ波形"},
    "set_notch_spec_sub": {
        "id": "Bar spektrum musik bereaksi langsung terhadap level suara sistem.",
        "en": "Audio visualizer bars react dynamically to real-time system audio peaks.",
        "ja": "システムの音声出力に合わせてスペクトラムバーがリアルタイムで動きます。",
    },
    "set_notch_glow": {"id": "Ambient Glow Warna Cover Album", "en": "Album Art Ambient Glow", "ja": "アルバムアート・アンビエント発光"},
    "set_notch_glow_sub": {
        "id": "Cahaya lembut dinamis mengikuti warna sampul lagu yang sedang diputar.",
        "en": "Soft dynamic aura matching the dominant color of your current track's cover.",
        "ja": "再生中の楽曲ジャケットの色に合わせてノッチが淡く光ります。",
    },
    "set_notch_cap_hide": {"id": "Sembunyikan dari Screen Capture / Share", "en": "Hide from Screen Capture / Share", "ja": "画面共有・録画からノッチを隠す"},
    "set_notch_cap_hide_sub": {
        "id": "Jaga privasi Notch agar tidak terekam saat rapat Zoom/Meet/OBS.",
        "en": "Exclude Notch from screen recordings and meetings (Zoom/Meet/OBS).",
        "ja": "Zoom・Meet・OBSなどの画面録画や共有にノッチを映さないようにします。",
    },
    "set_notch_fs": {"id": "Sembunyi Otomatis saat Video / Game F11", "en": "Auto-Hide in Fullscreen Video / Games", "ja": "全画面動画・ゲーム時に自動非表示"},
    "set_notch_fs_sub": {
        "id": "Menghilang total ketika menonton video atau bermain game layar penuh.",
        "en": "Completely vanishes when watching F11 fullscreen videos or gaming.",
        "ja": "動画やゲームの全画面表示時はノッチを完全に非表示にします。",
    },
    "set_notch_shelf": {"id": "AirDrop File Shelf & Image/Zip Tools", "en": "AirDrop File Shelf & Image/Zip Tools", "ja": "AirDrop ファイルシェルフ・変換/ZIP"},
    "set_notch_shelf_sub": {
        "id": "Aktifkan drop zone file dengan konverter gambar & kompresi ZIP offline.",
        "en": "Enable file drop shelf with offline image conversion & ZIP tools.",
        "ja": "ファイル一時保管、画像変換、ZIP圧縮機能を有効にします。",
    },
    "set_notch_api": {"id": "Developer Local HTTP API (127.0.0.1:9999)", "en": "Developer Local HTTP API (127.0.0.1:9999)", "ja": "開発者向けローカル HTTP API"},
    "set_notch_api_sub": {
        "id": "Izinkan skrip lokal mengirim live activity ke Notch (Nonaktif secara default).",
        "en": "Allow local scripts to push live activities to the Notch (Off by default).",
        "ja": "ローカルスクリプトからノッチへライブ通知を送信できます（既定でオフ）。",
    },
    # Settings Page 3: Performance, Language & Display
    "set_theme": {"id": "Tema Kaca macOS", "en": "macOS Glass Theme", "ja": "macOS グラステーマ"},
    "set_theme_sub": {
        "id": "Berlaku serentak untuk Dock, Spotlight Search, Control Center, & Stack.",
        "en": "Applies across Dock, Spotlight Search, Control Center, & Downloads Stack.",
        "ja": "Dock・Spotlight・コントロールセンター・スタック全体に適用されます。",
    },
    "set_perf": {"id": "Profil Performa Laptop", "en": "Laptop Performance Profile", "ja": "パフォーマンス設定"},
    "set_perf_sub": {
        "id": "Menyesuaikan FPS animasi & interval pemindaian agar mulus di spek apa pun.",
        "en": "Adapts animation FPS & polling intervals to stay smooth on any hardware.",
        "ja": "ハードウェアに合わせてアニメーションFPSと更新間隔を最適化します。",
    },
    "set_perf_auto": {"id": "Otomatis / Adaptif (Direkomendasikan)", "en": "Auto / Adaptive (Recommended)", "ja": "自動 / アダプティブ (推奨)"},
    "set_perf_bat": {"id": "Hemat Baterai (Laptop Ringan / 4GB)", "en": "Battery Saver (Lightweight / 4GB)", "ja": "省電力 (軽量 / 4GB RAM向け)"},
    "set_perf_ultra": {"id": "Ultra Mulus (60–144 FPS Penuh)", "en": "Ultra Smooth (Full 60–144 FPS)", "ja": "ウルトラスムーズ (60–144 FPS)"},
    "set_mon": {"id": "Target Monitor (Multi-Display)", "en": "Target Monitor (Multi-Display)", "ja": "表示モニター (マルチディスプレイ)"},
    "set_mon_sub": {
        "id": "Pilih monitor tempat Dock dan Notch ditampilkan.",
        "en": "Select which display shows the Dock and Notch.",
        "ja": "Dock とノッチを表示するモニターを選択します。",
    },
    "set_mon_item": {
        "id": "Layar {num}: {w}x{h} ({hz}Hz){tag}",
        "en": "Display {num}: {w}x{h} ({hz}Hz){tag}",
        "ja": "ディスプレイ {num}: {w}x{h} ({hz}Hz){tag}",
    },
    "set_mon_primary": {"id": " [Utama]", "en": " [Primary]", "ja": " [メイン]"},
    "set_autostart": {"id": "Jalankan Otomatis Saat Windows Nyala", "en": "Launch Automatically at Windows Startup", "ja": "Windows 起動時に自動実行"},
    "set_autostart_sub": {
        "id": "Otomatis memulai Geds N&D (Notch & Dock) ketika masuk ke Windows.",
        "en": "Start Geds N&D (Notch & Dock) automatically when signing in to Windows.",
        "ja": "Windows ログイン時に Geds N&D を自動で起動します。",
    },

    # --- Dock Labels & Context Menu ---
    "dock_downloads": {"id": "Unduhan (Downloads)", "en": "Downloads", "ja": "ダウンロード"},
    "dock_trash_items": {"id": "Tempat Sampah ({n} item)", "en": "Trash ({n} items)", "ja": "ゴミ箱 ({n} 項目)"},
    "dock_trash_empty": {"id": "Tempat Sampah (Kosong)", "en": "Trash (Empty)", "ja": "ゴミ箱 (空)"},
    "dock_unpin_drag": {"id": "Lepas dari Dock", "en": "Remove from Dock", "ja": "Dockから削除"},
    "dock_menu_open_bin": {"id": "Buka Tempat Sampah", "en": "Open Trash", "ja": "ゴミ箱を開く"},
    "dock_menu_empty_bin": {"id": "Kosongkan Tempat Sampah ({n} item)...", "en": "Empty Trash ({n} items)...", "ja": "ゴミ箱を空にする ({n} 項目)..."},
    "dock_menu_open_cc": {"id": "Buka macOS Control Center", "en": "Open Control Center", "ja": "コントロールセンターを開く"},
    "dock_menu_win_qs": {"id": "Quick Settings Windows (Win + A)", "en": "Windows Quick Settings (Win + A)", "ja": "Windows クイック設定 (Win + A)"},
    "dock_menu_win_notif": {"id": "Pusat Notifikasi Windows (Win + N)", "en": "Windows Notification Center (Win + N)", "ja": "Windows 通知センター (Win + N)"},
    "dock_menu_desktop": {"id": "Tampilkan Desktop (Win + D)", "en": "Show Desktop (Win + D)", "ja": "デスクトップを表示 (Win + D)"},
    "dock_menu_spotlight": {"id": "Buka Geds Spotlight (Alt + Space)", "en": "Open Geds Spotlight (Alt + Space)", "ja": "Geds Spotlight を開く (Alt + Space)"},
    "dock_menu_start": {"id": "Buka Start Menu Bawaan Windows", "en": "Open Windows Start Menu", "ja": "Windows スタートメニューを開く"},
    "dock_menu_poweruser": {"id": "Menu Power User Windows (Win + X)", "en": "Windows Power User Menu (Win + X)", "ja": "Windows パワーユーザーメニュー (Win + X)"},
    "dock_menu_new_finder": {"id": "Jendela Finder Baru", "en": "New Finder Window", "ja": "新規エクスプローラー"},
    "dock_menu_open_dl": {"id": "Buka Unduhan (Downloads)", "en": "Open Downloads", "ja": "ダウンロードを開く"},
    "dock_menu_open_dl_exp": {"id": "Buka Folder Unduhan di Explorer", "en": "Show Downloads in Explorer", "ja": "エクスプローラーでダウンロードを表示"},
    "dock_menu_new_win": {"id": "Jendela Baru {name}", "en": "New {name} Window", "ja": "新しい {name} ウィンドウ"},
    "dock_menu_show_exp": {"id": "Tampilkan di Explorer", "en": "Show in File Explorer", "ja": "エクスプローラーで場所を開く"},
    "dock_menu_admin": {"id": "Jalankan sebagai Administrator", "en": "Run as Administrator", "ja": "管理者として実行"},
    "dock_menu_pin": {"id": "Sematkan di Dock (Keep in Dock)", "en": "Keep in Dock", "ja": "Dock に追加"},
    "dock_menu_unpin": {"id": "Lepas dari Dock (Remove from Dock)", "en": "Remove from Dock", "ja": "Dock から削除"},
    "dock_menu_quit_app": {"id": "Tutup {name} (Quit)", "en": "Quit {name}", "ja": "{name} を終了"},
    "dock_menu_settings": {"id": "⚙ Pengaturan Geds N&D...", "en": "⚙ Geds N&D Settings...", "ja": "⚙ Geds N&D 設定..."},
    "dock_menu_mag": {"id": "Efek Magnifikasi macOS", "en": "Dock Magnification", "ja": "Dock 拡大表示"},
    "dock_menu_hidetb": {"id": "Sembunyikan Taskbar Bawaan Windows", "en": "Hide Windows Taskbar", "ja": "Windows タスクバーを隠す"},
    "dock_menu_quit": {"id": "Keluar dari Geds N&D", "en": "Quit Geds N&D", "ja": "Geds N&D を終了"},

    # --- Notch Extras, Context Menu & HUDs ---
    "notch_cam_active": {"id": "Kamera sedang aktif", "en": "Camera in use", "ja": "カメラ使用中"},
    "notch_mic_active": {"id": "Mikrofon sedang aktif", "en": "Microphone in use", "ja": "マイク使用中"},
    "notch_pin_act": {"id": "Kunci Notch Terbuka (Pin)", "en": "Pin Notch Open", "ja": "ノッチを固定"},
    "notch_unpin_act": {"id": "Lepas Kunci Notch (Unpin)", "en": "Unpin Notch", "ja": "固定を解除"},
    "notch_ctx_music": {"id": "Tab Musik & Sound Mixer", "en": "Music & Sound Mixer Tab", "ja": "音楽・ミキサー タブ"},
    "notch_ctx_tray": {"id": "Tab File Shelf & Converter", "en": "File Shelf & Converter Tab", "ja": "シェルフ・変換 タブ"},
    "notch_ctx_clip": {"id": "Tab Clipboard & Snippets", "en": "Clipboard & Snippets Tab", "ja": "クリップ・スニペット タブ"},
    "notch_ctx_focus": {"id": "Tab Fokus, Pomodoro & Catatan", "en": "Focus, Pomodoro & Notes Tab", "ja": "集中・タイマー・メモ タブ"},
    "notch_ctx_util": {"id": "Tab Kalender, Kamera & Alat", "en": "Calendar, Camera & Tools Tab", "ja": "カレンダー・ツール タブ"},
    "notch_ctx_snip": {"id": "Ambil Screenshot Area ke Shelf", "en": "Capture Area to Shelf", "ja": "範囲キャプチャをシェルフへ"},
    "notch_ctx_eye": {"id": "Ambil Warna Layar (Eyedropper)", "en": "Color Eyedropper", "ja": "カラーピッカー"},
    "notch_ctx_cam": {"id": "Buka Camera Mirror", "en": "Open Camera Mirror", "ja": "カメラミラーを開く"},
    "notch_ctx_clean": {"id": "Mode Bersihkan Layar & Keyboard", "en": "Screen & Keyboard Clean Lock", "ja": "画面清掃ロック"},
    "hud_action": {"id": "Aksi", "en": "Action", "ja": "操作"},
    "hud_usb_ready": {"id": "Siap", "en": "Ready", "ja": "準備完了"},
    "hud_eject": {"id": "Eject", "en": "Eject", "ja": "取り出し"},
    "hud_usb_safe": {"id": "USB ({lt}:) Aman Dicabut", "en": "USB ({lt}:) Safe to Remove", "ja": "USB ({lt}:) 安全に取外せます"},
    "hud_usb_busy": {"id": "USB ({lt}:) Sedang Dipakai", "en": "USB ({lt}:) Currently in Use", "ja": "USB ({lt}:) 使用中です"},
    "hud_busy": {"id": "Sibuk", "en": "Busy", "ja": "使用中"},
    "hud_on": {"id": "AKTIF", "en": "ON", "ja": "オン"},
    "hud_off": {"id": "Nonaktif", "en": "Off", "ja": "オフ"},
    "hud_snap": {"id": "Window Snap", "en": "Window Snap", "ja": "ウィンドウ配置"},
    "hud_copied": {"id": "Disalin", "en": "Copied", "ja": "コピー完了"},

    # --- Control Center & Downloads Stack Extras ---
    "cc_checking": {"id": "Memeriksa...", "en": "Checking...", "ja": "確認中..."},
    "cc_bt_devices": {"id": "Perangkat", "en": "Devices", "ja": "デバイス"},
    "cc_ext_monitor": {"id": "Monitor Eksternal", "en": "External Monitor", "ja": "外部モニター"},
    "stack_missing": {"id": "Folder tidak ditemukan", "en": "Folder not found", "ja": "フォルダが見つかりません"},
    "stack_empty": {"id": "Folder Unduhan masih kosong", "en": "Downloads folder is empty", "ja": "ダウンロードフォルダは空です"},
    "stack_items": {"id": "{n} item", "en": "{n} items", "ja": "{n} 項目"},
    "stack_item_tip": {
        "id": "{name}\nSeret keluar untuk kirim, atau klik untuk membuka.",
        "en": "{name}\nDrag out to share, or click to open.",
        "ja": "{name}\nドラッグで共有、またはクリックで開きます。",
    },

    # --- Spotlight Search ---
    "spot_app": {"id": "Aplikasi", "en": "Application", "ja": "アプリ"},
    "spot_enter_open": {"id": "↵ Buka", "en": "↵ Open", "ja": "↵ 開く"},
    "spot_calc_cat": {"id": "Kalkulator Spotlight", "en": "Spotlight Calculator", "ja": "Spotlight 計算"},
    "spot_calc_desc": {
        "id": "{raw}  =  {res}\nTekan Enter untuk menyalin hasil ke clipboard",
        "en": "{raw}  =  {res}\nPress Enter to copy result to clipboard",
        "ja": "{raw}  =  {res}\nEnter で結果をクリップボードにコピー",
    },
    "spot_open_site": {"id": "Buka Situs  {raw}", "en": "Open Website  {raw}", "ja": "サイトを開く  {raw}"},
    "spot_web_cat": {"id": "Situs Web", "en": "Website", "ja": "Webサイト"},
    "spot_search_web": {"id": 'Cari di Web "{raw}"', "en": 'Search Web "{raw}"', "ja": 'Web検索 "{raw}"'},
    "spot_web_search_cat": {"id": "Pencarian Web", "en": "Web Search", "ja": "Web検索"},
    "spot_web_search_desc": {"id": "Buka hasil pencarian di browser default", "en": "Open search results in your default browser", "ja": "既定のブラウザで検索結果を開きます"},
    "spot_count": {"id": "{n} hasil ditemukan", "en": "{n} results found", "ja": "{n} 件の結果"},
    "spot_default_cat": {"id": "Aplikasi Windows", "en": "Windows Application", "ja": "Windows アプリ"},

    # --- Notch Widgets & Command Palette ---
    "ph_sn_title": {"id": "Judul snippet...", "en": "Snippet title...", "ja": "タイトル..."},
    "ph_sn_text": {"id": "Isi teks / kode / template balasan...", "en": "Text / code / quick reply template...", "ja": "本文・コード・定型文..."},
    "btn_save_short": {"id": "+ Simpan", "en": "+ Save", "ja": "+ 保存"},
    "ph_tr_query": {
        "id": "Ketik atau tempel teks / URL / kata untuk diterjemahkan atau dicari...",
        "en": "Type or paste text / URL / words to translate or search...",
        "ja": "翻訳または検索したい文字・URLを入力...",
    },
    "btn_send": {"id": "Kirim →", "en": "Go →", "ja": "検索 →"},
    "tr_hint": {
        "id": "Tip: Pilih mesin Google, Translate ID/EN, YouTube, GitHub, ChatGPT, Perplexity, StackOverflow, atau DuckDuckGo.",
        "en": "Tip: Choose Google, Translate ID/EN, YouTube, GitHub, ChatGPT, Perplexity, StackOverflow, or DuckDuckGo.",
        "ja": "ヒント: Google・翻訳・YouTube・GitHub・ChatGPT 等から検索先を選択できます。",
    },
    "ph_notes": {
        "id": "Tulis catatan cepat atau naskah untuk Teleprompter kamera...",
        "en": "Write quick notes or a script for the camera Teleprompter...",
        "ja": "メモやテレプロンプター用の台本を入力...",
    },
    "ph_reminder": {"id": "+ Tambah pengingat...", "en": "+ Add reminder...", "ja": "+ リマインダーを追加..."},
    "btn_back_tools": {"id": "← Alat", "en": "← Tools", "ja": "← ツール"},
    "term_title": {"id": "Notch Terminal (PowerShell)", "en": "Notch Terminal (PowerShell)", "ja": "ノッチ端末 (PowerShell)"},
    "ph_term_cmd": {
        "id": "Ketik perintah lalu Enter (contoh: dir, ipconfig, git status)...",
        "en": "Type a command and press Enter (e.g., dir, ipconfig, git status)...",
        "ja": "コマンドを入力して Enter (例: dir, ipconfig, git status)...",
    },
    "ai_local": {"id": "AI: Lokal", "en": "AI: Local", "ja": "AI: ローカル"},
    "cam_title": {"id": "Camera Mirror", "en": "Camera Mirror", "ja": "カメラミラー"},
    "btn_close": {"id": "Tutup", "en": "Close", "ja": "閉じる"},
    "cam_checking": {"id": "Memeriksa webcam...", "en": "Checking webcam...", "ja": "Webカメラを確認中..."},
    "cam_none": {"id": "Tidak ada webcam terdeteksi di laptop ini.", "en": "No webcam detected on this laptop.", "ja": "カメラが見つかりませんでした。"},
    "cam_busy": {
        "id": "Kamera sedang digunakan aplikasi lain atau tidak tersedia.\n({err})",
        "en": "Camera is in use by another app or unavailable.\n({err})",
        "ja": "カメラは他のアプリで使用中か利用できません。\n({err})",
    },
    "tele_play": {"id": "Putar Naskah", "en": "Play Script", "ja": "再生"},
    "tele_pause": {"id": "Jeda", "en": "Pause", "ja": "一時停止"},
    "tele_speed": {"id": "Kecepatan", "en": "Speed", "ja": "速度"},
    "tele_default": {
        "id": "Selamat pagi semuanya, hari ini kita akan membahas progres terbaru...\n(Tempel atau tulis naskah di Tab Fokus → Catatan/Skrip)",
        "en": "Good morning everyone, today we will review our latest progress...\n(Paste or write your script in the Focus → Notes/Script tab)",
        "ja": "皆さんおはようございます。本日は最新の進捗について共有します...\n（集中タブ → メモ・台本から編集できます）",
    },
    "pin_capture": {"id": "📌 Pin Capture", "en": "📌 Pinned Capture", "ja": "📌 ピン留め画像"},
    "clean_title": {"id": "Mode Pembersihan Layar & Keyboard Aktif", "en": "Screen & Keyboard Clean Lock Active", "ja": "画面・キーボード清掃ロック中"},
    "clean_sub": {
        "id": "Silakan bersihkan layar dan keyboard dengan aman.\nTahan tombol di bawah selama 1 detik (atau tahan ESC) untuk membuka kembali.",
        "en": "You can safely wipe your screen and keyboard now.\nHold the button below for 1 second (or hold ESC) to unlock.",
        "ja": "画面とキーボードを安全に清掃できます。\n下のボタンまたは ESC キーを1秒長押しで解除します。",
    },
    "clean_btn": {"id": "Tahan 1 Detik untuk Buka Kunci", "en": "Hold 1s to Unlock", "ja": "1秒長押しでロック解除"},
    "clean_unlocking": {"id": "Membuka Kunci... {pct}%", "en": "Unlocking... {pct}%", "ja": "解除中... {pct}%"},
    "pal_footer": {
        "id": "Geds N&D Universal Command Palette  •  Enter Jalankan  •  Esc Tutup",
        "en": "Geds N&D Universal Command Palette  •  Enter Run  •  Esc Close",
        "ja": "Geds N&D コマンドパレット  •  Enter 実行  •  Esc 閉じる",
    },
    "pal_calc_badge": {"id": "Kalkulator (Enter Salin)", "en": "Calculator (Enter Copy)", "ja": "電卓 (Enter コピー)"},
    "pal_open_url": {"id": "Buka URL: {url}", "en": "Open URL: {url}", "ja": "URLを開く: {url}"},
    "pal_web_badge": {"id": "Web", "en": "Web", "ja": "Web"},
    "pal_running": {"id": "Berjalan • {exe}", "en": "Running • {exe}", "ja": "実行中 • {exe}"},
    "pal_shelf": {"id": "File Shelf", "en": "File Shelf", "ja": "シェルフ"},
    "pal_downloads": {"id": "Unduhan", "en": "Downloads", "ja": "ダウンロード"},
    "pal_snippet": {"id": "Snippet (Salin)", "en": "Snippet (Copy)", "ja": "スニペット (コピー)"},
    "pal_clip": {"id": "Clipboard (Salin)", "en": "Clipboard (Copy)", "ja": "履歴 (コピー)"},
    "pal_reminder": {"id": "Pengingat", "en": "Reminder", "ja": "リマインダー"},
    "pal_google": {"id": 'Cari di Google: "{q}"', "en": 'Search Google: "{q}"', "ja": 'Google で検索: "{q}"'},
    "pal_tr_id": {"id": 'Terjemahkan ke Indonesia: "{q}"', "en": 'Translate to Indonesian: "{q}"', "ja": 'インドネシア語に翻訳: "{q}"'},
    "pal_tr_en": {"id": 'Terjemahkan ke Inggris: "{q}"', "en": 'Translate to English: "{q}"', "ja": '英語に翻訳: "{q}"'},
    "pal_tab_badge": {"id": "Notch Tab", "en": "Notch Tab", "ja": "ノッチタブ"},
    "pal_act_badge": {"id": "Aksi Notch", "en": "Notch Action", "ja": "ノッチ機能"},
    "pal_cmd_music": {"id": "Tab: Musik & Lirik", "en": "Tab: Music & Lyrics", "ja": "タブ: 音楽と歌詞"},
    "pal_cmd_mixer": {"id": "Tab: Sound Mixer Per-Aplikasi", "en": "Tab: Per-App Sound Mixer", "ja": "タブ: 音量ミキサー"},
    "pal_cmd_tray": {"id": "Tab: File & Screenshot Shelf", "en": "Tab: File & Screenshot Shelf", "ja": "タブ: ファイルシェルフ"},
    "pal_cmd_clip": {"id": "Tab: Riwayat Clipboard & Snippets", "en": "Tab: Clipboard History & Snippets", "ja": "タブ: クリップ・スニペット"},
    "pal_cmd_focus": {"id": "Tab: Fokus, Pomodoro & Catatan", "en": "Tab: Focus, Pomodoro & Notes", "ja": "タブ: 集中・タイマー・メモ"},
    "pal_cmd_util": {"id": "Tab: Kalender, Alat, Snap & AI", "en": "Tab: Calendar, Tools, Snap & AI", "ja": "タブ: カレンダー・ツール・AI"},
    "pal_cmd_cap": {"id": "Ambil Screenshot Area (Stage ke Shelf)", "en": "Capture Area Screenshot to Shelf", "ja": "範囲スクリーンショット (シェルフ保存)"},
    "pal_cmd_eye": {"id": "Pemilih Warna Layar (Color Eyedropper)", "en": "Color Eyedropper Picker", "ja": "画面カラーピッカー"},
    "pal_cmd_cam": {"id": "Buka Camera Mirror", "en": "Open Camera Mirror", "ja": "カメラミラーを開く"},
    "pal_cmd_caff": {"id": "Toggle Keep Awake (Anti-Tidur)", "en": "Toggle Keep Awake (Prevent Sleep)", "ja": "スリープ防止を切替"},
    "pal_cmd_mic": {"id": "Toggle Bisukan Mikrofon Global", "en": "Toggle Global Microphone Mute", "ja": "グローバルマイク消音を切替"},
    "pal_cmd_dnd": {"id": "Toggle Fokus DND (Jangan Ganggu)", "en": "Toggle Focus Do Not Disturb", "ja": "集中おやすみモードを切替"},
    "pal_cmd_tele": {"id": "Buka Zoom Teleprompter", "en": "Open Camera Teleprompter", "ja": "テレプロンプターを開く"},
    "pal_cmd_term": {"id": "Buka Notch Terminal (PowerShell)", "en": "Open Notch Terminal (PowerShell)", "ja": "ノッチ端末を開く (PowerShell)"},
    "pal_cmd_clean": {"id": "Mode Bersihkan Layar & Keyboard", "en": "Screen & Keyboard Clean Lock", "ja": "画面清掃ロックモード"},
    "pal_cmd_sleft": {"id": "Snap Jendela ke Kiri Layar", "en": "Snap Window to Left Half", "ja": "ウィンドウを左半分に配置"},
    "pal_cmd_sright": {"id": "Snap Jendela ke Kanan Layar", "en": "Snap Window to Right Half", "ja": "ウィンドウを右半分に配置"},
    "pal_cmd_smax": {"id": "Snap Jendela ke Penuh (Maximize)", "en": "Maximize Active Window", "ja": "ウィンドウを最大化"},
    "pal_cmd_spot": {"id": "Buka Geds Spotlight Search (Alt+Space)", "en": "Open Geds Spotlight Search (Alt+Space)", "ja": "Geds Spotlight 検索 (Alt+Space)"},
    "pal_cmd_cfg": {"id": "Buka Pengaturan Geds N&D", "en": "Open Geds N&D Settings", "ja": "Geds N&D 設定を開く"},
    "shelf_remove_tip": {"id": "Hapus dari Shelf", "en": "Remove from Shelf", "ja": "シェルフから削除"},
    "shelf_chip_tip": {
        "id": "{path}\nKlik kanan untuk Konversi / Zip / Pin Float",
        "en": "{path}\nRight-click to Convert / Zip / Pin Float",
        "ja": "{path}\n右クリックで変換・ZIP・ピン留め",
    },
    "shelf_open_file": {"id": "Buka File", "en": "Open File", "ja": "ファイルを開く"},
    "shelf_pin_float": {"id": "📌 Pin Melayang di Atas Layar", "en": "📌 Float Pinned on Screen", "ja": "📌 画面上にピン留め"},
    "shelf_convert_menu": {"id": "🖼 Konversi Gambar Offline ke...", "en": "🖼 Convert Image Offline to...", "ja": "🖼 画像をオフライン変換..."},
    "shelf_save_as": {"id": "Simpan sebagai .{ext}", "en": "Save as .{ext}", "ja": ".{ext} 形式で保存"},
    "shelf_unzip": {"id": "📦 Ekstrak Arsip (.zip) di Sini", "en": "📦 Extract Archive (.zip) Here", "ja": "📦 ZIPアーカイブをここに展開"},
    "shelf_zip": {"id": "🗜 Kompres jadi .zip", "en": "🗜 Compress to .zip", "ja": "🗜 ZIP形式に圧縮"},
    "shelf_capture_tip": {
        "id": "Ambil Screenshot & simpan otomatis ke Shelf",
        "en": "Capture Screenshot & auto-stage to Shelf",
        "ja": "スクリーンショットを撮影してシェルフに保存",
    },
    "shelf_eyedrop_tip": {
        "id": "Ambil kode warna Hex piksel mana saja di layar",
        "en": "Pick any pixel Hex color code from screen",
        "ja": "画面上の任意のピクセル色(HEX)を取得",
    },
    "wifi_disconnected": {"id": "Terputus", "en": "Disconnected", "ja": "未接続"},
    "wifi_unavailable": {"id": "Tidak Ada Wi-Fi", "en": "No Wi-Fi", "ja": "Wi-Fi なし"},
    "wifi_connected": {"id": "Tersambung", "en": "Connected", "ja": "接続済み"},
    "lyrics_unavailable": {"id": "Lirik belum tersedia", "en": "Lyrics unavailable", "ja": "歌詞が見つかりません"},
    "lyrics_searching": {"id": "Mencari lirik: {title}...", "en": "Searching lyrics: {title}...", "ja": "歌詞を検索中: {title}..."},
    "lyrics_unavailable_track": {"id": "Lirik '{title}' belum tersedia", "en": "Lyrics unavailable for '{title}'", "ja": "「{title}」の歌詞が見つかりません"},
    "btn_mute_app": {"id": "Bisukan", "en": "Mute", "ja": "ミュート"},
    "btn_muted_app": {"id": "Muted", "en": "Muted", "ja": "消音中"},
    "clip_color": {"id": "Warna {hx}", "en": "Color {hx}", "ja": "色 {hx}"},
    "clip_meta": {"id": "{ts}  •  {chars} kar / {words} kata", "en": "{ts}  •  {chars} chars / {words} words", "ja": "{ts}  •  {chars} 文字 / {words} 語"},
    "spot_running": {"id": "Sedang Berjalan • {exe}", "en": "Running Window • {exe}", "ja": "実行中 • {exe}"},
    "spot_file": {"id": "File", "en": "File", "ja": "ファイル"},
    "spot_folder": {"id": "Folder", "en": "Folder", "ja": "フォルダ"},
    "spot_uwp": {"id": "Aplikasi Microsoft Store", "en": "Microsoft Store App", "ja": "Microsoft Store アプリ"},
    "spot_run_cmd": {"id": "Jalankan Terminal: {cmd}", "en": "Run in Terminal: {cmd}", "ja": "端末で実行: {cmd}"},
    "spot_run_cmd_desc": {"id": "Eksekusi perintah di PowerShell baru", "en": "Execute command in a new PowerShell window", "ja": "新しい PowerShell ウィンドウで実行"},
    "spot_open_path": {"id": "Buka Lokasi: {path}", "en": "Open Path: {path}", "ja": "パスを開く: {path}"},
    "spot_path_desc": {"id": "Buka langsung file atau folder di komputer", "en": "Open local file or folder directly", "ja": "ローカルのファイルまたはフォルダを開く"},
    "spot_reveal_tip": {"id": "↵ Buka   •   Ctrl+↵ Lokasi Explorer   •   > Perintah Terminal", "en": "↵ Open   •   Ctrl+↵ Show in Explorer   •   > Terminal Cmd", "ja": "↵ 開く   •   Ctrl+↵ フォルダ表示   •   > 端末コマンド"},
    "set_term_theme": {"id": "Tema PowerShell & CMD", "en": "PowerShell & CMD Theme", "ja": "PowerShell・CMD テーマ"},
    "set_term_theme_sub": {
        "id": "Ubah warna, transparansi kaca, & font PowerShell/CMD Windows secara visual tanpa memengaruhi fungsi skrip/perintah.",
        "en": "Customize Windows PowerShell & CMD colors, opacity, & font visually without affecting any shell behavior.",
        "ja": "コマンド機能やスクリプトを一切変更せず、PowerShell と CMD の配色・透明度・フォントのみを変更します。",
    },
    "set_term_apply": {"id": "Terapkan", "en": "Apply Now", "ja": "今すぐ適用"},
    "set_term_applied_title": {"id": "Tema Terminal Diterapkan", "en": "Terminal Theme Applied", "ja": "端末テーマを適用しました"},
    "set_term_applied_msg": {
        "id": "Tampilan visual PowerShell & CMD telah diubah ke '{name}'.\nBuka jendela PowerShell / CMD baru untuk melihatnya (100% aman bagi perintah/skrip).",
        "en": "PowerShell & CMD visual theme updated to '{name}'.\nOpen a new PowerShell / CMD window to view it (100% safe for all scripts).",
        "ja": "PowerShell・CMD の外観を「{name}」に更新しました。\n新しい端末ウィンドウを開くと反映されます（機能への影響はありません）。",
    },
    "term_default_opt": {"id": "Bawaan Windows (Reset)", "en": "Windows Default (Reset)", "ja": "Windows 既定 (リセット)"},
    "set_use_mac_term": {"id": "Buka Geds macOS Terminal dari Dock", "en": "Use macOS Terminal App from Dock", "ja": "Dock から macOS 端末を開く"},
    "set_use_mac_term_sub": {
        "id": "Saat mengklik PowerShell/CMD di Dock, buka jendela macOS Terminal (kaca gelap + Traffic Lights + PowerShell/CMD asli).",
        "en": "Launch the rounded macOS Terminal window (Traffic Lights + ANSI colors + real PowerShell/CMD tabs) when clicking Terminal in Dock.",
        "ja": "Dock の端末アイコンから macOS 風ガラス端末（信号ボタン・ANSIカラー・実シェル）を開きます。",
    },
    "term_popout": {"id": "↗ macOS App", "en": "↗ macOS App", "ja": "↗ macOS 端末"},
    "dock_menu_mac_term": {"id": "Buka Geds macOS Terminal (PowerShell & CMD)", "en": "Open Geds macOS Terminal (PowerShell & CMD)", "ja": "Geds macOS 端末を開く (PS/CMD)"},
    "dock_menu_classic_term": {"id": "Buka PowerShell / CMD Klasik Windows", "en": "Open Classic Windows Console", "ja": "クラシック Windows コンソールを開く"},
    "mascot_orb": {"id": "Maskot: Orb", "en": "Mascot: Orb", "ja": "マスコット: オーブ"},
    "mascot_cat": {"id": "Maskot: Kucing", "en": "Mascot: Cat", "ja": "マスコット: ネコ"},
    "mascot_rocket": {"id": "Maskot: Roket", "en": "Mascot: Rocket", "ja": "マスコット: ロケット"},
    "mascot_spark": {"id": "Maskot: Bintang", "en": "Mascot: Spark", "ja": "マスコット: スター"},
    "term_ctx_paste": {"id": "Tempel (Paste)", "en": "Paste", "ja": "貼り付け"},
    "term_ctx_clear": {"id": "Bersihkan Layar", "en": "Clear Screen", "ja": "画面をクリア"},
    "term_ctx_interrupt": {"id": "Kirim Interrupt (Ctrl+C)", "en": "Send Interrupt (Ctrl+C)", "ja": "割り込みを送信 (Ctrl+C)"},
    "term_new_tab_tip": {"id": "Tab Baru (PowerShell / CMD)", "en": "New Tab (PowerShell / CMD)", "ja": "新しいタブ (PowerShell / CMD)"},
    "term_new_ps": {"id": "Tab PowerShell Baru (PS)", "en": "New PowerShell Tab (PS)", "ja": "新しい PowerShell タブ (PS)"},
    "term_new_cmd": {"id": "Tab Command Prompt Baru (CMD)", "en": "New Command Prompt Tab (CMD)", "ja": "新しいコマンド プロンプト タブ (CMD)"},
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
        loc = (locale.getlocale()[0] or "").lower()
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
