# -*- coding: utf-8 -*-
"""把日个股回报率(2009-2013) zip 归档到 workspace/data/csmar/trd_dalyr 并查看说明。"""
import glob, os, shutil, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(ROOT, "workspace", "data", "csmar", "trd_dalyr")
os.makedirs(DST, exist_ok=True)
src = max(glob.glob(r"C:\Users\Lenovo\Downloads\*日个股回报率*.zip"), key=os.path.getmtime)
zp = os.path.join(DST, os.path.basename(src))
if not os.path.exists(zp):
    shutil.copy2(src, zp)
print("zip", zp, os.path.getsize(zp))
with zipfile.ZipFile(zp) as z:
    print(z.namelist())
    for n in z.namelist():
        if n.endswith(".txt"):
            print(z.read(n).decode("utf-8", errors="ignore")[:3000])
