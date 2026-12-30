# -*- coding: utf-8 -*-
import glob, os, zipfile, time
import xml.etree.ElementTree as ET
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, "workspace", "data", "csmar", "trd_dalyr")
zp = glob.glob(os.path.join(D, "*.zip"))[0]
with zipfile.ZipFile(zp) as z:
    for n in ["TRD_Dalyr.xlsx", "TRD_Dalyr1.xlsx", "TRD_Dalyr2.xlsx"]:
        if not os.path.exists(os.path.join(D, n)):
            z.extract(n, D)
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
for fn in ["TRD_Dalyr.xlsx", "TRD_Dalyr1.xlsx", "TRD_Dalyr2.xlsx"]:
    t0 = time.time()
    xf = zipfile.ZipFile(os.path.join(D, fn)).open("xl/worksheets/sheet1.xml")
    n = 0
    for event, elem in ET.iterparse(xf, events=("end",)):
        if elem.tag == NS + "row":
            vals = []
            for c in elem.findall(NS + "c"):
                if c.get("t") == "inlineStr":
                    isn = c.find(NS + "is")
                    vals.append("".join(x.text or "" for x in isn.iter(NS + "t")) if isn is not None else "")
                else:
                    v = c.find(NS + "v")
                    vals.append(v.text if v is not None else "")
            print(fn, "row", n, vals[:26], flush=True)
            elem.clear()
            n += 1
            if n >= 4:
                break
    print(fn, "header sec", round(time.time() - t0, 1))
