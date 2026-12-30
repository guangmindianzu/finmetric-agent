# -*- coding: utf-8 -*-
import ctypes
u = ctypes.windll.user32
HWND = 15144354
print("IsWindow", u.IsWindow(HWND), "IsIconic", u.IsIconic(HWND), "IsVisible", u.IsWindowVisible(HWND))
buf = ctypes.create_unicode_buffer(512)
u.GetWindowTextW(HWND, buf, 512)
print("title:", buf.value)
import win32gui
def cb(h, acc):
    if "Edge" in (win32gui.GetWindowText(h) or "") or "CSMAR" in (win32gui.GetWindowText(h) or ""):
        acc.append((h, win32gui.GetWindowText(h)[:50], win32gui.GetWindowRect(h), win32gui.IsIconic(h), win32gui.IsWindowVisible(h)))
win32gui.EnumWindows(cb, acc := [])
print("acc:", acc)
