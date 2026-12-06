import sys, subprocess, importlib.util

REQUIRED_PACKAGES = {
    "bleak": "bleak",
    "numpy": "numpy",
    "windows_capture": "windows-capture",
    "mss": "mss",
    "pystray": "pystray",
    "PIL": "pillow",
}

missing = [pkg for mod, pkg in REQUIRED_PACKAGES.items() if importlib.util.find_spec(mod) is None]
if missing:
    print(f"Установка библиотек (Installing dependencies): {', '.join(missing)}...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
    print("Готово! Запуск пульта (Done! Starting console)...\n")

import os, json, time, math, ctypes, asyncio, threading, winreg
from datetime import datetime
from collections import deque
import numpy as np
from bleak import BleakScanner, BleakClient

try:
    from windows_capture import WindowsCapture, Frame, InternalCaptureControl
    HAS_WGC = True
except ImportError:
    HAS_WGC = False

try:
    import mss
except ImportError:
    mss = None

try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")
LOG_FILE = os.path.join(BASE_DIR, "rgb_log.txt")
AUTOSTART_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
AUTOSTART_APP_NAME = "ZenggeRGBRemote"

SUPPORTED_PREFIXES = ("lednet", "zengge", "triones", "elk-bledom", "magic")

PRESETS = {
    "1": ("Белый (White)", 255, 255, 255),
    "2": ("Теплый (Warm White)", 255, 160, 60),
    "3": ("Красный (Red)", 255, 0, 0),
    "4": ("Зеленый (Green)", 0, 255, 0),
    "5": ("Синий (Blue)", 0, 0, 255),
    "6": ("Фиолетовый (Purple)", 180, 0, 255),
    "7": ("Голубой (Cyan)", 0, 200, 255),
    "8": ("Розовый (Pink)", 255, 20, 147),
    "0": ("Выключить (Turn Off)", 0, 0, 0),
}

device_name = ""
device_address = ""
fx_thread = None
fx_stop = threading.Event()
status_mode = "Ожидание (Idle)"
status_color = "—"
brightness = 1.0
last_static_rgb = None
last_static_name = ""
logs = deque(maxlen=100)
log_lock = threading.Lock()

latest_wgc_rgb = None
wgc_lock = threading.Lock()
tray_icon = None
_ctrl_handler_ref = None
console_open = True
console_wake_event = threading.Event()

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


last_state = {"mode": None, "cname": "", "c1": None, "c2": None}
was_minimized = False


def load_config():
    global device_name, device_address, brightness, last_state, was_minimized
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                device_name = data.get("device_name", "")
                device_address = data.get("device_address", "")
                brightness = float(data.get("brightness", 1.0))
                last_state = data.get("last_state", {"mode": None, "cname": "", "c1": None, "c2": None})
                was_minimized = bool(data.get("was_minimized", False))
        except Exception:
            pass


def save_config():
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "device_name": device_name,
                    "device_address": device_address,
                    "brightness": brightness,
                    "last_state": last_state,
                    "was_minimized": was_minimized,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )
    except Exception:
        pass


def is_autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, AUTOSTART_APP_NAME)
            return True
    except FileNotFoundError:
        return False
    except Exception:
        return False


def toggle_autostart():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
            if is_autostart_enabled():
                winreg.DeleteValue(key, AUTOSTART_APP_NAME)
                add_log("Автозапуск отключен (Autostart disabled).")
            else:
                python_exe = sys.executable.replace("python.exe", "pythonw.exe")
                if not os.path.exists(python_exe):
                    python_exe = sys.executable
                script_path = os.path.abspath(__file__)
                cmd = f'"{python_exe}" "{script_path}" --minimized'
                winreg.SetValueEx(key, AUTOSTART_APP_NAME, 0, winreg.REG_SZ, cmd)
                add_log("Автозапуск включен (Autostart enabled).")
    except Exception as e:
        add_log(f"Ошибка автозапуска (Autostart error): {e}")
def get_fullscreen_window_title():
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd or hwnd in (user32.GetShellWindow(), user32.GetDesktopWindow()):
            return None
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        if (rect.right - rect.left) >= sw and (rect.bottom - rect.top) >= sh:
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value.strip()
                if title and title not in ("Program Manager", "Windows Input Experience"):
                    return title
    except Exception:
        pass
    return None


def set_low_priority():
    try:
        kernel32.SetPriorityClass(kernel32.GetCurrentProcess(), 0x00004000)
    except Exception:
        pass


def close_console_window():
    global console_open, was_minimized
    was_minimized = True
    save_config()

    if not HAS_TRAY:
        return
    if console_open:
        console_open = False
        console_wake_event.clear()
        try:
            if sys.stdout:
                sys.stdout.flush()
            if sys.stderr:
                sys.stderr.flush()
        except Exception:
            pass
        hwnd = kernel32.GetConsoleWindow()
        fg = user32.GetForegroundWindow()
        kernel32.FreeConsole()
        if hwnd:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)
        if fg and fg != hwnd:
            user32.PostMessageW(fg, 0x0010, 0, 0)


def open_console_window():
    global console_open, was_minimized
    was_minimized = False
    save_config()
    if console_open:
        hwnd = kernel32.GetConsoleWindow()
        if hwnd:
            user32.ShowWindow(hwnd, 5)
            user32.SetForegroundWindow(hwnd)
        return

    if kernel32.AllocConsole():
        kernel32.SetConsoleCP(65001)
        kernel32.SetConsoleOutputCP(65001)
        sys.stdin = open("CONIN$", "r", encoding="utf-8", errors="replace")
        sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        os.system("title Zengge RGB Remote")
        console_open = True
        register_console_ctrl_handler()
        console_wake_event.set()


def make_tray_image():
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((1, 1, 14, 14), fill=(20, 20, 35, 255), outline=(0, 210, 255, 255), width=2)
    d.ellipse((5, 5, 10, 10), fill=(255, 45, 145, 255))
    return img


def register_console_ctrl_handler():
    global _ctrl_handler_ref
    HandlerRoutine = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_ulong)

    def _console_ctrl_handler(ctrl_type):
        if ctrl_type == 2:
            close_console_window()
            return True
        return False

    _ctrl_handler_ref = HandlerRoutine(_console_ctrl_handler)
    kernel32.SetConsoleCtrlHandler(_ctrl_handler_ref, True)


def setup_tray_and_close_hook():
    global tray_icon
    if not HAS_TRAY:
        return

    def on_show(icon, item):
        open_console_window()

    def on_exit(icon, item):
        stop_fx()
        icon.stop()
        os._exit(0)

    menu_tray = pystray.Menu(
        pystray.MenuItem("Открыть пульт (Open Console)", on_show, default=True),
        pystray.MenuItem("Выход (Exit)", on_exit),
    )
    tray_icon = pystray.Icon("zengge_rgb", make_tray_image(), "Zengge RGB Remote", menu_tray)
    threading.Thread(target=tray_icon.run, daemon=True).start()
    register_console_ctrl_handler()


def add_log(msg):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    with log_lock:
        logs.append(line)
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass


def show_logs():
    while console_open:
        os.system("cls")
        print("=== ЛОГИ ПУЛЬТА ZENGGE (LOGS) ===")
        with log_lock:
            for e in (list(logs)[-25:] or ["  Записей пока нет (No logs yet)."]):
                print(" ", e)
        try:
            cmd = input("\n[R] Обновить (Refresh)  [C] Очистить (Clear)  [Enter] Назад (Back): ").strip().lower()
        except EOFError:
            break
        if cmd == "r":
            continue
        if cmd == "c":
            with log_lock:
                logs.clear()
                open(LOG_FILE, "w").close()
            add_log("Логи очищены (Logs cleared).")
        else:
            break
async def scan_and_select_device():
    global device_name, device_address
    os.system("cls")
    print("=== ПОИСК КОНТРОЛЛЕРОВ ZENGGE (SCANNING BLE DEVICES) ===")
    print("Сканирование 5 секунд... (Scanning for 5 seconds...)\n")
    devices = await BleakScanner.discover(timeout=5.0)

    zengge_list = []
    other_list = []
    for d in devices:
        name = (d.name or "").strip()
        if not name:
            continue
        if name.lower().startswith(SUPPORTED_PREFIXES):
            zengge_list.append(d)
        else:
            other_list.append(d)

    found = zengge_list + other_list
    if not found:
        print("Устройства не найдены (No BLE devices found).")
        try:
            input("\nНажмите Enter (Press Enter)...")
        except EOFError:
            pass
        return

    for idx, d in enumerate(found, 1):
        tag = "[Zengge/LEDnet]" if d in zengge_list else "[Other BLE]"
        print(f"  [{idx}] {d.name}  ({d.address})  {tag}")

    try:
        choice = input("\nВыберите номер (Select number) [Enter - отмена / cancel]: ").strip()
    except EOFError:
        return
    if choice.isdigit() and 1 <= int(choice) <= len(found):
        selected = found[int(choice) - 1]
        device_name = selected.name
        device_address = selected.address
        save_config()
        add_log(f"Выбран контроллер (Selected): {device_name} [{device_address}]")


async def find_target_device():
    if device_address:
        dev = await BleakScanner.find_device_by_address(device_address, timeout=5.0)
        if dev:
            return dev
    if device_name:
        dev = await BleakScanner.find_device_by_name(device_name, timeout=5.0)
        if dev:
            return dev
    devices = await BleakScanner.discover(timeout=5.0)
    for d in devices:
        if (d.name or "").lower().startswith(SUPPORTED_PREFIXES):
            return d
    return None


def stop_fx():
    global fx_thread, status_mode
    if fx_thread and fx_thread.is_alive():
        fx_stop.set()
        fx_thread.join(timeout=2.0)
        add_log("Фоновый режим остановлен (Background mode stopped).")
    fx_stop.clear()
    fx_thread = None
    if "Анимация" in status_mode or "Экран" in status_mode:
        status_mode = "Остановлено (Stopped)"


def pick_color(title="Выберите цвет цифрой (Select color):", allow_off=True):
    print(f"\n{title}")
    for k, v in PRESETS.items():
        if k == "0" and not allow_off:
            continue
        print(f"  [{k}] {v[0]}")
    print("  [9] Свой цвет (Custom RGB: R G B)")
    try:
        c = input("\nНомер (Number): ").strip()
    except EOFError:
        return None
    if c in PRESETS and (c != "0" or allow_off):
        return PRESETS[c][0], PRESETS[c][1:]
    if c == "9":
        try:
            r, g, b = map(int, input("R G B (0-255): ").split())
            rgb = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
            return f"Custom RGB {rgb}", rgb
        except Exception:
            return "Белый (White)", (255, 255, 255)
    return None


def build_packets(r, g, b):
    r = max(0, min(255, int(r * brightness)))
    g = max(0, min(255, int(g * brightness)))
    b = max(0, min(255, int(b * brightness)))
    p1 = bytearray([0x00, 0x01, 0x80, 0x00, 0x00, 0x09, 0x0A, 0x0B, 0x31, r, g, b, 0x00, 0x00, 0xF0, 0x0F])
    p1.append(sum(p1[8:]) & 0xFF)
    p2 = bytearray([0x31, r, g, b, 0x00, 0x00, 0xF0, 0x0F])
    p2.append(sum(p2) & 0xFF)
    return p1, p2


def hsv(h):
    i = math.floor(h * 6)
    f = h * 6 - i
    q, t = 1 - f, f
    r, g, b = [(1, t, 0), (q, 1, 0), (0, 1, t), (0, q, 1), (t, 0, 1), (1, 0, q)][i % 6]
    return int(r * 255), int(g * 255), int(b * 255)


def calc_fast_bgra_arr(arr_bgra):
    h, w, _ = arr_bgra.shape
    step_y, step_x = max(1, h // 10), max(1, w // 10)
    small = arr_bgra[::step_y, ::step_x, 2::-1].reshape(-1, 3).astype(np.float32)
    mx = small.max(axis=1)
    mask = mx >= 25.0
    if not np.any(mask):
        return 40, 40, 50
    valid, mx = small[mask], mx[mask]
    mn = valid.min(axis=1)
    sat = (mx - mn) / 255.0
    weights = 0.2 + (sat ** 1.5) * 3.0
    w_sum = weights.sum()
    if w_sum == 0:
        return 40, 40, 50
    avg = (valid * weights[:, None]).sum(axis=0) / w_sum
    peak = avg.max()
    if peak > 0:
        avg = np.clip(avg * (255.0 / peak), 0, 255)
    return int(avg[0]), int(avg[1]), int(avg[2])
def run_wgc_session(win_title, stop_ev):
    cap = (
        WindowsCapture(cursor_capture=False, draw_border=False, window_name=win_title)
        if win_title
        else WindowsCapture(cursor_capture=False, draw_border=False, monitor_index=1)
    )
    last_t = 0.0

    @cap.event
    def on_frame_arrived(frame: Frame, capture_control: InternalCaptureControl):
        global latest_wgc_rgb
        nonlocal last_t
        if fx_stop.is_set() or stop_ev.is_set():
            capture_control.stop()
            return
        now = time.monotonic()
        if now - last_t < 0.075:
            return
        last_t = now
        rgb = calc_fast_bgra_arr(frame.frame_buffer)
        with wgc_lock:
            latest_wgc_rgb = rgb

    @cap.event
    def on_closed():
        pass

    cap.start()


def start_wgc_manager():
    if not HAS_WGC:
        return

    def _manager():
        current_target, stop_ev, sess_thread = "__INIT__", threading.Event(), None
        while not fx_stop.is_set():
            target = get_fullscreen_window_title()
            if target != current_target:
                if sess_thread and sess_thread.is_alive():
                    stop_ev.set()
                    sess_thread.join(timeout=1.0)
                stop_ev.clear()
                current_target = target

                def _worker(t_name):
                    try:
                        add_log(f"Захват окна (Window Capture): {t_name}" if t_name else "Захват монитора (Display Capture)")
                        run_wgc_session(t_name, stop_ev)
                    except Exception:
                        if t_name and not fx_stop.is_set() and not stop_ev.is_set():
                            try:
                                run_wgc_session(None, stop_ev)
                            except Exception:
                                pass

                sess_thread = threading.Thread(target=_worker, args=(target,), daemon=True)
                sess_thread.start()
            time.sleep(0.5)
        stop_ev.set()

    threading.Thread(target=_manager, daemon=True).start()


async def fx_worker(mode, c1, c2):
    global status_color, latest_wgc_rgb
    add_log(f"Поиск контроллера (Searching controller for {mode})...")
    dev = await find_target_device()
    if not dev:
        add_log("ОШИБКА: Контроллер не найден (Controller not found).")
        return
    sct = None
    if mode == "screen":
        if HAS_WGC:
            with wgc_lock:
                latest_wgc_rgb = None
            start_wgc_manager()
        elif mss:
            sct = mss.mss()
        else:
            add_log("ОШИБКА: Не установлены модули захвата (Capture modules missing).")
            return
    try:
        async with BleakClient(dev) as cl:
            chars = [
                c.uuid
                for s in cl.services
                for c in s.characteristics
                if "write" in c.properties or "write-without-response" in c.properties
            ]
            add_log(f"Подключено (Connected): {dev.name} [{dev.address}]")
            step, smooth_r, smooth_g, smooth_b, last_sent = 0, 120.0, 120.0, 120.0, None
            while not fx_stop.is_set():
                if mode == "screen":
                    if HAS_WGC:
                        with wgc_lock:
                            rgb = latest_wgc_rgb
                        if rgb is None:
                            await asyncio.sleep(0.05)
                            continue
                        tr, tg, tb = rgb
                    else:
                        try:
                            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
                            raw = sct.grab(mon)
                            arr = np.frombuffer(raw.bgra, dtype=np.uint8).reshape(raw.height, raw.width, 4)
                            tr, tg, tb = calc_fast_bgra_arr(arr)
                        except Exception:
                            try:
                                sct.close()
                            except Exception:
                                pass
                            await asyncio.sleep(0.25)
                            sct = mss.mss()
                            continue
                    smooth_r += (tr - smooth_r) * 0.4
                    smooth_g += (tg - smooth_g) * 0.4
                    smooth_b += (tb - smooth_b) * 0.4
                    r, g, b = int(smooth_r), int(smooth_g), int(smooth_b)
                    status_color = f"Live RGB({r}, {g}, {b})"
                    delay = 0.085
                elif mode == "rainbow":
                    if c2:
                        t = (math.sin(step * 0.1) + 1) / 2
                        r = int(c1[0] * (1 - t) + c2[0] * t)
                        g = int(c1[1] * (1 - t) + c2[1] * t)
                        b = int(c1[2] * (1 - t) + c2[2] * t)
                    else:
                        r, g, b = hsv((step % 100) / 100.0)
                    delay = 0.15
                elif mode == "breath":
                    f = (math.sin(step * 0.15) + 1) / 2
                    r, g, b = int(c1[0] * f), int(c1[1] * f), int(c1[2] * f)
                    delay = 0.12
                else:
                    r, g, b = c1 if step % 2 == 0 else (0, 0, 0)
                    delay = 0.25
                if (r, g, b) != last_sent:
                    p1, p2 = build_packets(r, g, b)
                    for u in chars:
                        try:
                            await cl.write_gatt_char(u, p1, response=False)
                            await cl.write_gatt_char(u, p2, response=False)
                        except Exception:
                            pass
                    last_sent = (r, g, b)
                step += 1
                await asyncio.sleep(delay)
    except Exception as e:
        add_log(f"Сбой BLE (BLE Error): {e}")
    finally:
        if sct:
            try:
                sct.close()
            except Exception:
                pass


def start_fx(mode, title, desc, c1=(255, 0, 0), c2=None):
    global fx_thread, status_mode, status_color, last_static_rgb
    stop_fx()
    last_static_rgb = None
    status_mode = title if mode == "screen" else f"Анимация (Effect): {title}"
    status_color = desc
    last_state.update({"mode": mode, "cname": title, "c1": list(c1) if c1 else None, "c2": list(c2) if c2 else None})
    save_config()

    add_log(f"Старт (Start): {title} ({desc})")
    fx_thread = threading.Thread(target=lambda: asyncio.run(fx_worker(mode, c1, c2)), daemon=True)
    fx_thread.start()


async def send_static(cname, r, g, b):
    global status_mode, status_color, last_static_rgb, last_static_name
    stop_fx()
    last_static_rgb, last_static_name = (r, g, b), cname
    status_mode, status_color = "Статичный цвет (Static Color)", cname
    last_state.update({"mode": "static", "cname": cname, "c1": [r, g, b], "c2": None})
    save_config()

    dev = await find_target_device()
    if not dev:
        add_log("ОШИБКА: Контроллер не найден (Controller not found).")
        return
    p1, p2 = build_packets(r, g, b)
    async with BleakClient(dev) as cl:
        for s in cl.services:
            for c in s.characteristics:
                if "write" in c.properties or "write-without-response" in c.properties:
                    try:
                        await cl.write_gatt_char(c.uuid, p1, response=False)
                        await cl.write_gatt_char(c.uuid, p2, response=False)
                    except Exception:
                        pass
    add_log(f"Цвет применён (Color applied): {cname}")


def menu():
    global brightness, console_open
    load_config()
    set_low_priority()
    setup_tray_and_close_hook()
    add_log("Пульт запущен (Console started).")
    m_type = last_state.get("mode")
    c1 = tuple(last_state["c1"]) if last_state.get("c1") else None
    c2 = tuple(last_state["c2"]) if last_state.get("c2") else None
    cname = last_state.get("cname", "")

    if m_type == "static" and c1:
        threading.Thread(target=lambda: asyncio.run(send_static(cname, *c1)), daemon=True).start()
    elif m_type == "screen":
        start_fx("screen", "Экран 10x10 (Screen Sync)", "Захват (Capturing)...")
    elif m_type == "rainbow":
        start_fx("rainbow", cname or "Радуга (Rainbow)", cname if c2 else "Все цвета (All colors)", c1 or (255, 0, 0), c2)
    elif m_type in ("breath", "strobe") and c1:
        start_fx(m_type, cname, cname, c1)

    if was_minimized and HAS_TRAY and console_open and "--minimized" not in sys.argv:
        threading.Timer(15.0, lambda: close_console_window() if console_open else None).start()

    if "--minimized" in sys.argv and HAS_TRAY:
        if not kernel32.GetConsoleWindow():
            console_open = False
        else:
            close_console_window()

    while True:
        if not console_open:
            console_wake_event.wait(timeout=0.5)
            continue

        try:
            os.system("cls")
            dev_label = f"{device_name} [{device_address}]" if device_name else "Автопоиск (Auto-detect Zengge/LEDnet)"
            autostart_label = "Вкл (On)" if is_autostart_enabled() else "Выкл (Off)"
            print("==========================================================")
            print("   ПУЛЬТ ПОДСВЕТКИ ZENGGE BLE (ZENGGE LED PC CONTROLLER)  ")
            print("==========================================================")
            print(f"  Контроллер (Device)  : {dev_label}")
            print(f"  Режим (Mode)         : {status_mode}")
            print(f"  Цвет (Color)         : {status_color}")
            print(f"  Яркость (Brightness) : {int(brightness * 100)}%")
            print(f"  Автозапуск (Autostart): {autostart_label}")
            print("----------------------------------------------------------")
            print("  [1] Статичный цвет (Static Color)")
            print("  [2] Радуга / Перелив 2 цветов (Rainbow / 2-Color Fade)")
            print("  [3] Дыхание (Breathing)")
            print("  [4] Стробоскоп (Strobe)")
            print("  [5] Экран 10x10 (Screen Sync / Ambilight)")
            print("  [B] Изменить яркость 10-100% (Set Brightness)")
            print("  [D] Найти / сменить контроллер (Scan & Select Device)")
            print("  [A] Автозапуск с Windows вкл/выкл (Toggle Autostart)")
            print("  [0] Выключить ленту (Turn Off)")
            print("  [S] Остановить анимацию / экран (Stop Effect)")
            print("  [H] Свернуть в трей (Minimize to Tray)")
            print("  [L] Логи (View Logs)")
            print("  [Q] Выход (Exit)")
            m = input("\nВыбор (Choice): ").strip().lower()
            if m == "q":
                stop_fx()
                if tray_icon:
                    tray_icon.stop()
                break
            if m == "d":
                stop_fx()
                asyncio.run(scan_and_select_device())
                continue
            if m == "a":
                toggle_autostart()
                continue
            if m == "h":
                close_console_window()
                continue
            if m == "s":
                stop_fx()
                continue
            if m == "l":
                show_logs()
                continue
            if m == "b":
                try:
                    val = int(input("\nЯркость 10-100% (Brightness 10-100): ").strip())
                    brightness = max(0.1, min(1.0, val / 100.0))
                    if last_static_rgb:
                        asyncio.run(send_static(last_static_name, *last_static_rgb))
                except Exception:
                    pass
                continue
            if m == "0":
                asyncio.run(send_static("Выключено (Off)", 0, 0, 0))
                continue
            if m == "1":
                res = pick_color()
                if res:
                    asyncio.run(send_static(res[0], *res[1]))
            elif m == "2":
                sub = input("\n[1] 7-цветная радуга (7-Color Rainbow)  [2] Перелив 2 цветов (2-Color Fade): ").strip()
                if sub == "2":
                    r1 = pick_color("Первый цвет (First color):", False)
                    r2 = pick_color("Второй цвет (Second color):", False)
                    if r1 and r2:
                        start_fx("rainbow", "Перелив 2 цветов (2-Color Fade)", f"{r1[0]} <-> {r2[0]}", r1[1], r2[1])
                else:
                    start_fx("rainbow", "7-цветная радуга (7-Color Rainbow)", "Все цвета (All colors)")
            elif m in ("3", "4"):
                res = pick_color("Цвет эффекта (Effect color):", False)
                if res:
                    title = "Дыхание (Breathing)" if m == "3" else "Стробоскоп (Strobe)"
                    start_fx("breath" if m == "3" else "strobe", title, res[0], res[1])
            elif m == "5":
                start_fx("screen", "Экран 10x10 (Screen Sync)", "Захват (Capturing)...")
        except EOFError:
            time.sleep(0.1)
        except KeyboardInterrupt:
            stop_fx()
            time.sleep(0.3)


if __name__ == "__main__":
    menu()
