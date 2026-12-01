# -*- coding: utf-8 -*-
"""默认配置 + 把前端传上来的值收敛到安全范围。

三件事，别混在一起：
  · DEFAULTS      —— 插件自带的出厂值，永远不变
  · 环境变量      —— 管理员在服务器上统一配的（主要是密钥），优先级高于 DEFAULTS
  · 用户自己存的  —— 在 store.py 里，按登录账号隔离，优先级最高（见 views._merge_cfg）

⚠️ 插件里**不要读写项目根目录的 config.json**：平台更新插件是整目录替换，
   写进去下次更新就没了；多人共用一个服务时还会互相覆盖。
   要持久化的东西一律走 store.py（平台数据库）。
"""
from __future__ import annotations

import os
from typing import Any, Dict

# 开关类（页面上是 checkbox）
BOOL_KEYS = ("enable_check", "trim_suffix")

# 数字类（页面上是 number，会被夹到 0~60000 且不超过 _NUM_LIMITS 的上限）
NUM_KEYS = ("concurrency", "delay_ms")
_NUM_LIMITS = {"concurrency": 8, "delay_ms": 10000}

# 敏感项：只回「有没有 / 是不是自己填的」，明文只回给本人（见 views._public_cfg）
SECRET_KEYS = ("api_key",)

# 环境变量名 → 配置键。管理员统一配一份，用户没填时兜底
ENV_SECRET = {"EXAMPLE_API_KEY": "api_key"}

DEFAULTS: Dict[str, Any] = {
    # —— 示例密钥（真实业务里换成第三方接口的 Key / Token / Cookie）——
    "api_key": "",
    # —— 开关 ——
    "enable_check": True,      # 开启规范检查
    "trim_suffix": True,       # 去掉名称末尾的括号注释
    # —— 参数 ——
    "concurrency": 2,          # 前端同时发几条（服务端每请求只处理一条）
    "delay_ms": 0,             # 每条之间的间隔，模拟慢任务时用
    # —— 引擎之类的多选项 ——
    "search_engines": ["baidu", "bing"],
}


def clamp_int(value: Any, key: str, default: int = 0) -> int:
    """数字统一走这里：转不了就回默认值，太大太小都夹住。"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(0, min(_NUM_LIMITS.get(key, 60000), n))


def server_defaults() -> Dict[str, Any]:
    """服务端默认配置：DEFAULTS + 环境变量（密钥）。"""
    cfg = dict(DEFAULTS)
    for env, key in ENV_SECRET.items():
        v = os.environ.get(env, "").strip()
        if v:
            cfg[key] = v
    return cfg


def apply_overrides(cfg: Dict[str, Any], data: Any,
                    allow_secret: bool = True) -> Dict[str, Any]:
    """把一份「用户填的」或「前端传的」配置合并进 cfg（就地修改并返回）。

    只认白名单里的键 —— 前端塞别的东西进来不会被写进配置。

    allow_secret：
      · True  —— 允许写密钥（用户主动保存时用）；
      · False —— 忽略密钥（业务请求里前端传来的密钥一律不认，
                 否则 A 可以用 B 的 Key，或者前端只要带个 Key 就能覆盖账号里的配置）。
    密钥为空 / 掩码（●●●● / ****abcd）一律视为「不改」，避免把掩码存成真 Key。
    """
    if not isinstance(data, dict):
        return cfg
    for k in BOOL_KEYS:
        if k in data:
            cfg[k] = bool(data[k])
    for k in NUM_KEYS:
        if k in data:
            cfg[k] = clamp_int(data[k], k, int(cfg.get(k) or 0))
    if allow_secret:
        for k in SECRET_KEYS:
            v = str(data.get(k) or "").strip()
            if v and set(v) != {"●"} and "****" not in v:
                cfg[k] = v
    if isinstance(data.get("search_engines"), list):
        allowed = ("baidu", "bing")
        engs = [str(x) for x in data["search_engines"] if str(x) in allowed]
        cfg["search_engines"] = engs or list(allowed)
    return cfg
