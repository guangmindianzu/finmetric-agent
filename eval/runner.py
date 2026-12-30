# -*- coding: utf-8 -*-
"""批量评测运行器（为后续 100 题评测准备）。

输入 questions.jsonl，每行：
{"id": "DID-001", "question": "...", "rubric": "eval/rubrics/DID-001.json"}
输出 out_dir/results.jsonl（每题一行：运行 id、得分、逐项评分与链条摘要），以及完整运行记录（runs/ 目录）。

用法：
  python -m eval.runner --questions eval/questions.jsonl --out eval/results
  python -m eval.runner --questions eval/questions.jsonl --provider mock --limit 6
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.config import load_config  # noqa: E402
from agent.orchestrator import RUNS_DIR, run_agent  # noqa: E402
from eval.grader import format_report, grade, load_run  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="批量运行题目并评分")
    ap.add_argument("--questions", required=True, help="题目 JSONL 文件")
    ap.add_argument("--out", default=os.path.join(ROOT, "eval", "results"), help="结果输出目录")
    ap.add_argument("--provider", default="", help="覆盖配置中的 provider（如 mock/deepseek）")
    ap.add_argument("--model", default="", help="覆盖配置中的 model")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--dir", default="", help="工作目录（默认使用配置 workspace）")
    args = ap.parse_args()

    cfg = load_config()
    if args.provider:
        cfg["provider"] = args.provider
        if args.provider == "mock":
            cfg["model"] = args.model or "mock-demo"
    if args.model and args.provider != "mock":
        cfg["model"] = args.model

    rows = []
    with open(args.questions, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    if args.limit:
        rows = rows[:args.limit]
    os.makedirs(args.out, exist_ok=True)
    out_path = os.path.join(args.out, "results.jsonl")
    t0 = time.time()
    with open(out_path, "w", encoding="utf-8") as fo:
        for i, row in enumerate(rows, start=1):
            qid = row.get("id") or f"Q{i:03d}"
            question = row["question"]
            print(f"[{i}/{len(rows)}] {qid}: {question[:60]}")
            res = run_agent(question, workspace=args.dir or None, cfg=cfg, max_steps=row.get("max_steps"))
            rep = None
            rubric_path = row.get("rubric")
            if rubric_path:
                if not os.path.isabs(rubric_path):
                    rubric_path = os.path.join(ROOT, rubric_path)
                if os.path.exists(rubric_path):
                    with open(rubric_path, encoding="utf-8") as fr:
                        rubric = json.load(fr)
                    run = load_run(os.path.join(RUNS_DIR, res["run_id"]))
                    rep = grade(rubric, run)
                    with open(os.path.join(RUNS_DIR, res["run_id"], "grade.json"), "w", encoding="utf-8") as fg:
                        json.dump(rep, fg, ensure_ascii=False, indent=2)
                    print("   " + format_report(rep).replace("\n", "\n   "))
                else:
                    print(f"   评分细则不存在：{rubric_path}")
            record = {"id": qid, "question": question, "run_id": res["run_id"], "status": res["status"],
                      "grade": rep, "answer_preview": (res.get("answer") or "")[:300]}
            fo.write(json.dumps(record, ensure_ascii=False) + "\n")
            fo.flush()
    print(f"\n完成 {len(rows)} 题，用时 {time.time() - t0:.1f}s，结果：{out_path}")


if __name__ == "__main__":
    main()
