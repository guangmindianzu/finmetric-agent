# -*- coding: utf-8 -*-
"""CSMAR 字段批量添加助手：搜索关键字并点击左列第一条结果。

用法：
  python _csmar_add.py shot 名称.png
  python _csmar_add.py add 关键字1 关键字2 ...
  python _csmar_add.py addrow 关键字 行号(1起)  # 指定点第几条结果
  python _csmar_add.py search 关键字            # 只搜索并截图
"""
import sys, time, os
import pyautogui, pyperclip
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _ui2 import focus, OUT

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.12

SEARCH_BOX = (1175, 275)
SEARCH_BTN = (1440, 275)
ROW1_Y = 400
ROW_H = 56
ROW_X = 1100


def search(kw):
    pyautogui.click(*SEARCH_BOX); time.sleep(0.25)
    pyautogui.hotkey("ctrl", "a"); time.sleep(0.12)
    pyperclip.copy(kw); time.sleep(0.08)
    pyautogui.hotkey("ctrl", "v"); time.sleep(0.25)
    pyautogui.click(*SEARCH_BTN); time.sleep(1.8)


def shot(name):
    im = pyautogui.screenshot()
    im.save(os.path.join(OUT, name))
    print("shot", name)


def main():
    focus()
    cmd = sys.argv[1]
    if cmd == "shot":
        shot(sys.argv[2])
    elif cmd == "search":
        search(sys.argv[2]); shot("csmar_last.png"); print("searched", sys.argv[2])
    elif cmd == "add":
        for kw in sys.argv[2:]:
            search(kw)
            pyautogui.click(ROW_X, ROW1_Y); time.sleep(0.9)
            print("added", kw)
        shot("csmar_added.png")
    elif cmd == "addrow":
        kw, row = sys.argv[2], int(sys.argv[3])
        search(kw)
        pyautogui.click(ROW_X, ROW1_Y + (row - 1) * ROW_H); time.sleep(0.9)
        print("added", kw, "row", row)
        shot("csmar_added.png")


if __name__ == "__main__":
    main()
