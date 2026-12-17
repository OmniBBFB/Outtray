# Outtray

Outtray 帮助 Agent 按工作流保存交付物，并把结果交给浏览器、Neovim 或终端。阅读报告由内置的 Outtray Reader 收录。入口是 Codex Skill，命令行也可独立使用。

[初版决策记录](docs/decisions.md) · [收纳协议](skill/CONTRACT.md) · [工作流接入](docs/storage.md) · [链接规则](docs/opener.md) · [Reader HTML 契约](docs/reader.md)

## 在 Linux 桌面安装

需要 Python 3.12+、uv、systemd 用户服务、xdg-open、xdg-terminal-exec、一个可用终端、Neovim，以及安装在 `~/.cargo/bin/dufs` 的静态文件服务。项目放在不含空格的稳定路径。确认本机 8766、8767 可用。已有同名静态预览服务会被复用，请先核对其配置。

```sh
python3 install/install.py
systemctl --user status outtray.service outputs-preview.service outtray-clean.timer
outtray handlers
```

安装器同步锁定依赖，安装命令并在检测到 Kitty 时配置链接分流，安装 Skill、契约、默认 Handler 配置和用户服务，更新 Codex 与 outputs 中的 AGENTS.md 受管段。旧 output-management 入口保留为兼容指引。被替换的文本保存在安装器打印的 `~/.local/state/outtray/install/<时间>/`。安装不移动任何旧产物。升级时重新运行安装器，已有 handlers.toml 保留。运行目录依赖本仓库，移动仓库后须重新安装。

## 首次使用

在仓库根目录执行一次以下示例。已有同 ID 报告时先更换示例中的报告 ID。

```sh
bundle=$(outtray create general guide) || exit 1
cp examples/guide.html "$bundle/index.html"
printf '# 使用指南\n\n[阅读入口](index.html)\n' > "$bundle/README.md"
outtray check "$bundle/index.html"
outtray link "$bundle/index.html"
outtray link "$bundle/README.md"
outtray open --dry-run "$bundle/README.md"
```

单独更新 Kitty 规则可执行 `python3 install/kitty_links.py` 启用[本机产物直达](docs/opener.md)，从终端超链接直接进入 Neovim 或终端。

访问 [书架](http://127.0.0.1:8766/)，选中文字按 a 添加批注。按 ? 查看快捷键。每次正式修订前后打开一次报告以保存各版本。入口按需扫描，无需导入。只保存每次观察到的不同内容，不捕获编辑器每一次保存。

`outtray link` 输出适用于对话的 HTTP 地址。普通 HTML、SVG、PDF 转到静态预览。在 Kitty 用 Ctrl+Shift+左键点击，文本和源码交给 Neovim，数据、媒体及目录定位到终端。没有接入的终端可运行 `outtray open 文件路径`。包改名或跨工作空间移动时用 `outtray move <id> <workspace> <日期_新名>`。使用 `outtray touch <目录>` 刷新当日入口。手动查询归属可用 `outtray dispatch --path <文件>`。

## 运行边界

- 8766 是 Outtray 入口，8767 独立预览原始内容。两者均只应监听 127.0.0.1，不提供本机账户间隔离。静态服务覆盖整个 outputs 含 archive。仅打开可信原始页面。切勿将服务直接暴露到外网。
- Reader 只显示经过清理的正文。交互原型保留为普通 HTML。备份原件时同时备份 `~/.local/share/outtray/reader.sqlite3` 中的阅读历史。服务启用时使用 SQLite 在线备份或先停服务。
- 每个工作流拥有自己的原件。内置的 mebrew 和 bilibili-render-pdf 注册仅提供分发声明。已有专用工作目录和发布流程保持原样。归属有冲突就先检查，不能让默认 Handler 覆盖它们。
- 停用可执行 `systemctl --user disable --now outtray.service outtray-clean.timer`。静态服务可独立停用。恢复旧设置时按安装备份逐项合并，保留安装后的其他改动。要停用 Kitty 分流，移除 open-actions.conf 中的 Outtray links 段。

## 归档和验证

`python3 tools/archive_legacy.py` 默认只打印迁移计划。确认应用未使用旧路径、检查绝对引用并备份后加 `--apply`。仅处理旧的四个约定目录，遇同名目标停止。恢复用 `--restore` 先预览，再加 `--apply`。相对软链接随位置调整，文本中的绝对路径及外部引用须另行核对。

```sh
uv sync --frozen
uv run python -m pytest -q
uv run python -m tools.browser_smoke
uv run python tools/probe_tui.py
```

浏览器验证使用已安装的 Google Chrome，或先执行 `uv run playwright install chromium`。终端探针需要 Codex CLI，在隔离 HOME 中向回环地址上的模拟响应服务发送测试提示，显示实际终端输出的 OSC 8 链接。实际点击由终端接管。
