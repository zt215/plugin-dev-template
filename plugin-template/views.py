# -*- coding: utf-8 -*-
"""插件蓝图（自定义页面形态）—— 平台的接口契约都写在这个文件里。

改造成自己的工具时，这个文件通常只需要动三处：
    1. 顶部 KEY / URL_PREFIX（必须和 plugin.json 一致）
    2. index() 里的 render_template 文件名
    3. api_run() 里调用 core.service 的那一行

平台铁律（违反会装不上 / 跑不起来 / 拖垮平台）：
    · 同进程运行：不开端口、不做独立服务、不 app.run；
    · 禁止 `from app import ...`：会把平台整个再执行一遍，连接池泄漏。
      要用户和数据库，只用 `from auth import login_required, current_user, get_db`；
    · 不写死路径（C:\\...）：需要随包带的文件用 os.path.dirname(__file__) 拼；
    · 不往插件目录写运行数据：用户设置走 store.py（数据库），临时文件走系统临时目录；
    · 不开后台线程常驻：长任务拆成「前端逐条请求 + 每次只处理一条」，天然落在单次 timeout 内；
    · 依赖只用白名单内的（见 README）。

前端的约定：页面里 fetch("api/xxx") 用**相对路径**，同源自动带平台登录态，不需要传 token。
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Tuple

from flask import Blueprint, jsonify, make_response, render_template, request, send_file

import store
from auth import current_user, login_required

from core import excel_io
from core import config as cfgmod
from core import service

KEY = "example"
URL_PREFIX = "/p/example"

bp = Blueprint(KEY, __name__, url_prefix=URL_PREFIX, template_folder="templates")

# 一次最多处理多少条（防止有人贴 5 万行进浏览器）
MAX_ITEMS = 200
# 内存里最多留几个会话的结果；超了就丢最旧的
MAX_SESSIONS = 30

# 结果缓存：{sid: {"user": uid, "cfg": {...}, "rows": {index: row}, "ts": 时间}}
# 存进程内存，服务重启就没了 —— 页面刷新重跑即可，这比落盘安全也简单
_CACHE_LOCK = threading.Lock()
_CACHE: Dict[str, Dict[str, Any]] = {}

# 插件自己的名字从 plugin.json 读 —— 改名字只改一处，不用翻代码
_META: Dict[str, Any] = {}


def _meta() -> Dict[str, Any]:
    global _META
    if not _META:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   "plugin.json"), "r", encoding="utf-8-sig") as f:
                _META = json.load(f) or {}
        except (OSError, ValueError):
            _META = {}
    return _META


# ---------------------------------------------------------------------------
# 配置：服务端默认 ← 本人保存的 ← 本次请求的参数
# ---------------------------------------------------------------------------
def _uid() -> int:
    try:
        u = current_user() or {}
        return int(u.get("id") or 0)
    except Exception:  # noqa: BLE001
        return 0


def _mine(uid: int) -> Dict[str, Any]:
    """当前登录用户自己保存的那一份（别人的读不到）。"""
    return store.load(uid) or {}


def _public_cfg(uid: int) -> Dict[str, Any]:
    """给页面用的配置。

    · 非敏感项：服务端默认 ← 本人保存的覆盖；
    · 密钥：本人填的明文回传（只有本人拿得到，响应加 no-store）；
      管理员用环境变量统一配的不回明文，只告诉前端「已由服务端配置，留空即用」。
    """
    base = cfgmod.server_defaults()
    mine = _mine(uid)
    cfg = cfgmod.apply_overrides(cfgmod.server_defaults(), mine)

    src: Dict[str, str] = {}
    for k in cfgmod.SECRET_KEYS:
        own = str(mine.get(k) or "").strip()
        if own:
            cfg[k] = own
            src[k] = "user"
        elif str(base.get(k) or "").strip():
            src[k] = "env"
        else:
            src[k] = ""

    out = {k: v for k, v in cfg.items() if k not in cfgmod.SECRET_KEYS}
    for k in cfgmod.SECRET_KEYS:
        out[k] = cfg[k] if src[k] == "user" else ""
    out["_src"] = src
    out["_saved"] = bool(mine)
    out["_saved_at"] = store.load_meta(uid).get("saved_at", "")
    return out


def _merge_cfg(data: Any, uid: int) -> Dict[str, Any]:
    """本次真正生效的配置。

    密钥只认服务端存的（本人 → 环境变量），**不看前端传了什么** ——
    这样密钥不会出现在每次业务请求里，也没法借用别人的。
    """
    cfg = cfgmod.apply_overrides(cfgmod.server_defaults(), _mine(uid))
    cfg = cfgmod.apply_overrides(cfg, data, allow_secret=False)
    return cfg


def _release_db() -> None:
    """取完配置立刻把数据库连接还回池。

    平台连接池是有限的（20 条）。一次业务请求可能要跑几十秒，
    如果一直攥着连接，几个人同时用就会把池子占满，别人全部排队。
    """
    try:
        import auth
        auth._core().release_db()
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# 会话缓存
# ---------------------------------------------------------------------------
def _touch(sid: str, uid: int, cfg: Dict[str, Any]) -> Dict[str, Any]:
    with _CACHE_LOCK:
        e = _CACHE.get(sid)
        if e is None:
            e = {"user": uid, "cfg": cfg, "rows": {}, "ts": time.time()}
            _CACHE[sid] = e
        e["ts"] = time.time()
        if len(_CACHE) > MAX_SESSIONS:
            for old, _ in sorted(_CACHE.items(), key=lambda kv: kv[1]["ts"])[:-MAX_SESSIONS]:
                _CACHE.pop(old, None)
        return e


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
@bp.route("/")
@login_required
def index():
    """插件首页。平台把它嵌在 iframe 里，所以不要画左边栏 / 返回按钮。"""
    uid = _uid()
    cfg = _public_cfg(uid)
    return render_template("%s_index.html" % KEY, user=current_user(), cfg=cfg,
                           key_state=cfg.get("_src", {}), columns=service.COLUMNS,
                           title=_meta().get("name") or KEY)


# ---------------------------------------------------------------------------
# 配置接口
# ---------------------------------------------------------------------------
@bp.get("/api/config")
@login_required
def api_config():
    resp = make_response(jsonify(_public_cfg(_uid())))
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/api/config")
@login_required
def api_config_save():
    """保存到「当前登录账号」名下。

    请求体：{"cfg": {...}, "clear": ["api_key"]}
      · 密钥留空 = 保持原值（空输入框不代表要删）；
      · 要真删，把键名放进 clear。
    """
    uid = _uid()
    if uid <= 0:
        return jsonify({"ok": False, "error": "未识别到登录用户"}), 401

    data = request.get_json(force=True, silent=True) or {}
    cfg_in = data.get("cfg") if isinstance(data.get("cfg"), dict) else data
    clear = data.get("clear") if isinstance(data.get("clear"), list) else []

    new = dict(_mine(uid))
    cfgmod.apply_overrides(new, cfg_in)
    for k in clear:
        if k in cfgmod.SECRET_KEYS:
            new[k] = ""

    ok = store.save(uid, new)
    out = _public_cfg(uid)
    out["ok"] = ok
    if not ok:
        out["error"] = "保存失败：数据库暂时不可用，请稍后重试"
    return jsonify(out)


@bp.post("/api/config/reset")
@login_required
def api_config_reset():
    """清除本账号保存的设置（含密钥），回到服务端默认。别人不受影响。"""
    uid = _uid()
    ok = store.clear(uid)
    out = _public_cfg(uid)
    out["ok"] = ok
    if not ok:
        out["error"] = "清除失败：数据库暂时不可用，请稍后重试"
    return jsonify(out)


# ---------------------------------------------------------------------------
# 业务接口
# ---------------------------------------------------------------------------
@bp.post("/api/preview")
@login_required
def api_preview():
    """名单上传或粘贴 → 名称列表。上传文件只落系统临时目录，用完即删。"""
    names: List[str] = []
    note = ""
    f = request.files.get("file")
    if f and f.filename:
        ext = os.path.splitext(os.path.basename(f.filename))[1].lower() or ".xlsx"
        fd, path = tempfile.mkstemp(prefix="plugin_list_", suffix=ext)
        os.close(fd)
        try:
            f.save(path)
            names, note = excel_io.read_names(path)
        except Exception as e:  # noqa: BLE001
            return jsonify({"error": "%s: %s" % (type(e).__name__, e)}), 400
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
    else:
        data = request.get_json(force=True, silent=True) or {}
        text = str(data.get("text") or "")
        for line in text.splitlines():
            line = line.strip().replace("，", ",")
            if line:
                names.append(line.split(",")[0].strip())
        # 去重保序 + 去空
        seen = set()
        uniq = []
        for n in names:
            if n and n not in seen:
                seen.add(n)
                uniq.append(n)
        names = uniq
        note = "按每行第一个字段读取"

    total = len(names)
    names = names[:MAX_ITEMS]
    return jsonify({"count": len(names), "total": total, "companies": names, "note": note})


@bp.post("/api/run")
@login_required
def api_run():
    """处理一条，跑完就返回。前端逐条调用 —— 不需要后台线程，也不会超时。"""
    data = request.get_json(force=True, silent=True) or {}
    name = str(data.get("name") or "").strip()
    sid = str(data.get("sid") or "").strip()
    if not name:
        return jsonify({"error": "内容为空"}), 400
    if not sid:
        return jsonify({"error": "缺少会话标识"}), 400
    try:
        index = int(data.get("index") or 0)
    except (TypeError, ValueError):
        index = 0

    uid = _uid()
    cfg = _merge_cfg(data.get("cfg"), uid)
    e = _touch(sid, uid, cfg)
    if e["user"] != uid:
        return jsonify({"error": "会话不属于当前用户"}), 403
    _release_db()               # 配置已取到，别让这条请求占着连接池

    t0 = time.monotonic()
    try:
        res = service.process_one(name, cfg)
        row = service.to_row(res)
    except Exception as ex:     # 单条出错不影响整批
        row = [name, "", "", 0, "异常", "%s: %s" % (type(ex).__name__, ex)]

    with _CACHE_LOCK:
        if len(e["rows"]) < MAX_ITEMS:
            e["rows"][index] = row
    return jsonify({"index": index, "row": row,
                    "elapsed": round(time.monotonic() - t0, 2)})


@bp.get("/api/export")
@login_required
def api_export():
    """导出结果：内存字节流直接下载，不写磁盘、不写插件目录。"""
    sid = str(request.args.get("sid") or "").strip()
    uid = _uid()
    with _CACHE_LOCK:
        e = _CACHE.get(sid)
        if not e or e["user"] != uid:
            return jsonify({"error": "结果已失效（服务重启或超时），请重新处理"}), 404
        rows = [e["rows"][i] for i in sorted(e["rows"])]
        cfg = dict(e["cfg"])
    if not rows:
        return jsonify({"error": "还没有可导出的结果"}), 400

    bio = io.BytesIO()
    excel_io.write_result(bio, rows, service.COLUMNS, cfg)
    bio.seek(0)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        bio, as_attachment=True,
        download_name="%s_结果_%s.xlsx" % (_meta().get("name") or KEY, ts),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@bp.get("/api/template")
@login_required
def api_template():
    bio = io.BytesIO()
    excel_io.write_template(bio)
    bio.seek(0)
    return send_file(
        bio, as_attachment=True, download_name="名单模板.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
