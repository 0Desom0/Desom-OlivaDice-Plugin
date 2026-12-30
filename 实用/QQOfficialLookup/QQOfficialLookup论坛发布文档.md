- **名称**：`QQ 官方机器人反查 (QQOfficialLookup)`
- **作者**：`Desom-fu`
- **版本**：`1.0.0`
- **OlivOS 兼容版本**：`1.0.0 妖刀村正及以上（compatible_svn ≥ 190，推荐 OlivOS 1.1.0+，需支持插件 WebUI 消息桥与 scheduleAPI；Python 3.10+）`
- **平台**：`主要面向 QQ 官方机器人（qqGuildv2_link）；人物卡反查可切换排查全部平台记录`
- **适用场景**：`旧官 Bot 被封禁/更换新官 Bot 后的人物卡归属核对、OpenID / union_openid 双向反查、QQ 头像比对与只读生成引继码`
- **操作系统**：`理论全平台（Windows / macOS / Linux；页面已适配桌面双栏与手机端全屏抽屉）`
- **前置插件**：`可选：OlivaDiceCore（3.5.34+ 支持页内一键生成 .port 同骰引继码与跨骰 ODC 数据码，并复用模板技能同义词；未安装仍可反查、头像核对与导出 .st）、OlivaDiceMaster（自动联动每晚备份锁与备份窗口）`
- **打开方式**：`OlivOS WebUI → 侧栏「插件页面」→ QQ官方反查`
- **开源协议**：`AGPL-3.0`

---

## 注意

**先看这五条，能省掉大部分提问：**

1. **没有聊天命令，也绝不会向群聊或私聊发消息。** 全部功能都在 OlivOS WebUI 的插件页面内完成；对群聊 / 私聊 / 入群事件的监听仅用于纯旁路记录 `union_openid` 映射。
2. **必须从宿主的侧栏打开，并妥善保护 WebUI 权限。** 直接访问 HTML 文件拿不到宿主消息桥，页面无法使用；插件复用 OlivOS WebUI 登录会话，可查阅全量人物卡、OpenID 与挂载服务器本地备份目录，**切勿把未受保护的 WebUI 暴露到公网**。将反查结果或 `.txt` 导入指引交给玩家前，请注意只发本人数据。
3. **严格只读，绝不代改业务数据，也不打穿懒加载。** 插件不会写入、覆盖或删除 `OlivaDiceCore` 磁盘上的任何人物卡与 `userConfig` 文件；冷盘建索引直接读磁盘 JSON，详情与导出遇到冷卡直读磁盘、仅在 `isLoaded` 为真时读取内存热副本，不会触发 `OlivaDiceCore 3.5.35+` 的 `LazyStore` 冷加载。唯一涉及 Core 的写入动作是生成同骰 6 位引继码时，在**内存** `dictPortCode` 中登记一次性引继码（不改卡、不落盘，重启即失效）。
4. **`union_openid` 与头像核对都有客观边界。** `union_openid` 仅在同一腾讯开放平台主体 / 互联应用下一致，跨主体不共享；头像核对采用精确 40px 字节流 MD5，玩家换头像或旧官 Bot 被封后回落默认企鹅图都无法判一致（插件已自动拦截默认占位图防止误判）。
5. **控制台日志里出现 `事件 [menu] 被插件 [QQ 官方机器人反查] 拦截` 是正常隔离行为。** 插件仅在校验 `namespace == 'QQOfficialLookup'` 后调用 `set_block(True)` 再交后台线程池，避免宿主继续传递导致异步回包丢失，绝不影响其他插件。

---

## 简介

QQ 官方机器人一旦被封禁或更换新 Bot，玩家在新官 Bot 里的 `openid` 会完全改变；有些旧号目录还可能早就删掉了，硬盘里只剩下以 `pcHash` 命名的孤立人物卡。光靠人工翻 JSON 核对哪张卡属于谁、再想办法把卡安全还给玩家，既容易看花眼又怕误改业务文件。

**QQOfficialLookup 是在 OlivOS WebUI 里做的纯只读反查后台**：通过多维人物卡特征、`union_openid`（`union_id`）双向串联与 QQ 头像 MD5 交叉验证，帮骰主准确核对旧账号归属，再只读生成引继码交还给玩家自行用原版 `.port` 迁移。

当前版本提供：

- **多维人物卡反查**：支持多卡名组合（AND / OR / 精确）、规则模板、最多 12 条属性/技能数值条件（内置 21 组跑团常用同义词并叠加 Core 模板 `synonyms`）、备注/映射、锁卡群号或群名、历史昵称/群名片、`OpenID` / `pcHash` / `union_openid` 直查，并支持无明文 ID 的历史孤立卡查看。
- **冷盘增量索引与高性能查询**：索引库独立落在 `plugin/cache/` 下（不进每晚备份），后台线程增量扫描并主动让出 GIL；采用覆盖索引、统计缓存、批量 `openid` 联查与分页缓存，日常检索毫秒级响应。
- **`union_openid` 双向互查**：后台纯旁路记录群聊、单聊（C2C）、`@mentions` 与入群事件中携带非空 `union_openid` 的映射，查询时联合插件留档库（含待刷缓冲）、`qqguildv2.sqlite3` 与运行期 `sdkUserInfo` 缓存，一键串联同一主体下的新旧官 Bot 与名下人物卡。
- **QQ 头像 MD5 比对**：支持用玩家真实 QQ 号或新官 Bot `openid` 与候选旧号做 40px 头像字节流 MD5 精确比对，并排展示预览图；支持单条核对与当页前 10 条候选串行批量核对（命中高亮置顶），自动动态探测并拦截腾讯默认占位头像。
- **只读生成引继码**：详情页支持一键生成 **同骰 6 位引继码（`.port pull`）**、**跨骰 ODC 数据码（`.port in`，支持全卡 / 单卡与 `.txt` 导入指引下载）**、快捷复制原版 `.port` 命令与单卡 `.st` 文本。
- **挂载外部只读备份目录**：无需把旧官 Bot 备份混入当前运行目录，解压后在设置页挂载（最多 20 个）即可直接反查并导出跨骰 ODC 码。
- **每晚自动备份零锁冲突**：自动联动 `OlivaDiceMaster` 的备份锁与备份时间窗口，备份期间暂停写盘并将新采集记录暂留内存缓冲，避免锁死每晚压缩备份。

---

## 下载

- ### 插件包

---

## 安装

1. 确认 OlivOS 支持插件 WebUI 消息桥与 `scheduleAPI`（`compatible_svn ≥ 190`，推荐 OlivOS 1.1.0+），运行环境为 **Python 3.10+**。
2. 将 `QQOfficialLookup.opk` 放入 OlivOS 的 `plugin/app/` 目录；使用源码部署时，请将包含 `app.json` 的内层 `QQOfficialLookup/` 文件夹放入 `plugin/app/`（注意不要套外层说明与 `tests/` 目录）。
3. **重载插件**。
4. 登录 OlivOS WebUI，在左侧栏「插件页面」点开 **QQ官方反查**。

**Python 依赖说明：**

- **无任何必装第三方依赖**（核心全部使用 Python 标准库，不依赖 Pillow 或 httpx）。
- **`requests`（可选）**：头像核对优先使用 `requests`（可复用 `OlivaDiceCore.webTool.get_system_proxy()` 系统代理）；未安装时自动回退标准库 `urllib.request`，但回退分支不会应用 Core 系统代理。
- **无须安装 `OlivaDiceWebUI`**：页面为单文件自包含 HTML，直接走 OlivOS 原生插件页面，自动跟随系统浅色 / 深色主题（也可顶栏手动切换）。

---

## 使用说明

### 推荐核对与迁移工作流

1. **收集线索**：让来找卡的玩家报出 1–2 张旧卡名、几个关键技能/属性数值、曾在哪个群锁过卡、历史昵称，或直接提供真实 QQ 号 / 新官 Bot 的 `openid`。
2. **多维反查缩小范围**：在 **「人物卡反查」** 填入条件检索；通常 2 张卡名或 1 张卡名 + 1–2 条技能值即可锁到唯一候选。
3. **二次交叉核验本人身份**：同开发主体优先点详情里的 **「查此 union」** 或去 **「`union_openid` 互查」**；同名卡或跨主体则用 **「QQ 头像核对」** 做辅助比对。
4. **只读出码交还玩家**：核对无误后，生成同骰引继码、跨骰 ODC 数据码（可下载 `.txt` 指引）或 `.st` 文本交给玩家自行导入。

---

### 一、人物卡反查

桌面端为「左侧筛选与候选列表 + 右侧常驻详情面板」，宽度 ≤ 1024px 自动切换为单栏 + 原生全屏滑入抽屉；列表分页默认每页 20 条（后端支持 5–50）。

| 筛选项 | 规则与说明 |
| --- | --- |
| 人物卡名 | 支持空白 / 中英文逗号 / 顿号 / 分号分隔，最多 8 个词；可选 **全部命中（AND）** 或 **任一命中（OR）**，勾选 **精确卡名** 要求完全一致 |
| 平台范围 | 默认仅查 **QQ 官方（`qqGuild`）**，可切为 **全部平台** 或 `qq` 等其他平台 |
| 规则模板 | 按人物卡模板名模糊匹配（如 `COC7`、`DND5E`、`default`） |
| 历史昵称 / 群名片 | 联查 `userConfig` 历史昵称、`qqguildv2.sqlite3` 群成员昵称/群名片及实时源下的 `union_map` 留档昵称 |
| 锁卡群号 / 群名 | 联查 `qqguildv2.sqlite3` 的群名与 `group_openid`，并**仅匹配 `lock_json` 群号键**（不会误命中卡名） |
| 备注 / 自定义映射 | 检索人物卡 `noteRecord` 与 `mappingRecord`（各取前 4,000 字符） |
| 直查 ID | 支持完整或前缀 `pcHash`、`OpenID` / `user_id`（模糊匹配）或 `union_openid`（精确匹配后反查 `qqGuild` 卡户） |
| 技能 / 属性条件 | 最多叠加 12 条，支持 `=`、`!=`、`>=`、`<=`、`>`、`<`、`仅需存在`；内置 21 组常见跑团同义词（如 `STR`/`力量`、`SAN`/`理智`、`侦查`/`侦察`、`图书馆使用`/`图书馆`、`信用评级`/`信誉`、`克苏鲁神话`/`CM` 等）并叠加 Core 模板 `synonyms`；单卡全命中额外加分 |
| 仅显示已反推出明文 ID | 勾选后过滤掉只有 `pcHash` 文件、没有 `userConfig` 映射的孤立卡（未勾选时孤立卡仍可查、可导出 `.st` 与跨骰 ODC 码） |

> 检索范围**不包含 `hiy` 骰点统计**。

---

### 二、QQ 头像核对

左侧与右侧的头像核对区域是**同一次比对的参照方与候选方**：

- **左侧「可选：QQ 头像核对目标」（参照标准：当前找你要卡的玩家本人）**：
  - **按玩家 QQ 号**：填 5–12 位纯数字 QQ 号（拉取 `https://q1.qlogo.cn/g?b=qq&nk={qq}&s=40`）。
  - **按新官 Bot OpenID**：选择或填写新官 Bot 的 `AppID` 与玩家的新 `openid`（拉取 `https://q.qlogo.cn/qqapp/{appid}/{openid}/40`）。
  - 点击 **「批量核对头像」**：串行比对当前页前 **10 条**带明文 ID 的候选（间隔 0.15s），**MD5 一致的条目自动高亮并置顶**。
- **右侧详情「核对头像」（单条精核）**：
  - 用左侧填好的目标与当前选中的旧号比对，并排展示两张 40px 头像与 MD5（结果分为：`match` 一致 / `mismatch` 不一致 / `fallback` 占位图 / 缺失 OpenID 或 AppID / 网络异常）。
  - 右侧的 **`旧号 AppID（留空自动解析）`** 平时无需手动填写，实际解析优先级为：
    1. 「数据源与维护」中的手动补充表（最高优先级）
    2. 当前运行态在线官 Bot
    3. 外部备份源自带的 `union_map.sqlite3`（如存在）
    4. `data/qqGuildv2/bot_self.json`
    5. 插件持久化 `bot_registry`
  - 只有旧号已从上述来源全部缺失时，才需要在输入框临时填旧 Bot AppID 或去设置页补充映射。
- **防误判与隐私**：插件内置已知腾讯默认占位图 MD5，并会按 `appid` 用全零非法 `openid` 动态探测默认回落图 MD5（缓存 30 分钟）；两侧任一命中占位图都不会判一致。头像仅存内存缓存（TTL 5 分钟、上限 256 条），绝不落盘。

---

### 三、`union_openid` 互查

- 支持 3 种模式：**自动识别（`auto`）**、**按 `union_openid` 查**、**按 `openid` 查**。
- 实时源查询会自动合并三处数据：① 本插件留档库（含单聊 C2C 与内存待刷缓冲）② `data/qqGuildv2/qqguildv2.sqlite3`（成员表 + 群主字段）③ 运行期 `sdkUserInfo` 内存缓存；外部只读源则联合外部 `union_map.sqlite3` 与外部 `qqguildv2.sqlite3`。
- 展示全部关联 `openid`、`union_openid`、`bot_hash`、`appid`、昵称/群名片、出现过的群与名下人物卡摘要，有卡条目可一键跳回详情页核对或出码。

---

### 四、快捷复制与只读出码

详情页顶部提供 `复制 ID`、`复制 .port code`、`复制 .port pull`、`复制 pcHash` 快捷按钮（带 `platform:id` 的原版 `.port` 命令模板）。下方一键出码支持三种方式：

| 方式 | 适用场景 | 外部备份源可用 | 前置要求与说明 |
| --- | --- | --- | --- |
| **同骰引继码（`.port pull <code>`）** | 旧卡与新号都在**同一个运行中骰子**上 | 否（仅当前实例） | 需 `OlivaDiceCore 3.5.34+`；仅在内存 `dictPortCode` 登记 6 位一次性引继码，有效期跟随 Core `portCodeTTL`（默认 24 小时），**重启骰子即失效**，不改磁盘卡 |
| **跨骰 ODC 数据码（`.port in ODC...`）** | **换新骰子**或从**外部只读备份目录**提取；支持全卡或展开单卡点击「仅此卡生成 ODC」 | 是 | 需 `OlivaDiceCore 3.5.34+`；纯内存编码分段，可逐段复制或直接下载 `odc_<pcHash前8位>_<时间戳>.txt` 玩家导入指引 |
| **复制 `.st` 文本** | 未安装 `.port` 版 Core 或仅需导入单卡数值/布尔属性 | 是 | 无需 `pcCardPorter`，直接提取技能拼装为 `.st ...` |

---

### 五、数据源与维护

- **6 项运维指标 + 5 个操作按钮**：查看状态并手动执行「增量刷新索引」、「全量重建索引」、「立即刷盘留档库」、「清理过期/超限记录」、「`VACUUM` 收缩体积」（页面位于此标签且可见时每 30 秒自动刷新状态）。
- **旁路留档与容量配置**：
  - `capture_enabled`：旁路留档开关（默认开）
  - `max_records`：最大去重记录数（默认 `100,000`，范围 `1,000–2,000,000`）
  - `retention_days`：未活跃保留天数（默认 `365`，范围 `0–3,650`，`0` 为永久）
- **外部只读备份目录（最多 20 个）**：填入解压后的旧 `OlivaDice` 目录即可，同级旧 `qqguildv2.sqlite3`、`bot_self.json`、`union_map.sqlite3` 留空时会自动探测常见相对路径。
- **旧官 Bot `bot_hash -> AppID` 手动补充表（最多 200 条）**：用于给已删除的旧官 Bot 永久补齐 AppID 以支持头像比对，同时展示系统已自动识别的 Bot 清单。

---

## 数据保存与备份避让

```text
plugin/data/QQOfficialLookup/
└── union_map.sqlite3                       # 去重 openid <-> union_openid、bot_registry、插件配置
                                            # （进入 OlivaDiceMaster 每晚自动备份）

plugin/cache/QQOfficialLookup/
├── search_index.sqlite3                    # 当前实例人物卡/userConfig 冷盘检索索引（WAL，不进备份）
└── ext_<16位hash>.sqlite3                  # 各外部只读备份源的独立检索索引（不进备份）
```

**外部只读读取的数据位置**（绝不写入）：

- `OlivaDiceCore.data.dataDirRoot`（默认 `./plugin/data/OlivaDice`）下的 `unity/pcCard/{data,selection,template,hiy,mh}` 与 `<bot_hash>/user/*`
- `data/qqGuildv2/qqguildv2.sqlite3`、`data/qqGuildv2/bot_self.json`
- 运行期内存只读探测：`sdkUserInfo`、`OlivaDiceCore.pcCard`（仅已加载热卡）、`dictPcCardTemplateDefault`、`console`、`OlivaDiceMaster.backup`

**`OlivaDiceMaster` 每晚自动备份零锁冲突设计：**

- `union_map.sqlite3` 采用 **短连接用完即关 + `journal_mode=DELETE`**（不留 `-wal`/`-shm`），并通过 `scheduleAPI` 每 5 分钟自动增量刷盘、每天凌晨 `03:30` 按保留策略清理并执行 `incremental_vacuum`。
- 每次落盘、清理或 `VACUUM` 前均检测 `OlivaDiceMaster.backup._archiveLock` 与每日备份时间窗口：
  - 计划备份前 120 秒至前 10 秒：预刷盘窗口（尽快落盘）。
  - 计划备份前 10 秒至后 90 秒，或 `_archiveLock` 占用期间：自动暂停写盘，新采集的 `union_openid` 暂留内存缓冲，等备份完成后再安全写入。
- 检索索引放在 `plugin/cache/` 下，不增加每晚备份包体积；即便极端掉电损坏，直接删除或点击「全量重建索引」即可恢复，不伤业务数据。

---

## 权限与已知限制

| 项目 | 说明与限制 |
| --- | --- |
| 运行环境 | 源码使用 PEP 604 语法，需要 **Python 3.10+**；`scheduleAPI` 不可用时插件仍可加载，但不会自动定时刷盘或每日清理 |
| 访问权限 | 复用 OlivOS WebUI 会话，无独立二次鉴权；外部备份目录接受服务器本地路径，切勿暴露 WebUI 到公网 |
| `union_openid` 边界 | 仅同开放平台开发主体 / 互联应用一致；只记录启用采集或入群记库后带非空 `union_openid` 的互动 |
| 非 `qqGuild` 联查限制 | `union_openid` 互查、直查 `union_openid` 以及从 `qqguildv2.sqlite3` / 留档库按昵称反查卡户时，均按 `qqGuild` 平台哈希关联 |
| 旧版 JSON 群成员文件 | 暂仅读取 `qqguildv2.sqlite3`，不扫描更早期的 `data/qqGuildv2/group_members` 目录 JSON |
| 头像核对限制 | 精确 40px MD5，换头像或旧号被封回落占位图即无法判一致；单批上限 10 条；缺 `requests` 回退 `urllib` 时不走 Core 系统代理 |
| 外部 `union_map.sqlite3` | 以 `?mode=ro&immutable=1` 只读打开，适用于静态解压备份，**请勿指向仍在被其他活进程写入的数据库文件** |
| 同骰引继码易失性 | 登记在 Core 内存 `dictPortCode`，重启骰子即失效，需重新生成 |
| 极端关停撞备份锁 | 重载/退出时若恰好撞上 `OlivaDiceMaster` 真实 `_archiveLock`，插件为不抢锁会跳过本次刷盘，尚未落盘的近期内存缓冲会随进程退出丢失 |
| 非 Master 备份方案 | 自动备份避让仅联动 `OlivaDiceMaster` 与 Core 备份配置，使用其他外部脚本定时打包备份时无自动避让 |
| `user` 目录删文件重扫 | 若检测到 `<bot_hash>/user/*` 下有文件被删，下次增量刷新会自动清空 `user_mappings` 并全量重扫 `user` 目录以保证准确 |
| 内置帮助热改 | `help.md` 在模块导入期预加载到内存，手动修改磁盘 `help.md` 需重载插件才生效 |

---

## 常见问题

### 首次查询或刷新提示「正在后台构建冷盘索引」？

正常行为。大骰子可能有数万份人物卡与用户配置，插件在后台线程分批建索引并主动让出 GIL，**不会卡住机器人回复或触发定时任务跳过**；顶部状态条实时显示进度，建好后自动完成查询，日常均为增量毫秒级刷新。

### 控制台出现 `<set_block> - True` 和 `事件 [menu] 被插件 [QQ 官方机器人反查] 拦截` 是报错吗？

不是报错，也不会影响其他插件。这只是本插件确认 `namespace == 'QQOfficialLookup'` 后拦截自己的 WebUI 请求并交后台线程处理，防止宿主后续覆写 `namespace` 导致异步回包丢失。

### 头像核对提示「缺少旧官 Bot AppID」？

说明该候选的 `bot_hash` 既不在在线账号里，也没有记录在外部 `union_map.sqlite3`、`bot_self.json` 或 `bot_registry` 中（通常是旧 Bot 曾被删掉）。可以在详情页右侧的 `旧号 AppID` 输入框临时填写，或在 **「数据源与维护 → 旧官 Bot AppID 映射补充表」** 永久添加一条 `bot_hash -> AppID` 映射。

### 为什么某位玩家的 `union_openid` 查不到？

通常有三种原因：① 该玩家在新旧官 Bot 启用留档或群成员库记录之后还没有过互动；② 新旧官 Bot 不属于同一腾讯开放平台主体 / 互联应用，腾讯不共享 `union_openid`；③ 设置页关闭了「启用 QQ 官方机器人 `union_openid` 旁路留档」。

### 某些记录没有明文 OpenID（只显示 `pcHash`），还能找回吗？

可以。这是旧 Bot 目录被删、只剩 `unity/pcCard` 留下的孤立卡。虽然无法反推明文 OpenID 和核对头像，但你依然可以在详情页看到完整卡面、复制 `.st` 文本，或直接按 `pcHash` 一键生成 **跨骰 ODC 数据码** 发给玩家导入。

### 离线旧备份怎么查，需要覆盖当前运行目录吗？

**不需要、也不要覆盖当前运行目录。** 把旧备份解压到任意普通文件夹，在 **「数据源与维护」** 点击「+ 添加外部目录」填好路径保存，再从顶栏下拉框切换过去即可零风险只读反查并生成跨骰 ODC 数据码。

---

## 更新日志

### v1.0.0

- 初版发布

---

## 效果图
