# -*- coding: utf-8 -*-
"""用 Win32 SendInput(UNICODE) 逐字符输入任意文本（绕过输入法）。

用法：python _uni_type.py "文本"
"""
import sys, time, ctypes
from ctypes import wintypes

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


def send_unicode(ch):
    code = ord(ch)
    for flags in (0x0004, 0x0004 | 0x0002):
        inp = INPUT(type=1, u=_INPUTunion(ki=KEYBDINPUT(0, code, flags, 0, 0)))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.01)


def type_text(text, enter=False):
    for ch in text:
        send_unicode(ch)
    if enter:
        time.sleep(0.3)
        import pyautogui
        pyautogui.press("enter")


if __name__ == "__main__":
    type_text(sys.argv[1], enter=("--enter" in sys.argv))
    print("typed", len(sys.argv[1]))
