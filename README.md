# Zengge-RGB-PC-Controller
Console RGB controller for Zengge / LEDnetWF Bluetooth LED strips on Windows with screen sync (Ambilight) and system tray support.

## ⚡ Performance Benchmark (Intel Celeron N5105 / Windows 11)

Tested during real-time **Screen Sync (Ambilight)** at 1080p 60Hz:

| Controller / App | RAM Usage | CPU Load | Startup Time | Setup Complexity |
| :--- | :---: | :---: | :---: | :---: |
| 🟢 **Zengge-RGB-PC-Controller** *(This Repo)* | **`~45 MB`** | **`0–3%`** | **`< 1 sec`** | **1 Python script** |
| 🟡 **Prismatik (Lightpack)** *(USB/Wi-Fi only)* | `~90 MB` | `3–6%` | `~2 sec` | Installer + no BLE |
| 🟡 **Hyperion.NG** + Python BLE Bridge | `~220 MB` | `5–10%` | `~4 sec` | Server + Web UI + Script |
| 🔴 **SignalRGB** *(No Zengge BLE support)* | `~850 MB` | `12–25%` | `~8 sec` | Heavy Electron App |
| 🔴 **Home Assistant (`uniled` / `lednetwf`)** | `~1.1 GB` | `8–15%` | `~30 sec` | Docker / VM + Add-ons |

> 💡 **Why so fast?** Uses native **Windows Graphics Capture (WGC)** with `IDLE` process priority — zero browser engine overhead, zero FPS drops in games.

## 🧩 Feature Comparison

| Feature | 🟢 **Zengge-RGB-PC-Controller** *(This Repo)* | **uniled / lednetwf_ble** *(Home Assistant)* | **Hyperion.NG** *(+ BLE Bridge)* | **Prismatik** *(Lightpack)* | **SignalRGB** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Direct Zengge / LEDnetWF BLE** | ✅ | ✅ | ❌ *(Bridge required)* | ❌ | ❌ |
| **Real-Time Screen Sync (Ambilight)** | ✅ *(Windows WGC)* | ❌ | ✅ | ✅ | ✅ |
| **Native Windows System Tray** | ✅ | ❌ *(Web UI only)* | ❌ *(Web UI only)* | ✅ | ✅ |
| **Global Power Hotkey (`=`)** | ✅ | ❌ | ❌ | ⚠️ *(Limited)* | ✅ |
| **Built-in Dynamic Effects** *(Rainbow, Police, Candle)* | ✅ | ⚠️ *(Basic)* | ✅ | ⚠️ *(Basic)* | ✅ |
| **Auto-Reconnect on Sleep / Disconnect** | ✅ | ✅ | ⚠️ *(Depends on bridge)* | ⚠️ | ✅ |
| **1-Click Windows Autostart** | ⏳🛠️ *(In Progress)* | ❌ *(Requires Server/VM)* | ⚠️ *(Service)* | ✅ | ✅ |
| **Zero External Servers / Docker** | ✅ | ❌ | ❌ | ✅ | ✅ |
| **100% Free & Open Source** | ✅ *(MIT)* | ✅ | ✅ | ✅ | ❌ *(Freemium / Paid)* |

## 🚀 Quick Start / Installation

### 📋 Requirements
* **OS:** Windows 10 / 11
* **Hardware:** Built-in **Bluetooth** or a USB Bluetooth adapter
* **Software:** [Python 3.10+](https://python.org) *(⚠️ Make sure to check **"Add Python to PATH"** during installation)*

### 🛠️ Setup & Run
1. **Download Python** from the official website and install it.
2. **Download or clone this repository:**
   ```bash
   git clone https://github.com
   cd Zengge-RGB-PC-Controller
   ```
3. **Install required libraries:**
   ```bash
   pip install bleak pystray pillow keyboard windows-capture numpy
   ```
4. **Turn on Bluetooth** on your PC and run the script:
   ```bash
   python zengge_rgb.py
   ```

