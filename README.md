# Zengge-RGB-PC-Controller
Console RGB controller for Zengge / LEDnetWF Bluetooth LED strips on **Windows & Linux** with screen sync (Ambilight) and system tray support.

## ⚡ Performance Benchmark (Intel Celeron N5105 / Windows 11 / Linux)

Tested during real-time **Screen Sync (Ambilight)** at 1080p 60Hz:

| Controller / App | RAM Usage | CPU Load | Startup Time | Setup Complexity |
| :--- | :---: | :---: | :---: | :---: |
| 🟢 **Zengge-RGB-PC-Controller** *(This Repo)* | **`~45 MB`** | **`0–3%`** | **`< 1 sec`** | **1 Python script** |
| 🟡 **Prismatik (Lightpack)** *(USB/Wi-Fi only)* | `~90 MB` | `3–6%` | `~2 sec` | Installer + no BLE |
| 🟡 **Hyperion.NG** + Python BLE Bridge | `~220 MB` | `5–10%` | `~4 sec` | Server + Web UI + Script |
| 🔴 **SignalRGB** *(No Zengge BLE support)* | `~850 MB` | `12–25%` | `~8 sec` | Heavy Electron App |
| 🔴 **Home Assistant (`uniled` / `lednetwf`)** | `~1.1 GB` | `8–15%` | `~30 sec` | Docker / VM + Add-ons |

> 💡 **Why so fast?** Uses native **Windows Graphics Capture (WGC)** on Windows and **`mss` / Spectacle / `grim`** on Linux with low process priority (`IDLE` / `nice`) — zero browser engine overhead, zero FPS drops in games.

## 🧩 Feature Comparison

| Feature | 🟢 **Zengge-RGB-PC-Controller** *(This Repo)* | **uniled / lednetwf_ble** *(Home Assistant)* | **Hyperion.NG** *(+ BLE Bridge)* | **Prismatik** *(Lightpack)* | **SignalRGB** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Direct Zengge / LEDnetWF BLE** | ✅ | ✅ | ❌ *(Bridge required)* | ❌ | ❌ |
| **Linux Support** | ✅ *(Native Python / KDE / X11 & Wayland)* | ⚠️ *(Requires Docker / VM)* | ✅ *(Daemon + Web UI)* | ⚠️ *(Abandoned / Old builds)* | ❌ *(Windows & macOS only)* |
| **Real-Time Screen Sync (Ambilight)** | ✅ *(WGC / MSS / Wayland)* | ❌ | ✅ | ✅ | ✅ |
| **Native System Tray** | ✅ *(beta)* | ❌ *(Web UI only)* | ❌ *(Web UI only)* | ✅ | ✅ |
| **Auto Fullscreen Game / Window Detection** | ✅ *(WGC + MSS fallback)* | ❌ | ⚠️ *(Manual setup)* | ✅ | ✅ |
| **Built-in Dynamic Effects** *(Rainbow, Strobe, Breath)* | ✅ | ⚠️ *(Basic)* | ✅ | ⚠️ *(Basic)* | ✅ |
| **Auto-Reconnect & Power Sync (Sleep / Shutdown)** | ✅ *(beta)* | ✅ | ⚠️ *(Depends on bridge)* | ⚠️ | ✅ |
| **1-Click OS Autostart** | ✅ *(Registry / `.desktop`)* | ❌ *(Requires Server/VM)* | ⚠️ *(Service)* | ✅ | ✅ |
| **Zero External Servers / Docker** | ✅ | ❌ | ❌ | ✅ | ✅ |
| **100% Free & Open Source** | ✅ *(MIT)* | ✅ | ✅ | ✅ | ❌ *(Freemium / Paid)* |

> 💡 **Linux Display Server Note (X11 vs Wayland):**
> * **X11 (Recommended for Gaming & Ambilight):** Uses ultra-fast direct screen capture via `mss` (`12+ FPS`, minimal CPU overhead).
> * **Wayland (KDE Plasma / wlroots):** Automatically falls back to `spectacle` or `grim` to capture active windows without root/portal popups (`~3–5 FPS`, great for desktop and media).

## 📋 Requirements
* **OS:** Windows 10 / 11 or Linux *(Arch / CachyOS / Ubuntu / KDE Plasma)*
* **Hardware:** Built-in **Bluetooth** or a USB Bluetooth adapter
* **Software:** [Python 3.10+](https://python.org) *(⚠️ On Windows, make sure to check **"Add Python to PATH"** during installation)*
* **Linux System Packages (Arch / CachyOS):**
  ```bash
  sudo pacman -S --needed bluez bluez-utils python-pip python-gobject libayatana-appindicator && sudo systemctl enable --now bluetooth
  ```

### 📸 Screenshots
<img width="830" height="593" alt="изображение" src="https://github.com/user-attachments/assets/93b2bc77-696e-4424-873a-58c75d84d29e" />
<img width="74" height="82" alt="изображение" src="https://github.com/user-attachments/assets/2a610ac6-06e9-4707-872c-a348036b850d" />
<img width="658" height="583" alt="изображение" src="https://github.com/user-attachments/assets/a455477f-8d12-4f5d-848a-64459f0faf14" />
<img width="958" height="617" alt="image" src="https://github.com/user-attachments/assets/e9960297-2e1b-44dc-a19c-47d204597990" />

