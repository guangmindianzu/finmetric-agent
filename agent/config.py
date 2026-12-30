# -*- coding: utf-8 -*-
"""全局配置：读写 config.json，支持环境变量提供 API Key，对外脱敏。"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(ROOT, "config.json")

DEFAULT_CONFIG = {
    "provider": "deepseek",            # deepseek | openai | ollama | mock
    "model": "deepseek-chat",
    "models": ["deepseek-chat", "deepseek-reasoner"],
    "api_base": "https://api.deepseek.com",
    "api_key": "",
    "api_key_env": "DEEPSEEK_API_KEY",
    "temperature": 0.1,
    "max_tokens": 8192,
    "max_steps": 18,
    "max_repair_rounds": 2,
    "max_observation_chars": 6000,
    "history_window": 10,
    "python_timeout": 120,
    "request_timeout": 180,
    "pricing": {"input_per_m": 0.27, "output_per_m": 1.10},
    "workspace": "workspace",
}

PROVIDER_DEFAULTS = {
    "deepseek": {"api_base": "https://api.deepseek.com", "model": "deepseek-chat"},
    "openai": {"api_base": "https://api.openai.com/v1", "model": "gpt-4o-mini"},
    "ollama": {"api_base": "http://localhost:11434", "model": "qwen2.5:7b"},
    "mock": {"api_base": "", "model": "mock-demo"},
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    cfg["pricing"] = dict(DEFAULT_CONFIG["pricing"])
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                saved = json.load(f)
            for k, v in saved.items():
                if k == "pricing" and isinstance(v, dict):
                    cfg["pricing"].update(v)
                elif v is not None:
                    cfg[k] = v
        except Exception:
            pass
    return cfg


def save_config(patch):
    cfg = load_config()
    for k, v in (patch or {}).items():
        if k == "pricing" and isinstance(v, dict):
            cfg["pricing"].update(v)
        elif v is not None:
            cfg[k] = v
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg


def resolve_api_key(cfg=None):
    cfg = cfg or load_config()
    key = (cfg.get("api_key") or "").strip()
    if key:
        return key
    env_name = (cfg.get("api_key_env") or "").strip()
    if env_name:
        return (os.environ.get(env_name) or "").strip()
    return ""


def mask_key(key):
    if not key:
        return ""
    if len(key) <= 10:
        return key[:2] + "***"
    return key[:4] + "…" + key[-4:]


def public_config(cfg=None):
    """给前端返回的配置：不暴露完整 Key。"""
    cfg = cfg or load_config()
    key = resolve_api_key(cfg)
    out = dict(cfg)
    out["api_key"] = ""
    out["has_key"] = bool(key)
    out["api_key_hint"] = mask_key(key)
    out["root"] = ROOT
    ws = cfg.get("workspace") or "workspace"
    out["default_dir"] = ws if os.path.isabs(ws) else os.path.join(ROOT, ws)
    return out


def ensure_workspace(cfg=None, override=None):
    cfg = cfg or load_config()
    ws = override or cfg.get("workspace") or "workspace"
    if not os.path.isabs(ws):
        ws = os.path.join(ROOT, ws)
    os.makedirs(ws, exist_ok=True)
    return os.path.abspath(ws)
