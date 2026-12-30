# -*- coding: utf-8 -*-
"""启动入口：python run.py [--port 8765]"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from server.app import main

if __name__ == "__main__":
    main()
