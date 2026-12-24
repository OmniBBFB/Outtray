# Outtray Reader · HTML 内容契约 v1

当用户需要可批注的长文报告时，Agent 在启用 Reader 的工作流目录里直接写入完整的 UTF-8 HTML 文件。先用临时扩展名写完再改名，防止收录中间稿。普通网页、交互式原型和草稿不添加 Reader 标记。

## 最小报告

```html
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="outtray:report" content="1">
  <meta name="outtray:id" content="b830287091724a08a3cb2a71aeb078f1">
  <title>构建流程复盘</title>
</head>
<body>
  <h1>构建流程复盘</h1>
  <article>
    <section id="observations">
      <h2>观察</h2>
      <p>这里放可直接阅读的正文。</p>
    </section>
  </article>
</body>
</html>
```

- 每份新报告用 `python3 -c 'import uuid; print(uuid.uuid4().hex)'` 生成独立 ID，替换示例值。ID 长 1–100 个字符，仅允许 ASCII 字母、数字、下划线、连字符。不要使用会随路径、标题或版本变化的值。
- 续写、重命名或跨已注册目录移动同一份报告必须保留 ID。派生独立报告时更换 ID。多个活动文件共用 ID 时，书架会显示冲突路径，直接打开返回 HTTP 409。不要把旧版副本留在扫描范围内。
- 使用 `.html` 或 `.htm`，把两个 meta 放在 head 起始处，协议标记须在前 64 KiB 内。必须有非空 title、一个 article 和至少一个 section，各节的 id 非空且唯一。优先采用简短稳定的英文标识。所有需要批注的文字都放在 section 内，首个标题用作目录。页面主标题由 Reader 按 title 显示，独立阅读用的 h1 放到 article 外。
- 正文支持段落、列表、表格、引文、折叠区、代码块和 HTTP(S) 来源链接。图片、样式、脚本和嵌入式应用不进入阅读视图。图表请附文字或表格说明。需完整交互时另交付普通 HTML。

同一书架中的报告可直接互链。使用 `/r/报告ID`，或加上 `#block-章节ID` 跳到指定章节。这样从局域网打开链接时会沿用当前地址、端口和登录状态。

## 自测题库

需要标记掌握程度时，在报告的 `article` 中使用下列结构。Reader 自动生成自测控件，原文无需脚本。题库与普通报告共用书架、批注和登录入口。

```html
<section id="intro" data-study="tools-practice">
  <p>先说出处理顺序，再打开答案核对。</p>
</section>
<section id="Q01" data-priority="P0" data-topic="工具调度">
  <p><strong>P0</strong> · Q01 · 工具调度</p>
  <h2>有依赖关系的工具，哪些能先执行？</h2>
  <details>
    <summary>查看参考答案</summary>
    <p>先找出所有入度为零的工具。一个工具成功后，再更新下游工具的未完成依赖数。</p>
  </details>
</section>
```

首节 ID 用 `intro`，`data-study` 填稳定的题库名。每题用独立的同级 section，题号和题库名遵循报告 ID 的字符规则。用 `data-topic` 标出主题，`data-priority` 可填 `P0`、`P1` 或 `P2`。建议将优先练习的题设为 P0，点击“显示全部”可查看所有题目。

掌握情况按报告、版本和题号保存在 Reader 数据库里。同一版题库在本机和登录后的局域网设备之间共享进度。页面底部可导出 JSON。若换版后题库名和整组题号仍一致，可在新版导入。确认导入或清除会影响所有设备上的当前版本。旧版标记仍可从版本菜单查看。

## 阅读和状态

打开书架或报告时，Reader 扫描注册根目录，跳过隐藏项和软链接。直接打开地址为 `/r/<报告 ID>`。每次扫描看到新内容时，按原始 HTML 的 SHA-256 保存清理后的阅读快照。未被扫描到的修改不会自动生成版本。删除原件或移出扫描范围后，历史数据保留在库内，恢复原 ID 的文件后可重新查看。

书架按 `/` 搜索标题。阅读时按 `?` 查看快捷键。用 `j/k` 滚动、`d/u` 翻半屏、`gg/G` 跳转首尾、`[/]` 切换章节。选中同一节内文字按 `a`，写入批注或留空保存高亮。点击引文回到原处。高亮依赖浏览器 CSS Custom Highlight API。

进度按滚动百分比保存，批注按章节和选区保存。每个版本独立，旧版批注通过版本下拉框查看。请备份数据目录中的 `reader.sqlite3`，它包含阅读快照、自测标记、进度和批注。

本机回环入口免登录。可另行启用局域网 HTTPS 服务，登录后读取同一书架，更新同一份批注和进度。将报告链接的 `http://127.0.0.1:8766` 换成设置时输出的 HTTPS 地址，保留原路径和版本参数。普通文件预览和桌面分发仍限本机。

## 集成验收

书架 `#search` 和 `.card`，正文 `article#report section[id]`，章节 DOM ID 加 `block-` 前缀。选中正文后点击 `#note-add`，填写 `#note-text`，点击 `#note-save`，重载后核对 `.note`、`#progress`。修改原件再重载，从 `#revision` 选择旧版查看原批注。
