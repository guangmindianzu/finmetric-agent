# -*- coding: utf-8 -*-
"""直接按 HWND 控制窗口：focus / max / shot / title."""
import ctypes, sys, time
import pyautogui
import pygetwindow as gw

OUT = r"C:\Users\Lenovo\Documents\Trae-CN\temp_20261221_01"
u = ctypes.windll.user32
HWND = 15144354


def focus(h=HWND):
    u.keybd_event(0x12, 0, 0, 0); time.sleep(0.05); u.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.1)
    u.ShowWindow(h, 9)
    u.BringWindowToTop(h)
    u.SetForegroundWindow(h)
    u.SetActiveWindow(h)
    time.sleep(0.8)


def title(h=HWND):
    buf = ctypes.create_unicode_buffer(512)
    u.GetWindowTextW(h, buf, 512)
    return buf.value


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "title":
        print(title())
    elif cmd == "focus":
        focus(); print("focused:", title())
    elif cmd == "max":
        focus(); u.ShowWindow(HWND, 3); time.sleep(1.0); print("maxed:", title())
    elif cmd == "shot":
        name = sys.argv[2] if len(sys.argv) > 2 else "shot.png"
        focus()
        time.sleep(0.3)
        im = pyautogui.screenshot()
        im.save(OUT + "\\" + name)
        print("saved", name, im.size)
