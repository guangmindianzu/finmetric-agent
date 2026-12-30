# -*- coding: utf-8 -*-
"""生成最优版 50 题自测打分报告（10 分制折算）。

用法：python scripts/report_best50.py --tag baseline [--out ...md]
"""
import argparse
import json
import os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B50 = os.path.join(ROOT, "eval", "best50")
MOD_NAMES = {"A": "描述统计与数据工程", "B": "合并与应计", "C": "面板模型", "D": "DID与事件研究",
             "E": "IV/PSM/RDD", "F": "时间序列", "G": "N题库补位", "H": "Q题库能力谱系", "I": "收尾补强"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    qs = {}
    for line in open(os.path.join(B50, "questions.jsonl"), encoding="utf-8"):
        line = line.strip()
        if line:
            r = json.loads(line)
            qs[r["id"]] = r
    res = {}
    rp = os.path.join(B50, "results", args.tag, "results.jsonl")
    for line in open(rp, encoding="utf-8"):
        line = line.strip()
        if line:
            r = json.loads(line)
            res[r["id"]] = r

    rows = []
    for qid in sorted(qs):
        q = qs[qid]
        r = res.get(qid)
        if r is None:
            rows.append({"id": qid, "module": q["module"], "title": q["title"], "score10": None,
                         "status": q["status"], "failed": [], "run_id": "", "dur": None, "note": q.get("note", "")})
            continue
        scale = r.get("scale") or 100
        s = r.get("score")
        score10 = None if s is None else round(float(s) / float(scale) * 10.0, 2)
        failed = []
        for it in (r.get("grade") or {}).get("items", []):
            if it.get("passed") is False:
                failed.append((it["id"], it["desc"], it["points"], it["reason"]))
        rows.append({"id": qid, "module": q["module"], "title": q["title"], "score10": score10,
                     "status": r.get("status"), "failed": failed, "run_id": r.get("run_id"),
                     "dur": r.get("duration_ms"), "vr": r.get("verification"),
                     "note": q.get("note", "")})

    scored = [x for x in rows if x["score10"] is not None]
    total = round(sum(x["score10"] for x in scored), 2)
    avg = round(total / len(scored), 2) if scored else 0
    by_mod = defaultdict(list)
    for x in scored:
        by_mod[x["module"]].append(x["score10"])

    lines = ["# 最优版 50 题 · 自测打分报告", "",
             f"- 批次：`{args.tag}`",
             f"- 已实跑并评分：**{len(scored)} / {len(rows)}**（另 {len(rows) - len(scored)} 题未跑"
             + ("：" + "、".join(x["id"] for x in rows if x["score10"] is None) if len(scored) < len(rows) else "") + "）",
             f"- 总分：**{total} / {10 * len(scored)}**（10 分制），平均 **{avg} / 10**", "",
             "## 分模块成绩", "",
             "| 模块 | 名称 | 已评题数 | 平均分(/10) | 得分明细 |", "|---|---|---|---|---|"]
    for m in "ABCDEFGHI":
        vals = by_mod.get(m, [])
        if not vals:
            continue
        lines.append(f"| {m} | {MOD_NAMES[m]} | {len(vals)} | {sum(vals)/len(vals):.2f} | "
                     + " ".join(str(v) for v in vals) + " |")
    lines += ["", "## 逐题成绩（10 分制）", "",
              "| 题号 | 标题 | 得分/10 | 运行 | 主要失分项 |", "|---|---|---|---|---|"]
    for x in rows:
        if x["score10"] is None:
            lines.append(f"| {x['id']} | {x['title']} | —（{x['status']}） | — | {x.get('note','')} |")
        else:
            fl = "；".join(f"{i} {d[:26]}（-{p}）" for i, d, p, _ in x["failed"][:2]) or "无"
            lines.append(f"| {x['id']} | {x['title']} | **{x['score10']}** | `{x['run_id']}` | {fl} |")
    lines += ["", "## 失分项汇总", ""]
    agg = defaultdict(lambda: [0, 0.0])
    for x in scored:
        for i, d, p, _ in x["failed"]:
            agg[(i, d)][0] += 1
            agg[(i, d)][1] += float(p)
    for (i, d), (n, pts) in sorted(agg.items(), key=lambda kv: (-kv[1][1], -kv[1][0]))[:40]:
        lines.append(f"- **{i}** {d} — {n} 次，累计失 {pts:.1f} 分")
    out = args.out or os.path.join(B50, "results", args.tag, "report.md")
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("saved", out)
    print(f"total {total}/{10*len(scored)} avg {avg}")
    for m in "ABCDEFGHI":
        vals = by_mod.get(m, [])
        if vals:
            print(f"  {m}: n={len(vals)} avg={sum(vals)/len(vals):.2f} {vals}")


if __name__ == "__main__":
    main()
