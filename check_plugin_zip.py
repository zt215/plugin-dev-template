# -*- coding: utf-8 -*-
"""插件包自检：上传之前先在这跑一遍，能省掉「传上去才报错」的来回。

用法：
    python check_plugin_zip.py 我的工具.zip
    python check_plugin_zip.py 我的工具.zip --expect-key salary

检查内容：
    · 能不能正常解压、有没有越界路径（../../）
    · plugin.json 在哪、必填字段全不全、key/版本号合不合法
    · 是「通用页」还是「自定义页面」，该有的文件在不在
    · 有没有把 .venv / node_modules / __pycache__ 打进去（会撑大包）
    · 包体积（平台上限 60MB）

退出码：0 = 可以传；1 = 有 FAIL（传上去也会被拒或装上用不了）。
"""
import argparse
import json
import os
import re
import sys
import zipfile

MAX_MB = 60
IGNORE_DIRS = (".venv", "venv", "env", "node_modules", "dist", "build",
               "__pycache__", ".git", ".buildenv", ".idea")
KEY_RE = re.compile(r"^[A-Za-z0-9_]{1,40}$")
VER_RE = re.compile(r"^v?\d+(\.\d+)*([-+][0-9A-Za-z.\-]+)?$")

ok_n = fail_n = warn_n = 0


def ok(msg):
    global ok_n
    ok_n += 1
    print("[OK]   " + msg)


def warn(msg):
    global warn_n
    warn_n += 1
    print("[WARN] " + msg)


def bad(msg):
    global fail_n
    fail_n += 1
    print("[FAIL] " + msg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("zip_path")
    ap.add_argument("--expect-key", default="", help="期望的 key（更新已有插件时填）")
    args = ap.parse_args()

    zp = args.zip_path
    if not os.path.isfile(zp):
        bad("文件不存在：%s" % zp)
        return 1
    size_mb = os.path.getsize(zp) / 1024.0 / 1024.0
    if size_mb > MAX_MB:
        bad("包 %.1f MB，超过平台上限 %d MB（打包时把 .venv / node_modules 排掉）"
            % (size_mb, MAX_MB))
    else:
        ok("包大小 %.2f MB（上限 %d MB）" % (size_mb, MAX_MB))

    try:
        z = zipfile.ZipFile(zp)
    except zipfile.BadZipFile:
        bad("不是有效的 zip（Windows 上右键「压缩为 ZIP」有时候会得到别的格式）")
        return 1
    names = [n for n in z.namelist() if not n.endswith("/")]
    ok("能正常解压，共 %d 个文件" % len(names))

    # 越界路径
    evil = [n for n in names if n.startswith("/") or ".." in n.replace("\\", "/").split("/")]
    if evil:
        bad("包里有越界路径（会被平台拒绝）：%s" % evil[:3])
    else:
        ok("没有越界路径")

    # 找 plugin.json：根目录或套一层
    roots = []
    for n in names:
        if os.path.basename(n) == "plugin.json":
            depth = n.count("/")
            if depth <= 1:
                roots.append(n)
    if not roots:
        bad("没找到 plugin.json（放在 zip 根目录，或套一层文件夹）")
        print("\n结果：%d 通过，%d 警告，%d 失败" % (ok_n, warn_n, fail_n))
        return 1
    if len(roots) > 1:
        bad("有多个 plugin.json，平台不知道用哪个：%s" % roots[:4])
        return 1
    pj = roots[0]
    base = pj[:-len("plugin.json")].rstrip("/")
    ok("plugin.json 位置：%s" % (pj if base == "" else pj + "（套在 %s/ 里）" % base))

    try:
        cfg = json.loads(z.read(pj).decode("utf-8-sig"))
    except Exception as e:                           # noqa: BLE001
        bad("plugin.json 不是合法 JSON：%s" % e)
        return 1

    # 必填字段
    key = str(cfg.get("key") or "").strip()
    name = str(cfg.get("name") or "").strip()
    ver = str(cfg.get("version") or "").strip()
    if not KEY_RE.match(key):
        bad("key 不合法（只能是字母数字下划线，1~40 位）：%r" % key)
    else:
        ok("key = %s" % key)
    if args.expect_key and key != args.expect_key:
        bad("key 是 %r，和期望的 %r 不一致（更新时会拒绝装错包）" % (key, args.expect_key))
    if not name:
        bad("缺 name")
    else:
        ok("name = %s" % name)
    if not VER_RE.match(ver):
        bad("version 不合法（建议 1.2.3）：%r" % ver)
    else:
        ok("version = %s" % ver)

    # 模式判定
    def has(rel):
        return (base + "/" + rel if base else rel) in names

    has_views = has("views.py")
    has_cmd = bool(str(cfg.get("command") or "").strip())
    if has_views:
        ok("模式：自定义页面（views.py + 蓝图）")
        bp = str(cfg.get("blueprint") or "views:bp")
        if ":" not in bp:
            bad("blueprint 要写成「模块:变量」，现在是 %r" % bp)
        else:
            ok("blueprint = %s" % bp)
        tpls = [n for n in names if "/templates/" in "/" + n]
        if not tpls:
            warn("没看到 templates/ 里的页面文件（视图里 render_template 会找不到）")
        else:
            if any(os.path.basename(n) == "index.html" for n in tpls):
                bad("模板不能叫 index.html（会和平台首页撞），改成 <key>_index.html")
            else:
                ok("模板：%s" % ", ".join(os.path.basename(n) for n in tpls[:4]))
        prefix = str(cfg.get("url_prefix") or "")
        if prefix and not prefix.startswith("/"):
            bad("url_prefix 要以 / 开头")
    elif has_cmd:
        ok("模式：通用页（上传文件 → 跑命令 → 下结果）")
        cmd = str(cfg.get("command"))
        for ph in ("{input}", "{output}"):
            if ph not in cmd:
                warn("command 里没用到 %s，结果可能拿不回来" % ph)
        entry = str(cfg.get("entry") or "")
        if entry:
            if has(entry):
                ok("entry = %s（在包里）" % entry)
            else:
                bad("entry 写的 %r，但包里没有这个文件" % entry)
        else:
            warn("没写 entry（command 里就不能用 {entry}）")
        if not str(cfg.get("accept") or ""):
            warn("没写 accept（通用页文件选择框默认只认 .xlsx/.xls/.csv）")
    else:
        bad("既没有 views.py 也没有 command → 装上只有一个空白页")

    # 打包垃圾
    junk = sorted({n.split("/")[0] for n in names
                   if n.split("/")[0] in IGNORE_DIRS})
    if junk:
        warn("包里带了这些目录（平台安装时会跳过，但建议自己排掉）：%s" % ", ".join(junk))
    if any(n.startswith("__MACOSX") or n.endswith(".DS_Store") for n in names):
        warn("有 macOS 的垃圾文件（__MACOSX / .DS_Store），可以删掉")
    if any(n.lower().endswith((".exe", ".dll", ".pyd")) for n in names):
        warn("包里带了 exe/dll/pyd：插件是 Python 源码，不是 exe；"
             "有二进制依赖要确认服务器架构一致")

    print("\n结果：%d 通过，%d 警告，%d 失败" % (ok_n, warn_n, fail_n))
    if fail_n:
        print("先修掉 FAIL 再上传。")
        return 1
    print("可以上传：小工具 → 安装插件 → 上传 zip 包。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
