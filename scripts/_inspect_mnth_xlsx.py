# -*- coding: utf-8 -*-
import os
from openpyxl import load_workbook
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
xlsx = os.path.join(ROOT, "workspace", "data", "csmar", "trd_mnth", "TRD_Mnth.xlsx")
wb = load_workbook(xlsx, read_only=True, data_only=True)
ws = wb[wb.sheetnames[0]]
for i, row in enumerate(ws.iter_rows(values_only=True)):
    if i > 8:
        break
    print(i, len(row), row[:20])
wb.close()
