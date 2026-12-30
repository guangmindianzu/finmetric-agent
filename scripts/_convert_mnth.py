# -*- coding: utf-8 -*-
"""流式解析 TRD_Mnth.xlsx（dimension 元数据错误，不能用 openpyxl 默认读取）为 CSV。"""
import os, csv, time, zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth")
xlsx = os.path.join(D, "TRD_Mnth.xlsx")
out = os.path.join(D, "TRD_Mnth.csv")
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
t0 = time.time()

zin = zipfile.ZipFile(xlsx)
f = zin.open("xl/worksheets/sheet1.xml")
header = None
n = 0
with open(out, "w", encoding="utf-8", newline="") as fo:
    w = csv.writer(fo)
    row = None
    for event, elem in ET.iterparse(f, events=("end",)):
        if elem.tag == NS + "row":
            vals = []
            for c in elem.findall(NS + "c"):
                t = c.get("t")
                if t == "inlineStr":
                    isn = c.find(NS + "is")
                    txt = "".join(x.text or "" for x in isn.iter(NS + "t")) if isn is not None else ""
                    vals.append(txt)
                else:
                    v = c.find(NS + "v")
                    vals.append(v.text if v is not None else "")
            elem.clear()
            if header is None:
                header = vals
                w.writerow(header)
                continue
            if n < 2:  # 跳过中文名/单位两行
                n += 1
                continue
            w.writerow(vals)
            n += 1
            if n % 200000 == 0:
                print("rows", n, round(time.time() - t0, 1), flush=True)
print("header", header)
print("data rows", n - 2, "sec", round(time.time() - t0, 1), "size", os.path.getsize(out))
