# Outtray

**把 Codex 生成的文件按任务放在一起，点链接就能用熟悉的工具打开。**

在终端里点开 HTML 报告，侧栏却显示一屏源码？几天后想重新跑一遍分析，又得翻聊天记录找脚本和数据？

Outtray 是为 Linux 终端用户设计的 Codex Skill。每次任务都有自己的目录，报告、脚本和数据各有一个链接。

## 用起来是什么样

> 用 Outtray 分析这份访问日志，给我一份能批注的 HTML 报告，附上 Python 脚本和慢请求明细 CSV。

在 Kitty 里按住 **Ctrl + Shift**，左键点击回复中的文件名。

| 点击 | 你会看到 |
| --- | --- |
| `report.html` | 浏览器打开 Outtray Reader。选中文字按 `a` 写批注，下次打开会回到上次读到的位置。 |
| `analyze.py` | Neovim 直接打开脚本。 |
| `slow-requests.csv` | 新终端进入 CSV 所在目录，可以接着用命令行分析。 |

当天的任务在 `~/outputs/` 顶层有快捷入口。午夜只清理快捷方式，原件留在工作空间里。在工作空间之间移动整个任务目录后，原链接仍然可用。

[工作汇报](http://127.0.0.1:8766/?shelf=work)在同一张日历中显示工作日报和周报。点日期读当天的日报，点该行的周报看这一周的汇报。每周从周一开始，周报按结束日期归周，保留实际起止范围。[个人日报](http://127.0.0.1:8766/?shelf=daily)仍可按日期前后翻阅。要跨栏目搜索，选[全部](http://127.0.0.1:8766/?shelf=all)。[如何收录新旧报告](docs/reader.md#mebrew-日报和周报)

## 快速开始

适用于 Linux 桌面。需要 Python 3.12+、[uv](https://docs.astral.sh/uv/)、systemd 用户服务、Neovim、`xdg-open`、`xdg-terminal-exec` 和安装在 `~/.cargo/bin/dufs` 的 [dufs](https://github.com/sigoden/dufs)。推荐使用 Kitty，其他终端可运行 `outtray open 文件路径`。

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
bundle=$(outtray create general guide) &&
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

设备共用报告、版本、批注和进度。局域网入口只接受来自私有 IPv4 地址的连接，不提供 `/open` 或普通文件预览。本机的 `http://127.0.0.1:8766/` 仍可免密访问。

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
