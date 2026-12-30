# 青果日志导出器（OlivaDiceLogExporter）使用说明

## 一、核心功能

1. **多维度日志检索**
   - 自动读取运行中 `OlivaDiceLogger` 的日志目录（跟随 `OlivaDiceCore.data.dataDirRoot`），并可在设置页挂载多个历史归档目录。
   - 支持 **UUID**（完整或片段）、**日志名模糊匹配**（支持空格多词）、**群号**以及 **自由粒度时间筛选**。
   - 时间输入支持任意跨度：
     - 按年：`2026`
     - 按月：`2026-01`
     - 按天：`2026-01-18`
     - 按时/分/秒：`2026-01-18 14`、`2026-01-18 14:30`、`2026-01-18 14:30:25`
     - 区间简写：`2026-01 ~ 2026-03` 或 `2026-01-18 14:00:00 ~ 2026-01-18 19:55:00`

2. **原生导出 `.md` / `.txt` / 自定义模板 / `.trpglog`**
   - 完整兼容 `OlivaDiceLogger 3.0.54` 全部字段：`log_total_duration`、`deleted`、`message_ref_idx`、合并转发虚拟 ID（`sender.id_type` / `source_id` / `VIRTUALID`）、跨平台非数字 ID、`reply_private` 暗骰与 `status_<uuid>.json` 检定统计。
   - **优化版 Markdown 模板**：支持 YAML Frontmatter、元信息概览、出场角色高对比度色板、跨天/启停分节、CommonMark 硬换行、精准 Markdown 语法转义（不破坏正文且不误触发列表/删除线）、骰娘检定引用块/Callout 区分、OOC 场外处理、文末检定统计表。
   - **工作台队列与双模式合并**：可在「日志检索」点击每行「`+加入队列`」或勾选多份批量加入队列（支持跨搜索/跨目录累积），在「导出工作台」中自由调整顺序、对队列全部日志统一应用当前导出配置打包 ZIP，或将队列合并为一份日志——支持**正常合并（按队列顺序依次拼接）**与**时间顺序合并（按每条消息时间戳完全线性排序）**，并可下载合并后的 `.olivadicelog`。
   - **本地 `.olivadicelog` / `.trpglog` 导入**：工作台支持直接拖入或选择本地 `.olivadicelog` 与标准 `.trpglog` 文件加入队列，同样支持预览、格式转换、混合合并与上传。
   - **全量内容分页预览**：工作台实时预览支持加载整份日志的全部条目（支持 50 / 100 / 200 / 500 条每页切换及首页/上一页/页码直达/下一页/末页），后端采用轻量缓存与按页惰性渲染，几十万条超长日志翻页依旧流畅。
   - **`.trpglog` 生成与防竞态**：直接原子落盘覆盖同目录 `.trpglog`，内置 `.log end` 锁礼让、短暂读锁协调、临时文件 `os.replace` 与乐观并发检查，避免与 `OlivaDiceLogger` 并发冲突。

3. **历史 `.doc`（在线渲染器导出文件）转换**
   - 保留对 `logrender.dice.center` 导出 `.doc`（HTML/MHTML）的批量转换，彻底修复白字隐身、虚拟/非数字 ID 丢色、丢图片与吞换行问题，直接输出优化版 `.md` 或 `.txt`。

4. **多地址上传与多跳转链接**
   - 默认预置 **青果官方日志站**（`http://api.dice.center/dicelogger/`），并同时绑定 **青果在线日志渲染器** 与 **Freecell Log Studio**（[GitHub](https://github.com/FreecellRaid/Freecell-log-studio) / [论坛发布帖](https://forum.olivos.run/d/934-log/)）两个跳转链接。
   - 可任意增删改多个上传地址、自定义表单字段名与 Header、提取 JSON 响应 URL，并支持为单个上传目标或全局绑定多条跳转链接模板。
   - 跳转模板可用占位符：`{encoded_name}`、`{raw_name}`、`{uuid}`、`{log_name}`、`{encoded_log_name}`、`{response_url}`、`{encoded_response_url}`。

## 二、配置文件位置

- 插件配置与上传历史保存在：`./plugin/data/OlivaDiceLogExporter/config.json`（写入时自动维护 `.bak` 备份）。
- 本插件仅读取 `.olivadicelog` 与 `status_*.json`，绝不修改或删除任何原始日志。
