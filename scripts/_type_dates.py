# -*- coding: utf-8 -*-
import sys, time
import pyautogui
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.2
sx, sy, start, ex, ey, end = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
for x, y, v in [(sx, sy, start), (ex, ey, end)]:
    pyautogui.click(x, y)
    time.sleep(0.5)
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.2)
    pyautogui.write(v, interval=0.05)
    time.sleep(0.5)
    pyautogui.press("enter")
    time.sleep(0.8)
print("typed", start, end)
