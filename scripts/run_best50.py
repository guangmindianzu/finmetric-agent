# -*- coding: utf-8 -*-
"""最优版 50 题批量实跑 + 自测打分（并发版）。

用法：
  python scripts/run_best50.py --workers 4 --tag baseline
  python scripts/run_best50.py --workers 2 --tag rerun --ids G03,H02,I01
"""
import argparse
import json
import os
import shutil
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.config import load_config  # noqa: E402
from agent.orchestrator import RUNS_DIR, run_agent  # noqa: E402
from eval.grader import format_report, grade, load_run  # noqa: E402

B50 = os.path.join(ROOT, "eval", "best50")
_PRINT_LOCK = threading.Lock()


def log(msg):
    with _PRINT_LOCK:
        print(msg, flush=True)


def _link_tree(src, dst):
    """把 src 目录树以硬链接方式复制到 dst（同卷瞬时、省空间；新建文件只落在 dst）。"""
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        d = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(d, exist_ok=True)
        for f in files:
            sp, dp = os.path.join(root, f), os.path.join(d, f)
            try:
                os.link(sp, dp)
            except Exception:
                try:
                    shutil.copy2(sp, dp)
                except Exception:
                    pass


def prepare_ws(qid):
    """每道题一个隔离工作区：data/demo/sample_data 硬链接自共享工作区，derived 为空。
    避免不同题之间通过 derived/ 或 runs/ 产物互相泄露/干扰。"""
    ws = os.path.join(B50, "ws", qid)
    if os.path.isdir(ws):
        shutil.rmtree(ws, ignore_errors=True)
    os.makedirs(ws, exist_ok=True)
    src = os.path.join(ROOT, "workspace")
    for sub in ("data", "demo", "sample_data"):
        s = os.path.join(src, sub)
        if os.path.isdir(s):
            _link_tree(s, os.path.join(ws, sub))
    os.makedirs(os.path.join(ws, "derived"), exist_ok=True)
    return ws


def build_index():
    recs = {}
    for line in open(os.path.join(B50, "questions.jsonl"), encoding="utf-8"):
        line = line.strip()
        if line:
            r = json.loads(line)
            recs[r["id"]] = r
    return recs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tag", default="baseline")
    ap.add_argument("--ids", default="", help="逗号分隔的题号子集；空=全部 ready 题")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--shared-ws", action="store_true", help="使用共享 workspace（关闭隔离，默认隔离）")
    args = ap.parse_args()

    os.environ.setdefault("FM_DISABLE_REFLECTION", "1")
    cfg = load_config()
    idx = build_index()
    rows = [json.loads(l) for l in open(os.path.join(B50, "run_questions.jsonl"), encoding="utf-8") if l.strip()]
    if args.ids:
        wanted = [x.strip() for x in args.ids.split(",") if x.strip()]
        rows = [r for r in rows if r["id"] in wanted]
    if args.limit:
        rows = rows[:args.limit]

    out_dir = os.path.join(B50, "results", args.tag)
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "results.jsonl")
    done = set()
    if args.resume and os.path.exists(out_path):
        for line in open(out_path, encoding="utf-8"):
            line = line.strip()
            if line:
                try:
                    done.add(json.loads(line)["id"])
                except Exception:
                    pass
    rows = [r for r in rows if r["id"] not in done]
    log(f"[best50] tag={args.tag} workers={args.workers} todo={len(rows)} (skip completed {len(done)})")

    write_lock = threading.Lock()
    t0 = time.time()

    def one(row, k, total):
        qid = row["id"]
        question = row["question"]
        rubric_path = os.path.join(ROOT, row["rubric"])
        ts = time.time()
        ws = None if args.shared_ws else prepare_ws(qid)
        res = run_agent(question, workspace=ws, cfg=cfg, max_steps=(args.max_steps or None))
        rid = res.get("run_id")
        rec = idx.get(qid, {})
        score = None
        rep_brief = None
        try:
            rubric = json.load(open(rubric_path, encoding="utf-8"))
            run = load_run(os.path.join(RUNS_DIR, rid))
            rep = grade(rubric, run)
            with open(os.path.join(RUNS_DIR, rid, "grade.json"), "w", encoding="utf-8") as fg:
                json.dump(rep, fg, ensure_ascii=False, indent=2)
            with open(os.path.join(RUNS_DIR, rid, "grade.md"), "w", encoding="utf-8") as fm:
                fm.write(format_report(rep) + "\n")
            score = rep.get("score")
            rep_brief = {
                "score": rep.get("score"), "auto_score": rep.get("auto_score"),
                "auto_max": rep.get("auto_max"), "max_score": rep.get("max_score"),
                "content_score": rep.get("content_score"), "process_score": rep.get("process_score"),
                "total_score": rep.get("total_score"), "process_weight": rep.get("process_weight"),
                "fully_correct": rep.get("fully_correct"),
                "feedback_summary": rep.get("feedback_summary"),
                "deductions": rep.get("deductions", [])[:10],
                "improvements": rep.get("improvements", [])[:10],
                "benchmark_feedback": rep.get("benchmark_feedback", {}),
                "items": [{"id": it["id"], "desc": it["desc"], "kind": it.get("kind"), "points": it["points"],
                           "earned": it["earned"], "passed": it["passed"],
                           "reason": (it.get("reason") or "")[:220]} for it in rep.get("items", [])],
            }
        except Exception as e:  # noqa: BLE001
            rep_brief = {"error": f"{type(e).__name__}: {e}"}
        dur = res.get("duration_ms") or int((time.time() - ts) * 1000)
        out_row = {
            "id": qid, "title": rec.get("title"), "module": rec.get("module"),
            "run_id": rid, "status": res.get("status"),
            "score": score, "scale": rec.get("scale", 100),
            "grade": rep_brief,
            "verification": (res.get("verification") or {}).get("score"),
            "vr_status": (res.get("verification") or {}).get("status"),
            "duration_ms": dur, "cost": res.get("cost_estimate"),
            "tokens": (res.get("usage") or {}).get("total_tokens"),
            "answer_preview": (res.get("answer") or "")[:260],
        }
        with write_lock:
            with open(out_path, "a", encoding="utf-8") as fo:
                fo.write(json.dumps(out_row, ensure_ascii=False) + "\n")
        log(f"[{k}/{total}] {qid} {res.get('status')} score={score} dur={dur/1000:.0f}s rid={rid}")
        return out_row

    results = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(one, r, i + 1, len(rows)) for i, r in enumerate(rows)]
        for fut in as_completed(futs):
            try:
                results.append(fut.result())
            except Exception as e:  # noqa: BLE001
                log(f"[best50] task exception: {type(e).__name__}: {e}")

    log(f"[best50] finished {len(results)} in {time.time()-t0:.0f}s -> {out_path}")


if __name__ == "__main__":
    main()
