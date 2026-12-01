# -*- coding: utf-8 -*-
"""把模板分发包发到 GitHub Release。

用法：
    python tools/publish_github.py                 # 用 VERSION 里的版本
    python tools/publish_github.py --tag v1.0.1    # 指定 tag
    python tools/publish_github.py --push           # 先 git push
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys, urllib.error, urllib.request, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
API = "https://api.github.com"
UPLOAD = "https://uploads.github.com"
REPO = os.environ.get("PLUGIN_TPL_REPO", "zt215/plugin-dev-template")
TOKEN_FILE = os.path.join(HERE, "github_token.txt")
UA = "plugin-dev-template-publisher"

SKIP = {".git", "__pycache__", ".venv", "venv", "dist", "out", ".idea", ".vscode", ".workbuddy"}


def load_token(cli=""):
    if cli: return cli.strip()
    if os.environ.get("GITHUB_TOKEN"): return os.environ["GITHUB_TOKEN"].strip()
    if os.path.exists(TOKEN_FILE): return open(TOKEN_FILE, encoding="utf-8").read().strip()
    print("[!] 没有 token：设 GITHUB_TOKEN 或放 tools/github_token.txt"); sys.exit(2)


def api(method, path, body=None, tok="", base=API, raw=None):
    data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method, headers={
        "Authorization": "Bearer " + tok, "User-Agent": UA,
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/zip" if raw is not None else "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            txt = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(txt) if txt.strip().startswith(("{", "[")) else txt)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:400]


def build_zip(version):
    dist = os.path.join(ROOT, "dist"); os.makedirs(dist, exist_ok=True)
    path = os.path.join(dist, "平台插件开发模板_v%s.zip" % version)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in SKIP]
            for f in files:
                if f.endswith((".pyc", ".zip", ".png")) or f == "github_token.txt":
                    continue
                full = os.path.join(base, f)
                rel = os.path.relpath(full, ROOT).replace("\\", "/")
                z.write(full, "平台插件开发模板/" + rel)
        z.write(os.path.join(ROOT, "模板界面预览.png"),
                "平台插件开发模板/模板界面预览.png")
        # 示例插件包（二进制，不放进源码树，由 dist/ 提供）
        # 干净克隆里没有 dist/ 时，现场跑一次模板自带的打包.py 生成，避免分发包缺件
        dist_dir = os.path.join(ROOT, "dist")
        os.makedirs(dist_dir, exist_ok=True)
        ex = [f for f in sorted(os.listdir(dist_dir))
              if f.endswith(".zip") and f.startswith("示例插件包_")]
        if not ex:
            packer = os.path.join(ROOT, "plugin-template", "打包.py")
            if os.path.isfile(packer):
                subprocess.run([sys.executable, packer],
                               cwd=os.path.join(ROOT, "plugin-template"),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                pdir = os.path.join(ROOT, "plugin-template", "dist")
                if os.path.isdir(pdir):
                    for f in sorted(os.listdir(pdir)):
                        if f.endswith(".zip"):
                            shutil.copyfile(os.path.join(pdir, f),
                                           os.path.join(dist_dir, "示例插件包_" + f))
            ex = [f for f in sorted(os.listdir(dist_dir))
                  if f.endswith(".zip") and f.startswith("示例插件包_")]
        for f in ex:
            z.write(os.path.join(dist_dir, f), "平台插件开发模板/" + f)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="")
    ap.add_argument("--token", default="")
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    version = (a.tag.lstrip("vV") if a.tag else open(os.path.join(ROOT, "VERSION"), encoding="utf-8").read().strip())
    tag = "v" + version
    zp = build_zip(version)
    print("分发包：%s（%.0f KB）" % (zp, os.path.getsize(zp)/1024))
    if a.dry_run: return
    tok = load_token(a.token)

    s, d = api("GET", "/repos/" + REPO, tok=tok)
    if s == 404:
        s, d = api("POST", "/user/repos", {"name": REPO.split("/")[-1], "private": False,
            "description": "一合科技平台插件开发标准模板（脚手架 + 账号级配置 + 打包自检）",
            "has_issues": True, "has_wiki": False}, tok=tok)
        print("已建公开仓库:", (d.get("html_url") if isinstance(d, dict) else REPO))
    elif s == 200 and isinstance(d, dict) and d.get("private"):
        print("[!] 仓库是私有的，平台读不到，请改为 Public")

    if a.push:
        import subprocess
        r = subprocess.run(["git", "-C", ROOT, "push", "-u", "origin", "main"],
                           capture_output=True, text=True, encoding="utf-8")
        print(r.stdout.strip() or r.stderr.strip())
        if r.returncode: sys.exit(1)

    body = {"tag_name": tag, "name": "平台插件开发模板 %s" % tag,
            "body": "平台插件开发模板 %s\n\n解压后按「从这里开始.md」执行，\n或直接上传附件里的示例插件包验证平台安装流程。" % tag,
            "draft": False, "prerelease": False}
    s, d = api("POST", "/repos/%s/releases" % REPO, body, tok=tok)
    if s == 422:
        s, d = api("GET", "/repos/%s/releases/tags/%s" % (REPO, tag), tok=tok)
    if not isinstance(d, dict) or "id" not in d:
        print("建 Release 失败:", s, d); sys.exit(1)
    rid = d["id"]
    # 附件名必须纯 ASCII：中文名会被 GitHub 转成 _v1.0.0.zip，下载直链不可用
    for name, src in [("platform-plugin-template-v%s.zip" % version, zp)]:
        s2, assets = api("GET", "/repos/%s/releases/%d/assets" % (REPO, rid), tok=tok)
        if isinstance(assets, list):
            for x in assets:
                if x.get("name") == name:
                    api("DELETE", "/repos/%s/releases/assets/%d" % (REPO, x["id"]), tok=tok)
        with open(src, "rb") as f: raw = f.read()
        s3, up = api("POST", "/repos/%s/releases/%d/assets?name=%s" % (REPO, rid,
                     urllib.parse.quote(name)), tok=tok, base=UPLOAD, raw=raw)
        print("附件:", name, s3, (up.get("size") if isinstance(up, dict) else up))
    print("Release:", d.get("html_url"))


if __name__ == "__main__":
    import urllib.parse
    main()
