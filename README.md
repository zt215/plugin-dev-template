# 平台插件开发模板（一合科技）

给平台（周计划系统 / 小工具）开发插件的标准起点：**能直接跑、能直接装**。

- 一键新建：`python 新建插件.py my_tool "我的工具" 🧰`
- 完整手册：`plugin-template/README.md`
- 30 秒上手：`从这里开始.md`
- 界面预览：`模板界面预览.png`
- **发布到 GitHub 的格式与要求**：`GitHub上传格式与要求.md`（仓库结构、tag / Release 规则、附件名、.gitignore、验收清单）

## GitHub 上的东西

| 位置 | 内容 |
|---|---|
| 源码（本仓库，Public） | 模板本体 + 脚手架 + 平台自检脚本 + 说明 |
| Release 附件 `platform-plugin-template-v<ver>.zip` | 发给开发者的完整分发包（含示例插件包、预览图）。本地同名文件是 `平台插件开发模板_v<ver>.zip`，**上传 Release 时用纯 ASCII 名**，中文名会被 GitHub 改坏 |
| Release 附件 `example-plugin-v<ver>.zip` | 模板直接打出来的样例插件包，可上传平台验证 |

> 本仓库**不是插件**，根目录没有 `plugin.json`；平台里请装示例插件包，
> 或用脚手架生成的新插件仓库（那个仓库根目录必须有 `plugin.json`）。

## 发布注意（平台从 GitHub 装插件的坑）

1. tag 必须 `v<plugin.json version>`，如 `v1.0.0` → 版本号 `1.0.0`
2. 改了代码一定要改 `plugin.json` 的 `version`，否则平台永远显示「已是最新」
3. 仓库必须 **Public**（平台用未认证请求读 GitHub）
4. 插件仓库根目录要有 `plugin.json`，否则源码 zip 找不到入口
5. `.venv/` / `__pycache__` / `config.json` / 密钥文件一律 `.gitignore`
