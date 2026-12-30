# -*- coding: utf-8 -*-
"""查找 Edge 窗口并可聚焦/按键/截图。用法：
  python _edge.py list
  python _edge.py focus [hwnd]
  python _edge.py hotkey ctrl+shift+t [hwnd]
  python _edge.py shot name.png [hwnd]
"""
import ctypes, sys, time
import pyautogui
import pygetwindow as gw
import pyperclip

OUT = r"C:\Users\Lenovo\Documents\Trae-CN\temp_20261221_01"
u = ctypes.windll.user32
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.15


def edge_windows():
    out = []
    for w in gw.getAllWindows():
        t = w.title or ""
        if "Edge" in t or "CSMAR" in t or "统一身份认证" in t or "首页 和另外" in t:
            out.append(w)
    return out


def focus(hwnd=None):
    ws = [w for w in gw.getAllWindows() if w._hWnd == hwnd] if hwnd else edge_windows()
    if not ws:
        ws = edge_windows()
    if not ws:
        raise SystemExit("no edge window")
    w = ws[0]
    h = w._hWnd
    u.keybd_event(0x12, 0, 0, 0); time.sleep(0.05); u.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.1)
    if u.IsIconic(h):
        u.ShowWindow(h, 9); time.sleep(0.5)
    u.BringWindowToTop(h)
    u.SetForegroundWindow(h)
    u.SetActiveWindow(h)
    time.sleep(0.7)
    return w


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "list":
        for w in gw.getAllWindows():
            if (w.title or "").strip():
                print(w._hWnd, w.title[:70], w.left, w.top, w.width, w.height, w.isMaximized, w.isMinimized)
    elif cmd == "focus":
        h = int(sys.argv[2]) if len(sys.argv) > 2 else None
        w = focus(h); print("focused", w._hWnd, w.title, w.left, w.top, w.width, w.height)
    elif cmd == "hotkey":
        h = int(sys.argv[3]) if len(sys.argv) > 3 else None
        focus(h)
        pyautogui.hotkey(*sys.argv[2].split("+")); print("hotkey", sys.argv[2])
    elif cmd == "shot":
        h = int(sys.argv[3]) if len(sys.argv) > 3 else None
        focus(h); time.sleep(0.3)
        im = pyautogui.screenshot(); im.save(OUT + "\\" + sys.argv[2]); print("saved", sys.argv[2], im.size)
