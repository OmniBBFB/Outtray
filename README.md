# Outtray

**把 Codex 生成的文件按任务放在一起，点链接就能用熟悉的工具打开。**

在终端里点开 HTML 报告，侧栏却显示一屏源码？几天后想重新跑一遍分析，又得翻聊天记录找脚本和数据？

Outtray 是为 Linux 终端用户设计的 Codex Skill。问答与排障默认在对话中给出结论。只有用户要求文件或任务需要独立成品时才创建交付包。

## 用起来是什么样

> 用 Outtray 分析这份访问日志，给我一份能批注的 HTML 报告，附上 Python 脚本和慢请求明细 CSV。

在 Kitty 里按住 **Ctrl + Shift**，左键点击回复中的文件名。

| 点击 | 你会看到 |
| --- | --- |
| `report.html` | 浏览器打开 Outtray Reader。选中文字按 `a` 写批注，下次打开会回到上次读到的位置。 |
| `analyze.py` | Neovim 直接打开脚本。 |
| `slow-requests.csv` | 新终端进入 CSV 所在目录，可以接着用命令行分析。 |

## 临时交付和正式收纳

“生成报告”默认进入[临时交付](http://127.0.0.1:8766/?shelf=tmp)，保留 7 天。要长期保留，可以直接说“生成正式报告”，或对已有交付说“把刚才的报告保存下来”。Agent 会补齐说明并整包转正，原 Outtray 链接继续有效。

| 用途 | 命令 |
| --- | --- |
| 临时交付到 `~/outputs/tmp/` | `outtray create 工作空间 短名` |
| 正式交付到 `~/outputs/agent/` | `outtray create --formal 工作空间 短名` |
| 从现在起再保留 7 天 | `outtray renew 临时包目录` |
| 补齐 README 后转正 | `outtray promote 包ID` |
| 预览可回收目录 | `outtray expire --dry-run` |

每天零点，Outtray 将到期的已登记临时包移入系统回收站。有批注、日历引用或身份冲突的包会跳过。阅读不续期。正式包保留顶层当日快捷入口，午夜清理旧入口，原件不动。旧版已有交付物不迁移。升级前请把需要长期保存的脚本命令改成 `outtray create --formal`。详见[收纳规则](docs/storage.md)。

要清理临时报告，在[本机书架](http://127.0.0.1:8766/)的报告右侧或正文顶栏点击垃圾桶。核对文件夹路径和报告列表后再确认。**整个任务文件夹都会移到工作机的回收站**，包括同目录的其他报告、脚本和附件。[删除范围和恢复方法](docs/reader.md#删除任务文件夹)

[日报与周报](http://127.0.0.1:8766/?shelf=calendar)共用一张日历。点日期同时查看当天的个人概览和工作日报，点右侧篇数查看该周结束的所有周报。打开个人日报原文可按日期前后翻阅。要跨栏目搜索，选[全部](http://127.0.0.1:8766/?shelf=all)。[如何收录新旧报告](docs/reader.md#mebrew-日报和周报)

## 按轮查看 Codex 补丁

从本机书架点「按轮查看 Diff」，或运行 `outtray link --diff` 获取地址。默认打开最近有补丁的会话。运行 `outtray link --diff "$CODEX_THREAD_ID"` 可打开指定会话中最新一轮有记录的补丁。

要在本机重新打开正在审查的那一轮，直接复制切轮后的浏览器地址，或用 `outtray link --diff "$CODEX_THREAD_ID" --turn "$turn_id"` 生成链接。`turn_id` 是 Codex 记录的完整轮次 ID，页面上的序号只用于显示。带 `?turn=` 的链接在出现新补丁后仍定位到原轮次。找不到指定轮次时，页面会提示并提供「查看最新一轮」选项。

按 `/` 搜索会话，按 `[` 和 `]` 切轮。选中文件后，按 `n` 和 `p` 跳到下一处或上一处改动。按 `z` 放大或还原。点击代码行，按 `c` 输入评论，回车加入草稿。点「复制反馈」可带上该轮链接、路径和行号。草稿只保存在当前页面，离开前先复制。按 `r` 重新读取补丁并保留草稿。

Outtray 只读工作机 Codex 历史数据库里的已完成 `fileChange` 记录。子代理的改动归入原轮次。同一文件的多次编辑按顺序展示，增删行数累计计算。Shell 命令、格式化工具和手动编辑可能没有补丁记录。页面不读取工作目录中的文件，也不会向会话发送消息。局域网阅读器不提供会话列表和补丁接口。

### 在 Windows 和 Linux 使用同一链接

在工作机安装或更新 Outtray 后，运行 `systemctl --user enable --now outtray-alias@8766.socket outtray-alias@8767.socket`。两个入口只绑定回环地址。让 Windows Workspace 在开启反向连接时同时转发 Windows 的 28766、28767 到工作机的 8766、8767。只在信任的电脑使用，本机其他进程也可访问这些内容。

运行 `outtray link --portable --diff`，或用 `outtray link --portable 文件` 获取转发地址。指定轮次时也可加 `--portable`。HTML、PDF、SVG 和 Diff 可以直接预览。Markdown、代码、数据和目录等本地目标只显示在工作机打开的操作说明。Windows 保留了 8766 时，直接粘贴地址应使用 28766。新版 Workspace 会在点击聊天中的 8766 链接时自动换端口。原有工作机链接和 Kitty 分发方式不变。

## 快速开始

适用于 Linux 桌面。需要 Python 3.12+、[uv](https://docs.astral.sh/uv/)、systemd 用户服务、Neovim、`xdg-open`、`xdg-terminal-exec`、用于回收的 `gio` 和安装在 `~/.cargo/bin/dufs` 的 [dufs](https://github.com/sigoden/dufs)。推荐使用 Kitty，其他终端可运行 `outtray open 文件路径`。

安装器会更新用户级 Codex 指令、安装 Skill 和命令，并为 Kitty 配置链接分发。两个本地服务使用 `127.0.0.1:8766` 和 `8767`。**本机其他进程可以读取预览内容，包括归档文件。**

```sh
git clone https://github.com/OmniBBFB/Outtray.git
cd Outtray
python3 install/install.py
```

新开一个 Codex 会话，试试上面的提示词。也可以用仓库自带的示例体验阅读和批注。

<details>
<summary>用示例报告试读</summary>

在仓库根目录运行一次。确保 `~/.local/bin` 在 PATH 中。

```sh
bundle=$(outtray create --formal general guide) &&
  cp examples/guide.html "$bundle/index.html" &&
  printf '# 使用指南\n\n[阅读入口](index.html)\n' > "$bundle/README.md" &&
  outtray check "$bundle/index.html" &&
  outtray link "$bundle/index.html"
```

打开输出的链接或访问[本机书架](http://127.0.0.1:8766/)。按 `?` 查看快捷键。若已收录相同 ID 的示例，直接打开已有报告即可。

Reader 只收录符合[内容契约](docs/reader.md)的 HTML。普通网页、交互原型、PDF 和 SVG 在浏览器里打开。修订前后各打开一次报告，Reader 会保存看到的不同版本，旧批注留在对应版本中。

[自测题库](docs/reader.md#自测题库)也能放进书架。按优先级和掌握情况筛选、随机抽题、展开答案，均使用 Reader 的 8766 端口。已登录的设备共用同一版题库的标记。

</details>

<details>
<summary>在手机或另一台电脑上阅读报告</summary>

默认只在本机提供服务。要从可信局域网访问书架，先安装 OpenSSL，再将示例地址换成这台电脑的内网 IPv4 地址。

```sh
outtray setup-lan 192.168.1.20
systemctl --user enable --now outtray-lan.service
```

按提示设置独立密码。在另一台设备打开命令输出的 HTTPS 地址。首次访问会看到自签名证书提示，核对浏览器中的 SHA-256 指纹与命令输出一致后再输入密码。

设备共用报告、版本、批注和进度。局域网入口只接受来自私有 IPv4 地址的连接。本机的 `http://127.0.0.1:8766/` 仍可免密访问。

如需在另一台设备上预览单文件 HTML，把 `outtray link 文件` 输出的完整本机 `/open/` 链接写入 `~/.config/outtray/lan/previews.txt`，每行一个。访问时将链接开头的 `http://127.0.0.1:8766` 换成上面的 HTTPS 地址，保留原路径。登录后，预览页可运行内联脚本和样式。其他文件默认不可用。删去对应行即可撤销后续访问。

- 改密、更换地址或续期时，重新运行 `outtray setup-lan <内网地址>`，再执行 `systemctl --user restart outtray-lan.service`。重启后需要重新登录。证书有效期一年，地址变化或剩余不足 30 天时重新签发。
- 配置、密码校验值和证书私钥保存在 `~/.config/outtray/lan/`。请勿分享该目录。要复核指纹，运行 `openssl x509 -in ~/.config/outtray/lan/cert.pem -noout -sha256 -fingerprint`。
- 停用局域网访问可运行 `systemctl --user disable --now outtray-lan.service`。

</details>

<details>
<summary>安装细节、升级与停用</summary>

- 仓库请放在不含空格的固定路径。升级或移动仓库后重新运行安装器。安装器保留已有的 `handlers.toml`，将被替换的配置备份至 `~/.local/state/outtray/install/<时间>/`，不会移动旧产物。
- 检测到 Kitty 时自动配置本地包链接。单独更新可运行 `python3 install/kitty_links.py`。移除 `~/.config/kitty/open-actions.conf` 里的 Outtray links 段即可停用。浏览器访问源码和数据链接不会启动应用。
- 8766 提供 Reader 和链接解析，8767 预览整个 `~/outputs/`。已有同名静态预览服务会被复用，请核对配置。只打开可信网页，勿将服务直接暴露到外网。
- 阅读历史、批注和进度保存在 `~/.local/share/outtray/reader.sqlite3`。请使用 SQLite 在线备份，或停服后与原件一起备份。
- 停用 Reader 与每日清理可运行 `systemctl --user disable --now outtray.service outtray-clean.timer`。静态服务 `outputs-preview.service` 可独立停用。恢复安装前设置时，按备份逐项合并其他改动。

</details>

<details>
<summary>检查服务、归档旧文件与运行测试</summary>

```sh
systemctl --user status outtray.service outputs-preview.service outtray-clean.timer
outtray handlers
```

`mebrew` 和 `bilibili-render-pdf` 的注册只声明工作流归属，不会迁移材料或自动发布。

`python3 tools/archive_legacy.py` 默认预览旧目录的迁移计划。检查引用、关闭仍在使用旧路径的程序并备份后，再加 `--apply`。恢复时用 `--restore` 预览，再加 `--apply`。工具调整相对软链接，遇同名目标会停止。文本中的绝对路径和外部引用需单独检查。

```sh
uv sync --frozen
uv run python -m pytest -q
uv run python -m tools.browser_smoke
uv run python tools/probe_tui.py
```

浏览器测试使用 Google Chrome，或先运行 `uv run playwright install chromium`。终端测试需要 Codex CLI，在隔离环境中检查生成的 OSC 8 超链接。

</details>

[收纳协议](skill/CONTRACT.md) · [链接分发](docs/opener.md) · [接入工作流](docs/storage.md) · [设计决策](docs/decisions.md)
