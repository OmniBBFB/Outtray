# Outtray 收纳协议 v1

用户指定路径、已有文件位置与项目正式文档规范优先。独立产物统一归入 ~/outputs/。未确认归属时询问。临时材料放任务临时目录或包内 build/。不在产物目录存放凭据或私密配置。本机回环服务对其他本机进程可读。

## 分发

Outtray 按工作流选择 Handler，并提供默认 Handler。执行 outtray handlers 查询注册，注册表位于 ~/.config/outtray/handlers.toml。优先遵从用户指定的流程，已有产物由归属 Handler 修改。两者冲突时先核对迁移意图。新任务匹配专用 Skill，否则走 agent。每个专用流程自行定义目录、身份、更新与发布规则。使用别人的产物作为输入不改变新任务归属。Reader 能力须单独启用。

## 默认 Handler

每包为 agent/<workspace>/YYYY-MM-DD_<slug>/，日期为本地首次创建日。工作空间取长期项目名或个人领域，跨项目可用 general，名称用中文、字母、数字、下划线和短横线。每件任务按交付目的收纳，允许同包多种文件。续作复用已有包。README.md 列明用途、日期、状态、入口相对链接，有需要再写来源、启动、再生成步骤。按需创建 assets、sources、build、deliverables、src。无 output.json。话题组织可引用多份原件，不重复保存。

- 新建用 outtray create <workspace> <slug>。工具维护 .outtray-id，不手改。当天入口由 create、move 或 outtray touch <目录> 创建。每天按本机日历清理工具创建的旧软链接。正式链接不依赖这些软链接。
- 编辑时保留身份。报告内的稳定 ID 与文件名独立，修改前先访问旧版 Reader 地址保存快照，修改后校验并访问新版。移动前检查目标、引用、相对资源和冲突，再执行 outtray move <包ID> <workspace> <含原日期的新目录名>。移动后校验原 ID、入口和资源。包内普通文件改名后重新生成链接。跨 Handler 移交按双方规则处理。
- 派生新内容用 create，按需复制正文，生成新报告 ID 并标注来源。不要复制身份文件。重复 ID 应查明原件，不能随意覆盖。
- archive/ 不参与 Reader 发现，归档会使当前链接失效。迁移先列出映射与引用影响，遵照用户授权，保留原件、身份和相对结构。删除须经授权。
- HTML 报告遵循 Reader 内容契约。普通 HTML、PDF、SVG 经浏览器打开，文本和源码用 Neovim，数据、媒体及其他文件在目录打开终端。对话用 outtray link 返回的 HTTP 地址。Kitty 负责直接分发，非网页目标的 HTTP 请求只返回 204。
- 规则变更记录原因、兼容影响与迁移方法，重复例外提交修订建议。未经同意不改全局协议。
