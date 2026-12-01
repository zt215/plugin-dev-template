# 平台插件标准模板（自定义页面形态）

把这份目录复制/脚手架一份，改掉业务逻辑，就是平台能直接安装的插件包。
**开箱即跑**：`python 自测.py` 全过 → `python 打包.py` 出 zip → 上传即可。

- 示例业务：名单批处理（导入 Excel/CSV → 逐条规范化检查 → 导出 Excel）
- 示例业务是**真的能跑**的，不是空壳；改业务时替换 `core/service.py` 的 `process_one()` 即可
- 依赖只用平台白名单里的（flask / pymysql / openpyxl），没有 GUI、不开端口、不写插件目录

---

## 一、30 秒上手

```bash
# 1) 自测（不连平台、不连数据库，用假 auth + 假 DB 跑真实请求）
python 自测.py

# 2) 打包（跑到 dist/ 下，并自动调用平台的 check_plugin_zip.py 自检，结尾必须 0 失败）
python 打包.py

# 3) 上传：平台 → 小工具 → 安装插件 → 选 dist/example-1.0.0.zip
#    或命令行：
python ../install_plugin.py dist/example-1.0.0.zip --user 手机号 --password 密码
```

装完在「小工具」里点开就能用。

### 新建一个自己的插件（推荐，别手工复制）

```bash
cd tools-dev-kit
python 新建插件.py my_tool "我的工具" 🧰
# 会在 plugins/my_tool/ 生成一份已改好 key/名称/图标/表名/模板名的插件，并自动跑一遍自测
```

---

## 二、目录结构

```
plugin-template/
├── plugin.json                # 平台靠它识别插件（key/name/version/blueprint/url_prefix）
├── views.py                   # 蓝图：页面 + 配置接口 + 业务接口（接口契约都在这）
├── store.py                   # 按登录账号存设置/密钥（平台 MySQL，一人一行，互不可见）
├── core/
│   ├── config.py              # 默认配置 + 环境变量 + 参数收敛（白名单键）
│   ├── excel_io.py            # 读名单 / 写结果 / 下载模板（全内存，不落盘）
│   └── service.py             # ★ 业务逻辑（改这里）；COLUMNS 决定表格和导出的列
├── templates/
│   └── example_index.html     # 页面：工具栏 / 设置 / 结果表 / 日志 / 进度条 / 弹窗
├── requirements.txt
├── 自测.py                    # 本地端到端自测（改完代码先跑这个）
├── 打包.py                    # 一键打 zip + 平台自检
└── README.md
```

`自测.py` 和 `打包.py` 是开发工具，**不会打进 zip**。

---

## 三、改成自己的工具：只动 3 个地方

| # | 文件 | 改什么 |
|---|---|---|
| 1 | `core/service.py` | `process_one()` 换成你的业务；`COLUMNS` 改成你的列头（前端表格、导出 Excel 都跟着变） |
| 2 | `templates/<key>_index.html` | 标题文案、按钮名、占位符；表头是循环渲染 `columns`，不用手写 `<th>` |
| 3 | `plugin.json` | `key` / `name` / `icon` / `desc` / `version` |

需要额外的接口就照 `api_run()` 的样子在 `views.py` 里加一个 `@bp.post("/api/xxx")`。

> 页面标题、导出文件名自动取 `plugin.json` 的 `name`；数据库表名自动取 `key`
> （`plugin_<key>_cfg`）—— 这两个都不用改代码。
> 用 `新建插件.py` 生成时，`key`、`name`、`icon`、`url_prefix`、模板文件名、
> Blueprint 名也已经自动改好了，你只需要动第 1、2 项。

---

## 四、已经内置好的能力（别重复造）

| 能力 | 在哪 | 说明 |
|---|---|---|
| **账号级配置/密钥** | `store.py` + `views._public_cfg` | 谁登录填的存谁名下，别人看不到；换电脑登录同一账号免重填。密钥明文只回给本人，响应带 `no-store` |
| **环境变量兜底** | `core/config.py` 的 `ENV_SECRET` | 管理员统一配一份（如 `EXAMPLE_API_KEY`），用户没填就用它，且**不回显明文** |
| **Excel/CSV 导入** | `core/excel_io.read_names()` | 自动识别名称列（公司名称/企业名称/客户名称…），去空去重，只认 xlsx/xlsm/csv/txt |
| **Excel 导出** | `core/excel_io.write_result()` | 内存 BytesIO 直接下载；结果表 + 运行信息表（参数回溯） |
| **长任务不超时** | `views.api_run` + 页面 `pump()` | 前端拆成「逐条请求」，每次只处理一条，跑完即返回；不开后台线程 |
| **结果缓存** | `views._CACHE` | 进程内存、按 `sid` + 登录用户隔离，最多 30 个会话 |
| **连接池友好** | `views._release_db()` | 取完配置立刻归还数据库连接，长任务不占池子 |
| **错误兜底** | 各接口 | 单条出错只标这一条「异常」，整批继续；数据库挂了降级不阻断主流程 |

---

## 五、接口契约

| 方法 | 路径 | 入参 | 出参 |
|---|---|---|---|
| GET | `/p/<key>/` | — | 页面（继承 `plugin_base.html`） |
| GET | `/api/config` | — | 配置 + `_src`（`user`/`env`/空）+ `_saved` + `_saved_at` |
| POST | `/api/config` | `{cfg:{...}, clear:["api_key"]}` | 同上 + `ok` |
| POST | `/api/config/reset` | — | 清空本人记录，返回默认配置 |
| POST | `/api/preview` | 文件（multipart `file`）或 `{text}` | `{count, total, companies, note}` |
| POST | `/api/run` | `{name, index, sid, cfg}` | `{index, row, elapsed}` |
| GET | `/api/export?sid=` | — | xlsx 文件流 |
| GET | `/api/template` | — | 名单模板 xlsx |

前端的 `fetch("api/xxx")` 一律用**相对路径**：同源，自动带平台登录态，不用传 token。

---

## 六、铁律（违反会装不上 / 跑不起来 / 拖垮平台）

| 别做 | 为什么 |
|---|---|
| `from app import ...` | 会把平台 `app.py` 执行第二遍 → 第二个连接池 → 连接只借不还，跑一阵全线 500。要用户/数据库只用 `from auth import ...` |
| 模板叫 `index.html` | 和平台首页撞，渲染到别人的页面。必须 `<key>_index.html` |
| 在页面里画左边栏 / 「返回小工具」 | 平台外壳已经有了，会出现两层导航 |
| `core/` 里 import PySide6 / PyQt / tkinter | 服务器没有图形库，一 import 整个页面 500 |
| 往插件目录写运行数据 | 平台更新是整目录替换，写进去会丢。要持久化走 `store.py`（数据库），临时文件走 `tempfile` |
| 开后台线程常驻 | 热更新会残留线程。长任务用「前端逐条请求」 |
| 写死 `C:\...` 路径 | 服务器是 Linux。要随包带的文件用 `os.path.dirname(__file__)` 拼 |
| 把密钥回传到前端 / 写进导出文件 | 除了本人页面（本人填的），其它地方一律不回显；导出时排除 `SECRET_KEYS` |
| 依赖白名单外的包 | 装不上（不能编译）。白名单：flask、pymysql、openpyxl、pandas、python-docx、PyMuPDF、requests、Pillow、qrcode |

---

## 七、验收清单（交付前逐条勾）

```bash
python 自测.py                 # 必须「全部通过」
python 打包.py                 # 结尾必须「0 失败」
python ../check_plugin_zip.py xx-1.0.0.zip --expect-key <key>   # 打包脚本已自动跑
```

真装一遍（会重启平台，约 3 秒）：

```bash
python ../install_plugin.py xx-1.0.0.zip --user 手机号 --password 密码
```

装完检查：
- [ ] 小工具列表里能看到它，点开是完整界面（不是空白页）
- [ ] 上传一个真实文件 → 能识别出条数
- [ ] 点开始 → 表格逐行回填、进度条和日志都在动
- [ ] 导出 Excel 能打开，列头和页面一致
- [ ] 换一个账号登录：看不到上一个人填的密钥（状态应显示「○ 未填」）
- [ ] 服务重启后再打开，自己的设置还在

---

## 八、常见错误对照

| 现象 | 原因 | 处理 |
|---|---|---|
| `TemplateNotFound` | 模板名和 `render_template` 里的不一致 / 又叫了 `index.html` | 统一成 `<key>_index.html` |
| 页面空白、控制台 404 | `url_prefix` 和 `plugin.json` 不一致 | 两处必须一样 |
| 装上后小工具里没有 | `plugin.json` 的 `key` 不合法（只能字母数字下划线） | 用 `check_plugin_zip.py` 查 |
| 跑一阵所有用户都卡 | 有人 `from app import ...`（双连接池） | 改用 `from auth import ...` |
| 请求 30 秒断开 | 单次请求跑太久 | 拆成逐条请求；别在接口里 sleep 大循环 |
| 样式丢了 / 很丑 | 没继承 `plugin_base.html`，或改了平台 `style.css` | 继承基模板，自定义样式加前缀写在本页 |
| 数据库连接耗尽 | 长任务里一直握着连接 | 参照 `views._release_db()` |
| 更新插件后配置没了 | 写在了插件目录 | 改用 `store.py` |

---

## 九、发布与自动更新（可选）

`plugin.json` 填 `repo`（`owner/repo`）或 `update_url`（返回 `{version, zip, notes}` 的 JSON），
平台就会在「小工具 → 检查更新」里提示新版本，点更新自动下载、备份、替换、重启。

发新版最短路径：改 `version` → `git tag v1.1.0 && git push origin v1.1.0` → GitHub 建 Release、把 zip 传成附件。

> 详见平台目录下的 `小工具插件包开发与自动更新.md`、`插件包格式规范.md`。
