# -*- coding: utf-8 -*-
"""新建插件：把 plugin-template 复制成一份能直接跑的插件，key/名称/图标/表名/模板名全改好。

用法：
    python 新建插件.py <key> <名称> [图标]
    python 新建插件.py bid_watch "招标监控" 📡
    python 新建插件.py bid_watch "招标监控" 📡 --force      # 目标已存在时覆盖

生成位置：<平台目录>/plugins/<key>/
生成之后：
    cd plugins/<key>
    python 自测.py     # 先跑通
    python 打包.py     # 出 zip（结尾 0 失败再上传）

它只做替换，不改你的业务逻辑。真正的业务写在 core/service.py 的 process_one()。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLATFORM = os.path.dirname(HERE)
TEMPLATE = os.path.join(HERE, "plugin-template")
PLUGINS = os.path.join(PLATFORM, "plugins")

KEY_RE = re.compile(r"^[A-Za-z0-9_]{1,40}$")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".git", ".venv", "dist",
                                "build", "out", "*.zip")


def die(msg: str) -> None:
    print("[错误] " + msg)
    raise SystemExit(1)


def patch(path: str, pairs) -> int:
    """按精确字符串替换（不做正则，避免误伤），返回替换次数。"""
    if not os.path.isfile(path):
        return 0
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    n = 0
    for old, new in pairs:
        if old in text:
            n += text.count(old)
            text = text.replace(old, new)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("key", help="插件 key：字母数字下划线，1~40 位，装到 plugins/<key>/")
    ap.add_argument("name", help="显示名，例如「招标监控」")
    ap.add_argument("icon", nargs="?", default="🧰", help="一个 emoji，默认 🧰")
    ap.add_argument("--force", action="store_true", help="目标目录已存在时覆盖")
    ap.add_argument("--no-test", action="store_true", help="生成后不跑自测")
    args = ap.parse_args()

    key = args.key.strip()
    name = args.name.strip()
    if not KEY_RE.match(key):
        die("key 只能用字母、数字、下划线（1~40 位），现在是 %r" % key)
    if key in ("app", "auth", "views", "store", "core", "templates", "static", "config"):
        die("%r 会和平台/插件自身的模块重名，换一个（建议加前缀，如 my_%s）" % (key, key))
    if not name:
        die("名称不能为空")
    if not os.path.isdir(TEMPLATE):
        die("找不到模板目录：%s" % TEMPLATE)

    dst = os.path.join(PLUGINS, key)
    if os.path.exists(dst):
        if not args.force:
            die("目录已存在：%s\n      确认要覆盖就加 --force（会删掉里面的改动）" % dst)
        shutil.rmtree(dst)

    os.makedirs(PLUGINS, exist_ok=True)
    shutil.copytree(TEMPLATE, dst, ignore=IGNORE)

    # 模板页 → <key>_index.html
    tpl_dir = os.path.join(dst, "templates")
    old_tpl = os.path.join(tpl_dir, "example_index.html")
    new_tpl = os.path.join(tpl_dir, "%s_index.html" % key)
    if os.path.isfile(old_tpl):
        os.replace(old_tpl, new_tpl)

    # plugin.json
    patch(os.path.join(dst, "plugin.json"), [
        ('"key": "example"', '"key": "%s"' % key),
        ('"name": "示例工具"', '"name": "%s"' % name),
        ('"icon": "🧪"', '"icon": "%s"' % args.icon),
        ('"url_prefix": "/p/example"', '"url_prefix": "/p/%s"' % key),
        ('"desc": "平台插件标准模板：名单批处理（导入 → 逐条处理 → 导出 Excel）"',
         '"desc": "%s"' % name),
    ])

    # views.py：蓝图名与前缀（必须和 plugin.json 一致）
    # 页面标题、导出文件名不用改 —— views.py 会从 plugin.json 里读 name
    patch(os.path.join(dst, "views.py"), [
        ('KEY = "example"', 'KEY = "%s"' % key),
        ('URL_PREFIX = "/p/example"', 'URL_PREFIX = "/p/%s"' % key),
    ])

    print("已生成：%s" % dst)
    print("\n接下来：")
    print("  1) 打开 core/service.py，把 process_one() 换成你的业务（COLUMNS 改成你的列）")
    print("  2) 打开 templates/%s_index.html，改文案" % key)
    print("  3) cd \"%s\"" % dst)
    print("     python 自测.py && python 打包.py")
    print("  4) 平台 → 小工具 → 安装插件，上传 %s-*.zip" % key)
    print("  5) 要发到 GitHub 供平台安装/更新：先看 GitHub上传格式与要求.md（tag / Release 附件硬要求）")

    if args.no_test:
        return 0

    print("\n--- 生成后自测 ---")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    r = subprocess.run([sys.executable, "自测.py"], cwd=dst, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout or "")
    if r.returncode != 0:
        if r.stderr.strip():
            print(r.stderr)
        print("[提醒] 自测没通过 —— 先把上面 FAIL 的项修掉再打包。")
        return r.returncode
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    raise SystemExit(main())
