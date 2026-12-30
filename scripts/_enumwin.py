# -*- coding: utf-8 -*-
import ctypes
u = ctypes.windll.user32
EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
res = []
def cb(h, l):
    n = u.GetWindowTextLengthW(h)
    if n > 0:
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, buf, n + 1)
        cls = ctypes.create_unicode_buffer(128)
        u.GetClassNameW(h, cls, 128)
        if u.IsWindowVisible(h) or "Edge" in cls.value or "Chrome" in cls.value:
            res.append((h, cls.value, buf.value[:70], bool(u.IsIconic(h))))
    return True
u.EnumWindows(EnumProc(cb), 0)
for r in res:
    print(r)
