# Phase 0–2 实现边界

Python 3.12+，工作机本地运行。入口统一由 outtray.cli 组合，目录参数均为绝对 pathlib.Path。

* outtray.storage，包根位于 root/{tmp,agent}/<workspace>/YYYY-MM-DD_<slug>，包内 .outtray-id。create(root, workspace, slug, *, temporary=False) -> Path（Python 接口保留原默认值，CLI 默认传 True，--formal 传 False），renew(root, bundle) -> Path，expires_at(bundle) -> float | None，promote(root, bundle_id, workspace=None, name=None) -> Path，locate(root, bundle_id) -> Path，move(root, bundle_id, workspace, name) -> Path（name 含日期），touch_today(root, bundle: Path)，clean_today(root)，dispatch(root, workflow: str, path: Path | None = None) -> dict，handlers(root) -> list[dict]。每条含 name、root（相对字符串）、skill、reader（布尔）、identity。默认 name 和 workflow 均为 agent。读取本机用户配置的 Handler 注册，不执行注册内容。
* outtray.opener，kind(path) -> 'browser'|'nvim'|'terminal'，make_url(root, path) -> str，resolve_url(root, url) -> Path，launch(root, url, dry_run=False)。稳定地址 http://127.0.0.1:8766/open/<id>/<编码相对路径>，使用 storage.locate 和 .outtray-id。HTML 报告链接由上层接管。普通 HTML/PDF 用 http://127.0.0.1:8767/ 。只允许受管包内的安全文件。
* outtray.reader，report_id(path) -> str | None，create_app(root, data, roots: list[Path], *, lan=None) -> FastAPI（roots 为所有已启用 Reader 的绝对目录），GET / 和 /r/{id}。协议 HTML 用 <meta name="outtray:report" content="1">、<meta name="outtray:id" content="稳定ID">、title、article 和有 id 的 section。报告独立可读。浏览器本地服务绑定 127.0.0.1:8766。
* outtray serve-lan 在指定的私有 IPv4 地址上通过 HTTPS 提供 Reader，端口 8766。LanAccess 校验连接来源、Host 和登录会话。只有本机的 outtray serve 注册 /open。
* CLI、Desktop、定时任务、安装、Skill、示例与浏览器集成测试在主分支实现。身份冲突应报错。无共享 output.json。
