# 上传到 GitHub 的模板格式与要求

> 适用对象：要给「周计划系统 → 小工具」开发插件、并把插件发到 GitHub 供平台**安装 / 检查更新**的人。
> 本文件是发布侧的规范；插件包本身怎么写，另见 `插件包格式规范.md` 与 `plugin-template/README.md`。
> 最近更新：2026-12-02（按 `zt215/phone-plugin`、`zt215/plugin-dev-template` 两个真实仓库验证过）。

---

## 0. 一句话结论

**GitHub 上要同时有「一份能当插件装的源码」和「一个带 zip 附件的 Release」**：

| 位置 | 平台用它做什么 | 硬性要求 |
|---|---|---|
| 仓库源码（默认分支 `main`） | 没有 Release 时，平台退而下载 `archive/refs/heads/main.zip` 或 tag 源码包 | **根目录必须有 `plugin.json`**；仓库必须 **Public** |
| Release 的 `releases/latest` | 「检查更新」读它的 `tag_name` 和第一个 `.zip` 附件 | tag 必须是 `v<plugin.json version>`；附件名纯 ASCII；**只放一个 zip** |
| Release 的 zip 附件 | 「从 GitHub 安装」优先下载它 | zip 内 `plugin.json` 在根目录或只套一层；顶层目录名建议 = `key` |

> 平台用的是**未认证**的 GitHub API（每小时 60 次/IP）。所以仓库必须公开，
> 私有仓库、需要登录才能读的 Release 都读不到。

---

## 1. 标准仓库目录（插件仓库，直接照抄）

```
<repo-name>/                     ← 仓库根，就是 git 根
├── .gitignore                   ← 必填，见第 4 节
├── plugin.json                  ← 必填，且必须在根目录（平台按此找入口）
├── views.py                     ← 形态 B：蓝图 bp；形态 A 则改为 command/entry
├── store.py                     ← 可选：账号级配置（按 user_id 隔离）
├── requirements.txt             ← 只列白名单依赖
├── core/                        ← 可选：业务逻辑
│   ├── __init__.py
│   └── ...
├── templates/<key>_index.html   ← 必填（形态 B），文件名不能叫 index.html
├── tools/
│   ├── publish_github.py        ← 一键打包 + 建 Release + 传附件
│   └── selftest.py              ← 可选：不连平台的本地自测
├── README.md                    ← 必填：安装方式、更新规则、密钥说明
└── 插件说明.md                  ← 可选：打进发布包的完整说明
```

**最小可装版本**（只有一个页面时也够）：

```
<repo>/
├── .gitignore
├── plugin.json
├── views.py
├── requirements.txt
└── templates/<key>_index.html
```

> 反例：把插件包解压后的 `phone/` 目录整层放进仓库根（`repo/phone/plugin.json`）——
> 「上传 zip」能装，但「从 GitHub 安装」下载的源码 zip 里 `plugin.json` 在 `phone/` 下，
> 平台只认**根目录或套一层**，多一层就找不到入口。仓库根请直接放 `plugin.json`。

**非插件仓库**（如模板分发包、纯文档）不要放 `plugin.json`，
也不要把这个仓库地址填进平台的「从 GitHub 安装」；这类仓库只用来发 Release 附件给人下载。

---

## 2. `plugin.json` 格式

```json
{
  "key": "phone",
  "name": "企业联系电话获取与验证",
  "icon": "📞",
  "version": "1.2.0",
  "desc": "一句话说明",
  "author": "一合科技",
  "blueprint": "views:bp",
  "url_prefix": "/p/phone",
  "timeout": 900
}
```

| 字段 | 必填 | 要求 |
|---|---|---|
| `key` | ✅ | 只含字母/数字/下划线，1~40 位；**全局唯一**，更新时不能改，否则平台当成另一个工具 |
| `name` | ✅ | 显示名，中文可以 |
| `version` | ✅ | 建议 `1.2.3`；**每次发版必须改**，否则平台认为「已是最新」 |
| `blueprint` | 形态 B ✅ | `模块:变量`，如 `views:bp`；`views.py` 里必须有 `bp` |
| `url_prefix` | 形态 B ✅ | 以 `/` 开头，建议 `/p/<key>`，与 `plugin.json` 的 key 对应 |
| `templates/` | 形态 B ✅ | 文件名必须是 `<key>_index.html`，**不能叫 `index.html`** |
| `icon` / `desc` / `author` / `timeout` | ⬜ | 选填 |

形态 A（通用页：上传文件 → 跑命令 → 下结果）用 `command` + `entry` + `accept`，
并且 `command` 里要用到 `{input}` / `{output}`，详见 `插件包格式规范.md` 第 2 节。

---

## 3. tag 与 Release 规则（最容易错）

| 项 | 要求 | 原因 |
|---|---|---|
| tag | **`v` + `plugin.json` 的 version**，如 `1.2.0` → `v1.2.0` | 平台 `lstrip("vV")` 后当版本号；写成 `release-1.2` 会比对失败 |
| Release 状态 | 非 draft、非 prerelease | `releases/latest` 不返回草稿和预发布 |
| 附件名 | **纯 ASCII**，建议 `<repo>-v<version>.zip`，如 `phone-plugin-v1.2.0.zip` | 中文名会被 GitHub 改坏（实测 `平台插件开发模板_v1.0.0.zip` → `_v1.0.0.zip`），下载直链失效 |
| 附件数量 | **一个 Release 只放一个 `.zip`** | 平台遍历 assets 取**第一个** `.zip`；放源码包/示例包会被误当更新源 |
| 附件内容 | zip 内 `plugin.json` 在根目录或只套一层；顶层目录名 = `key` 最稳 | 平台 `_install_plugin_dir()` 只向下找一层 |
| 附件体积 | ≤ 60 MB | 平台安装上限；`.venv` 一进去就几百 MB，会下载超时 |
| 附件里不能有 | `../` 越界路径、多个 `plugin.json`、`.exe/.dll/.pyd` | 会被拒或告警 |

**版本比较**：平台把 `1.2` 和 `1.2.0` 视为相同，`1.2.0-rc.1` 排在 `1.2.0` 前。
只改代码不改 `version`，即使重新发 Release，平台仍显示「已是最新」。

**发新版的标准动作**：

```bash
# 1. 改 plugin.json 的 version（必须！）
# 2. 本地自检
python tools/selftest.py
python ../check_plugin_zip.py dist/<key>-v<version>.zip --expect-key <key>

# 3. 一键发布（读 plugin.json → 打包 → 建仓库 → 建 Release → 传附件，幂等）
python tools/publish_github.py --push
```

脚本会做：仓库不存在则建 **Public** 仓库 → `tag = v<version>` → 建 Release（tag 已存在则复用并覆盖同名附件） → 上传 zip。
token 从 `--token` / 环境变量 `GITHUB_TOKEN` / `tools/github_token.txt` 读取，**token 文件绝不入库**。

---

## 4. 必须提交 / 必须排除

`.gitignore` 最小内容（照抄）：

```gitignore
# 运行数据与密钥（绝不入库）
config.json
*_token.txt
github_token.txt
.env
.venv/
venv/
env/
__pycache__/
*.py[cod]
dist/
build/
out/
*.zip
*.exe
.DS_Store
.idea/
.vscode/
.workbuddy/
```

| 类别 | 说明 |
|---|---|
| ✅ 必须提交 | `plugin.json`、`views.py`、`templates/`、`requirements.txt`、`README.md`、`tools/publish_github.py`、`core/`、`store.py` |
| ❌ 绝对不能提交 | 任何真实 Key / Cookie / token、`config.json`（含高德 Key 等）、`.venv/`、打好的 `*.zip`、`*.exe`、`__pycache__/` |
| ⚠️ 平台会自动忽略 | `.venv` / `dist` / `__pycache__` / `.git` / `*.pyc` / `*.log`，但**别依赖它**，自己排掉才不会撑大仓库 |

**凭据怎么给**：页面里按登录账号填（存平台数据库，别人看不到），
或服务端设环境变量（`AMAP_KEY` / `BAIDU_AK` / `PHONE_BIZ_COOKIE`）做全公司兜底。
环境变量不回显明文，页面填的优先级更高。

---

## 5. 代码侧硬性约束（简表）

完整版见 `插件包格式规范.md` 第 3 节，这里列发布时最常被拒的：

- 依赖**仅**：`flask`、`pymysql`、`openpyxl`、`pandas`、`python-docx`、`PyMuPDF`、`requests`、`Pillow`、`qrcode`；
  其余一律标准库（`lxml` 不在白名单，用 `html.parser`）。
- 禁止 `from app import ...`、禁止 `app.run()`、禁止 GUI 库、禁止 `Thread(` 常驻后台线程。
- 长任务拆成**前端逐条同步请求**；结果存内存 / 平台数据库，不往插件目录写运行数据。
- 不写死绝对路径；名单只写 `tempfile` 临时目录，用完即删；Excel 用 `BytesIO` 下载。
- 数据库连接用 `auth.get_db()`，取完配置立刻归还连接池，避免长抓取占住连接。

---

## 6. 平台实际怎么读（排查时对着看）

| 平台动作 | 读的 GitHub 地址 |
|---|---|
| 从 GitHub 安装 | `GET /repos/{owner}/{repo}` → 取 `default_branch`；`GET /repos/{repo}/releases/latest` → 第一个 `.zip` 附件 |
| 没有 Release 附件 | `https://github.com/{repo}/archive/refs/tags/{tag}.zip` |
| 连 Release 都没有 | `https://github.com/{repo}/archive/refs/heads/{default_branch}.zip` |
| 检查更新 | `GET /repos/{repo}/releases/latest` → `tag_name` 去 `v` → 与本地 `plugin.json version` 比 |
| 更新下载 | 同一个 `releases/latest` 的第一个 `.zip` 附件的 `browser_download_url` |

安装成功后平台把 `{owner}/{repo}` 写进 `plugin_meta.repo`，以后点「检查更新」就走这条线。
**换仓库名 / 换 owner 后，要在平台重新「从 GitHub 安装」一次**，否则仍指向旧仓库。

---

## 7. 发布前验收清单（逐项打勾）

- [ ] 仓库是 **Public**，默认分支 `main`
- [ ] 仓库根目录有 `plugin.json`，`key` 没变、`version` 已比上一版大
- [ ] `python check_plugin_zip.py <zip> --expect-key <key>` → **10 通过 / 0 警告 / 0 失败**
- [ ] `python 自测.py`（模板自带）全过
- [ ] `tag = v<version>`，Release 非草稿、非预发布
- [ ] Release 只有**一个** zip 附件，名字纯 ASCII，大小 ≤ 60 MB
- [ ] 下载的 zip 里 `plugin.json` 在根或只套一层，顶层目录 = key
- [ ] 递归看一遍 `git ls-files`：没有 `.venv` / `config.json` / token / `*.zip`
- [ ] `releases/latest` 用未登录态（无 token）也能读到，附件直链 200 可下载
- [ ] 在平台点一次「从 GitHub 安装」+「检查更新」，确认能装、能显示新版本

---

## 8. 常见错误对照（截图那张表 + 实测补充）

| 现象 | 根因 | 修法 |
|---|---|---|
| 平台永远显示「已是最新」 | 只改代码没改 `plugin.json version`，或 tag 没跟着升 | version 与 tag 同步升 |
| 装不上，提示找不到入口 | 源码 zip 里没有根目录 `plugin.json`（多套了一层目录 / 仓库放错了位置） | 把 `plugin.json` 提到仓库根 |
| 「读不到这个仓库」 | 仓库是 **Private** | 改 Public |
| 下载超时 / 仓库几百 MB | 把 `.venv`、`dist`、`*.zip` 提交了 | `.gitignore` 排掉，必要时清历史 |
| 附件下载 404 / 名字变成 `_v1.0.0.zip` | Release 附件用了中文名 | 删掉重传纯 ASCII 名 |
| 平台更新时下到错包 | 一个 Release 放了多个 `.zip`（示例包、源码包） | 只留插件包一个附件，其他东西放仓库源码 |
| 撞上 API 频率限制 | 未认证请求 60 次/小时/IP，插件多了会撞 | 错峰检查，或先在平台手动上传 zip |
| tag 指向旧 commit | 发完 Release 又补了 README / 脚本 | 补 push 后把 tag ref 同步到最新 commit |

---

## 9. 两个可直接参考的真实仓库

| 仓库 | tag | 附件 | 说明 |
|---|---|---|---|
| `zt215/phone-plugin` | `v1.2.0` | `phone-plugin-v1.2.0.zip` | 插件仓库（根目录 `plugin.json`，平台可直接装） |
| `zt215/plugin-dev-template` | `v1.0.0` | `platform-plugin-template-v1.0.0.zip`、`example-plugin-v1.0.0.zip` | 非插件仓库，只发模板/示例包给人下载 |
| `zt215/workcompare-plugin` | `v1.0.0` | `workcompare-plugin-v1.0.0.zip` | 另一个已上线的插件仓库，同样是这套结构 |

> 模板仓库带了**两个** zip 附件（模板分发包 + 示例插件包），因为它是给人下载的资料库，
> 不会被平台当插件安装；**插件仓库请务必只放一个 zip**。

---

## 10. 给 AI / 外包开发者的交付指令模板

直接复制下面这段给对方：

```
按「GitHub上传格式与要求.md」和「插件包格式规范.md」做，交付：
1) 一个 Public 的 GitHub 仓库，根目录有 plugin.json（key=<key>，version=<ver>），
   默认分支 main，.gitignore 排除 .venv / config.json / token / *.zip；
2) 一个 tag = v<ver> 的 Release，非草稿非预发布，只带一个纯 ASCII 名的 zip 附件，
   附件内 plugin.json 在根目录或只套一层，顶层目录名 = key；
3) check_plugin_zip.py 必须 0 失败，自测.py 全过；
4) 提供仓库地址、Release 链接、附件直链，以及本机留的 tools/publish_github.py。
密钥一律不入库，页面按登录账号填或走环境变量。
```
