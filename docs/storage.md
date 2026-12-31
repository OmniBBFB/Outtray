# 收纳与工作流分发

默认 Handler 为 `agent`，由 `outtray` Skill 处理。每个工作空间可以跨多个主题。每个交付包保留一份原件，分类、话题和阅读状态都可以变化。

## 交付类型

独立报告、文档和试用原型默认由 `outtray create <workspace> <slug>` 存入 `~/outputs/tmp/<workspace>/YYYY-MM-DD_<slug>/`。一个包只放同一交付目的的成品及必要资源。验证脚本、日志、截图和草稿等过程文件放在 `/tmp/` 的任务目录内。用户指定路径、项目规范、已有位置和专用工作流优先。

临时包和正式包共用包 ID 与 Reader 契约。临时包无需 README，也不建顶层快捷方式。每个临时包在 `$XDG_STATE_HOME/outtray/<根路径指纹>/` 单独登记目录身份和到期时间。创建、实质更新后执行 `outtray touch <包目录>` 或手动执行 `outtray renew <包目录>`，各自从当时起算 7 天。查看报告不改变期限。

`outtray-clean.timer` 每日零点执行快捷方式清理和 `outtray expire`。用 `outtray expire --dry-run` 检查到期列表。只回收登记与真实目录匹配、ID 唯一且已到期的临时包。任一报告有批注、日历引用或报告 ID 冲突都跳过整包。使用 `gio trash`，失败时不直接删除。恢复后无自动到期登记，可显式续期或转正。Reader 保留历史快照，方便恢复后找回进度。

用户要保留临时交付时，Agent 先核对整包，补齐 README 和必要资源。读取 `.outtray-id` 后执行 `outtray promote <包ID> [--workspace 工作空间] [--name 含原日期的新目录名]`。工具拒绝覆盖。转正后核验旧链接和包内引用，更新使用绝对路径的调用方。

## 正式包

明确需要正式交付时执行 `outtray create --formal <workspace> <slug>`。已有正式包无需迁移。

`~/outputs/agent/<workspace>/YYYY-MM-DD_<slug>/` 的日期采用工作机首次创建时的本地日期。工作空间和短名用中文、字母、数字、下划线或连字符。工具创建包时写入一行 32 位小写十六进制 UUID 到 `.outtray-id`，同时建立当日入口。交付时补充 README 和实际产物。无需 output.json。

- 修改原包时保留包 ID 和报告 ID，更新 README 后刷新当日入口。
- 移动或改名时保留原日期和 ID。先核对调用者、绝对路径和包外引用。使用 move，更新链接并验证。工具拒绝覆盖目标，且不改写正文中的路径。
- 分叉时新建包，复制需要的内容并重新分配报告 ID。不要复制身份文件。同一 ID 出现两次时查询会报错，先核对哪一份是原件。
- 包引用通过扫描确定当前路径。文件在包内改名后，应更新相对链接和对应交付链接。个别文件的独立追踪依赖对应的内容协议。

## 当日入口

根目录的同名软链接指向真实包。重名时依次追加 `-2`、`-3`。当日创建或通过 touch_today 重新登记的入口会持续到下一个本地日。清理程序只处理工具记录的旧链接，会检查目标、inode 和状态变更时间。自行替换的链接保留。记录存在 `$XDG_STATE_HOME/outtray/<根路径指纹>/today.json`，默认状态目录为 `~/.local/state`。状态丢失时保留已有链接。正式链接不依赖软链接。

## 新增 Handler

在 `~/.config/outtray/handlers.toml`（支持 XDG_CONFIG_HOME）按需添加多条声明。例如以下两个条目仅说明配置格式，不会执行发布或移动操作。

```toml
[[handlers]]
name = "bilibili-render-pdf"
skill = "bilibili-render-pdf"
root = "shizhi"
identity = "opaque"
reader = false

[[handlers]]
name = "mebrew"
skill = "mebrew"
root = "mebrew"
identity = "delegated"
reader = true
```

每个 Handler 独占根目录下一层真实目录。名称和 Skill 不得与其他条目冲突。`agent`、`tmp` 和 `archive` 已保留。分发时可按名称或 Skill 选择。修改已有产物时先确定路径所属 Handler，显式指定冲突会报错。读取注册表不会执行命令，专用流程仍由 Agent 加载对应 Skill 执行。

- `opaque` 为默认，专用流程保留全部内部身份。
- `delegated` 表示由专用流程负责引用解析。本版仅声明此能力，尚无通用解析适配器。
- `native` 表示沿用默认两级目录布局和身份标识，可通过包 ID 定位。移动仍由所属 Handler 处理。
- `reader` 默认为 false。选择 true 后，重启 Reader 以扫描此根目录中符合其内容契约的报告。报告 ID 与工作流内部的身份彼此独立。
