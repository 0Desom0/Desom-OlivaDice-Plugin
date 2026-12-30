- **名称**：`青果日志导出器 (OlivaDiceLogExporter)`
- **作者**：`Desom-fu`
- **版本**：`1.0.3`
- **OlivOS 兼容版本**：`1.0.0 妖刀村正及以上（compatible_svn ≥ 190，需支持插件 WebUI 消息桥）`
- **平台**：`理论全平台`
- **操作系统**：`理论全平台（Windows / macOS / Linux；页面已在 Chromium 内核浏览器及移动端窄屏验证）`
- **前置插件**：`可选：OlivaDiceLogger、OlivaDiceCore；未安装时也可通过归档目录或本地文件使用`
- **开源协议**：`AGPL-3.0`

---

## 简介

跑团日志越积越多之后，单靠服务器翻目录找某一场的 UUID、把 `.olivadicelog` 转成排版干净的 Markdown、把拆成几段的团录按时间合到一起，或者整理以前从在线渲染器导出的历史 `.doc`，都很烦人

**OlivaDiceLogExporter 是面向骰主的纯 WebUI 青果日志管理工具**，支持浅色 / 深色 / 跟随系统主题与手机端窄屏操作。

当前版本提供：

- **多维检索与 SQLite 秒开索引**：按日志名 / 角色名、UUID、群号 / 频道 ID、自由粒度时间（年 / 月 / 日 / 时 / 分 / 秒 / 区间 / 时间戳）、TRPGLOG 状态与检定统计状态快速筛查；使用本地 SQLite 持久化索引（WAL 模式）与冷扫描渐进秒开，支持挂载多个外部只读历史归档目录。
- **原生多格式导出**：完整解析 `OlivaDiceLogger 3.0.54` 全部字段（`log_total_duration`、`deleted`、`message_ref_idx`、合并转发虚拟 ID `VIRTUALID`/`source_id`、跨平台非数字 ID、`reply_private` 暗骰与 `status_<uuid>.json` 检定统计），原生导出优化版 `.md`、`.txt`、自定义模板、标准 `.trpglog` 或批量 `.zip`。
- **工作台队列与双模式合并**：支持跨搜索、跨目录累积入队，也支持本地拖入 `.olivadicelog` / `.trpglog` 混合处理；可对整条队列统一套用导出配置打 ZIP，或合并为一份日志——支持 **正常合并（按队列顺序拼接）** 与 **时间顺序合并（完全线性时间）**，并可直接下载合并后的 `.olivadicelog`。
- **全量分页预览**：工作台实时预览支持渲染视图与源码视图切换，支持全量分页加载（每页 50 / 100 / 200 / 500 条 + 页码直达），后端轻量缓存与按页惰性渲染，几十万条超长日志翻页依然流畅。
- **历史 `.doc` 转换**：保留对 `logrender.dice.center` 导出 `.doc`（HTML/MHTML 格式）的批量转 `.md` / `.txt`，修复白字隐身、虚拟 ID 丢色、丢图片与吞换行问题。
- **多站上传与双渲染器跳转**：默认预置青果官方日志站，同时绑定 **青果在线日志渲染器** 与 **Freecell Log Studio** 双跳转链接；支持自定义多个上传地址、表单字段、请求头、JSON 响应 URL 提取与全局附加跳转模板。

---

## 下载

插件已上架 OlivOS 插件市场，安装和更新请前往插件市场详情页（本帖不提供文件上传下载）：

- 主站：https://plugin.olivos.run/#/plugin/OlivaDiceLogExporter
- 备用站（中国大陆）：https://plugins.olivos.run/#/plugin/OlivaDiceLogExporter

---

## 安装

1. 确认 OlivOS 版本支持插件 WebUI（`compatible_svn ≥ 190`）。
2. 将 `OlivaDiceLogExporter.opk` 放入 OlivOS 的 `plugin/app/` 目录；若使用源码部署，请将包含 `app.json` 的内层 `OlivaDiceLogExporter/` 文件夹放入 `plugin/app/`（注意不要连外层说明和 `tests/` 一起套两层目录）。
3. **重载插件**。
4. 登录 OlivOS WebUI，在左侧栏「插件页面」点开 **日志导出管理**。

---

## 使用说明

页面顶部提供 **数据源下拉切换**、**全局刷新**、**浅色 / 深色主题切换**，下方状态条实时展示当前数据源的日志份数、有效消息数、已有 `trpglog` 数、含统计数、后台索引进度以及可一键复制的当前目录路径。

主导航包含 5 个标签页：

### 一、日志检索

**数据源自动探测顺序（默认「运行中日志目录」）：**

1. `OlivaDiceLogger.data.dataPath + dataLogPath`
2. `OlivaDiceCore.data.dataDirRoot/unity/logger`
3. 默认相对路径 `./plugin/data/OlivaDice/unity/logger`

若需要查阅旧备份，可在「设置与帮助」添加最多 **32 个**服务器本地归档目录，在顶栏随时切换。

**检索与筛选维度：**

| 筛选项 | 说明 |
| --- | --- |
| 日志名 / 角色名 | 支持空格分隔多关键词（AND 匹配），同时检索日志名、文件名与索引中的全部发言人姓名（含同账号曾用名） |
| UUID | 支持完整或片段匹配，自动去除前导 `log_` |
| 群号 / 频道 ID | 匹配 `group_ids` 与 `host_ids` |
| 自由粒度时间 | 支持单框区间（`~` / `～` / `to` / `到` / `至`）或双框起止；兼容年（`2026`）、月（`2026-01`）、日（`2026-01-18`）、时/分/秒（`2026-01-18 14:30:25`）以及 10/13 位 Unix 时间戳；内置「今天 / 近 7 天 / 本月 / 近 3 个月 / 今年」快捷筛选 |
| TRPGLOG 状态 | 全部 / 已生成 / 未生成 |
| 检定统计状态 | 全部 / 含 status 统计 / 无统计 |
| 排序方式 | 最近记录优先、最早记录优先、消息数最多、时长最长、日志名 A-Z |

- **单行操作**：点击 UUID 一键复制；行尾可直达 `导出/预览`、`+加入队列`（再次点击移出，支持跨搜索、跨目录累积）、`trpglog`（直接原子生成/刷新同目录 `.trpglog`）、`上传`（弹出多站上传窗口）。
- **批量勾选**：勾选多份后可一键「加入工作台队列」、「直接合并并预览」（≥ 2 份）或使用默认导出配置「快速导出 ZIP」。
- **翻页**：每页默认 30 条，支持首页 / 上一页 / 页码直达 / 下一页 / 末页。

### 二、导出工作台

工作台左侧为队列与配置，右侧为实时预览（屏幕宽度 ≤ 1024px 时自动切换为「导出配置 / 实时预览」双标签，手机端底部操作栏自动吸底）。

#### 1. 混合队列、本地导入与双模式合并

- 队列可同时容纳来自不同目录（运行中 + 多个归档目录）的日志，也可直接**拖入或选择本地文件**（支持 `.olivadicelog`、`.trpglog`、`.txt`、`.jsonl`，后端按首行自动识别 JSONL 或标准 `.trpglog`，编码兼容 UTF-8 / GB18030）。
- 队列项支持上移 / 下移手动排序、按起始时间自动排序、单份聚焦预览、移出与清空。
- 队列 ≥ 2 份时可在两种模式间切换：
  - **合并为一份日志**：
    - **正常合并（`append`）**：严格按队列从上到下顺序拼接。
    - **时间顺序合并（`chronological`）**：按每条消息时间戳完全线性重排；无时间戳条目顺延前一条已知时间，同时间戳下入站消息排在回复前。
    - 支持按 `message_id` 去重（`.trpglog` 无 `message_id` 不会被误删）、自定义合并后日志名、自动合并检定统计表，并额外提供 **「下载合并 `.olivadicelog`」** 按钮（重新序列化为标准 `OlivaDiceLogger 3.0.54` JSONL）。
  - **队列批量应用配置**：右侧聚焦预览单份效果，导出时点击 **「批量导出队列全部 (N 份 ZIP)」**，将当前导出配置（含角色微调与时间切片）统一应用到队列全部日志并打包下载。

#### 2. 全量分页预览

- 支持 **渲染视图 / 源码视图** 切换，每页可选 `50 / 100 / 200 / 500` 条并直达任意页码（首页附带 Frontmatter / 概览，末页附带检定统计表）。
- 渲染视图内置安全 HTML 过滤，仅放行插件自身生成的角色着色标签，拦截脚本与异常标签。

#### 3. 导出格式与主要选项

支持 4 种格式：**Markdown（`.md`，默认）**、**纯文本（`.txt`）**、**自定义模板**、**标准 `.trpglog`**，另支持**精确到秒的时间切片**与**逐角色微调**（自定义颜色、改名、标记为骰娘/系统、导出时隐藏；内置 **「同号改名联动」** 开关与 **「一键统一同号昵称」** 按钮，自动展示同一 QQ 号 / OpenID 的历史曾用名，开启联动后改名可同步生效于同一账号下的全部发言与合并转发 `source_id` 虚拟角色）。

| 分类 | 选项 | 说明与默认值 |
| --- | --- | --- |
| Markdown 专属 | 角色着色模式 | `inline` 内联色块（默认）/ `style_block` 文首 `<style>` 瘦身 / `plain` 纯 Markdown 无 HTML |
| Markdown 专属 | 骰娘 / 系统样式 | `blockquote` 引用块 `>`（默认）/ `callout` `> [!note]` / `plain` 普通正文 |
| Markdown 专属 | 长间隔分割线 | 默认 `180` 分钟（范围 `0–10080`，`0` 为关闭） |
| Markdown 专属 | 结构与排版开关 | YAML Frontmatter、标题与角色概览、跨天 `## YYYY-MM-DD` 分节、CommonMark 双空格硬换行、Markdown 语法防误触转义（保护 `![alt](url)` 图片）、文末检定统计表（以上默认全开） |
| 纯文本 TXT | 文本样式 | `qq` QQ 聊天记录风格（默认）/ `log` `[时间] <角色> 正文` |
| 自定义模板 | 模板格式 | 最长 1000 字，默认 `{sender.name}({sender.id}) {formatted_time}\n{message}\n`；支持 `{time}`、`{formatted_time}`、`{type}`、`{message_id}`、`{message_ref_idx}`、`{deleted}`、`{message}`、`{name}`、`{id}`、`{user_id}`、`{group_id}`、`{host_id}`、`{source_id}`、`{id_type}` 及 `{sender.*}` / `{dect.*}` 点分占位符 |
| 通用过滤与策略 | 时间显示 | `2` 完整日期时间（默认）/ `1` 仅 `HH:MM:SS` / `0` 不带时间 |
| 通用过滤与策略 | CQ 码处理 | `smart` 智能渲染（默认：图片转 Markdown 图片、@ 转昵称、表情转文字、移除 reply）/ `placeholder` / `raw` / `strip` |
| 通用过滤与策略 | 场外括号（OOC） | `keep` 原样保留（默认）/ `dim` 引用斜体淡化 / `hide` 隐藏 |
| 通用过滤与策略 | 转发虚拟 ID | `hide` 隐藏（默认）/ `source` 回显原始 `source_id` / `virtual` 显示完整 `VIRTUALID` |
| 通用过滤与策略 | 常用开关 | 合并同人连续发言（开）、显示角色 ID（关）、去行首 `#*＃＊` 扮演前缀（开）、跳过已删消息（开）、包含暗骰 `reply_private`（开）、隐藏 `.log` 控制命令与回执（关）、纠序回复对（开，将同 `message_id` 且间隔 ≤ 3 秒的回复排回原消息后）、文件名加 `_output` 后缀（关） |

> 通用过滤与微调选项不作用于标准 `.trpglog` 输出；标准 `.trpglog` 仅跳过 `deleted=True` 与 `log_total_duration` 元数据行，保持原生染色器兼容。

### 三、历史 DOC 转换

专用于批量转换 **`logrender.dice.center` 导出的 `.doc` / `.html` / `.htm` / `.mht`**（本质为 HTML/MHTML）：

- **自动修复**：过滤白字 / 透明隐身样式并剥离 DarkReader 等扩展注入的样式属性、回退 `.log_child_id_*` 映射色、兼容数字 QQ / `VIRTUALID` / OpenID 等任意非空白 ID、保留 `<br>` 换行与 `<img>` 图片、自动提取正文内联的 UUID 与总时长。
- **输出**：可直接转换并下载为 `.md` 或 `.txt`（多文件自动打包 ZIP）；页面预览固定展示前 30 条。
- **不支持**：真正的压缩 Word `.docx`（`PK` 文件头）和旧版二进制 OLE `.doc`（导入时会明确提示拒绝）。

### 四、上传与链接

- **默认预置目标**：青果官方日志站（`http://api.dice.center/dicelogger/`，POST，`file` / `name` 字段，超时 60 秒，重试 3 次，跟随系统代理），默认同时绑定两条跳转链接：
  - **青果在线日志渲染器**：`https://logrender.dice.center/#2-{encoded_name}`
  - **Freecell Log Studio**：`https://freecellraid.github.io/Freecell-log-studio/#source=oliva&id={encoded_name}`（项目仓库：[FreecellRaid/Freecell-log-studio](https://github.com/FreecellRaid/Freecell-log-studio)，论坛发布帖：<https://forum.olivos.run/d/934-log/>）
- **自定义上传目标**（最多 30 个）：支持配置 `http://` / `https://` 地址、`POST` / `PUT`、自定义文件与日志名字段、额外表单字段 JSON（≤ 32 项）、自定义 Header JSON（≤ 32 项）、超时（3–600s）、重试（1–10 次，指数退避上限 4s）、是否跟随系统代理（复用 `OlivaDiceCore.webTool.get_system_proxy()`）以及响应 JSON 点分路径提取动态 URL（如 `data.url`）。
- **跳转链接模板**：支持为单个目标或全局附加最多 30 条跳转链接，弹窗内置 `+ 青果渲染器`、`+ Freecell（青果）`、`+ Freecell（直链）` 快捷预设。可用占位符：`{encoded_name}`、`{raw_name}`、`{uuid}`、`{log_name}`、`{encoded_log_name}`、`{response_url}`、`{encoded_response_url}`。
- **多站顺序推送与历史**：单站失败不中断其余站点；页面记录最近 **100 条**上传历史与全部生成的跳转链接，支持一键清空及「恢复青果默认」。

### 五、设置与帮助

- 统一管理工作台默认导出项、添加 / 删除外部只读归档目录、切换主题，以及查阅内置帮助文档。

---

## 数据保存

插件自身文件保存在 OlivOS 数据目录，不进 OPK：

```text
plugin/data/OlivaDiceLogExporter/
├── config.json             # 主题、归档目录列表、默认导出配置、上传目标、全局跳转、上传历史
├── config.json.bak         # 原子写盘前自动维护的备份（主文件损坏时自动回退）
└── index_cache.sqlite3     # SQLite WAL 持久化日志索引缓存（附 -wal / -shm）
```

- **持久化索引与渐进秒开**：插件启动完成后会在后台静默预热实时日志目录。冷扫描遇到 > 24 份或总计 > 6 MiB 未命中缓存的文件时，会按修改时间优先对最新 80 份做首尾 8 KB 快速摘要实现秒开，其余在后台线程逐批补全并写入 `index_cache.sqlite3`；之后翻页与筛选均走内存快照和索引，刷新仅增删变动文件，不会作废历史缓存。
- **`.trpglog` 同目录落盘的四层防竞态**：
  1. 探测 `OlivaDiceCore` 群配置中的 `logEndingLock`，若正在执行 `.log end` 则礼让跳过覆写；
  2. 读锁与写锁解耦，优先复用 `OlivaDiceLogger 3.0.55+` 的 `get_logger_io_lock`（旧版回退 `gLoggerIOLockMap`）；
  3. 写前校验源 `.olivadicelog` 与目标 `.trpglog` 的 `(mtime_ns, size)`，若期间已被 Logger 更新则放弃旧快照覆写；
  4. 先写同目录 `.tmp` 并 `fsync`，再 `os.replace` 原子替换（Windows 占用时最多退避重试 5 次）；若目录无写权限或被占用，会降级使用内存快照完成本次下载/上传并提示用户。

---

## 权限与已知限制

| 项目 | 说明与限制 |
| --- | --- |
| 访问权限 | 无独立鉴权，直接复用 OlivOS WebUI 登录会话；请勿暴露公网 |
| 文件传输上限 | 单次上传 / 下载分块上限 **100 MiB**（512 KiB/块）；单会话最多 12 个活跃传输、32 个已上传临时文件 |
| 合并模式行为 | 合并日志时后端固定执行一次回复纠序（不跟随工作台单文件「纠序回复对」勾选状态） |
| 上传 `.trpglog` 范围 | 上传到日志站的是标准 `.trpglog`，不应用角色改名/隐藏、OOC 过滤、CQ 码渲染或时间切片 |
| 时间切片边界 | 缺少时间戳的消息在启用时间切片时会被保留，不会被误裁掉 |
| 重定向限制 | HTTP 上传固定 `allow_redirects=False`，若自建日志站返回 301/302 会直接报失败并重试，请填写最终直达地址 |
| 凭据保存 | 自定义上传目标的 Header / 额外表单字段以明文存于 `config.json` 与 `config.json.bak` |
| DOC 转换限制 | 仅支持 `logrender.dice.center` 导出的 HTML/MHTML（`.doc`/`.html`/`.htm`/`.mht`），不支持真 Word `.docx` 或二进制 OLE `.doc`，且仅输出 `.md` / `.txt` |
| 角色色板 | `config.json` 内置 14 色高对比色板（最多支持 32 色），目前仅支持手工改配置文件调整，WebUI 暂未提供全局色板编辑器 |

---

## 常见问题

### 顶栏显示「运行中日志目录（未找到）」？

说明当前未加载 `OlivaDiceLogger`，或你的日志目录不在默认探测路径。可以点击顶栏数据源下拉中的 **「＋ 添加 / 管理归档目录…」** 手动填入实际日志目录路径。

### 导出或上传时，为什么原目录里多了一个 / 更新了 `.trpglog`？

只有在「磁盘单份 `.olivadicelog`、未启用时间切片、且未改名上传/直接生成 `.trpglog`」时，插件才会顺手刷新同目录同名 `.trpglog`（方便与 `OlivaDiceLogger` 保持同步）。原始 `.olivadicelog` 与 `status_*.json` 永远只读不改；若当时恰好碰到 `.log end` 或目录只读，插件会自动跳过覆写，直接用内存快照完成你的下载或上传。

### 上传日志失败或提示缺少 `requests`？

- 提示缺少 `requests`：在 OlivOS 使用的 Python 环境中安装 `requests` 即可，不影响本地导出功能。
- 提示 HTTP 301 / 302：插件不跟随重定向，请把上传地址改成最终跳转后的 URL。
- 提示超时或连接失败：检查该上传目标的「跟随系统代理」开关，以及目标站点是否可达。

### 几十万条超长日志预览会卡死吗？

工作台实时预览已改为后端分页缓存与按页惰性渲染（每页 50–500 条），翻页为毫秒级响应；但若对超长日志执行**全量下载**或全量合并导出，耗时和内存仍取决于机器性能，前端下载超时上限为 180 秒（批量 ZIP 为 240 秒）。

### 索引缓存异常或想重新扫描怎么办？

直接点击顶栏刷新按钮即可增量更新；若遇异常掉电导致索引库异常，可安全删除 `plugin/data/OlivaDiceLogExporter/index_cache.sqlite3`（含 `-wal`/`-shm`）后刷新，插件会自动重建，不会损失任何日志与配置。

---

## 特别感谢与相关项目

本插件默认内置了 **Freecell Log Studio** 的在线日志渲染跳转预设，感谢作者提供的优秀跑团日志渲染工具：

- 项目仓库：[FreecellRaid/Freecell-log-studio](https://github.com/FreecellRaid/Freecell-log-studio)
- 论坛发布帖：<https://forum.olivos.run/d/934-log/>

---

## 更新日志

### v1.0.3

- 修复在未打包 `html.parser` / `_markupbase` 标准库的 OlivOS 发行包（如 `1.0.0` / `1.1.0` Windows exe）上插件无法加载的问题：为 `doc_converter.py` 增加纯正则 HTML 解析与实体解码回退实现

### v1.0.2

- 首页「日志检索」新增「快捷排序」按钮栏，并补全排序下拉框至全部 10 种正反方向：名称（A-Z / Z-A）、记录时段（最早 / 最晚）、最近记录（最晚 / 最早）、规模（最多 / 最少）、时长（最长 / 最短）；点击同一按钮即可一键切换升降序

### v1.0.1

- 列表索引改为全量保存全部发言人姓名及同一 QQ 号 / OpenID 下的全部历史曾用名，并自动兼容升级旧索引缓存
- 导出工作台「出场角色微调」新增多曾用名提示、**「同号改名联动」** 开关按钮与 **「一键统一同号昵称」** 按钮，改名时可一键同步同一 QQ 号 / OpenID 下的所有发言及合并转发 `source_id` 关联角色（同时支持队列批量导出）

### v1.0.0

- 初版发布

---

## 效果图
