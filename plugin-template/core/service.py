# -*- coding: utf-8 -*-
"""业务逻辑：一条记录怎么处理。

换成自己的业务时，基本只改这个文件 + excel_io.py 的列定义。
这里故意做成「输入一条 → 输出一行结果」的纯函数：
  · 不联网、不写文件、不读全局变量（配置从参数传进来）；
  · 出异常也只影响这一条，views.py 会用 try 包住并标成「异常」。
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict

# 结果表列头（前端和导出 Excel 共用，改这里两边一起变）
COLUMNS = ("原名", "规范化名称", "类型", "字数", "检查", "说明")

_PUNCT = re.compile(r"[\s\u3000\xa0]+")


def normalize(name: str) -> str:
    """去掉空白、全角括号转半角、去掉首尾符号。"""
    s = str(name or "")
    s = s.replace("（", "(").replace("）", ")").replace("，", ",")
    s = _PUNCT.sub("", s)
    return s.strip("、,;.;。")


def strip_suffix(s: str) -> str:
    """去掉末尾的括号注释：`某某公司(总部)` → `某某公司`。"""
    return re.sub(r"\([^()]*\)$", "", s)


def kind_of(s: str) -> str:
    if any(w in s for w in ("集团", "公司", "有限", "股份")):
        return "公司"
    if any(w in s for w in ("厂", "店", "铺", "门市", "经营部", "工作室")):
        return "个体/门店"
    if any(w in s for w in ("局", "院", "校", "中心", "协会", "委员会")):
        return "机构"
    return "其他"


def process_one(raw: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """处理一条。返回的 dict 直接对应结果表一行（顺序按 COLUMNS）。"""
    delay = int(cfg.get("delay_ms") or 0)
    if delay > 0:
        time.sleep(min(delay, 3000) / 1000.0)   # 模拟慢任务，正式业务删掉

    clean = normalize(raw)
    if cfg.get("trim_suffix", True):
        clean = strip_suffix(clean)
    kind = kind_of(clean)

    issues = []
    if not clean:
        issues.append("名称为空")
    elif len(clean) < 4:
        issues.append("名称过短")
    if len(clean) > 60:
        issues.append("名称过长")
    if cfg.get("enable_check", True) and kind == "其他" and clean:
        issues.append("看不出企业类型")

    if not clean:
        status = "异常"
    elif len(issues) >= 2:
        status = "异常"
    elif issues:
        status = "注意"
    else:
        status = "通过"

    return {
        "name": str(raw or ""),
        "clean": clean,
        "kind": kind,
        "length": len(clean),
        "check": status,
        "note": "；".join(issues),
    }


def to_row(res: Dict[str, Any]) -> list:
    """dict → 列表，顺序跟 COLUMNS 对齐（前端按列号取值）。"""
    return [res.get("name", ""), res.get("clean", ""), res.get("kind", ""),
            res.get("length", 0), res.get("check", ""), res.get("note", "")]
