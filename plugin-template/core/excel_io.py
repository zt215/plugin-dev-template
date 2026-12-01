# -*- coding: utf-8 -*-
"""Excel / CSV 读写。三条规则：

  · 读：用户上传的文件先落到系统临时目录，**读完立刻删**（views.py 里 finally）；
  · 写：结果写进内存 BytesIO 直接下载，**不落磁盘、不写插件目录**；
  · 依赖：只用 openpyxl（平台白名单内）。旧版 .xls 需要 xlrd，平台没装，
    所以这里明确报错让用户另存为 xlsx，而不是抛一个看不懂的 ImportError。
"""
from __future__ import annotations

import csv
import io
import os
from datetime import datetime
from typing import Any, Dict, List, Sequence, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# 表头里出现这些词，就认为这一列是「名称」
_NAME_HINTS = ("名称", "公司", "企业", "单位", "姓名", "客户", "标题", "name")
_HEADER_WORDS = {"名称", "公司名称", "企业名称", "单位名称", "姓名", "客户名称", "标题", "name"}

_HEAD_FILL = PatternFill("solid", fgColor="2563EB")
_HEAD_FONT = Font(bold=True, color="FFFFFF")


def _clean_names(values: Sequence[Any]) -> List[str]:
    """去空、去重（保序）、去掉误当数据的表头行。"""
    out: List[str] = []
    seen = set()
    for v in values:
        s = str(v if v is not None else "").strip()
        if not s or s in _HEADER_WORDS:
            continue
        if s in seen:
            continue
        seen.add(s)
        out.append(s)
    return out


def _read_xlsx(path: str) -> Tuple[List[str], str]:
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.worksheets[0]
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(row)
            if len(rows) > 20000:          # 兜底：别把几十万行的表读进内存
                break
    finally:
        wb.close()
    if not rows:
        return [], "空表"

    header = rows[0] if rows else ()
    idx = None
    for i, cell in enumerate(header):
        if any(k in str(cell if cell is not None else "") for k in _NAME_HINTS):
            idx = i
            break
    if idx is None:
        idx = 0
        start = 1 if str(header[0] if header else "").strip() in _HEADER_WORDS else 0
        note = "未识别到名称列，按第 1 列读取"
    else:
        start = 1
        note = "按第 %d 列（%s）读取" % (idx + 1, header[idx])

    values = [r[idx] if idx < len(r) else None for r in rows[start:]]
    return _clean_names(values), note


def _read_text(path: str) -> Tuple[List[str], str]:
    raw = open(path, "rb").read()
    text = ""
    for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        raise ValueError("文件编码识别不了，请另存为 UTF-8 的 CSV")
    names = []
    for line in text.splitlines():
        line = line.strip().replace("，", ",")
        if not line:
            continue
        names.append(line.split(",")[0])
    return _clean_names(names), "按每行第一个字段读取"


def read_names(path: str) -> Tuple[List[str], str]:
    """读名单文件 → (名称列表, 说明)。异常直接抛，由接口转成 400 提示。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return _read_xlsx(path)
    if ext in (".csv", ".txt"):
        return _read_text(path)
    if ext == ".xls":
        raise ValueError("不支持旧版 .xls，请在 Excel 里「另存为」.xlsx 或 .csv 再上传")
    raise ValueError("不支持的文件类型：%s（只认 .xlsx/.xlsm/.csv/.txt）" % (ext or "无扩展名"))


def _style_header(ws, columns: Sequence[str]) -> None:
    for i, title in enumerate(columns, start=1):
        c = ws.cell(row=1, column=i, value=title)
        c.fill = _HEAD_FILL
        c.font = _HEAD_FONT
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.freeze_panes = "A2"


def write_result(bio: io.BytesIO, rows: List[Sequence[Any]], columns: Sequence[str],
                 cfg: Dict[str, Any]) -> None:
    """把结果写成 xlsx 到内存流（调用方负责 seek(0) 后 send_file）。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "结果"
    _style_header(ws, columns)
    for r, row in enumerate(rows, start=2):
        for c, val in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=val)
            cell.alignment = Alignment(vertical="center", wrap_text=(c == len(columns)))

    widths = (26, 26, 12, 8, 10, 40)
    for i, w in enumerate(widths[:len(columns)], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # 第二张表：本次跑的参数，方便回溯（排错时最有用的一张表）
    info = wb.create_sheet("运行信息")
    info["A1"] = "生成时间"
    info["B1"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    info["A2"] = "共处理"
    info["B2"] = len(rows)
    info["A3"] = "参数"
    info["B3"] = ", ".join("%s=%s" % (k, v) for k, v in sorted(cfg.items())
                           if k != "api_key")      # 密钥不写进导出文件
    info.column_dimensions["A"].width = 14
    info.column_dimensions["B"].width = 80

    wb.save(bio)


def write_template(bio: io.BytesIO) -> None:
    """给用户下载的名单模板。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "名单"
    _style_header(ws, ("名称",))
    ws.append(["内蒙古一合科技有限责任公司"])
    ws.append(["呼和浩特市某某商贸有限公司"])
    ws.append(["某某机械厂"])
    ws.column_dimensions["A"].width = 40

    tip = wb.create_sheet("填写说明")
    for i, line in enumerate([
        "1. 只要一列「名称」，第一行是表头，从第二行开始写。",
        "2. 名称列叫「公司名称」「企业名称」「客户名称」都能自动识别。",
        "3. 也支持 CSV：每行一个名称（逗号后面可以跟备注，只读第一个字段）。",
        "4. 一次最多 200 条。",
    ], start=1):
        tip.cell(row=i, column=1, value=line)
    tip.column_dimensions["A"].width = 78
    wb.save(bio)
