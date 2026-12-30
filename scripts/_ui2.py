# -*- coding: utf-8 -*-
"""CSMAR UI 控制助手（pyautogui + pyperclip）。
用法：
  python _ui2.py restore
  python _ui2.py maximize
  python _ui2.py click X Y [double]
  python _ui2.py paste 文本
  python _ui2.py hotkey ctrl+a
  python _ui2.py shot [name]
  python _ui2.py crop x y w h [name]   # 物理像素裁剪
  python _ui2.py scroll X Y N
"""
import sys, time, os
import pyautogui, pyperclip, pygetwindow as gw
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.15
OUT = r"C:\Users\Lenovo\Documents\Trae-CN\temp_20261221_01"


def csmar():
    ws = [w for w in gw.getAllWindows() if w._hWnd == 15144354]
    if not ws:
        ws = [w for w in gw.getAllWindows() if "CSMAR" in (w.title or "")]
    if not ws:
        raise SystemExit("CSMAR window not found")
    return ws[0]


def focus():
    import ctypes
    u = ctypes.windll.user32
    w = csmar()
    h = w._hWnd
    if u.GetForegroundWindow() == h:
        return w
    if w.isMinimized:
        u.ShowWindow(h, 9)
        time.sleep(0.4)
    # 模拟一次 Alt 键解锁前台窗口限制
    u.keybd_event(0x12, 0, 0, 0); time.sleep(0.05); u.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.1)
    u.BringWindowToTop(h)
    u.SetForegroundWindow(h)
    u.SetActiveWindow(h)
    time.sleep(0.6)
    return w


def main():
    cmd = sys.argv[1]
    if cmd in ("restore", "focus"):
        w = focus(); print("focused", w.left, w.top, w.width, w.height)
    elif cmd == "maximize":
        import ctypes
        w = focus(); ctypes.windll.user32.ShowWindow(w._hWnd, 3); time.sleep(1.0); print("maximized", w.isMaximized)
    elif cmd == "click":
        focus()
        x, y = int(sys.argv[2]), int(sys.argv[3])
        if len(sys.argv) > 4 and sys.argv[4] == "double":
            pyautogui.doubleClick(x, y)
        else:
            pyautogui.click(x, y)
        time.sleep(0.5)
    elif cmd == "paste":
        focus()
        pyperclip.copy(sys.argv[2])
        time.sleep(0.1)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
    elif cmd == "setfield":
        focus()
        x, y, val = int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
        pyautogui.click(x, y); time.sleep(0.35)
        pyautogui.hotkey("ctrl", "a"); time.sleep(0.15)
        pyperclip.copy(val); time.sleep(0.1)
        pyautogui.hotkey("ctrl", "v"); time.sleep(0.35)
        pyautogui.press("tab"); time.sleep(0.2)
    elif cmd == "hotkey":
        focus()
        keys = [k.strip() for k in sys.argv[2].split("+")]
        pyautogui.hotkey(*keys)
        time.sleep(0.4)
    elif cmd == "type":
        focus()
        pyautogui.write(sys.argv[2], interval=0.03)
        time.sleep(0.3)
    elif cmd == "shot":
        focus()
        im = pyautogui.screenshot()
        name = sys.argv[2] if len(sys.argv) > 2 else "_screen.png"
        im.save(os.path.join(OUT, name))
        print("shot", im.size, name)
    elif cmd == "crop":
        focus()
        x, y, w, h = map(int, sys.argv[2:6])
        name = sys.argv[6] if len(sys.argv) > 6 else "_crop.png"
        im = pyautogui.screenshot().crop((x, y, x + w, y + h))
        im.save(os.path.join(OUT, name))
        print("crop", im.size, name)
    elif cmd == "scroll":
        focus()
        x, y, n = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
        pyautogui.moveTo(x, y)
        pyautogui.scroll(n)
        time.sleep(0.5)
    else:
        print("unknown", cmd)


if __name__ == "__main__":
    main()
