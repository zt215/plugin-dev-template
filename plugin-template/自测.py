# -*- coding: utf-8 -*-
"""本地自测：不用起平台、不用连数据库，直接验证插件是否「合格」。

用法：
    python 自测.py

它做的事：
  · 用假 auth / 假数据库替换平台，把 views.py 的蓝图挂到一个临时 Flask 上；
  · 走一遍真实请求：页面渲染 → 保存设置 → 名单预览 → 逐条处理 → 导出 Excel；
  · 顺便验证「A 保存的密钥 B 看不到」这类容易写错的地方。

改完业务代码先跑这个，全 OK 再打包。任何 FAIL 都会让退出码非 0。
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import types
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

FAIL = []


# ---------------------------------------------------------------------------
# 假数据库：够用就行，只认 store.py 里那几条 SQL
# ---------------------------------------------------------------------------
class FakeDB:
    def __init__(self):
        self.rows = {}      # {uid: {"json": "...", "updated_at": datetime}}

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        pass


class FakeCursor:
    def __init__(self, db):
        self.db = db
        self._one = None
        self._many = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, args=None):
        s = " ".join(str(sql).split())
        low = s.lower()
        self._one, self._many = None, []
        if low.startswith("create table"):
            return
        if low.startswith("select cfg_json"):
            uid = int(args[0])
            if uid in self.db.rows:
                self._one = {"cfg_json": self.db.rows[uid]["json"]}
            return
        if low.startswith("select updated_at"):
            uid = int(args[0])
            if uid in self.db.rows:
                self._one = {"updated_at": self.db.rows[uid]["updated_at"]}
            return
        if low.startswith("insert into"):
            uid = int(args[0])
            self.db.rows[uid] = {"json": args[1], "updated_at": args[2] or datetime.now()}
            return
        if low.startswith("delete from"):
            self.db.rows.pop(int(args[0]), None)
            return
        raise AssertionError("自测的假数据库不认这条 SQL：%s" % s[:80])

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._many

    def close(self):
        pass


FAKE_DB = FakeDB()
CURRENT = {"u": {"id": 1001, "name": "测试甲", "username": "t_a", "role": "user"}}


def _make_auth():
    """伪造平台的 auth 模块（真平台里它是 auth.py）。"""
    from functools import wraps
    from flask import jsonify, session

    mod = types.ModuleType("auth")
    mod.get_db = lambda: FAKE_DB
    mod.current_user = lambda: CURRENT["u"]

    def login_required(f):
        @wraps(f)
        def wrapped(*a, **kw):
            if not session.get("uid"):
                return jsonify({"ok": False, "msg": "请先登录"}), 401
            return f(*a, **kw)
        return wrapped

    mod.login_required = login_required
    mod.admin_required = login_required
    mod._core = lambda: sys.modules["__main__"]
    return mod


# 桩要先挂好，views 才能 import auth
sys.modules["auth"] = _make_auth()


def release_db():
    """真平台里是 app.release_db()；自测里什么都不用做。"""


globals()["release_db"] = release_db
setattr(sys.modules["__main__"], "release_db", release_db)


def check(name, cond, extra=""):
    print(("  [OK]   " if cond else "  [FAIL] ") + name + ("" if cond else "  -> %s" % (extra,)))
    if not cond:
        FAIL.append(name)


# 万一拿不到平台的 plugin_base.html（比如模板被单独拷走了），用这个最小的顶上，
# 保证自测在任何目录都能跑。
_MIN_BASE = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>{% block title %}小工具{% endblock %}</title></head><body>
<div class="pl-wrap">{% block body %}{% endblock %}</div>
{% block script %}{% endblock %}</body></html>"""


def _template_loader():
    """模板搜索路径：插件自己的 templates/ + 平台的 templates/（plugin_base.html）。"""
    from jinja2 import ChoiceLoader, FileSystemLoader

    dirs = [os.path.join(HERE, "templates")]
    platform_tpl = os.path.join(os.path.dirname(os.path.dirname(HERE)), "templates")
    if os.path.isfile(os.path.join(platform_tpl, "plugin_base.html")):
        dirs.append(platform_tpl)
    else:
        tmp = tempfile.mkdtemp(prefix="plugin_base_")
        with open(os.path.join(tmp, "plugin_base.html"), "w", encoding="utf-8") as f:
            f.write(_MIN_BASE)
        dirs.append(tmp)
        print("（没找到平台的 plugin_base.html，用最小模板代替）")
    return ChoiceLoader([FileSystemLoader(d) for d in dirs])


def main() -> int:
    try:
        from flask import Flask
        import views
    except Exception as e:  # noqa: BLE001
        print("导入失败：%s: %s" % (type(e).__name__, e))
        print("先确认依赖装好了：pip install flask openpyxl pymysql")
        return 2

    app = Flask(__name__, template_folder=os.path.join(HERE, "templates"))
    app.secret_key = "selftest"
    app.jinja_loader = _template_loader()
    app.register_blueprint(views.bp)
    P = views.URL_PREFIX
    c = app.test_client()

    A = {"id": 1001, "name": "测试甲"}
    B = {"id": 1002, "name": "测试乙"}
    with c.session_transaction() as s:
        s["uid"] = A["id"]
    CURRENT["u"] = A

    print("\n[1] 页面渲染")
    r = c.get(P + "/")
    html = r.data.decode("utf-8", "replace")
    check("首页 200", r.status_code == 200, r.status_code)
    check("用了页面模板", "ex-app" in html and "ex-table" in html)
    check("显示当前账号", "测试甲" in html)
    check("列头来自 core/service.COLUMNS", "<th>原名</th>" in html and "<th>检查</th>" in html)
    check("没有 Jinja 残留", "{%" not in html and "{{" not in html)

    print("\n[2] 设置按账号保存")
    d = c.get(P + "/api/config").get_json()
    check("首次进来没有记录", d.get("_saved") is False, d)
    r = c.post(P + "/api/config", json={"cfg": {"api_key": "KEY-A-123", "enable_check": False}})
    d = r.get_json()
    check("保存成功", d.get("ok") is True and d.get("_src", {}).get("api_key") == "user", d)
    check("本人能看到明文", c.get(P + "/api/config").get_json().get("api_key") == "KEY-A-123")

    with c.session_transaction() as s:
        s["uid"] = B["id"]
    CURRENT["u"] = B
    d = c.get(P + "/api/config").get_json()
    check("别人看不到 A 的密钥", d.get("api_key") == "" and d.get("_saved") is False, d)
    c.post(P + "/api/config", json={"cfg": {"api_key": "KEY-B-456"}})

    with c.session_transaction() as s:
        s["uid"] = A["id"]
    CURRENT["u"] = A
    check("A 的密钥没被 B 覆盖", c.get(P + "/api/config").get_json().get("api_key") == "KEY-A-123")
    with app.app_context():
        eff = views._merge_cfg({"api_key": "HACK"}, A["id"])
        check("业务配置里的密钥只认账号记录", eff.get("api_key") == "KEY-A-123", eff.get("api_key"))

    print("\n[3] 名单导入")
    r = c.post(P + "/api/preview", json={"text": "内蒙古一合科技有限责任公司\n某某机械厂\n\n某某机械厂"})
    d = r.get_json()
    check("粘贴解析 + 去重", d.get("count") == 2, d)

    print("\n[4] 逐条处理")
    payload = {"name": "内蒙古一合科技有限责任公司（总部）", "index": 0, "sid": "s1",
               "cfg": {"trim_suffix": True, "enable_check": True}}
    r = c.post(P + "/api/run", json=payload)
    d = r.get_json()
    row = d.get("row") or []
    check("返回一行结果", len(row) == len(views.service.COLUMNS), row)
    check("规范化去掉了括号注释", row[1] == "内蒙古一合科技有限责任公司", row[1])
    check("判定为通过", row[4] == "通过", row)

    r = c.post(P + "/api/run", json={"name": "张三", "index": 1, "sid": "s1", "cfg": {}})
    row = r.get_json().get("row") or []
    check("短名称被标注意/异常", row[4] in ("注意", "异常"), row)

    print("\n[5] 导出 Excel")
    r = c.get(P + "/api/export?sid=s1")
    check("导出 200", r.status_code == 200, r.status_code)
    ok_xlsx = False
    detail = ""
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(r.data))
        ws = wb["结果"]
        headers = [c0.value for c0 in ws[1]]
        ok_xlsx = (headers[:len(views.service.COLUMNS)] == list(views.service.COLUMNS)
                   and ws.max_row >= 2 and "运行信息" in wb.sheetnames)
        detail = headers
    except Exception as e:  # noqa: BLE001
        detail = "%s: %s" % (type(e).__name__, e)
    check("xlsx 能打开且表头正确", ok_xlsx, detail)

    print("\n[6] 清除与边界")
    r = c.post(P + "/api/config/reset", json={})
    check("清除自己的设置", r.get_json().get("ok") is True)
    check("A 已清空", c.get(P + "/api/config").get_json().get("api_key") == "")
    with c.session_transaction() as s:
        s["uid"] = B["id"]
    CURRENT["u"] = B
    check("B 的还在", c.get(P + "/api/config").get_json().get("api_key") == "KEY-B-456")
    r = c.post(P + "/api/run", json={"name": "", "index": 0, "sid": "x"})
    check("空内容返回 400", r.status_code == 400, r.status_code)
    r = c.get(P + "/api/export?sid=not-exist")
    check("导出不存在的会话返回 404", r.status_code == 404, r.status_code)

    print("\n结果：%d 项失败" % len(FAIL))
    if FAIL:
        for f in FAIL:
            print("   - " + f)
        return 1
    print("全部通过，可以打包了：python 打包.py")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    raise SystemExit(main())
