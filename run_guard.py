# -*- coding: utf-8 -*-
"""守护模式启动入口：pythonw run_guard.py [--port 8765]（服务异常退出会被自动拉起）。"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from server.guard import main

if __name__ == "__main__":
    main()
