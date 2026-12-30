# -*- coding: utf-8 -*-
"""分层记忆：任务状态（计划/事实/假设/中间产物/数据字典）+ 领域知识卡 + 落盘快照。

对应老师说的「记忆」：不只是最近 20 条消息，而是可跨步骤复用、可审计的任务状态。
"""
import json
import os

from .utils import now_iso, to_jsonable, truncate


class RunMemory:
    def __init__(self, run_id, question, workspace):
        self.run_id = run_id
        self.question = question
        self.workspace = workspace
        self.created_at = now_iso()
        self.plan = []                # [{id, step, tool, status: pending|done|dropped, evidence}]
        self.assumptions = []         # [str]
        self.limitations = []         # [str]
        self.facts = []               # [{name, value, unit, source_step, note}]
        self.datasets = {}            # path -> {shape, columns:{name:{dtype,missing_rate}}, source, updated_at}
        self.intermediates = {}       # key -> {value, step, ts}
        self.knowledge_loaded = []    # topics
        self.open_issues = []         # [str]
        self.tool_log = []            # [{step, tool, ok, summary, warnings}]
        self.verifications = []       # [verification report]
        self.started_steps = []

    # ---------------- 写入 ----------------
    def set_plan(self, plan):
        norm = []
        old = {p.get("id"): p for p in self.plan}
        if isinstance(plan, list):
            for i, item in enumerate(plan, start=1):
                if isinstance(item, str):
                    item = {"step": item}
                if not isinstance(item, dict):
                    continue
                pid = item.get("id", i)
                try:
                    pid = int(pid)
                except Exception:
                    pid = i
                entry = {
                    "id": pid,
                    "step": str(item.get("step") or item.get("description") or item.get("title") or "").strip(),
                    "tool": item.get("tool") or "",
                    "status": item.get("status") if item.get("status") in ("pending", "done", "dropped") else "pending",
                    "evidence": item.get("evidence") or "",
                }
                prev = old.get(pid)
                if prev and prev.get("status") == "done" and entry["status"] == "pending":
                    entry["status"] = "done"
                    entry["evidence"] = prev.get("evidence", "")
                    if not entry["step"]:
                        entry["step"] = prev.get("step", "")
                if entry["step"]:
                    norm.append(entry)
        if norm:
            self.plan = norm

    def mark_plan_step(self, step_id, status="done", evidence="", note=""):
        for p in self.plan:
            if p["id"] == step_id:
                p["status"] = status
                if evidence:
                    p["evidence"] = truncate(str(evidence), 300)
                if note:
                    p["note"] = note
                return True
        return False

    def add_plan_step(self, step, tool="", status="pending"):
        pid = max([p["id"] for p in self.plan] or [0]) + 1
        self.plan.append({"id": pid, "step": str(step), "tool": tool or "", "status": status, "evidence": ""})
        return pid

    def set_assumptions(self, items):
        if isinstance(items, str):
            items = [items]
        if isinstance(items, list):
            cleaned = [str(x).strip() for x in items if str(x).strip()]
            if cleaned:
                self.assumptions = cleaned

    def set_limitations(self, items):
        if isinstance(items, str):
            items = [items]
        if isinstance(items, list):
            cleaned = [str(x).strip() for x in items if str(x).strip()]
            if cleaned:
                self.limitations = cleaned

    def add_assumption(self, text):
        text = str(text).strip()
        if text and text not in self.assumptions:
            self.assumptions.append(text)

    def add_fact(self, name, value, unit="", source_step=None, note=""):
        self.facts.append(to_jsonable({"name": str(name), "value": value, "unit": unit or "",
                                       "source_step": source_step, "note": note or ""}))

    def note_dataset(self, path, df, source="tool"):
        try:
            cols = {}
            for c in df.columns:
                s = df[c]
                cols[str(c)] = {
                    "dtype": str(s.dtype),
                    "missing": int(s.isna().sum()),
                    "missing_rate": round(float(s.isna().mean()), 4) if len(df) else 0.0,
                    "nunique": int(s.nunique(dropna=True)),
                }
            self.datasets[path] = {
                "shape": [int(df.shape[0]), int(df.shape[1])],
                "columns": cols, "source": source, "updated_at": now_iso(),
            }
        except Exception:
            pass

    def note_intermediate(self, key, value, step=None):
        self.intermediates[key] = {"value": to_jsonable(value), "step": step, "ts": now_iso()}

    def note_knowledge(self, topic):
        if topic and topic not in self.knowledge_loaded:
            self.knowledge_loaded.append(topic)

    def add_issue(self, text):
        text = str(text).strip()
        if text and text not in self.open_issues:
            self.open_issues.append(text)

    def note_tool(self, step, tool, ok, summary, warnings=None):
        self.tool_log.append({"step": step, "tool": tool, "ok": bool(ok),
                              "summary": truncate(summary or "", 400),
                              "warnings": list(warnings or [])[:6]})

    def note_verification(self, report):
        self.verifications.append(report)

    # ---------------- 导出 ----------------
    def snapshot(self):
        return to_jsonable({
            "run_id": self.run_id, "question": self.question, "workspace": self.workspace,
            "created_at": self.created_at, "updated_at": now_iso(),
            "plan": self.plan, "assumptions": self.assumptions, "limitations": self.limitations,
            "facts": self.facts, "datasets": self.datasets, "intermediates": self.intermediates,
            "knowledge_loaded": self.knowledge_loaded, "open_issues": self.open_issues,
            "tool_log": self.tool_log, "verifications": self.verifications,
        })

    def save(self, run_dir):
        path = os.path.join(run_dir, "memory.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.snapshot(), f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def compact(self, max_chars=3200):
        """给模型看的紧凑记忆快照（跨步骤状态，而不是原始消息堆叠）。"""
        lines = []
        if self.plan:
            lines.append("【计划】")
            mark = {"pending": "○", "done": "●", "dropped": "×"}
            for p in self.plan:
                extra = f"（工具:{p['tool']}）" if p.get("tool") else ""
                ev = f" → {truncate(p.get('evidence',''), 80)}" if p.get("evidence") else ""
                lines.append(f"{mark.get(p['status'],'○')} {p['id']}. {p['step']}{extra}{ev}")
        if self.tool_log:
            lines.append("【已执行工具（最近，勿重复调用）】")
            for t in self.tool_log[-10:]:
                mark = "✓" if t.get("ok") else "✕"
                lines.append(f"{mark} step {t.get('step')} {t.get('tool')}：{truncate(t.get('summary', ''), 60)}")
        if self.facts:
            lines.append("【已记录关键结果】")
            for f in self.facts[-12:]:
                src = f" (step {f['source_step']})" if f.get("source_step") else ""
                lines.append(f"- {f['name']} = {f['value']}{(' ' + f['unit']) if f.get('unit') else ''}{src}")
        if self.datasets:
            lines.append("【数据字典（已见数据）】")
            for path, info in list(self.datasets.items())[:6]:
                cols = info.get("columns", {})
                col_desc = ", ".join(f"{k}:{v.get('dtype','')}" for k, v in list(cols.items())[:14])
                lines.append(f"- {path} shape={info.get('shape')} 列: {col_desc}")
        if self.intermediates:
            lines.append("【中间产物】")
            for k, v in list(self.intermediates.items())[-8:]:
                lines.append(f"- {k}: {truncate(str(v.get('value')), 120)} (step {v.get('step')})")
        if self.assumptions:
            lines.append("【当前假设】" + "；".join(self.assumptions[:8]))
        if self.open_issues:
            lines.append("【未决问题/警告】" + "；".join(self.open_issues[-6:]))
        if self.knowledge_loaded:
            lines.append("【已加载知识卡】" + ", ".join(self.knowledge_loaded))
        return truncate("\n".join(lines), max_chars)
