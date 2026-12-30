# -*- coding: utf-8 -*-
"""知识记忆工具：按主题读取金融计量领域知识卡（方法论、检验流程、常见坑）。"""
import os

from . import Param, ToolError, ToolSpec, register

KNOWLEDGE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge")


def list_knowledge_topics():
    if not os.path.isdir(KNOWLEDGE_DIR):
        return []
    return sorted(os.path.splitext(f)[0] for f in os.listdir(KNOWLEDGE_DIR) if f.endswith(".md"))


def read_knowledge(topic):
    topic = str(topic).strip().lower()
    if topic.endswith(".md"):
        topic = topic[:-3]
    path = os.path.join(KNOWLEDGE_DIR, topic + ".md")
    if not os.path.exists(path):
        # 允许模糊匹配
        for t in list_knowledge_topics():
            if topic and (topic in t or t in topic):
                path = os.path.join(KNOWLEDGE_DIR, t + ".md")
                topic = t
                break
        else:
            raise ToolError("invalid_args", f"没有主题 {topic!r} 的知识卡",
                            hint="可用主题：" + ", ".join(list_knowledge_topics()))
    with open(path, encoding="utf-8") as f:
        return topic, f.read().strip()


def _load_knowledge(ctx, topic):
    t, text = read_knowledge(topic)
    if getattr(ctx, "memory", None) is not None:
        ctx.memory.note_knowledge(t)
    return {"ok": True, "data": {"topic": t, "content": text},
            "summary": f"已加载知识卡：{t}（{len(text)} 字）", "warnings": []}


register(ToolSpec(
    name="load_knowledge",
    description="读取金融计量领域知识卡（方法论、检验选择、常见错误）。需要回忆方法细节时调用。",
    params=[Param("topic", "string", "知识卡主题", required=True)],
    handler=_load_knowledge,
    tags=["memory"],
    output="{topic, content}",
))
