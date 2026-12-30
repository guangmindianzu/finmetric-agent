# -*- coding: utf-8 -*-
"""把下载的月个股回报率 zip 复制到 workspace/data/csmar/trd_mnth 并解压体检。"""
import glob, os, shutil, zipfile
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
os.makedirs(DST, exist_ok=True)
srcs = glob.glob(r"C:\Users\Lenovo\Downloads\*月个股回报率*.zip")
print("zips:", srcs)
src = max(srcs, key=os.path.getmtime)
zp = os.path.join(DST, os.path.basename(src))
if not os.path.exists(zp):
    shutil.copy2(src, zp)
print("copied:", zp, os.path.getsize(zp))
with zipfile.ZipFile(zp) as z:
    names = z.namelist()
    print("members:", names[:10])
    z.extractall(DST)
for f in os.listdir(DST):
    p = os.path.join(DST, f)
    if os.path.isfile(p):
        print(f, os.path.getsize(p))
