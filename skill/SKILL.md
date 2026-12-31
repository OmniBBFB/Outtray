---
name: outtray
description: 判断是否交付文件，管理临时交付、延期和正式收纳。用于选择工作流、创建或修改产物包、移动归档、生成可点击链接、生成 Outtray Reader HTML 报告及排查打开问题。涵盖 ~/outputs/ 下的交付。
---

# Outtray

问答、分析、调研、排障默认在对话中答复。分享某一轮的代码改动时，用 `outtray link --diff "$CODEX_THREAD_ID" --turn "$turn_id"` 生成直达链接，填写已核实的完整轮次 ID。只有会话 ID 时用 `outtray link --diff "$CODEX_THREAD_ID"` 并说明会打开最新有补丁的一轮。

处理产物前先读 `~/outputs/CONTRACT.md`。验证脚本、临时截图和草稿写入 `/tmp/` 下的任务目录，禁止放入交付包。用户需要文件或任务必须有独立成品才继续。入口命令是 `~/.local/bin/outtray`。项目正式文档和代码留在项目，已有文件或用户指定位置优先。归属有实际歧义时先问。不要为了生成链接而复制原件。

生成 MeBrew 日报、周报或工作日报合辑时，先查 `outtray dispatch mebrew`。已启用默认 MeBrew 书架时，按 [Reader 的日期规则](reader.md#mebrew-日报和周报) 查找同一期的 HTML 或引用。个人日报、工作日报和周报按类型分别收录，共用“日报与周报”日历。多日合辑的章节 ID 用 `day-YYYY-MM-DD`。跨批次的前后篇由 Reader 计算。

1. 先确定工作流。已有产物用 `outtray dispatch --path 文件`，新任务用 `outtray handlers` 查匹配的 Skill，按用户指示选定。遇到专用流程，读取对应 Skill 与收纳协议，保留其原生身份和目录。不要递归调用自己。MeBrew 日常记录无需创建交付包。选用 B 站讲义工作流时遵守现有材料库协议，发布须另有授权。
2. 普通交付先找已有任务。用户说“生成报告”或要临时预览时用 `outtray create 工作空间 短名`，默认临时保留 7 天，交付时说明期限。明确正式或长期保留才用 `outtray create --formal 工作空间 短名`。只把成品和必要依赖写入返回目录。修改或转正已登记的临时包前先执行 `outtray renew 包目录` 防止到期回收。实质更新后执行 `outtray touch 包目录`。手动延期用 renew。
   用户要保留临时成果时，核对整包和引用，按契约补全 README.md、必要依赖和使用说明，默认不改正文。读取包的 `.outtray-id`，执行 `outtray promote 包ID`，按需附加 `--workspace 工作空间` 或 `--name 含原日期的目录名`。核验原 ID、旧链接和相对资源。不要复制建包。普通移动、派生、归档遵守契约。
3. 临时与正式报告都遵循 Reader 协议。生成以阅读为目的的 HTML 时先读本 Skill 的 `reader.md`，参考 `template.html`。新报告用 `python3 -c 'import uuid; print(uuid.uuid4().hex)'` 产生唯一 ID，替换模板标记。执行 `outtray check 文件`。普通交互页面不加报告标记。
4. 每个主要文件单独执行 `outtray link 文件`，用 `curl --noproxy '*' -fsSL -o /dev/null "$url"` 核验地址，报告检查是否进入 /r/。409 时排查重复 ID，禁止悄悄给原件换 ID。服务异常先查 `systemctl --user status outtray.service outputs-preview.service`。专用 Handler 未注册通用打开能力时使用其原生入口。
5. 最终用已核验的 HTTP 地址作为可点击 Markdown 链接。在 Kitty 中用 Ctrl+Shift+左键打开。文本、代码、数据、媒体及目录用 `outtray open --dry-run "$url"` 确认目标应用，HTTP 204 表示没有浏览器页面。其他终端可提供 `outtray open` 命令。无法使用 HTTP 时给可复制命令并说明原因。外部 HTTP(S) 链接直接使用。仅在用户要求打开时执行 `outtray open 文件`。
