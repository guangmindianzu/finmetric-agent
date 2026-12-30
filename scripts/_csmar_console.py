# -*- coding: utf-8 -*-
"""把一行 JS 粘贴到 Edge DevTools 控制台执行。

用法：python _csmar_console.py "<js>" [x y]
默认点击控制台提示符位置 (1755, 1495)。
"""
import sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ui2 import focus, OUT
import pyautogui, pyperclip

pyautogui.FAILSAFE = False
js = sys.argv[1]
if js.startswith("@"):
    with open(js[1:], encoding="utf-8") as f:
        js = f.read().strip().replace("\r", "").replace("\n", " ")
x, y = (int(sys.argv[2]), int(sys.argv[3])) if len(sys.argv) > 3 else (1755, 1495)
focus()
pyautogui.click(x, y)
pyautogui.press("shift")
time.sleep(0.3)
pyautogui.hotkey("ctrl", "a")
pyautogui.press("backspace")
time.sleep(0.15)
pyperclip.copy(js)
time.sleep(0.15)
pyautogui.hotkey("ctrl", "v")
time.sleep(0.5)
pyautogui.press("enter")
time.sleep(1.8)
pyautogui.screenshot().save(os.path.join(OUT, "csmar_console_run.png"))
print("ran:", js)
