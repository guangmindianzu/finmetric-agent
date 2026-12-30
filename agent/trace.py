# -*- coding: utf-8 -*-
"""可观测性：结构化事件流（JSONL）+ 运行元数据落盘，支持回放与成本统计。"""
import json
import os
import threading
import time

from .utils import now_iso, to_jsonable, truncate


class Trace:
    def __init__(self, run_dir, run_info=None):
        self.run_dir = run_dir
        os.makedirs(run_dir, exist_ok=True)
        self.path = os.path.join(run_dir, "trace.jsonl")
        self.events = []
        self._lock = threading.Lock()
        self._seq = 0
        self.info = dict(run_info or {})
        self.info.setdefault("run_id", os.path.basename(run_dir))
        self.info.setdefault("started_at", now_iso())
        self.info.setdefault("status", "running")
        self.info.setdefault("tokens", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
        self.info.setdefault("cost_estimate", {"total": 0.0, "currency": "USD"})
        self._meta_path = os.path.join(run_dir, "run.json")
        with open(self.path, "w", encoding="utf-8"):
            pass
        self._flush_info()

    def emit(self, type_, title, status="info", data=None, duration_ms=None, tokens=None):
        with self._lock:
            self._seq += 1
            ev = {
                "seq": self._seq, "ts": now_iso(), "type": type_, "title": title,
                "status": status, "duration_ms": duration_ms, "tokens": tokens,
                "data": to_jsonable(data),
            }
            self.events.append(ev)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            return ev

    def update_info(self, **kw):
        with self._lock:
            for k, v in kw.items():
                self.info[k] = to_jsonable(v)
            self._flush_info()

    def add_usage(self, usage, cost=None):
        with self._lock:
            t = self.info.setdefault("tokens", {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0})
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                t[k] = int(t.get(k, 0)) + int((usage or {}).get(k, 0) or 0)
            if cost:
                c = self.info.setdefault("cost_estimate", {"total": 0.0, "currency": "USD"})
                c["total"] = round(float(c.get("total", 0.0)) + float(cost.get("total", 0.0)), 6)
                c["input"] = round(float(c.get("input", 0.0)) + float(cost.get("input", 0.0)), 6)
                c["output"] = round(float(c.get("output", 0.0)) + float(cost.get("output", 0.0)), 6)
                c["currency"] = cost.get("currency", c.get("currency", "USD"))
            self._flush_info()

    def _flush_info(self):
        self.info["updated_at"] = now_iso()
        text = json.dumps(to_jsonable(self.info), ensure_ascii=False, indent=2)
        tmp = self._meta_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        # Windows 上目标文件可能被读取方/索引进程短暂占用（WinError 5/32），
        # os.replace 会失败并导致运行目录没有 run.json（前端表现为 run 不存在）。
        # 这里重试若干次，仍失败则退化为直接覆写，保证元数据一定落地。
        for attempt in range(8):
            try:
                os.replace(tmp, self._meta_path)
                return
            except PermissionError:
                time.sleep(0.05 * (attempt + 1))
        with open(self._meta_path, "w", encoding="utf-8") as f:
            f.write(text)
        try:
            os.remove(tmp)
        except OSError:
            pass

    def snapshot(self):
        with self._lock:
            return list(self.events)


def load_trace_events(run_dir):
    path = os.path.join(run_dir, "trace.jsonl")
    events = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        events.append(json.loads(line))
                    except Exception:
                        pass
    return events


def read_json(path, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(to_jsonable(obj), f, ensure_ascii=False, indent=2)
