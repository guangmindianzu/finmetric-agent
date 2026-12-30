# -*- coding: utf-8 -*-
"""极简桌面 UI 操作：click x y / dclick x y / type text / paste text / key combo / scroll x y n
用法：python scripts/_ui.py click 865 174
"""
import sys, time, ctypes

u = ctypes.windll.user32
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP, MOUSEEVENTF_WHEEL = 0x2, 0x4, 0x800
KEYEVENTF_KEYUP = 0x2

VK = {"ctrl": 0x11, "shift": 0x10, "alt": 0x12, "enter": 0x0D, "tab": 0x09, "esc": 0x1B,
      "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "home": 0x24, "end": 0x23,
      "backspace": 0x08, "delete": 0x2E, "space": 0x20, "f5": 0x74, "f11": 0x7A, "f12": 0x7B}

def click(x, y, n=1):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.12)
    for _ in range(n):
        u.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
        time.sleep(0.05)
        u.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        time.sleep(0.12)

def key(combo):
    parts = [p.strip().lower() for p in combo.split("+")]
    codes = [VK.get(p, ord(p.upper()) if len(p) == 1 else 0) for p in parts]
    for c in codes:
        u.keybd_event(c, 0, 0, 0); time.sleep(0.03)
    for c in reversed(codes):
        u.keybd_event(c, 0, KEYEVENTF_KEYUP, 0); time.sleep(0.03)

def paste(text):
    import pyperclip
    pyperclip.copy(text)
    time.sleep(0.08)
    key("ctrl+v")
    time.sleep(0.12)

def focus_csmar():
    """把标题含 CSMAR 的 Edge 窗口恢复到前台（避免被 Trae 窗口遮挡）。"""
    found = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    u.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
    u.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    def cb(h, l):
        n = u.GetWindowTextLengthW(h)
        if n > 0:
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            if "CSMAR" in buf.value:
                found.append((h, buf.value))
        return True
    u.EnumWindows(EnumProc(cb), 0)
    for h, title in found:
        u.ShowWindow(h, 9)
        u.ShowWindow(h, 5)
        u.BringWindowToTop(h)
        u.SetForegroundWindow(h)
        time.sleep(0.5)
        return h, title
    return None, None


def main():
    if sys.argv[1] != "nofocus":
        focus_csmar()
    cmd = sys.argv[1]
    if cmd in ("click", "dclick"):
        click(sys.argv[2], sys.argv[3], 2 if cmd == "dclick" else 1)
    elif cmd == "key":
        key(sys.argv[2])
    elif cmd == "paste":
        paste(sys.argv[2])
    elif cmd == "scroll":
        x, y, n = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
        u.SetCursorPos(x, y); time.sleep(0.1)
        for _ in range(abs(n)):
            u.mouse_event(MOUSEEVENTF_WHEEL, 0, 0, 120 if n > 0 else -120, 0)
            time.sleep(0.06)
    elif cmd == "move":
        u.SetCursorPos(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == "drag":
        x1, y1, x2, y2 = map(int, sys.argv[2:6])
        u.SetCursorPos(x1, y1); time.sleep(0.1)
        u.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0); time.sleep(0.1)
        steps = 20
        for i in range(1, steps + 1):
            u.SetCursorPos(int(x1 + (x2 - x1) * i / steps), int(y1 + (y2 - y1) * i / steps))
            time.sleep(0.02)
        u.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)

if __name__ == "__main__":
    main()
