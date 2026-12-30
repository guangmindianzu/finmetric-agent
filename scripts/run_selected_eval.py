# -*- coding: utf-8 -*-
"""对指定题号运行真实 Agent 并自动评分。

用法：python scripts/run_selected_eval.py A02 D01 F01
输出：eval/results/selected_results.jsonl（追加），逐题打印得分、分步得分与未通过得分点。
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from agent.config import load_config  # noqa: E402
from agent.orchestrator import RUNS_DIR, run_agent  # noqa: E402
from eval.grader import grade, load_run  # noqa: E402

OUT_DIR = os.path.join(ROOT, "eval", "results")
os.makedirs(OUT_DIR, exist_ok=True)


def main():
    ids = [x.upper() for x in sys.argv[1:]]
    if not ids:
        print("用法：python scripts/run_selected_eval.py A02 D01 F01")
        return
    qmap = {}
    for qfile in ["questions_50.jsonl", "questions_new.jsonl"]:
        p = os.path.join(ROOT, "eval", qfile)
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    qmap[r["id"]] = r
    cfg = load_config()
    out_path = os.path.join(OUT_DIR, "selected_results.jsonl")
    for qid in ids:
        if qid not in qmap:
            print("未知题号", qid)
            continue
        q = qmap[qid]
        print(f"\n========== {qid} {q['title']} ==========", flush=True)
        t0 = time.time()
        res = run_agent(q["question"], cfg=cfg)
        rid = res["run_id"]
        print(f"run_id={rid} status={res['status']} answer_len={len(res.get('answer') or '')} "
              f"duration={round(time.time()-t0,1)}s tokens={(res.get('usage') or {}).get('total_tokens')}", flush=True)
        with open(os.path.join(ROOT, q["rubric_path"]), encoding="utf-8") as fr:
            rubric = json.load(fr)
        rep = grade(rubric, load_run(os.path.join(RUNS_DIR, rid)))
        print(f"SCORE {rep['score']} / 100", flush=True)
        for d in rep["dimension_scores"]:
            print(f"  [{d['step']}] {d['name']}: {d['earned']}/{d['max']} ({d['n_pass']}/{d['n_items']})", flush=True)
        fails = [i for i in rep["items"] if i["passed"] is False]
        for it in fails:
            print(f"  FAIL [{it['id']}] {it['desc']} ({it['earned']}/{it['points']}) — {it['reason'][:160]}", flush=True)
        rf = res.get("reflection") or {}
        if rf:
            print(f"  反思({rf.get('method')}): 待改进 {len(rf.get('weaknesses', []))} 项，新增经验 {rf.get('lessons_added', 0)} 条，累计 {rf.get('lessons_total', 0)} 条", flush=True)
            for w in (rf.get("weaknesses") or [])[:4]:
                print(f"    - [{w.get('dimension')}] {str(w.get('issue'))[:150]}", flush=True)
            for l in (rf.get("lessons") or [])[:3]:
                print(f"    + 经验[{l.get('topic')}] {str(l.get('lesson'))[:140]}", flush=True)
        with open(out_path, "a", encoding="utf-8") as fo:
            fo.write(json.dumps({"id": qid, "run_id": rid, "score": rep["score"],
                                 "dimension_scores": rep["dimension_scores"],
                                 "answer": res.get("answer", ""), "grade": rep,
                                 "reflection": rf}, ensure_ascii=False) + "\n")
        print(f"完整结果：runs/{rid}/ 与 eval/results/selected_results.jsonl", flush=True)


if __name__ == "__main__":
    main()
