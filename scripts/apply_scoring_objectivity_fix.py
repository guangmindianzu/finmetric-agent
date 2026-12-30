# -*- coding: utf-8 -*-
"""评分标准客观化（第 3 项）：关键词检查 scope 统一改为 answer、去掉纯泛化短词。

对应 eval/grader.py v3 的三项客观化改造之一：
1) 数值项要求“工具算到 + 答案写出”（在 grader.py 内实现）；
2) 内容分 / 过程分拆开（在 grader.py 内实现）；
3) 关键词项 scope 从 answer_assumptions/all 改为 answer，并移除纯泛化短词（本脚本改 rubric JSON）。

覆盖方向：50 题题库实际引用的三处 rubric 目录（eval/rubrics、eval/best50/rubrics、eval/rubrics_new）。
说明：只删除“不能 / 报告 / 结果 / 影响”这类纯填充词，保留 聚类/稳健/检验/回归/系数/样本/显著/假设
等领域词（它们本身就是评分要点，例如“聚类稳健标准误”）。个别题目补充等价表述同义词。
可重复执行（幂等）：始终以 eval/_rubrics_backup_pre_objectivity/ 中的原始 rubric 为输入。
"""
import json
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKUP_ROOT = os.path.join(ROOT, "eval", "_rubrics_backup_pre_objectivity")
DIRS = [
    ("rubrics", os.path.join(ROOT, "eval", "rubrics"), BACKUP_ROOT),
    ("best50_rubrics", os.path.join(ROOT, "eval", "best50", "rubrics"), os.path.join(BACKUP_ROOT, "best50_rubrics")),
    ("rubrics_new", os.path.join(ROOT, "eval", "rubrics_new"), os.path.join(BACKUP_ROOT, "rubrics_new")),
]

# 纯泛化填充词：几乎在任何表述里都会出现，不能证明真正回答了评分点
GENERIC = {"不能", "报告", "结果", "影响"}

# 等价表述同义词补充（原关键词过窄，但答案是同一含义的规范说法）
EXTRA_SYNONYMS = {
    "C08.json": {
        "S7.1": ["不是一致估计", "都有偏误", "上下界", "都不是一致"],
    },
    "N03.json": {
        "S6.1": ["不插值", "不填补", "不按 0", "不按0", "不参与分箱"],
    },
}

for _key, src_dir, bak_dir in DIRS:
    os.makedirs(bak_dir, exist_ok=True)
    for fn in sorted(os.listdir(src_dir)):
        if fn.endswith(".json") and not os.path.exists(os.path.join(bak_dir, fn)):
            shutil.copy2(os.path.join(src_dir, fn), os.path.join(bak_dir, fn))

for key, src_dir, bak_dir in DIRS:
    n_files = n_scope = n_drop = n_items = n_syn = 0
    emptied = []
    for fn in sorted(os.listdir(bak_dir)):
        if not fn.endswith(".json"):
            continue
        rb = json.load(open(os.path.join(bak_dir, fn), encoding="utf-8"))
        for it in rb.get("items", []):
            chk = it.get("check") or {}
            if chk.get("type") not in ("keyword_any", "keyword_all"):
                continue
            n_items += 1
            if chk.get("scope", "answer") != "answer":
                chk["scope"] = "answer"
                n_scope += 1
            kws = [str(k) for k in chk.get("keywords", [])]
            kept = [k for k in kws if k not in GENERIC]
            if not kept:
                emptied.append((fn, it.get("id"), kws))
                kept = kws
            n_drop += len(kws) - len(kept)
            for extra in EXTRA_SYNONYMS.get(fn, {}).get(str(it.get("id")), []):
                if extra not in kept:
                    kept.append(extra)
                    n_syn += 1
            chk["keywords"] = kept
        json.dump(rb, open(os.path.join(src_dir, fn), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        n_files += 1
    print(f"[{key}] rubrics={n_files} keyword_items={n_items} scope->answer={n_scope} dropped={n_drop} added_synonyms={n_syn} emptied={emptied}")
