# OlivaDiceWebUI 回复词字段插入方案与逐条模板目录

> 状态：设计文档，不是已实现功能。本文只读取本地源码、整理方案与默认模板；没有修改 WebUI、Core、插件模板或运行中的回复数据，没有部署、重载或实发消息。文中的新注册 API、元数据字段和文件名均为拟新增契约。

## 1. 目标与范围

在现有「回复词」编辑器加入当前词条字段按钮、去重后的通用语法按钮和图片按钮，点击后插入光标位置。每个按钮必须有中文名称与说明。只辅助编写，保存继续走现有流程，不改变模板解析与消息发送规则。

本方案把“每一个回复词”限定为 WebUI 当前默认恢复模块管理的全部 `dictStrCustom` 条目：OlivaDiceCore、OlivaDiceJoy、OlivaDiceMaster、OlivaDiceLogger、OlivaDiceOdyssey、OlivaStoryCore。不是全部机器上任意第三方插件，也不包含 `dictStrConst` 日志文案或独立的帮助词条。第三方通过下文可选接口自行声明。

附录逐条保留源码中的默认模板、已有中文说明、模板内字段、可补充字段及调用证据。不覆盖用户自定义值，不把默认模板强制重写成带姓名的文案。

### 源码范围

- WebUI：`C:/Users/Administrator/projects/pr-work/OlivaDiceWebUI`。
- 六个官方模块：同级各自仓库内同名 Python 包。
- 宿主参考：`C:/Users/Administrator/projects/pr-work/OlivOS/OlivOS`。
- 用户规则模板：本仓库 `示例/Desom's_OVO_PluginTemplate/YourPluginName/`。
- 轻量模板：本仓库 `示例/LightPluginTemplate/`，采用另一套回复存储和变量命名，不能直接当作 Core 回复注入。

## 2. 本轮修订结论

1. 同作用的通用语法只保留一个按钮，不同时展示别名。
2. Core 普通指令回复可以补充 `tName`、`tUserName`，但不能对全部 Core 条目无条件补齐。
3. OlivOS 官方系列的六个模块由 WebUI 集中维护元数据；无需逐个给官方插件添加 WebUI 依赖。
4. 第三方回复由插件自行声明字段与能力，WebUI 不擅自继承 Core 的姓名字段。
5. 插件只在目标 WebUI 已加载且具有新注册能力时注入；没有 WebUI或只有旧版 WebUI时不注入，正常业务不受影响。
6. 插件模板需要补充字段声明和可选注册示例。字段注册仅描述可插入的文本，不向 Core 注入运行时变量值。
7. 官方接入版、独立服务版使用相同元数据结构和可选注册 API；两者都加载时分别注册。

## 3. 通用按钮：按作用去重

| 中文按钮 | 唯一插入写法 | 中文说明 |
| --- | --- | --- |
| 换行 | `{\n}` | 同一条消息内换行；不产生新消息 |
| 制表符 | `{\t}` | 插入制表符；客户端不保证列对齐 |
| 分条发送 | `{SPLIT}` | 把前后内容分条发送，仍受分页数量、延迟等设置限制 |
| 随机回复分隔 | <code>&#124;</code>（仅一个竖线，无反斜杠） | 用竖线分开候选文案，运行时随机选择一段，不是依次发送 |
| 普通竖线 | `{OR}` | 输出字面的竖线，不参与随机选择 |

不再单列 `{\f}` 和 `{DEVIDE}` 按钮：前者与分条发送效果重复，后者与普通竖线重复。手工写的旧语法继续交给现有解析器处理，不删除支持，也不自动替换原有内容。

`{\r}`、`{\b}`、`{\a}`、`{\v}` 不列入常用工具栏；它们虽能被 Core 转义，但不是可靠的聊天排版功能。本次不再为这些字符增加“更多”入口。

通用语法的“通用”指可在支持对应解析流程的回复中使用，不表示任何字符串配置都支持。按钮能力由词条元数据控制。现有未知第三方词条仍允许原样手工编辑，显示“插件未声明字段能力”，不伪造有效性承诺。

### 解析先后必须保持

Core `formatReplySTR` 先按 `|` 随机选择，再还原 `{OR}` / `{DEVIDE}`，执行扩展格式化钩子，最后进行变量、牌堆与转义处理；消息发送收口再处理 `{SPLIT}`。没有命中变量的花括号内容可能尝试作为牌堆名。因此不能把所有 `{...}` 都自动认作可用变量，不能仅凭字段存在于全局默认表就展示按钮。

## 4. tName / tUserName 的核实结论

### 4.1 普通 Core 指令

`OlivaDiceCore/msgReply.py:144-158` 的 `unity_reply` 会复制 `dictTValue`，并把两个姓名字段初始化为发送者名称。之后 `tName` 会被角色卡名、目标名等覆盖，`tUserName` 也存在特定分支改写。

因此，经过该入口、继续传递相同上下文的普通回复，推荐字段按钮包含：

- `{tName}`：人物卡名称；若无人物卡，则为用户名称。个别明确改写该字段的管理类回复等例外，按该词条的专属说明展示，不把本定义套到不支持 tName 的回复上。
- `{tUserName}`：当前上下文中的用户名称，普通指令通常是发送者昵称。

这两个按钮只补进候选字段，不强行插入默认文案。每条回复在自己的 fields 中独立列出需要的姓名字段：可以两个都要、只要其中一个，或两个都不要；不使用字段组或隐式继承。

### 4.2 不能盲目继承的反例

| 场景 | 源码证据 | 处理 |
| --- | --- | --- |
| 机器人入群招呼 `strHello` | `ordinaryInviteManager.py:177-182` 只复制默认表 | 不提供“真实姓名”按钮；Core 默认值分别是 `N/A`、`用户` |
| 好友申请、群邀请通知 | `ordinaryInviteManager.py:49-75,92-115` 只写用户 ID、邀请者 ID、结果等 | 不把姓名默认值当作真实名称 |
| 帮助查询 | `helpDoc.py:125-133` 仅在有事件时设置 `tUserName` | `tUserName` 条件可用；不继承 `tName` |
| 敏感词替换标记 | `censorAPI.py` 的 `doCensorReplaceOlivOSSafe` 使用默认表 | 不是用户名称场景，不自动补姓名 |
| 团队成员显示 | `msgReplyModel.py:1981-1986` 使用局部 `format_dict` | 只支持成员的 `tUserName`、`tPcName` 及明确传入的参数，无 `tName` |
| 团队技能更新、SC、掷骰子模板 | 调用处传入独立字典 | 逐项使用局部字典，不能继承命令外层姓名 |
| 神话淬炼片段 `strMHEffect` | 团队 SC 路径仅传 `tOriginalLoss`、`tActualLoss` | 使用所有调用路径都适用的字段交集，不补姓名 |
| `strBotName` | `msgReply.py:7502` 直接读取为名字 | 不是通用回复格式化模板 |
| Logger 统计子模板 | `logger.py` 用指定 `.replace()` 替换 | 只声明明确被替换的字段，不套用 Core 所有语法 |

没有调用证据的源码保留键，附录照录默认模板并明确标记；不会因为名字看起来像命令回复就假定姓名有效。动态 `WithReason` 变体则依据 `skill_check_custom` 的拼接逻辑关联，不误判为无调用。

### 4.3 官方与第三方的边界

“WebUI 统一管理”是元数据维护归属，不等于所有官方模块都继承同一字段表。官方 Joy、Master、Logger、Odyssey、Story 的词条仍按各自调用方式登记。第三方只展示它自己声明的字段，不因键名为 `str...` 或使用 Core 的 `formatReplySTR` 就自动加姓名。

## 5. 元数据结构与维护方式

### 5.1 内置字典

拟新增 `OlivaDiceWebUI/reply_fields.json`，与现有 `reply_notes.json` 并列。后端模块导入阶段加载一次，避免 OPK 临时解包目录被清理后再读文件。

建议结构如下，字段名称为新方案，不是现有接口：

```json
{
  "schema": 1,
  "modules": {
    "OlivaDiceCore": {
      "strRoll": {
        "fields": {
          "tName": {"label": "人物卡名称", "description": "人物卡名称；若无人物卡，则为用户名称"},
          "tUserName": {"label": "用户名称", "description": "当前上下文中的用户名称"},
          "tRollResult": {"label": "掷骰结果", "description": "本次完整掷骰结果文本"}
        },
        "capabilities": ["core_format", "message_output"]
      },
      "strHello": {
        "fields": {},
        "capabilities": ["core_format", "message_output"],
        "description": "当前入群招呼路径没有填充真实姓名"
      },
      "strBotName": {
        "fields": {},
        "capabilities": [],
        "description": "机器人自称，按普通字符串使用"
      }
    }
  }
}
```

这里只展示结构样例，完整逐条模板与字段目录见附录。每条回复的 fields 都是独立、完整的字段声明，连同中文名称和说明写在该条目内，不引用字段组，也不从其他回复合并字段。只需要 tUserName 的回复就只写 tUserName，不必同时写 tName。

两个配置项分别控制不同种类的按钮：

- `fields`：当前回复的变量清单，例如 `{tName}`、`{tRollResult}`。这是字段按钮的唯一来源。
- `capabilities`：当前回复支持的处理能力，用于决定字段按钮之外的通用辅助按钮是否适用；不是追加变量列表，也不会给 fields 自动补字段。
- `core_format`：经过 Core 模板格式化，允许换行、制表符、随机回复分隔、普通竖线等对应语法。即使声明了它，也只能展示 fields 明确列出的变量。
- `message_output`：最终用于消息正文，可提供带平台限制说明的图片辅助。分条按钮还需确认该词条会经过 Core 分条发送流程，不能仅因它是消息正文就承诺分条有效。
- `capabilities` 为空：仍可展示 fields 明确声明的变量，但不展示未经声明支持的通用辅助；fields 也为空时按纯文本配置编辑。
- 带 Python `.format()` 或指定 `.replace()` 的模板没有 `core_format`；不要制造额外解析路径。

所以，“在 fields 的基础上新增另外的”如果指增加换行、随机、图片这类辅助按钮，可以这样理解；如果指自动增加其他变量，则不是。

### 5.2 字段列表规则

1. 元数据按“来源模块 + 回复键”组织，避免来源混淆。
2. 每条回复的每个字段独立写明中文名称和中文说明；同名字段在不同回复里可以有不同解释，不使用公共字段组或说明继承。
3. 字段按钮只读取当前条目的 fields，不对默认文案做运行时猜测，不扫描源码生成按钮，也不从 capabilities 推导或补充变量。
4. 默认文案提取用于维护目录和发现遗漏，不用于推断全部可用字段。
5. 同一回复中字段按变量名去重；不把相同作用的别名再次变成按钮。
6. 未识别的运行时回复允许手工输入，不禁止保存未知变量，避免误伤插件语法。
7. 不把元数据写进 `customReply.json`，不改变导入、导出和主从账号行为。
8. 后端返回字段描述与能力，前端只负责展示、插入；两端不各维护一份字段文案。
9. 普通页面加载不读取日志、用户记录或凭据来生成示例；字段说明使用静态文本。

## 6. 插件可选注入契约

### 6.1 拟新增公开接口

两种 WebUI 包顶层均导出同名接口：

```python
REPLY_FIELD_API_VERSION = 1

def register_reply_fields(owner: str, replies: dict) -> None:
    """按 owner 替换该插件上一份回复字段声明；不写磁盘、不改实际回复。"""
```

此接口尚不存在，需先实现 WebUI 再接入模板。不要让第三方直接访问 `service.REPLY_NOTES` 或某个内部全局字典。

`replies` 按回复键组织，每个条目包含：

- `note`：该回复的中文用途说明。
- `fields`：变量名 → `{label, description}`，插件显式写出所有希望显示的字段。
- `capabilities`：只声明解析与消息输出能力，以控制通用辅助按钮；不增加或继承任何变量。

注册时检查结构与字段类型；格式错误应明确记录错误，不吞掉、不阻止插件正常业务初始化。只注册描述，不接收回调、脚本、HTML，不执行插件传来的代码。中文说明一律按纯文本展示，不能交给 HTML 渲染。字段名需允许插件实际使用的名称，不只匹配 `t` 前缀。v1 的结构错误与冲突分别使用 TypeError / ValueError，消息只包含 owner、键名和错误类型，不回显整份声明。

### 6.2 有 WebUI 才注册

放在插件 `init_after` 对应的数据初始化流程中，先完成现有 Core 回复注入，再执行以下可选动作：

1. 使用 `Proc.get_plugin_list()` 判断目标 namespace 是否确实加载。
2. 从 `sys.modules` 获取已加载模块，不主动 `import` 未启用的 WebUI，避免意外加载其服务。
3. 检查公开 API 版本和函数是否存在。
4. 官方版、独立版都在时分别注册；只在其中一个时只注册一个。
5. 没有 WebUI 或旧版没有接口时直接跳过，不启动端口，不降低插件功能。
6. 注册失败只记录该次错误，回复处理继续工作；不能用 `except: pass` 静默掩盖。

### 6.3 初始化、重载与冲突

- 注册表在模块导入时创建，不能在 WebUI 的 `init_after` 中无条件清空：否则会抹掉先执行的插件注册。
- `register_reply_fields` 对同一 owner 采用整份替换；重复初始化不重复追加按钮，删掉的声明也能消失。
- WebUI 只使用当前 `Proc.get_plugin_list()` 中仍存在的 owner；卸载插件后的记录不展示。
- 宿主全量重载会重新加载模块，注册表随新模块重建，插件再次在 `init_after` 注册。
- 官方版与独立版独立保存注册数据，共享同一实现；源码开发模式可能引用同一模块，幂等注册仍成立。
- 第三方不能静默覆盖内置官方词条元数据。多个第三方争用同名回复键时明确报告冲突，不“最后注册者获胜”。这只是元数据规则，不替 Core 重新设计回复覆盖机制。
- 插件若改变官方回复的运行时格式化语义，不能只靠新字段声明伪装兼容；需要单独协调该官方词条元数据，不自动全局覆盖。

## 7. 规则插件模板要补什么

目标：`示例/Desom's_OVO_PluginTemplate/YourPluginName/`。当前 `msgCustomManager.py` 已有 NativeGUI 注释注入，没有 WebUI 字段接入；本次计划在其旁边增加可选字段注册，不改掉 NativeGUI。

### 7.1 在 msgCustom.py 声明

以下是拟新增 API 完成后的完整示例契约。现有示例命令确实在发送前赋了 `tTempleResult`，并在入口赋了两个姓名，因此这三个字段可由模板自己明确声明：

```python
dictReplyFields = {
    'strTemple': {
        'note': '示例命令的回复',
        'fields': {
            'tName': {
                'label': '当前对象名称',
                'description': '本模板入口取发送者名称；命令内部若覆盖则使用覆盖后的名称',
            },
            'tUserName': {
                'label': '用户昵称',
                'description': '触发示例命令的用户昵称',
            },
            'tTempleResult': {
                'label': '示例结果',
                'description': '示例命令计算后写入的结果文本',
            },
        },
        'capabilities': ['core_format', 'message_output'],
    },
}
```

声明不是赋值。仍由 `msgReply.py` 向本次 `dictTValue` 写入实际结果，WebUI 不负责运行命令或制造字段值。插件没有赋姓名就不要声明姓名；不能照抄本例后把所有插件都当作有两个名称。

### 7.2 在 msgCustomManager.py 增加可选注册函数

```python
def register_webui_reply_fields(Proc):
    import sys

    loaded = set(Proc.get_plugin_list())
    for namespace in ('OlivaDiceWebUI', 'OlivaDiceWebUIStandalone'):
        if namespace not in loaded:
            continue
        module = sys.modules.get(namespace)
        if getattr(module, 'REPLY_FIELD_API_VERSION', None) != 1:
            continue
        register = getattr(module, 'register_reply_fields', None)
        if not callable(register):
            continue
        try:
            register('YourPluginName', YourPluginName.msgCustom.dictReplyFields)
        except (TypeError, ValueError) as exc:
            Proc.log(3, 'YourPluginName: 回复字段说明注册失败：%s' % exc)
```

`YourPluginName` 已是该模板管理器中的模块引用；重命名插件时与既有 namespace 一起替换。接入位置为现有 `msgReply.data_init`，不是再新增另一套生命周期：

```python
def data_init(plugin_event, Proc):
    YourPluginName.msgCustomManager.initMsgCustom(Proc.Proc_data['bot_info_dict'])
    YourPluginName.msgCustomManager.register_webui_reply_fields(Proc)
```

### 7.3 轻量模板不强行迁移

LightPluginTemplate 使用自己的 `message_custom.json`、`message_variable.json` 和 `{user_name}` 等字段。它没有把这些回复放入 Core 的 `dictStrCustomDict`，仅注册说明也不会使其自动出现在 OlivaDiceWebUI 中。

因此，本功能实际接入改动放在 Core 规则模板。轻量模板现有说明文档补充适用边界和引用：只有插件本来就向 Core 注册了回复，才使用该接入方式。不要为了字段按钮把轻量模板的数据迁移到 Core，或强制新增 WebUI 依赖。

## 8. 编辑器与图片交互

### 8.1 字段插入

- “当前回复字段”按钮展示中文名称和变量写法，中文说明可见，手机不依赖 hover。
- 使用编辑器最后记录的 `selectionStart` / `selectionEnd`，按钮夺焦不丢位置。
- 有选区时替换选区；从未聚焦时追加到末尾；插入后回到编辑器，光标在插入内容之后。
- 账号或回复切换后重置选区；图片提示或其他弹层打开期间不允许向新词条误插旧操作。
- 沿用 `draft`、字数限制、脏状态、未保存确认与保存接口。
- 超过 20000 字时整次插入拒绝并提示，不截断字段或 CQ 码。
- 保留语法高亮与滚动同步；检查输入法组合、键盘操作、撤销重做。
- 姓名与其他变量统一列在当前回复自己的 fields 中，按变量名去重；没有“继承字段”区域，也不再另放重复姓名按钮。

### 8.2 图片插入

默认一次点击插入：

```text
[CQ:image,file=reply/图片名.png]
```

自动选中 `图片名.png`，便于替换。`reply/` 是建议整理目录，不是宿主强制目录。

提示必须说明：

- 文件在运行 OlivOS 的机器上，不是在浏览器所在机器。
- 上例实际位置是 `OlivOS目录/data/images/reply/图片名.png`。
- 子文件夹示例：实际文件 `data/images/reply/表情/开心.png`，写入 `file=reply/表情/开心.png`。
- 可手工建立子文件夹，路径统一写 `/`，保留扩展名并注意 Linux 大小写。
- 不要在相对路径再次加 `data/images/`，宿主会补齐。
- 本按钮不上传、不创建文件夹、不验证本地文件存在，不把插入成功说成发送成功。
- 文件名尽量避免 CQ 参数分隔符、方括号和竖线；后者在 Core 模板中还有随机分隔含义。
- 图片发送取决于目标平台与适配器；纯名称、编号、令牌等配置项不提供图片按钮。

证据：宿主 `contentAPI.resourcePathTransform` 拼到 `data/<ftype>`；OneBot 与 QQ 官方适配器对图片使用 `images`。不是 `plugin/data/image/`。

## 9. 实施清单

### 阶段 A：元数据与接口

1. 在 WebUI 新增 `reply_fields.json` 与一个小型注册模块 `reply_fields.py`；加载内置字典、管理第三方注册与去重。
2. 根据附录登记六模块回复。默认文案字段是基础，独立局部字典中的额外字段一并登记；姓名按本方案分类，不能全局自动加。
3. `service.replies` 保留现有列表语义，补充每条字段与能力；通用按钮定义在回复查询响应中只传一份。
4. 官方 `bridge.py`、独立版 `server.py` 使用相同查询结果契约；前端 `Reply` 类型与相关读取处同步。
5. 两个包顶层公开同名注册 API，`scripts/package.py` 把新 JSON 和共享模块加入独立版打包列表。

### 阶段 B：前端

1. 在 `syntaxEditor.tsx` 提供明确的选区和插入控制接口，避免从页面随意查 DOM 修改值。
2. `replyHighlight.tsx` 透传该接口，保留原高亮逻辑。
3. `RepliesPage.tsx` 增加字段、通用语法和图片入口、中文说明、能力禁用原因。
4. `api.ts` 与主页面回复读取调用同步更新；共用 `SyntaxEditor` 的程心编辑器保持原行为。
5. 复用现有按钮、卡片和主题，窄屏换行，不引入新编辑器库。

### 阶段 C：模板和使用说明

1. 规则模板 `msgCustom.py` 增加字段声明示例。
2. `msgCustomManager.py` 增加有能力才注册的帮助函数。
3. 在现有 `data_init` 接入注册；正常 Core 回复注入始终执行。
4. 现有模板注释和轻量模板说明补充“元数据不等于运行时变量”“无 WebUI 不注册”的说明。
5. WebUI README 补充按钮、图片路径及第三方 API 用法。

## 10. 验收与失败边界

### 元数据验收

- 内置六模块每个源码默认键都有条目；别名只保留一个常用按钮。
- Core 普通指令姓名补充、帮助只有条件 `tUserName`、团队局部字典、无姓名通知等分别验证。
- 默认文案没有用到、但实际局部字典支持的 `tOldValue` / `tNewValue` / `tSanLossExpr` / `tRollDetail` 可被正确展示。
- 注册数据只有中文说明与变量名，不包含实际用户隐私、令牌或运行时结果。
- 无 WebUI、仅旧版 WebUI、仅官方版、仅独立版、两版同时加载均不影响原插件命令。
- 两种初始化先后顺序、重复注册、全量重载、owner 不再加载、键冲突、非法声明有确定结果。
- 元数据失败时不能伪造默认字段，也不能阻断回复编辑和正常命令。

### 前端验收

- 首尾、中间、选区、连续插入、失焦后插入、账号切换准确。
- 取消图片操作或切换词条不误改另一份草稿。
- Unicode 名称、换行、反斜杠与图片子目录保存再读取不变。
- 字数上限不产生残缺变量；无自动保存；撤销重做与中文输入法可用。
- 手机与桌面、亮暗主题实际打开页面检查；不实发 QQ。
- 共用语法编辑器的程心页面无回归。

### 拟执行验证入口

实施完成后的验证使用现有 `tests/test_webui.py` 相关用例，新增测试只覆盖此功能的输入/输出与不确定边界；字段接入测试重点验证用户看到的字段和禁用原因，不测试纯文本拼接或实现细节。前端沿用 `npm run lint --prefix frontend`，需要交付安装包时构建两版并检查新字典确实存在。浏览器针对回复词编辑器与共享编辑器调用方做小范围回归，不运行无关全量用例，不连接真实 QQ 消息出口。

本次仅文档，核验的是目录完整性、模板与源码一致性、中文说明覆盖和接入示例语法；不能据此声称新功能已经运行。

## 11. 需要保留的事实边界

- 本文默认“olivos 项目里面的”是当前 WebUI 明确管理的六个官方模块；第三方无需逐个修改 WebUI 内置字典。
- 对不能格式化的纯文本条目仍保留编辑与中文解释，只禁用不适用按钮，不替用户改变 Core 处理逻辑。
- 如果目标变为“所有 Core 场景必须返回真实姓名”，那是另一个 Core 行为变更，需要决定申请通知、机器人入群、团队成员等分别指谁；不是本次字段按钮能解决的。
- 附录“模板内字段”是准确的源码占位符清单，不等于运行时全部可能变量；“补充候选”明确区分局部字典实证和普通命令上下文推断。
- 对未找到调用的保留键不删除、不编造触发入口；默认模板仍逐条列出。当前目录不会承诺覆盖未来安装的新插件。

## 12. 源码目录与统计

| 模块 | 默认回复数 |
| --- | ---: |
| OlivaDiceCore | 343 |
| OlivaDiceJoy | 4 |
| OlivaDiceMaster | 51 |
| OlivaDiceLogger | 77 |
| OlivaDiceOdyssey | 26 |
| OlivaStoryCore | 5 |
| **合计** | **506** |

以上计数只统计 `dictStrCustom`。本次默认文本取自每个仓库的 `<模块名>/msgCustom.py`，用途说明取自 WebUI 的 `reply_notes.json`；调用位置取自六模块 Python 源码的静态索引。没有执行插件导入。

### 默认模板来源快照

下列哈希用于识别本文提取时的源码快照，不代表上游版本或未发布变更的归属。

| 模块 | msgCustom.py SHA-256 |
| --- | --- |
| OlivaDiceCore | `481cd286bb5cc38b4d8f8cf7060931f0747c79c90bc4df2dd587e6c614a7f178` |
| OlivaDiceJoy | `6b831e566d57946bee4ca064f61a1edc94a857a218de3bcb6e7cf1736fe393a5` |
| OlivaDiceMaster | `44f6a2213dfe533e9559b28de086efbce6b03ba4e35fc5d3eda202752a5c13e9` |
| OlivaDiceLogger | `4f841e7a7b5a07f37edd1313aae9127f1fa504e3697d65a090914b4ca28f39a4` |
| OlivaDiceOdyssey | `8df761cd7aaae48512a090935d6d322ccc5cd0da91e4258d1a88fa2ca72d50ea` |
| OlivaStoryCore | `21687789eaa65fac789273a4c30500c561ae4956d80294c6a0ea64a6d861d8c8` |

## 附录：506 条回复的默认模板与字段

阅读规则：

- 每个四级标题对应一个回复键，不省略无变量词条和空白分隔符。
- `text` 代码块是 Python 字符串求值后的原始默认文本；保留实际换行。代码围栏前额外一行是 Markdown 边界，不属于字符串。只有空白的模板也照录，并单列空白解释。
- “默认模板字段”只证明默认值使用了该占位符；“额外局部字段”来自真实传入字典；“普通上下文候选”是对 Core 入口及字典传递的静态判断，不是运行结果。
- 字段表没有列出的全局变量不自动提供。专门的小字典以本表为界；通用按钮按前文解析能力提供。
- Core 姓名策略逐条写明；非 Core 模块不自动补姓名。第三方未知词条无论叫什么键都按可选注册契约处理。
- 普通人物卡与掷骰场景中，`tName` 的中文说明统一为“人物卡名称；若无人物卡，则为用户名称”。下文“当前操作对象名”“人物卡或角色名称”等概述按此理解；对抗、代骰对应相应对象，管理类回复明确另作赋值的仍保留专属解释。
- 一个回复可有多处调用，后面的调用证据列出所有已定位的唯一文件/行/函数；它们是本地源码行号，后续修改可能移动。

### 1. OlivaDiceCore（343 条）

#### 1.1 `strBotName`

**用途**：机器人的自称

**默认模板**：

```text
Bot
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：不是通用回复格式化入口；不自动提供 tName / tUserName。

**消费方式与限制**：直接读取的机器人名称配置；不启用变量、随机回复、分条和图片按钮。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:24`。

**调用证据**：`OlivaDiceCore/msgReply.py:110`（`unity_init_after`）；`OlivaDiceCore/msgReply.py:7502`（`replyMsg`）；`OlivaDiceCore/msgReply.py:7773`（`sendMsgByEvent`）；`OlivaDiceCore/msgReply.py:7903`（`_replyMsgPrivateByEvent`）；`OlivaDiceCore/pulse.py:56`（`unity_heartbeat`）。

#### 1.2 `strForGroupOnly`

**用途**：当在非群聊场景调用功能时回复的缺省语句

**默认模板**：

```text
此功能仅对群聊开放
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:25`。

**调用证据**：`OlivaDiceCore/msgReply.py:1538`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2455`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3371`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3403`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5627`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5649`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6837`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:459`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:508`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:580`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:681`（`replySET_command`）；`OlivaDiceLogger/msgReply.py:411`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:696`（`unity_reply`）。

#### 1.3 `strSetStr`

**用途**：更新 str 回复词时的回复

**默认模板**：

```text
回复词[{tStrName}]已更新
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tStrName}` | 正在修改的回复词键名 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:26`。

**调用证据**：`OlivaDiceCore/msgReply.py:1020`（`unity_reply`）。

#### 1.4 `strBecomeMaster`

**用途**：完成认证并成为Master时的回复词

**默认模板**：

```text
口令正确，[{tUserName}]已成为Master
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:27`。

**调用证据**：`OlivaDiceCore/msgReply.py:1121`（`unity_reply`）。

#### 1.5 `strBecomeMasterAlready`

**用途**：Master权限者忘了自己已经认证过；并尝试再次认证时的回复词

**默认模板**：

```text
你已经拥有Master权限，无需再次认证
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:28`。

**调用证据**：`OlivaDiceCore/msgReply.py:373`（`unity_reply`）。

#### 1.6 `strCantBecomeMaster`

**用途**：未完成认证，无法成为Master时的回复词

**默认模板**：

```text
无Master权限且口令错误，拒绝认证
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:29`。

**调用证据**：`OlivaDiceCore/msgReply.py:1134`（`unity_reply`）。

#### 1.7 `strMasterSystemRestart`

**用途**：远程调用重载时的回复词

**默认模板**：

```text
[{tUserName}]远程调用重载
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:30`。

**调用证据**：`OlivaDiceCore/msgReply.py:989`（`unity_reply`）。

#### 1.8 `strMasterConsoleShow`

**用途**：显示配置项时的回复词

**默认模板**：

```text
[{tConsoleKey}]当前为[{tConsoleValue}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConsoleKey}` | 核心配置项名称 | 默认模板字段 |
| `{tConsoleValue}` | 核心配置项的值或列表 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:31`。

**调用证据**：`OlivaDiceCore/msgReply.py:942`（`unity_reply`）。

#### 1.9 `strMasterConsoleShowList`

**用途**：显示配置项列表时的回复词

**默认模板**：

```text
[{tConsoleKey}]当前为:
{tConsoleValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConsoleKey}` | 核心配置项名称 | 默认模板字段 |
| `{tConsoleValue}` | 核心配置项的值或列表 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:32`。

**调用证据**：`OlivaDiceCore/msgReply.py:849`（`unity_reply`）。

#### 1.10 `strMasterConsoleSet`

**用途**：设置配置项时的回复词

**默认模板**：

```text
[{tUserName}]已将[{tConsoleKey}]设置为[{tConsoleValue}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConsoleKey}` | 核心配置项名称 | 默认模板字段 |
| `{tConsoleValue}` | 核心配置项的值或列表 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:33`。

**调用证据**：`OlivaDiceCore/msgReply.py:973`（`unity_reply`）。

#### 1.11 `strMasterConsoleAppend`

**用途**：追加配置项时的回复词

**默认模板**：

```text
[{tUserName}]已修改[{tConsoleKey}]条目
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConsoleKey}` | 核心配置项名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:34`。

**调用证据**：`OlivaDiceCore/msgReply.py:722`（`unity_reply`）；`OlivaDiceCore/msgReply.py:835`（`unity_reply`）。

#### 1.12 `strMasterConsoleSetInvalid`

**用途**：尝试设置非法的配置值时的回复词

**默认模板**：

```text
非法的配置值
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:35`。

**调用证据**：`OlivaDiceCore/msgReply.py:712`（`unity_reply`）；`OlivaDiceCore/msgReply.py:772`（`unity_reply`）；`OlivaDiceCore/msgReply.py:790`（`unity_reply`）；`OlivaDiceCore/msgReply.py:798`（`unity_reply`）；`OlivaDiceCore/msgReply.py:825`（`unity_reply`）；`OlivaDiceCore/msgReply.py:955`（`unity_reply`）。

#### 1.13 `strMasterConsoleNotFound`

**用途**：尝试访问不存在的配置项时的回复词

**默认模板**：

```text
无法访问的配置项
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:36`。

**调用证据**：`OlivaDiceCore/msgReply.py:947`（`unity_reply`）；`OlivaDiceCore/msgReply.py:978`（`unity_reply`）。

#### 1.14 `strMasterRemoteOn`

**用途**：远程开启时的回复词

**默认模板**：

```text
已在[{tId}]远程开启
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:37`。

**调用证据**：`OlivaDiceCore/msgReply.py:482`（`unity_reply`）；`OlivaDiceCore/msgReply.py:534`（`unity_reply`）；`OlivaDiceCore/msgReply.py:621`（`unity_reply`）。

#### 1.15 `strMasterRemoteOff`

**用途**：远程关闭时的回复词

**默认模板**：

```text
已在[{tId}]远程关闭
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:38`。

**调用证据**：`OlivaDiceCore/msgReply.py:486`（`unity_reply`）；`OlivaDiceCore/msgReply.py:538`（`unity_reply`）；`OlivaDiceCore/msgReply.py:625`（`unity_reply`）。

#### 1.16 `strMasterRemoteOnAlready`

**用途**：尝试远程开启，但已经开启时的回复词

**默认模板**：

```text
[{tId}]已处于开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:39`。

**调用证据**：`OlivaDiceCore/msgReply.py:491`（`unity_reply`）；`OlivaDiceCore/msgReply.py:543`（`unity_reply`）；`OlivaDiceCore/msgReply.py:640`（`unity_reply`）。

#### 1.17 `strMasterRemoteOffAlready`

**用途**：尝试远程关闭，但已经关闭时的回复词

**默认模板**：

```text
[{tId}]已处于关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:40`。

**调用证据**：`OlivaDiceCore/msgReply.py:495`（`unity_reply`）；`OlivaDiceCore/msgReply.py:547`（`unity_reply`）；`OlivaDiceCore/msgReply.py:644`（`unity_reply`）。

#### 1.18 `strMasterRemoteDefaultOn`

**用途**：远程默认开启时的回复词

**默认模板**：

```text
已在[{tId}]远程默认开启
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:41`。

**调用证据**：`OlivaDiceCore/msgReply.py:612`（`unity_reply`）。

#### 1.19 `strMasterRemoteDefaultOff`

**用途**：远程默认关闭时的回复词

**默认模板**：

```text
已在[{tId}]远程默认关闭
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:42`。

**调用证据**：`OlivaDiceCore/msgReply.py:616`（`unity_reply`）。

#### 1.20 `strMasterRemoteDefaultOnAlready`

**用途**：尝试远程默认开启，但已经默认开启时的回复词

**默认模板**：

```text
[{tId}]已处于默认开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:43`。

**调用证据**：`OlivaDiceCore/msgReply.py:631`（`unity_reply`）。

#### 1.21 `strMasterRemoteDefaultOffAlready`

**用途**：尝试远程默认关闭，但已经默认关闭时的回复词

**默认模板**：

```text
[{tId}]已处于默认关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:44`。

**调用证据**：`OlivaDiceCore/msgReply.py:635`（`unity_reply`）。

#### 1.22 `strMasterRemoteNone`

**用途**：尝试远程设置但未找到对应的记录时的回复词

**默认模板**：

```text
设置失败，未找到[{tId}]的相关记录
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 远程控制目标的群或会话标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:45`。

**调用证据**：`OlivaDiceCore/msgReply.py:551`（`unity_reply`）；`OlivaDiceCore/msgReply.py:555`（`unity_reply`）。

#### 1.23 `strAddCensor`

**用途**：敏感词添加时的回复词

**默认模板**：

```text
敏感词已添加
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:46`。

**调用证据**：`OlivaDiceCore/msgReply.py:1078`（`unity_reply`）。

#### 1.24 `strDelCensor`

**用途**：敏感词移除时的回复词

**默认模板**：

```text
敏感词已移除
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:47`。

**调用证据**：`OlivaDiceCore/msgReply.py:1100`（`unity_reply`）。

#### 1.25 `strCensorReplace`

**用途**：在回复中用于替换敏感词的符号

**默认模板**：

```text
*
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:48`。

**调用证据**：`OlivaDiceCore/censorAPI.py:425`（`doCensorReplaceOlivOSSafe`）。

#### 1.26 `strNeedMaster`

**用途**：没有Master权限却触发了相关指令时的提示

**默认模板**：

```text
需要Master权限
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:49`。

**调用证据**：`OlivaDiceCore/msgReply.py:1180`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1243`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:569`（`unity_reply`）。

#### 1.27 `strNeedAdmin`

**用途**：没有管理员以上权限却触发了相关指令时的提示

**默认模板**：

```text
需要管理员以上权限
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:50`。

**调用证据**：`OlivaDiceCore/msgReply.py:1209`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1272`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1324`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1373`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1391`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1533`（`unity_reply`）。

#### 1.28 `strWelcomeSet`

**用途**：【.welcome】群内欢迎词设置

**默认模板**：

```text
欢迎词已设置
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:51`。

**调用证据**：`OlivaDiceCore/msgReply.py:1510`（`unity_reply`）。

#### 1.29 `strWelcomeDel`

**用途**：【.welcome】群内欢迎词清除

**默认模板**：

```text
欢迎词已清除
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:52`。

**调用证据**：`OlivaDiceCore/msgReply.py:1528`（`unity_reply`）。

#### 1.30 `strHello`

**用途**：入群后的打招呼消息（若留空则不发送消息）

**默认模板**：

```text
欢迎使用本机器人! 请使用[.help]查看帮助
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:53`。

**调用证据**：`OlivaDiceCore/ordinaryInviteManager.py:181`（`unity_group_member_increase`）。

#### 1.31 `strBot`

**用途**：【.bot】指令；回复的主要信息

**默认模板**：

```text
欢迎使用本机器人! 请使用[.help]查看帮助
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:54`。

**调用证据**：`OlivaDiceCore/msgReply.py:1469`（`unity_reply`）。

#### 1.32 `strBotExit`

**用途**：【.bot exit】指令；指令退群时的回复词

**默认模板**：

```text
即将退出本群
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:55`。

**调用证据**：`OlivaDiceCore/msgReply.py:1384`（`unity_reply`）。

#### 1.33 `strBotExitRemote`

**用途**：远程指令退群时的回复词（用户侧）

**默认模板**：

```text
收到远程控制, 即将退出本群，骰主附加消息：{tExtraMsg}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tExtraMsg}` | 骰主附加消息 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:56`。

**调用证据**：`OlivaDiceCore/msgReply.py:414`（`unity_reply`）。

#### 1.34 `strBotExitRemoteShow`

**用途**：远程指令退群时的回复词（骰主侧）

**默认模板**：

```text
即将远程退出群[{tGroupId}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:57`。

**调用证据**：`OlivaDiceCore/msgReply.py:407`（`unity_reply`）。

#### 1.35 `strBotExitRemoteUnit`

**用途**：远程退群时逐个显示已退出的群（骰主侧）

**默认模板**：

```text
已退出群[{tGroupId}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:58`。

**调用证据**：`OlivaDiceCore/msgReply.py:421`（`unity_reply`）。

#### 1.36 `strBotAddFriendNotice`

**用途**：好友添加时通知窗口的消息

**默认模板**：

```text
好友添加请求, 来自[{tUserId}]
备注:{tComment}
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tComment}` | 好友或群邀请申请的备注 | 默认模板字段 |
| `{tResult}` | 好友请求的接受或忽略结果 | 默认模板字段 |
| `{tUserId}` | 对应场景的用户标识 | 默认模板字段 |

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:59`。

**调用证据**：`OlivaDiceCore/ordinaryInviteManager.py:115`（`unity_friend_add_request`）。

#### 1.37 `strBotAddGroupNotice`

**用途**：群邀请时通知窗口的消息

**默认模板**：

```text
群添加请求，来自群[{tGroupId}], 邀请者[{tInvaterId}]
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tInvaterId}` | 邀请者用户标识；沿用 Core 的既有拼写 | 默认模板字段 |
| `{tResult}` | 群邀请的接受或忽略结果 | 默认模板字段 |

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:60`。

**调用证据**：`OlivaDiceCore/ordinaryInviteManager.py:74`（`unity_group_invite_request`）。

#### 1.38 `strBotAddGroupNoticeIgnoreResult`

**用途**：群邀请时自动忽略的通知窗口消息片段

**默认模板**：

```text
已忽略
请输入[{tAcceptCommand}]以远程接受请求
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAcceptCommand}` | 接受当前请求的命令文本 | 默认模板字段 |

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:61`。

**调用证据**：`OlivaDiceCore/ordinaryInviteManager.py:67`（`unity_group_invite_request`）。

#### 1.39 `strBotAddGroupRemoteAcceptShow`

**用途**：手动接受群邀请时的通知窗口消息

**默认模板**：

```text
已远程接受请求[{tInvateFlag}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tInvateFlag}` | 远程接受的群邀请请求标识；沿用 Core 的既有拼写 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:62`。

**调用证据**：`OlivaDiceCore/msgReply.py:657`（`unity_reply`）。

#### 1.40 `strAccept`

**用途**：群邀请时自动接受的通知窗口消息片段；默认为：已接受

**默认模板**：

```text
已接受
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:63`。

**调用证据**：`OlivaDiceCore/ordinaryInviteManager.py:71`（`unity_group_invite_request`）；`OlivaDiceCore/ordinaryInviteManager.py:112`（`unity_friend_add_request`）。

#### 1.41 `strIgnore`

**用途**：群邀请时自动忽略的通知窗口消息片段；默认为：已忽略

**默认模板**：

```text
已忽略
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此路径仅复制默认表，未赋真实姓名；通常得到 tName=N/A、tUserName=用户，不作为姓名按钮提供。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:64`。

**调用证据**：`OlivaDiceCore/ordinaryInviteManager.py:108`（`unity_friend_add_request`）。

#### 1.42 `strReject`

**用途**：群邀请时自动驳回的通知窗口消息片段；默认为：已驳回

**默认模板**：

```text
已驳回
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：当前六模块源码未定位到字面调用，不能宣称有有效姓名；保留模板记录，不自动补姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:65`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 1.43 `strBotOn`

**用途**：【.bot on】指令；机器人开启时的回复词

**默认模板**：

```text
开启成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:66`。

**调用证据**：`OlivaDiceCore/msgReply.py:1199`（`unity_reply`）。

#### 1.44 `strBotAlreadyOn`

**用途**：【.bot on】指令；尝试开启机器人，；但是机器人已经处于开启状态时的回复词

**默认模板**：

```text
已经处于开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:67`。

**调用证据**：`OlivaDiceCore/msgReply.py:1204`（`unity_reply`）。

#### 1.45 `strBotOff`

**用途**：【.bot off】指令；机器人关闭时的回复词

**默认模板**：

```text
关闭成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:68`。

**调用证据**：`OlivaDiceCore/msgReply.py:1262`（`unity_reply`）。

#### 1.46 `strBotAlreadyOff`

**用途**：【.bot off】指令；尝试关闭机器人，；但是机器人已经处于关闭状态时的回复词

**默认模板**：

```text
已经处于关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:69`。

**调用证据**：`OlivaDiceCore/msgReply.py:1267`（`unity_reply`）。

#### 1.47 `strBotNotUnderHost`

**用途**：所使用的功能需要在频道场景下时的回复词

**默认模板**：

```text
无所属主频道
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:70`。

**调用证据**：`OlivaDiceCore/msgReply.py:886`（`unity_reply`）；`OlivaDiceCore/msgReply.py:920`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1319`（`unity_reply`）；`OlivaDiceCore/msgReply.py:1368`（`unity_reply`）。

#### 1.48 `strBotHostLocalOn`

**用途**：（默认关闭模式）；机器人在本主频道开启时的回复词

**默认模板**：

```text
本主频道开启成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:71`。

**调用证据**：`OlivaDiceCore/msgReply.py:1309`（`unity_reply`）。

#### 1.49 `strBotAlreadyHostLocalOn`

**用途**：（默认关闭模式）；尝试在本主频道开启机器人，；但是机器人已经处于开启状态时的回复词

**默认模板**：

```text
本主频道已经处于开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:72`。

**调用证据**：`OlivaDiceCore/msgReply.py:1314`（`unity_reply`）。

#### 1.50 `strBotHostLocalOff`

**用途**：（默认关闭模式）；机器人在本主频道关闭时的回复词

**默认模板**：

```text
本主频道关闭成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:73`。

**调用证据**：`OlivaDiceCore/msgReply.py:1358`（`unity_reply`）。

#### 1.51 `strBotAlreadyHostLocalOff`

**用途**：（默认关闭模式）；尝试在本主频道关闭机器人，；但是机器人已经处于关闭状态时的回复词

**默认模板**：

```text
本主频道已经处于关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:74`。

**调用证据**：`OlivaDiceCore/msgReply.py:1363`（`unity_reply`）。

#### 1.52 `strBotHostOn`

**用途**：（默认开启模式）；机器人在本主频道开启时的回复词

**默认模板**：

```text
本主频道进入默认开启模式
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:75`。

**调用证据**：`OlivaDiceCore/msgReply.py:877`（`unity_reply`）。

#### 1.53 `strBotAlreadyHostOn`

**用途**：（默认开启模式）；尝试在本主频道开启机器人，；但是机器人已经处于开启状态时的回复词

**默认模板**：

```text
本主频道已经处于默认开启模式
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:76`。

**调用证据**：`OlivaDiceCore/msgReply.py:881`（`unity_reply`）。

#### 1.54 `strBotHostOff`

**用途**：（默认开启模式）；机器人在本主频道关闭时的回复词

**默认模板**：

```text
本主频道进入默认关闭模式
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:77`。

**调用证据**：`OlivaDiceCore/msgReply.py:911`（`unity_reply`）。

#### 1.55 `strBotAlreadyHostOff`

**用途**：（默认开启模式）；尝试在本主频道关闭机器人，；但是机器人已经处于关闭状态时的回复词

**默认模板**：

```text
本主频道已经处于默认关闭模式
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:78`。

**调用证据**：`OlivaDiceCore/msgReply.py:915`（`unity_reply`）。

#### 1.56 `strHelpDoc`

**用途**：【.help】指令；的回复格式

**默认模板**：

```text
已为[{tUserName}]找到以下条目:
{tHelpDocResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tHelpDocResult}` | 帮助文档内容或相似条目列表 | 默认模板字段 |
| `{tUserName}` | 查询帮助的发送者昵称；无 plugin_event 调用时仅有默认值 | 默认模板字段 |

**姓名策略**：提供 tUserName（有消息事件时为发送者）；tName 在独立帮助路径未赋值，不作为通用按钮。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:79`。

**调用证据**：`OlivaDiceCore/helpDoc.py:162`（`getHelp`）；`OlivaDiceCore/msgReply.py:1574`（`unity_reply`）。

#### 1.57 `strHelpDocRecommend`

**用途**：【.help】指令；未找到条目并触发模糊搜索时的回复格式

**默认模板**：

```text
已为[{tUserName}]找到以下相似条目:
{tHelpDocResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tHelpDocResult}` | 帮助文档内容或相似条目列表 | 默认模板字段 |
| `{tUserName}` | 查询帮助的发送者昵称；无 plugin_event 调用时仅有默认值 | 默认模板字段 |

**姓名策略**：提供 tUserName（有消息事件时为发送者）；tName 在独立帮助路径未赋值，不作为通用按钮。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:80`。

**调用证据**：`OlivaDiceCore/helpDoc.py:191`（`getHelp`）。

#### 1.58 `strHelpDocNotFound`

**用途**：【.help】指令；未找到条目时的回复内容

**默认模板**：

```text
未找到匹配条目
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 查询帮助的发送者昵称；无 plugin_event 调用时仅有默认值 | 条件可用 |

**姓名策略**：提供 tUserName（有消息事件时为发送者）；tName 在独立帮助路径未赋值，不作为通用按钮。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:81`。

**调用证据**：`OlivaDiceCore/helpDoc.py:196`（`getHelp`）；`OlivaDiceCore/helpDoc.py:220`（`getHelp`）；`OlivaDiceCore/helpDoc.py:227`（`getHelp`）。

#### 1.59 `strDrawTi`

**用途**：【.ti】指令；临时症状抽取的回复词

**默认模板**：

```text
[{tName}]疯狂发作-临时症状:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tResult}` | 抽取的临时疯狂症状 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:82`。

**调用证据**：`OlivaDiceCore/msgReply.py:2010`（`unity_reply`）。

#### 1.60 `strDrawLi`

**用途**：【.li】指令；总结症状抽取的回复词

**默认模板**：

```text
[{tName}]疯狂发作-总结症状:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tResult}` | 抽取的总结疯狂症状 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:83`。

**调用证据**：`OlivaDiceCore/msgReply.py:2017`（`unity_reply`）。

#### 1.61 `strDrawSk`

**用途**：【.sk】指令；震骇反应抽取的回复词

**默认模板**：

```text
[{tName}]震骇反应:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tResult}` | 抽取的震骇反应 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:84`。

**调用证据**：`OlivaDiceCore/msgReply.py:2024`（`unity_reply`）。

#### 1.62 `strDrawPh`

**用途**：【.ph】指令；异变恐惧症状抽取的回复词

**默认模板**：

```text
[{tName}]异变-恐惧症状:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tResult}` | 抽取的异变恐惧症状 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:85`。

**调用证据**：`OlivaDiceCore/msgReply.py:2031`（`unity_reply`）。

#### 1.63 `strDrawName`

**用途**：【.name】指令；随机名称抽取的回复词

**默认模板**：

```text
[{tUserName}]的随机名称:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 随机姓名结果 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:86`。

**调用证据**：`OlivaDiceCore/msgReply.py:2246`（`unity_reply`）。

#### 1.64 `strDrawDeck`

**用途**：【.draw】指令；牌堆抽取的回复词

**默认模板**：

```text
[{tUserName}]抽到了:
{tDrawDeckResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDrawDeckResult}` | 抽牌结果或推荐牌堆列表 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 条件可用 |

**姓名策略**：带 valDict 的指令调用可提供两者；脱离消息上下文调用只有默认值，标为条件可用。

**消费方式与限制**：getDrawDeck 可独立调用或接受指令 valDict；姓名只在传入有效消息上下文时可靠。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:87`。

**调用证据**：`OlivaDiceCore/drawCard.py:600`（`getDrawDeck`）。

#### 1.65 `strDrawDeckHideShow`

**用途**：【.drawh】指令；牌堆暗抽取的回复词（群内）

**默认模板**：

```text
[{tUserName}]进行了暗抽牌
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:88`。

**调用证据**：`OlivaDiceCore/msgReply.py:1678`（`unity_reply`）。

#### 1.66 `strDrawDeckRecommend`

**用途**：【.draw/.drawh】指令；牌堆抽取的回复词（结果）

**默认模板**：

```text
已为[{tUserName}]找到以下相似牌堆:
{tDrawDeckResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDrawDeckResult}` | 抽牌结果或推荐牌堆列表 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 条件可用 |

**姓名策略**：带 valDict 的指令调用可提供两者；脱离消息上下文调用只有默认值，标为条件可用。

**消费方式与限制**：getDrawDeck 可独立调用或接受指令 valDict；姓名只在传入有效消息上下文时可靠。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:89`。

**调用证据**：`OlivaDiceCore/drawCard.py:612`（`getDrawDeck`）。

#### 1.67 `strDrawDeckNotFound`

**用途**：【.draw/.drawh】指令；牌堆抽取的回复词（结果）

**默认模板**：

```text
牌堆未找到
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 条件可用 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 条件可用 |

**姓名策略**：带 valDict 的指令调用可提供两者；脱离消息上下文调用只有默认值，标为条件可用。

**消费方式与限制**：getDrawDeck 可独立调用或接受指令 valDict；姓名只在传入有效消息上下文时可靠。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:90`。

**调用证据**：`OlivaDiceCore/drawCard.py:616`（`getDrawDeck`）。

#### 1.68 `strRollRecord`

**用途**：【.rr】指令；重放掷骰时的回复词

**默认模板**：

```text
按照[{tRollFormatType}]重新显示的上次掷骰:
{tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollFormatType}` | 重新显示掷骰时的结果格式名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:91`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:824`（`replyRR_command`）。

#### 1.69 `strRoll`

**用途**：【.r】等指令；掷骰时的回复词

**默认模板**：

```text
[{tName}]掷骰: {tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:92`。

**调用证据**：`OlivaDiceCore/msgReply.py:7426`（`unity_reply`）；`OlivaDiceJoy/msgReply.py:217`（`poke_rd`）。

#### 1.70 `strRollWithReason`

**用途**：【.r】等指令；带理由掷骰时的回复词

**默认模板**：

```text
[{tName}]由于[{tRollReason}]掷骰: {tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:93`。

**调用证据**：`OlivaDiceCore/msgReply.py:7415`（`unity_reply`）。

#### 1.71 `strRollHide`

**用途**：【.rh】等指令；掷暗骰时的回复词（结果）

**默认模板**：

```text
于群[{tGroupId}]中[{tName}]掷骰: {tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:94`。

**调用证据**：`OlivaDiceCore/msgReply.py:7433`（`unity_reply`）。

#### 1.72 `strRollHideWithReason`

**用途**：【.rh】等指令；带理由掷暗骰时的回复词（结果）

**默认模板**：

```text
于群[{tGroupId}]中[{tName}]由于[{tRollReason}]掷骰: {tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:95`。

**调用证据**：`OlivaDiceCore/msgReply.py:7423`（`unity_reply`）。

#### 1.73 `strRollHideShow`

**用途**：【.rh】等指令；掷暗骰时的回复词（群内）

**默认模板**：

```text
[{tName}]掷暗骰
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:96`。

**调用证据**：`OlivaDiceCore/msgReply.py:7428`（`unity_reply`）。

#### 1.74 `strRollHideShowWithReason`

**用途**：【.rh】等指令；带理由掷暗骰时的回复词（群内）

**默认模板**：

```text
[{tName}]由于[{tRollReason}]掷暗骰
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:97`。

**调用证据**：`OlivaDiceCore/msgReply.py:7418`（`unity_reply`）。

#### 1.75 `strRollRange`

**用途**：OneDice标准的全量测试指令回复格式

**默认模板**：

```text
表达式: {tRollPara}
细节: {tRollResultDetail}
结果: {tRollResultInt}
范围: {tRollResultIntRange}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tRollResultDetail}` | 掷骰计算细节 | 默认模板字段 |
| `{tRollResultInt}` | 掷骰结果数值 | 默认模板字段 |
| `{tRollResultIntRange}` | 表达式结果的可能范围 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:98`。

**调用证据**：`OlivaDiceCore/msgReply.py:6885`（`unity_reply`）。

#### 1.76 `strRollError01`

**用途**：掷骰错误:；无法解析的表达式

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！无法解析的表达式！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:99`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:925`（`get_SkillCheckError`）。

#### 1.77 `strRollError02`

**用途**：掷骰错误:；无法计算的表达式

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！无法计算的表达式！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:100`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:927`（`get_SkillCheckError`）。

#### 1.78 `strRollError03`

**用途**：掷骰错误:；输入了非法的表达式

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！输入了非法的表达式！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:101`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:929`（`get_SkillCheckError`）。

#### 1.79 `strRollError04`

**用途**：掷骰错误:；输入了非法的子参数

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！输入了非法的子参数！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:102`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:931`（`get_SkillCheckError`）。

#### 1.80 `strRollError05`

**用途**：掷骰错误:；输入了非法的运算符

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！输入了非法的运算符！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:103`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:933`（`get_SkillCheckError`）。

#### 1.81 `strRollError06`

**用途**：掷骰错误:；发现未定义运算符

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！发现未定义运算符！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:104`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:935`（`get_SkillCheckError`）。

#### 1.82 `strRollError07`

**用途**：掷骰错误:；解析到空语法树

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！解析到空语法树！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:105`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:937`（`get_SkillCheckError`）。

#### 1.83 `strRollError08`

**用途**：掷骰错误:；错误的左值

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！错误的左值！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:106`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:939`（`get_SkillCheckError`）。

#### 1.84 `strRollError09`

**用途**：掷骰错误:；错误的右值

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！错误的右值！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:107`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:941`（`get_SkillCheckError`）。

#### 1.85 `strRollError10`

**用途**：掷骰错误:；错误的子参数

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！错误的子参数！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:108`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:943`（`get_SkillCheckError`）。

#### 1.86 `strRollError11`

**用途**：掷骰错误:；计算极值时出错

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！计算极值时出错！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:109`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:945`（`get_SkillCheckError`）。

#### 1.87 `strRollError12`

**用途**：掷骰错误:；解析技能变量时出错

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！解析技能变量时出错！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:110`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:947`（`get_SkillCheckError`）。

#### 1.88 `strRollError13`

**用途**：掷骰错误:；计算量超过资源限制

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！计算量超过限制！
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:111`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:949`（`get_SkillCheckError`）。

#### 1.89 `strRollErrorUnknown`

**用途**：掷骰错误:；未知的错误

**默认模板**：

```text
表达式[{tRollPara}]掷骰错误！未知的错误: {tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 掷骰异常的错误标识或原因 | 默认模板字段 |
| `{tRollPara}` | 掷骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:112`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:952`（`get_SkillCheckError`）。

#### 1.90 `strRollErrorHelp`

**用途**：掷骰错误的提示片段

**默认模板**：

```text

请使用[.help r]查看掷骰帮助，或使用[.help onedice]查看先进的OneDice标准。
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:113`。

**调用证据**：`OlivaDiceCore/msgReply.py:6207`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6231`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6302`（`unity_reply`）；`OlivaDiceCore/msgReply.py:7310`（`unity_reply`）；`OlivaDiceCore/msgReply.py:7399`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:3450`（`team_ra`）；`OlivaDiceCore/msgReplyModel.py:4090`（`team_r`）。

#### 1.91 `strSetGroupTempRule`

**用途**：【.set(coc/dnd/temp/rule)】等指令；设置群规则模板

**默认模板**：

```text
已设置本群套用模板[{tPcTempName}]的规则[{tPcTempRuleName}]{tLazyResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLazyResult}` | 群模板规则或对抗规则的详细说明追加文本 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tPcTempRuleName}` | 人物卡模板中的规则名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:114`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:431`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:552`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:644`（`replySET_command`）。

#### 1.92 `strDelGroupTempRule`

**用途**：【.set(coc/dnd/temp/rule)】等指令；清除群规则模板

**默认模板**：

```text
已清除本群套用模板与规则，将按照人物卡设置各自进行检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:115`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:451`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:572`（`replySET_command`）；`OlivaDiceCore/msgReplyModel.py:664`（`replySET_command`）。

#### 1.93 `strSetGroupTempError`

**用途**：【.set(temp/rule)】等指令；对应的模板不存在

**默认模板**：

```text
试图套用的模板不存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:116`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:674`（`replySET_command`）。

#### 1.94 `strSetGroupTempRuleError`

**用途**：【.set(temp/rule)】等指令；对应的模板规则不存在

**默认模板**：

```text
试图套用的模板规则不存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:117`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:678`（`replySET_command`）。

#### 1.95 `strSetGroupRavRule`

**用途**：【.setrav】指令；设置rav规则

**默认模板**：

```text
已设置本群RAV判定规则[{tRavRuleName}]{tLazyResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLazyResult}` | 群模板规则或对抗规则的详细说明追加文本 | 默认模板字段 |
| `{tRavRuleName}` | 群内采用的对抗检定规则名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:118`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:488`（`replySET_command`）。

#### 1.96 `strDelGroupRavRule`

**用途**：【.setrav】指令；清除rav规则

**默认模板**：

```text
已清除本群RAV判定规则，将使用默认规则（规则1：官方规则）
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:119`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:500`（`replySET_command`）。

#### 1.97 `strSetGroupMainDice`

**用途**：【.set】指令；设置群内主骰

**默认模板**：

```text
已设置本群套用主骰[{tResult}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 设置后的群主骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:120`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:742`（`replySET_command`）。

#### 1.98 `strShowGroupMainDice`

**用途**：【.set】指令；显示群内主骰

**默认模板**：

```text
本群已套用主骰[{tResult}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 当前群主骰表达式 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:121`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:385`（`replySET_command`）。

#### 1.99 `strShowGroupMainDiceNone`

**用途**：【.set】指令；群内未设置主骰

**默认模板**：

```text
本群未设置主骰
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:122`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:389`（`replySET_command`）。

#### 1.100 `strDelGroupMainDice`

**用途**：【.set】指令；删除群内主骰

**默认模板**：

```text
已清除本群套用主骰
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:123`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:770`（`replySET_command`）。

#### 1.101 `strSnSet`

**用途**：【.sn】指令；已修改群名片

**默认模板**：

```text
已将[{tUserName}]的群名片修改为[{tResult}]
若误设置群名片，请使用指令[.sn clr]来清除自定义名片
若需开启自动更改群名片功能，请使用命令[.sn auto on]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 设置后的群名片文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:124`。

**调用证据**：`OlivaDiceCore/msgReply.py:2904`（`unity_reply`）。

#### 1.102 `strSnPcCardNone`

**用途**：【.sn】指令；未设置人物卡

**默认模板**：

```text
[{tUserName}]未设置人物卡，无法进行名片设置
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:125`。

**调用证据**：`OlivaDiceCore/msgReply.py:2913`（`unity_reply`）。

#### 1.103 `strSnSetAtOther`

**用途**：【.sn】代他人修改指令；已修改群名片

**默认模板**：

```text
已将[{tUserName01}]的群名片修改为[{tResult}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 目标用户设置后的群名片文本 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:126`。

**调用证据**：`OlivaDiceCore/msgReply.py:2901`（`unity_reply`）。

#### 1.104 `strSnPcCardNoneAtOther`

**用途**：【.sn】代他人修改指令；未设置人物卡

**默认模板**：

```text
[{tUserName01}]未设置人物卡，无法进行名片设置
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:127`。

**调用证据**：`OlivaDiceCore/msgReply.py:2909`（`unity_reply`）。

#### 1.105 `strSnAutoOn`

**用途**：【.sn auto】指令；开启自动群名片

**默认模板**：

```text
[{tUserName}]已开启自动群名片功能，人物卡数值变动时将自动更新群名片
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:128`。

**调用证据**：`OlivaDiceCore/msgReply.py:2492`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2539`（`unity_reply`）。

#### 1.106 `strSnAutoAlreadyOn`

**用途**：【.sn auto】指令；自动群名片已处于开启状态

**默认模板**：

```text
[{tUserName}]的自动群名片功能已处于开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:129`。

**调用证据**：`OlivaDiceCore/msgReply.py:2475`（`unity_reply`）。

#### 1.107 `strSnAutoOff`

**用途**：【.sn auto】指令；关闭自动群名片

**默认模板**：

```text
[{tUserName}]已关闭自动群名片功能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:130`。

**调用证据**：`OlivaDiceCore/msgReply.py:2517`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2543`（`unity_reply`）。

#### 1.108 `strSnAutoAlreadyOff`

**用途**：【.sn auto】指令；自动群名片已处于关闭状态

**默认模板**：

```text
[{tUserName}]的自动群名片功能已处于关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:131`。

**调用证据**：`OlivaDiceCore/msgReply.py:2500`（`unity_reply`）。

#### 1.109 `strSnClearGroup`

**用途**：【.sn clear】指令；已清除本群的名片记录

**默认模板**：

```text
已清除[{tName}]人物卡在本群的名片记录
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 清除名片记录所对应的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:132`。

**调用证据**：`OlivaDiceCore/msgReply.py:2617`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2719`（`unity_reply`）。

#### 1.110 `strSnClearGlobal`

**用途**：【.sn clear】指令；已清除全局名片记录

**默认模板**：

```text
已清除[{tName}]人物卡的全局名片记录
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 清除名片记录所对应的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:133`。

**调用证据**：`OlivaDiceCore/msgReply.py:2637`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2763`（`unity_reply`）。

#### 1.111 `strSnClearAll`

**用途**：【.sn clear all】指令；已清除所有名片记录

**默认模板**：

```text
已清除[{tName}]人物卡中的的所有名片记录（包括群名片和全局名片）
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 清除名片记录所对应的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:134`。

**调用证据**：`OlivaDiceCore/msgReply.py:2591`（`unity_reply`）。

#### 1.112 `strSnClearGroupAll`

**用途**：【.sn group clear all】指令；已清除所有群的名片记录（保留全局名片）

**默认模板**：

```text
已清除[{tName}]人物卡在所有群中的名片记录（全局名片保留）
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 清除名片记录所对应的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:135`。

**调用证据**：`OlivaDiceCore/msgReply.py:2691`（`unity_reply`）。

#### 1.113 `strSnClearNone`

**用途**：【.sn clear】指令；没有目前指令能删除的名片记录

**默认模板**：

```text
[{tName}]人物卡没有目前指令能删除的名片记录
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 清除名片记录所对应的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:136`。

**调用证据**：`OlivaDiceCore/msgReply.py:2571`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2641`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2671`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2723`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2767`（`unity_reply`）。

#### 1.114 `strPcSetMapValueError`

**用途**：映射表达式不是合法的表达式

**默认模板**：

```text
[{tResult}]不是合法的表达式
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 非法的映射表达式 | 默认模板字段 |

**姓名策略**：当前六模块源码未定位到字面调用，不能宣称有有效姓名；保留模板记录，不自动补姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:137`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 1.115 `strPcInitSet`

**用途**：【.init set】指令；设置先攻列表

**默认模板**：

```text
先攻列表已设置:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 设置后的先攻列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:138`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1624`（`replyRI_command`）。

#### 1.116 `strPcInitShow`

**用途**：【.init show】指令；当前先攻列表

**默认模板**：

```text
当前先攻列表（第{tRound}轮）:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 当前轮的先攻列表 | 默认模板字段 |
| `{tRound}` | 当前先攻轮数 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:139`。

**调用证据**：`OlivaDiceCore/msgReply.py:6073`（`unity_reply`）。

#### 1.117 `strPcInitReset`

**用途**：【.init reset】指令；重新生成先攻列表

**默认模板**：

```text
重新生成先攻列表:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 重新生成的先攻列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:140`。

**调用证据**：`OlivaDiceCore/msgReply.py:5846`（`unity_reply`）。

#### 1.118 `strPcInitClear`

**用途**：【.init clear】指令；清空先攻列表

**默认模板**：

```text
已清空先攻列表
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:141`。

**调用证据**：`OlivaDiceCore/msgReply.py:5897`（`unity_reply`）。

#### 1.119 `strPcInitShowNode`

**用途**：【.init】指令；列表每行展示格式

**默认模板**：

```text
{tId}. [{tSubName}]：{tSubResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 先攻条目的显示序号 | 默认模板字段 |
| `{tSubName}` | 先攻子条目或当前行动对象的名称 | 默认模板字段 |
| `{tSubResult}` | 先攻值等子结果文本 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:142`。

**调用证据**：`OlivaDiceCore/msgReply.py:5841`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6066`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:1764`（`process_batch_init`）；`OlivaDiceCore/msgReplyModel.py:1934`（`process_single_init`）。

#### 1.120 `strPcInitShowNodeSpecial`

**用途**：【.init】指令；当前回合先攻列表展示格式

**默认模板**：

```text
-> {tId}. [{tSubName}]：{tSubResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 先攻条目的显示序号 | 默认模板字段 |
| `{tSubName}` | 先攻子条目或当前行动对象的名称 | 默认模板字段 |
| `{tSubResult}` | 先攻值等子结果文本 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:143`。

**调用证据**：`OlivaDiceCore/msgReply.py:6061`（`unity_reply`）。

#### 1.121 `strPcInitDel`

**用途**：【.init del】指令；从先攻列表中删除

**默认模板**：

```text
已从先攻列表中删除[{tName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:144`。

**调用证据**：`OlivaDiceCore/msgReply.py:5747`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5752`（`unity_reply`）。

#### 1.122 `strPcInitEnd`

**用途**：【.init end】指令；回合结束时的提示

**默认模板**：

```text
回合结束！现在轮到[{tSubName}]{tAtUser}行动了！（先攻值：{tSubResult}，第{tRound}轮）
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAtUser}` | 当前先攻对象的 @ 消息片段 | 默认模板字段 |
| `{tRound}` | 当前先攻轮数 | 默认模板字段 |
| `{tSubName}` | 先攻子条目或当前行动对象的名称 | 默认模板字段 |
| `{tSubResult}` | 先攻值等子结果文本 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:145`。

**调用证据**：`OlivaDiceCore/msgReply.py:5999`（`unity_reply`）。

#### 1.123 `strPcInitEndNoList`

**用途**：【.init end】指令；没有先攻列表时的提示

**默认模板**：

```text
当前没有先攻列表
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:146`。

**调用证据**：`OlivaDiceCore/msgReply.py:5911`（`unity_reply`）。

#### 1.124 `strPcInit`

**用途**：【.coc/.dnd】指令；人物卡作成

**默认模板**：

```text
[{tPcTempName}]人物卡作成:{tPcInitResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcInitResult}` | 人物卡作成结果 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:147`。

**调用证据**：`OlivaDiceCore/msgReply.py:5188`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5286`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5327`（`unity_reply`）。

#### 1.125 `strPcInitErrorRange`

**用途**：【.coc/.dnd】指令；人物卡作成超出范围

**默认模板**：

```text
[{tPcTempName}]人物卡作成失败:
错误的人物卡作成范围(需为1-10)
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:148`。

**调用证据**：`OlivaDiceCore/msgReply.py:5193`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5291`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5332`（`unity_reply`）。

#### 1.126 `strPcUpdateSkillValue`

**用途**：【.st】指令；人物卡技能快速更新

**默认模板**：

```text
[{tName}]的人物卡已更新，本次录入了{tEntryCount}条:
{tSkillUpdate}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tEntryCount}` | 本次录入、修改的条目数量 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillUpdate}` | 人物卡技能更新的细节文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:149`。

**调用证据**：`OlivaDiceCore/msgReply.py:4802`（`unity_reply`）。

#### 1.127 `strPcUpdateSkillValueAtOther`

**用途**：【.st】代骰指令；代他人进行人物卡技能快速更新

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]的人物卡更新，本次录入了{tEntryCount}条:
{tSkillUpdate}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tEntryCount}` | 本次录入、修改的条目数量 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tSkillUpdate}` | 人物卡技能更新的细节文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:150`。

**调用证据**：`OlivaDiceCore/msgReply.py:4797`（`unity_reply`）。

#### 1.128 `strPcSetSkillValue`

**用途**：【.st】指令；人物卡保存

**默认模板**：

```text
[{tUserName}]的人物卡[{tName}]已保存，本次录入了{tEntryCount}条
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tEntryCount}` | 本次录入、修改的条目数量 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:151`。

**调用证据**：`OlivaDiceCore/msgReply.py:4475`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5001`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:1512`（`setPcNoteOrRecData`）。

#### 1.129 `strPcSetSkillValueAtOther`

**用途**：【.st】代骰指令；代他人进行人物卡保存

**默认模板**：

```text
[{tUserName01}]的人物卡[{tName}]已保存，本次录入了{tEntryCount}条
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tEntryCount}` | 本次录入、修改的条目数量 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:152`。

**调用证据**：`OlivaDiceCore/msgReply.py:4471`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4997`（`unity_reply`）。

#### 1.130 `strPcSetSpecialSkills`

**用途**：人物卡特殊属性录入警告

**默认模板**：

```text


检测到特殊技能{tSpecialSkills}，这些技能会根据相关属性的值进行自动计算。如果手动设置值将覆盖自动计算。若需要自动计算请删除这些技能。
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tSpecialSkills}` | 检测到的特殊技能列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:153`。

**调用证据**：`OlivaDiceCore/msgReply.py:4790`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4980`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:1502`（`setPcNoteOrRecData`）；`OlivaDiceCore/msgReplyModel.py:3303`（`team_st`）。

#### 1.131 `strPcGetSingleSkillValue`

**用途**：【.st】指令；查看单个技能

**默认模板**：

```text
[{tName}]的[{tSkillName}]: {tSkillValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:154`。

**调用证据**：`OlivaDiceCore/msgReply.py:3280`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5123`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:1526`（`setPcNoteOrRecData`）。

#### 1.132 `strPcGetSingleSkillValueAtOther`

**用途**：【.st】代骰指令；查看他人单个技能

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]查询人物卡[{tName}]的[{tSkillName}]: {tSkillValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:155`。

**调用证据**：`OlivaDiceCore/msgReply.py:3276`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5119`（`unity_reply`）。

#### 1.133 `strPcGetMultiSkillValue`

**用途**：【.st】指令；查看多个技能

**默认模板**：

```text
[{tName}]的技能属性查询结果如下:
{tSkillValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillValue}` | 多技能查询的结果文本，不是单个技能数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:156`。

**调用证据**：`OlivaDiceCore/msgReply.py:3289`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5132`（`unity_reply`）。

#### 1.134 `strPcGetMultiSkillValueAtOther`

**用途**：【.st】代骰指令；查看他人多个技能

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]进行的技能属性查询结果如下:
{tSkillValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tSkillValue}` | 多技能查询的结果文本，不是单个技能数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:157`。

**调用证据**：`OlivaDiceCore/msgReply.py:3285`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5128`（`unity_reply`）。

#### 1.135 `strPcShow`

**用途**：【.st show】指令；查看人物卡

**默认模板**：

```text
[{tUserName}]的人物卡[{tName}]:
{tPcShow}

{tDefaultShow}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDefaultShow}` | 人物卡默认值显示模式的说明片段 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tPcShow}` | 人物卡属性显示内容 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:158`。

**调用证据**：`OlivaDiceCore/msgReply.py:3157`（`unity_reply`）。

#### 1.136 `strPcShowAtOther`

**用途**：【.st show】代骰指令；代他人查看人物卡

**默认模板**：

```text
[{tUserName01}]的人物卡[{tName}]:
{tPcShow}

{tDefaultShow}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDefaultShow}` | 人物卡默认值显示模式的说明片段 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tPcShow}` | 人物卡属性显示内容 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:159`。

**调用证据**：`OlivaDiceCore/msgReply.py:3153`（`unity_reply`）。

#### 1.137 `strPcShowNone`

**用途**：【.st show】指令；没有人物卡时查看人物卡

**默认模板**：

```text
当前没有人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:160`。

**调用证据**：`OlivaDiceCore/msgReply.py:3189`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5032`（`unity_reply`）。

#### 1.138 `strPcShowNoneAtOther`

**用途**：【.st show】代骰指令；指定用户没有人物卡时查看人物卡

**默认模板**：

```text
目标人物没有人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:161`。

**调用证据**：`OlivaDiceCore/msgReply.py:3185`（`unity_reply`）；`OlivaDiceCore/msgReply.py:5028`（`unity_reply`）。

#### 1.139 `strShowDefaultOn`

**用途**：【.st defaultshow】指令；开启默认值技能显示模式

**默认模板**：

```text
[{tUserName}]已开启非默认值显示模式，st show将只显示与模板默认值不同的技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:162`。

**调用证据**：`OlivaDiceCore/msgReply.py:3700`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3747`（`unity_reply`）。

#### 1.140 `strShowDefaultAlreadyOn`

**用途**：【.st defaultshow】指令；默认值技能显示模式已处于开启状态

**默认模板**：

```text
[{tUserName}]的非默认值显示模式已处于开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:163`。

**调用证据**：`OlivaDiceCore/msgReply.py:3683`（`unity_reply`）。

#### 1.141 `strShowDefaultOff`

**用途**：【.st defaultshow】指令；关闭默认值技能显示模式

**默认模板**：

```text
[{tUserName}]已关闭非默认值显示模式，st show将显示所有技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:164`。

**调用证据**：`OlivaDiceCore/msgReply.py:3725`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3751`（`unity_reply`）。

#### 1.142 `strShowDefaultAlreadyOff`

**用途**：【.st defaultshow】指令；默认值技能显示模式已处于关闭状态

**默认模板**：

```text
[{tUserName}]的非默认值显示模式已处于关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:165`。

**调用证据**：`OlivaDiceCore/msgReply.py:3708`（`unity_reply`）。

#### 1.143 `strDefaultShowOff`

**用途**：默认值技能显示模式关闭时的技能标记说明

**默认模板**：

```text
[*]为使用en自动成长技能
输入[.st defaultshow on]只显示非默认值技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:166`。

**调用证据**：`OlivaDiceCore/msgReply.py:3149`（`unity_reply`）。

#### 1.144 `strDefaultShowOn`

**用途**：默认值技能显示模式开启时的技能标记说明

**默认模板**：

```text
[*]为使用en自动成长技能
输入[.st defaultshow off]显示所有技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:167`。

**调用证据**：`OlivaDiceCore/msgReply.py:3145`（`unity_reply`）。

#### 1.145 `strPcList`

**用途**：【.st list】指令；查看人物卡列表

**默认模板**：

```text
[{tUserName}]的人物卡:
{tPcList}

当前选择:[{tPcSelection}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcList}` | 人物卡列表 | 默认模板字段 |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:168`。

**调用证据**：`OlivaDiceCore/msgReply.py:3341`（`unity_reply`）。

#### 1.146 `strPcListLocked`

**用途**：【.st list】指令；查看人物卡列表（本群已锁定）

**默认模板**：

```text
[{tUserName}]的人物卡:
{tPcList}

本群选择:[{tPcSelection}]
全局选择:[{tGlobalPcSelection}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGlobalPcSelection}` | 全局选中的人物卡名称 | 默认模板字段 |
| `{tPcList}` | 人物卡列表 | 默认模板字段 |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:169`。

**调用证据**：`OlivaDiceCore/msgReply.py:3337`（`unity_reply`）。

#### 1.147 `strPcListNone`

**用途**：【.st list】指令；人物卡列表为空

**默认模板**：

```text
当前没有人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:170`。

**调用证据**：`OlivaDiceCore/msgReply.py:3322`（`unity_reply`）。

#### 1.148 `strPcLock`

**用途**：【.st lock】指令；锁定人物卡

**默认模板**：

```text
本群人物卡已锁定(当前人物卡：{tName})，其他群切换人物卡将不影响本群人物卡状态，本群切换人物卡也不会影响其他群状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:171`。

**调用证据**：`OlivaDiceCore/msgReply.py:3355`（`unity_reply`）。

#### 1.149 `strPcLockError`

**用途**：【.st lock】指令；锁定人物卡失败

**默认模板**：

```text
本群锁定人物卡失败，请重试(当前人物卡：{tName})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:172`。

**调用证据**：`OlivaDiceCore/msgReply.py:3361`（`unity_reply`）。

#### 1.150 `strPcLockNone`

**用途**：【.st lock】指令；没有人物卡时尝试锁定人物卡

**默认模板**：

```text
[{tUserName}]未设置人物卡，无法锁定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:173`。

**调用证据**：`OlivaDiceCore/msgReply.py:3366`（`unity_reply`）。

#### 1.151 `strPcUnLock`

**用途**：【.st unlock】指令；解锁人物卡

**默认模板**：

```text
本群人物卡锁定已解除(当前人物卡：{tName})，其他群切换人物卡将同步至本群
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:174`。

**调用证据**：`OlivaDiceCore/msgReply.py:3393`（`unity_reply`）。

#### 1.152 `strPcUnLockNone`

**用途**：【.st unlock】指令；没有需要解锁的人物卡

**默认模板**：

```text
本群未启用人物卡锁定功能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:175`。

**调用证据**：`OlivaDiceCore/msgReply.py:3398`（`unity_reply`）。

#### 1.153 `strPcInitSt`

**用途**：【.st init】指令；人物卡作成

**默认模板**：

```text
人物卡[{tName}]已按照[{tPcTempName}]完成人物卡作成:{tPcInitResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tPcInitResult}` | 人物卡作成结果 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:176`。

**调用证据**：`OlivaDiceCore/msgReply.py:3538`（`unity_reply`）。

#### 1.154 `strPcSetRecommend`

**用途**：【.st set】指令；模糊搜索人物卡推荐列表

**默认模板**：

```text
未找到人物卡[{tPcSelection}]，你是想找以下人物卡吗？
{tSearchResult}
请输入序号以切换对应人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tSearchResult}` | 模糊搜索候选列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:177`。

**调用证据**：`OlivaDiceCore/msgReply.py:3440`（`unity_reply`）。

#### 1.155 `strPcSet`

**用途**：【.st set】指令；切换人物卡

**默认模板**：

```text
人物卡已切换至[{tPcSelection}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:178`。

**调用证据**：`OlivaDiceCore/msgReply.py:3463`（`unity_reply`）。

#### 1.156 `strPcSetError`

**用途**：【.st set】指令；切换人物卡错误；人物卡不存在

**默认模板**：

```text
试图切入的人物卡不存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:179`。

**调用证据**：`OlivaDiceCore/msgReply.py:3441`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3475`（`unity_reply`）。

#### 1.157 `strPcNew`

**用途**：【.st new】指令；新建人物卡

**默认模板**：

```text
[{tUserName}]的人物卡[{tPcSelection}]已创建
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:180`。

**调用证据**：`OlivaDiceCore/msgReply.py:3575`（`unity_reply`）。

#### 1.158 `strPcNewAtOther`

**用途**：【.st new】代骰指令；帮他人新建人物卡

**默认模板**：

```text
[{tUserName01}]的人物卡[{tPcSelection}]已创建
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:181`。

**调用证据**：`OlivaDiceCore/msgReply.py:3571`（`unity_reply`）。

#### 1.159 `strPcNewError`

**用途**：【.st new】指令；新建人物卡发生错误

**默认模板**：

```text
请附带需要创建的人物卡名称
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:182`。

**调用证据**：`OlivaDiceCore/msgReply.py:3554`（`unity_reply`）。

#### 1.160 `strPcDel`

**用途**：【.st del】指令；删除单张人物卡

**默认模板**：

```text
人物卡[{tPcSelection}]已删除
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:183`。

**调用证据**：`OlivaDiceCore/msgReply.py:3653`（`unity_reply`）。

#### 1.161 `strPcDelMulti`

**用途**：【.st del】指令；批量删除人物卡

**默认模板**：

```text
以下{tLenSkillName}张人物卡已删除: 
{tSkillName}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLenSkillName}` | 成功删除的人物卡数量 | 默认模板字段 |
| `{tSkillName}` | 成功删除的人物卡名称列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:184`。

**调用证据**：`OlivaDiceCore/msgReply.py:3657`（`unity_reply`）。

#### 1.162 `strPcDelPartialSuccess`

**用途**：【.st del】指令；批量删除人物卡，但部分内容未匹配

**默认模板**：

```text
以下{tLenSkillName}张人物卡已删除: 
{tSkillName}
同时以下{tLenFailedSkills}段内容未匹配到人物卡，已忽略: 
{tFailedSkills}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tFailedSkills}` | 未匹配到人物卡的输入条目 | 默认模板字段 |
| `{tLenFailedSkills}` | 未匹配到人物卡的条目数量 | 默认模板字段 |
| `{tLenSkillName}` | 成功删除的人物卡数量 | 默认模板字段 |
| `{tSkillName}` | 成功删除的人物卡名称列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:185`。

**调用证据**：`OlivaDiceCore/msgReply.py:3648`（`unity_reply`）。

#### 1.163 `strPcDelAll`

**用途**：【.st del all】指令；删除全部人物卡

**默认模板**：

```text
已删除全部人物卡，共{tLenSkillName}张
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLenSkillName}` | 成功删除的人物卡数量 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:186`。

**调用证据**：`OlivaDiceCore/msgReply.py:3642`（`unity_reply`）。

#### 1.164 `strPcDelError`

**用途**：【.st del】指令；未匹配到可删除的人物卡

**默认模板**：

```text
以下内容未匹配到可删除的人物卡: 
{tFailedSkills}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tFailedSkills}` | 未匹配到人物卡的输入条目 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:187`。

**调用证据**：`OlivaDiceCore/msgReply.py:3662`（`unity_reply`）。

#### 1.165 `strPcDelNone`

**用途**：【.st del】指令；删除人物卡错误；人物卡列表为空

**默认模板**：

```text
人物卡列表为空
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:188`。

**调用证据**：`OlivaDiceCore/msgReply.py:3592`（`unity_reply`）。

#### 1.166 `strPcClear`

**用途**：【.st clear】指令；清空人物卡

**默认模板**：

```text
当前人物卡[{tPcSelection}]已清空
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:189`。

**调用证据**：`OlivaDiceCore/msgReply.py:3768`（`unity_reply`）。

#### 1.167 `strPcClearNone`

**用途**：【.st clear】指令；清空人物卡错误；当前没有人物卡

**默认模板**：

```text
当前没有人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:190`。

**调用证据**：`OlivaDiceCore/msgReply.py:3772`（`unity_reply`）。

#### 1.168 `strPcRm`

**用途**：【.st rm】指令；删除人物卡技能完全成功

**默认模板**：

```text
人物卡[{tPcSelection}]的以下{tLenSkillName}条技能已删除: 
{tSkillName}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLenSkillName}` | 成功操作的技能或人物卡数量 | 默认模板字段 |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tSkillName}` | 被删除的技能名称列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:191`。

**调用证据**：`OlivaDiceCore/msgReply.py:3890`（`unity_reply`）。

#### 1.169 `strPcRmPartialSuccess`

**用途**：【.st rm】指令；删除人物卡技能部分成功

**默认模板**：

```text
人物卡[{tPcSelection}]的以下{tLenSkillName}条技能已删除: 
{tSkillName}
同时以下{tLenFailedSkills}条技能不存在，无法删除: 
{tFailedSkills}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tFailedSkills}` | 未匹配、无法删除的技能或人物卡条目 | 默认模板字段 |
| `{tLenFailedSkills}` | 未匹配或处理失败的条目数量 | 默认模板字段 |
| `{tLenSkillName}` | 成功操作的技能或人物卡数量 | 默认模板字段 |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tSkillName}` | 被删除的技能名称列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:192`。

**调用证据**：`OlivaDiceCore/msgReply.py:3884`（`unity_reply`）。

#### 1.170 `strPcRmNone`

**用途**：【.st rm】指令；删除人物卡技能失败；技能不存在

**默认模板**：

```text
人物卡[{tPcSelection}]的以下{tLenFailedSkills}条技能不存在，无法删除: 
{tFailedSkills}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tFailedSkills}` | 未匹配、无法删除的技能或人物卡条目 | 默认模板字段 |
| `{tLenFailedSkills}` | 未匹配或处理失败的条目数量 | 默认模板字段 |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:193`。

**调用证据**：`OlivaDiceCore/msgReply.py:3896`（`unity_reply`）。

#### 1.171 `strPcRmCardNone`

**用途**：【.st rm】指令；删除人物卡技能失败；人物卡不存在

**默认模板**：

```text
人物卡不存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:194`。

**调用证据**：`OlivaDiceCore/msgReply.py:3800`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4176`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4249`（`unity_reply`）。

#### 1.172 `strPcTemp`

**用途**：【.st temp】指令；设置人物卡模板

**默认模板**：

```text
人物卡[{tPcSelection}]套用模板[{tPcTempName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:195`。

**调用证据**：`OlivaDiceCore/msgReply.py:3934`（`unity_reply`）。

#### 1.173 `strPcTempShow`

**用途**：【.st temp】指令；查看人物卡模板

**默认模板**：

```text
人物卡[{tPcSelection}]:
模板[{tPcTempName}]{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tResult}` | 人物卡模板的附加说明 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:196`。

**调用证据**：`OlivaDiceCore/msgReply.py:3983`（`unity_reply`）。

#### 1.174 `strPcTempError`

**用途**：【.st temp】指令；设置人物卡模板失败

**默认模板**：

```text
试图套用的模板不存在，或是未设置人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:197`。

**调用证据**：`OlivaDiceCore/msgReply.py:3938`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3942`（`unity_reply`）；`OlivaDiceCore/msgReply.py:3987`（`unity_reply`）。

#### 1.175 `strPcTempRule`

**用途**：【.st rule】指令；设置人物卡模板规则

**默认模板**：

```text
人物卡[{tPcSelection}]套用模板[{tPcTempName}]的规则[{tPcTempRuleName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tPcTempRuleName}` | 人物卡模板中的规则名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:198`。

**调用证据**：`OlivaDiceCore/msgReply.py:4021`（`unity_reply`）。

#### 1.176 `strPcTempRuleShow`

**用途**：【.st rule】指令；查看人物卡模板规则

**默认模板**：

```text
人物卡[{tPcSelection}]:
模板[{tPcTempName}]
规则[{tPcTempRuleName}]{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tPcTempRuleName}` | 人物卡模板中的规则名称 | 默认模板字段 |
| `{tResult}` | 人物卡规则的附加说明 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:199`。

**调用证据**：`OlivaDiceCore/msgReply.py:4077`（`unity_reply`）。

#### 1.177 `strPcTempRuleError`

**用途**：【.st rule】指令；设置人物卡模板规则失败

**默认模板**：

```text
试图套用的模板规则不存在，或是未设置人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:200`。

**调用证据**：`OlivaDiceCore/msgReply.py:4025`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4029`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4081`（`unity_reply`）。

#### 1.178 `strPcGroupTempRuleShow`

**用途**：【.st temp/rule】指令；当前群存在人物卡模板时的片段

**默认模板**：

```text


但本群已全局套用:
模板[{tPcTempName}]
规则[{tPcTempRuleName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcTempName}` | 人物卡模板名称 | 默认模板字段 |
| `{tPcTempRuleName}` | 人物卡模板中的规则名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:201`。

**调用证据**：`OlivaDiceCore/msgReply.py:3978`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4071`（`unity_reply`）。

#### 1.179 `strPcRecRm`

**用途**：【.st rec rm】指令；删除人物卡映射

**默认模板**：

```text
已删除人物卡[{tName}]的映射[{tSkillName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillName}` | 人物卡映射名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:202`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1435`（`setPcNoteOrRecData`）。

#### 1.180 `strPcNoteRm`

**用途**：【.st note rm】指令；删除人物卡记录

**默认模板**：

```text
已删除人物卡[{tName}]的记录[{tSkillName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillName}` | 人物卡记录名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:203`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1447`（`setPcNoteOrRecData`）。

#### 1.181 `strPcRecError`

**用途**：【.st rec rm】指令；删除人物卡映射失败

**默认模板**：

```text
未找到人物卡[{tName}]对应的映射[{tSkillName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillName}` | 人物卡映射名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:204`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1455`（`setPcNoteOrRecData`）。

#### 1.182 `strPcNoteError`

**用途**：【.st note rm】指令；删除人物卡映射失败

**默认模板**：

```text
未找到人物卡[{tName}]对应的记录[{tSkillName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillName}` | 人物卡记录名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:205`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1461`（`setPcNoteOrRecData`）。

#### 1.183 `strPcExportCardNone`

**用途**：【.st export】指令；当前没有人物卡

**默认模板**：

```text
当前没有人物卡，无法导出
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:206`。

**调用证据**：`OlivaDiceCore/msgReply.py:4342`（`unity_reply`）。

#### 1.184 `strNoPcInputCard`

**用途**：【.st export】指令；未找到指定人物卡或人物卡无技能数据

**默认模板**：

```text
未找到人物卡[{tPcInputCard}]或人物卡[{tPcInputCard}]没有技能数据
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcInputCard}` | 指定导出的人物卡名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:207`。

**调用证据**：`OlivaDiceCore/msgReply.py:4351`（`unity_reply`）。

#### 1.185 `strPcCardNoSkill`

**用途**：【.st export】指令；人物卡无技能数据

**默认模板**：

```text
人物卡[{tPcInputCard}]没有可导出的技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcInputCard}` | 指定导出的人物卡名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:208`。

**调用证据**：`OlivaDiceCore/msgReply.py:4413`（`unity_reply`）。

#### 1.186 `strPcCardExport`

**用途**：【.st export】指令；导出人物卡技能数据

**默认模板**：

```text
已成功导出人物卡[{tPcInputCard}]的技能数据：
{tExport}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tExport}` | 人物卡导出的技能文本 | 默认模板字段 |
| `{tPcInputCard}` | 指定导出的人物卡名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:209`。

**调用证据**：`OlivaDiceCore/msgReply.py:4421`（`unity_reply`）。

#### 1.187 `strPortUsage`

**用途**：【.port】指令；用法说明(无参数或参数错误时，含参数组合、split 任意位置、官方bot头像校验与示例)

**默认模板**：

```text
人物卡引继指令：
[.port code] 生成当前账号的同骰引继码
[.port code [平台] [user_id]] (Master/官方头像校验)为指定账号生成同骰引继码
[.port code out ([卡名]...) (split)] 导出跨骰引继码
[.port code out ([卡名]...) [平台] [user_id] (split)] (Master/官方头像校验)导出指定账号人物卡
[.port code out [对方同骰码] (split)] 凭对方同骰码导出其跨骰引继码
[.port pull 同骰码] 或 [.port pull [平台] [user_id]] 拉取整套人物卡
[.port in 跨骰码] 导入跨骰码(可加 force/nolock)
默认导出当前账号全部人物卡；只有写了卡名时才导出指定人物卡
聊天直发只发送 ODC1... 引继码正文，不额外附带 [.port in] 命令前缀
2段及以上默认发文件；追加 [split] 可强制逐段发送，且 [split] 可放在导出参数任意位置
[user_id] 与 [平台] 可通过 [.uinfo user] 查看
官方机器人上填写自己的 QQ 号时，可通过头像校验代替 Master
示例: [.port code out qq 121096913 split]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:210`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1310`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1411`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1462`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1492`（`replyPort`）。

#### 1.188 `strPortCodeSame`

**用途**：【.port code】指令；生成同骰引继码时的回复；同骰引继码用于同一骰内换账号/换平台迁移人物卡

**默认模板**：

```text
已生成同骰引继码：{tPortCode}
有效期{tPortTTL}, 一次性
请在新账号处发送 [.port pull {tPortCode}] 完成迁移
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortCode}` | 运行时生成的引继码；元数据不保存实际值 | 默认模板字段 |
| `{tPortTTL}` | 引继码的有效期说明 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:211`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1385`（`replyPort`）。

#### 1.189 `strPortCodeSameOther`

**用途**：【.port code [平台] [user_id] / [user_id] [平台]】指令；Master为指定账号生成同骰引继码时的回复

**默认模板**：

```text
已为{tPortTarget}生成同骰引继码：{tPortCode}
有效期{tPortTTL}, 一次性
请交给对方在目标账号处发送 [.port pull {tPortCode}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortCode}` | 运行时生成的引继码；元数据不保存实际值 | 默认模板字段 |
| `{tPortTTL}` | 引继码的有效期说明 | 默认模板字段 |
| `{tPortTarget}` | 引继涉及的目标账号说明 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:212`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1383`（`replyPort`）。

#### 1.190 `strPortOutResult`

**用途**：【.port code out】指令；生成跨骰引继码时的回复；跨骰引继码本身就是完整数据, 可导入任意装有本插件的骰

**默认模板**：

```text
已生成跨骰引继码({tPortCardCount}张卡, {tPortLen}字)：
{tPortCode}
请在目标骰处发送 [.port in 上述引继码] 完成导入
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortCardCount}` | 引继涉及的人物卡数量 | 默认模板字段 |
| `{tPortCode}` | 运行时生成的引继码；元数据不保存实际值 | 默认模板字段 |
| `{tPortLen}` | 跨骰引继码的字符数 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:213`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1246`（`_exportUser`）。

#### 1.191 `strPortOutResultSplit`

**用途**：【.port code out ... split】指令；使用 split 参数强制逐段发送跨骰引继码时的提示语

**默认模板**：

```text
已按要求将跨骰引继码分为{tPortPartCount}段, 稍后逐段发出
请在目标骰处逐段发送 [.port in 每段引继码](顺序不限)
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortPartCount}` | 跨骰引继码的分段数量 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:214`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1249`（`_exportUser`）。

#### 1.192 `strPortOutResultFile`

**用途**：【.port code out】指令；跨骰引继码分为2段及以上时，默认上传说明文件供下载时的提示语

**默认模板**：

```text
跨骰引继码共{tPortPartCount}段, 已整理为文件[{tPortFileName}]供下载
文件内已写入来源平台、user_id 与导入方法；如需直接逐段发送，请在导出时追加 [split]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortFileName}` | 跨骰引继文件的文件名 | 默认模板字段 |
| `{tPortPartCount}` | 跨骰引继码的分段数量 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:215`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1258`（`_exportUser`）。

#### 1.193 `strPortInPart`

**用途**：【.port in】指令；收到多段跨骰码的其中一段时的回复

**默认模板**：

```text
已收到第{tPortPartIdx}/{tPortPartTotal}段, 还缺第{tPortPartMissing}段
请继续发送 [.port in 剩余段]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortPartIdx}` | 本次收到的分段序号 | 默认模板字段 |
| `{tPortPartMissing}` | 尚未收到的分段序号列表 | 默认模板字段 |
| `{tPortPartTotal}` | 导入需要的分段总数 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:216`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1473`（`replyPort`）。

#### 1.194 `strPortInDone`

**用途**：【.port in】指令；跨骰码导入完成时的回复

**默认模板**：

```text
导入完成, 共{tPortCardCount}张卡：新增{tPortNewCount}张, 改名{tPortRenameCount}张, 覆盖{tPortOverwriteCount}张
恢复群锁定{tPortLockCount}项
导入的卡：{tPortCardList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortCardCount}` | 引继涉及的人物卡数量 | 默认模板字段 |
| `{tPortCardList}` | 引继涉及的人物卡列表 | 默认模板字段 |
| `{tPortLockCount}` | 恢复的群人物卡锁定数量 | 默认模板字段 |
| `{tPortNewCount}` | 引继新增的人物卡数量 | 默认模板字段 |
| `{tPortOverwriteCount}` | 引继覆盖的人物卡数量 | 默认模板字段 |
| `{tPortRenameCount}` | 引继时自动改名的人物卡数量 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:217`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1296`（`_importBlob`）。

#### 1.195 `strPortInEmpty`

**用途**：【.port in】指令；引继码内没有人物卡数据时的回复

**默认模板**：

```text
这个引继码里没有人物卡数据
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:218`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1287`（`_importBlob`）。

#### 1.196 `strPortInButSameCode`

**用途**：【.port in】指令；用户把同骰码发给了in入口时的纠正提示

**默认模板**：

```text
[{tPortCode}]是同骰引继码, 请使用 [.port pull {tPortCode}] 拉取
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortCode}` | 运行时生成的引继码；元数据不保存实际值 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:219`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1459`（`replyPort`）。

#### 1.197 `strPortPullDone`

**用途**：【.port pull】指令；同骰引继完成时的回复

**默认模板**：

```text
引继完成, 共{tPortCardCount}张卡：新增{tPortNewCount}张, 改名{tPortRenameCount}张, 覆盖{tPortOverwriteCount}张
导入的卡：{tPortCardList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortCardCount}` | 引继涉及的人物卡数量 | 默认模板字段 |
| `{tPortCardList}` | 引继涉及的人物卡列表 | 默认模板字段 |
| `{tPortNewCount}` | 引继新增的人物卡数量 | 默认模板字段 |
| `{tPortOverwriteCount}` | 引继覆盖的人物卡数量 | 默认模板字段 |
| `{tPortRenameCount}` | 引继时自动改名的人物卡数量 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:220`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1440`（`replyPort`）。

#### 1.198 `strPortPullSelf`

**用途**：【.port pull】指令；引继码指向当前账号自身时的回复

**默认模板**：

```text
这枚引继码指向的就是当前账号, 无需迁移
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:221`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1426`（`replyPort`）。

#### 1.199 `strPortCodeInvalid`

**用途**：【.port】指令；引继码不存在或已过期时的回复

**默认模板**：

```text
引继码不存在或已过期, 请重新生成
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:222`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1345`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1423`（`replyPort`）。

#### 1.200 `strPortCardNotFound`

**用途**：【.port code out】指令；指定的人物卡不存在时的回复

**默认模板**：

```text
未找到人物卡[{tPcName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:223`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1231`（`_exportUser`）。

#### 1.201 `strPortNoCard`

**用途**：【.port】指令；当前账号没有人物卡时的回复

**默认模板**：

```text
当前没有可导出的人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:224`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1237`（`_exportUser`）；`OlivaDiceCore/pcCardPorter.py:1375`（`replyPort`）。

#### 1.202 `strPortTargetNoCard`

**用途**：【.port pull】指令；对方账号没有人物卡时的回复

**默认模板**：

```text
{tPortTarget}没有可导出或可迁移的人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortTarget}` | 引继涉及的目标账号说明 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:225`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1355`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1373`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1430`（`replyPort`）。

#### 1.203 `strPortNeedMaster`

**用途**：【.port】指令；非Master尝试指定账号操作、且无法走官方bot头像校验时的回复

**默认模板**：

```text
指定账号生成引继码需要Master权限
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:226`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1197`（`_authorizeSpecifiedAccount`）。

#### 1.204 `strPortAvatarCheck`

**用途**：【.port】指令；官方bot头像校验开始时的群/会话提示

**默认模板**：

```text
正在通过头像校验 [{tName}] 与 QQ[{tPortQQ}] 是否为同一人，请稍候
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 默认模板字段 |
| `{tPortQQ}` | 头像校验涉及的 QQ 号 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:227`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1188`（`_authorizeSpecifiedAccount`）。

#### 1.205 `strPortAvatarFail`

**用途**：【.port】指令；官方bot头像校验未通过时的回复

**默认模板**：

```text
头像校验未通过，无法确认是同一人。请改用 [.port code] 生成同骰码，或联系骰主
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:228`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1193`（`_authorizeSpecifiedAccount`）。

#### 1.206 `strPortAvatarError`

**用途**：【.port】指令；官方bot头像校验拉图失败时的回复

**默认模板**：

```text
头像校验失败：无法读取头像。请稍后重试，或改用 [.port code]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:229`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1195`（`_authorizeSpecifiedAccount`）。

#### 1.207 `strPortCrcError`

**用途**：【.port in】指令；引继码校验失败(缺字/错字)时的回复

**默认模板**：

```text
引继码校验失败：可能有缺字或错字, 请重新完整复制
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:230`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1477`（`replyPort`）。

#### 1.208 `strPortVersionError`

**用途**：【.port in】指令；引继码版本高于当前插件时的回复

**默认模板**：

```text
引继码版本不支持, 请升级插件后再试
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:231`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1479`（`replyPort`）。

#### 1.209 `strPortDictError`

**用途**：【.port in】指令；双方模板码表版本不一致时的回复

**默认模板**：

```text
引继码使用了当前插件不支持的模板压缩字典, 请升级双方插件后重新生成引继码
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:232`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1481`（`replyPort`）。

#### 1.210 `strPortBadFormat`

**用途**：【.port in】指令；内容不是有效引继码时的回复

**默认模板**：

```text
这不是有效的引继码
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:233`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1483`（`replyPort`）。

#### 1.211 `strPortInError`

**用途**：【.port in】指令；其他导入失败情况的回复

**默认模板**：

```text
导入失败：{tPortError}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPortError}` | 引继操作的错误原因 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:234`。

**调用证据**：`OlivaDiceCore/pcCardPorter.py:1486`（`replyPort`）；`OlivaDiceCore/pcCardPorter.py:1489`（`replyPort`）。

#### 1.212 `strPcBlockRm`

**用途**：【.st blockrm】指令；删除人物卡技能块

**默认模板**：

```text
已删除人物卡[{tName}]的[{tBlockName}]技能块内容
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBlockName}` | 当前操作的技能块名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:235`。

**调用证据**：`OlivaDiceCore/msgReply.py:4318`（`unity_reply`）。

#### 1.213 `strPcBlockRmNone`

**用途**：【.st blockrm】指令；未找到指定技能块

**默认模板**：

```text
人物卡[{tName}]未找到[{tBlockName}]技能块内容
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBlockName}` | 当前操作的技能块名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:236`。

**调用证据**：`OlivaDiceCore/msgReply.py:4323`（`unity_reply`）。

#### 1.214 `strPcBlockList`

**用途**：【.st blockrm】指令；展示人物卡所有的技能块

**默认模板**：

```text
人物卡[{tName}]包含以下技能块:
{tBlockList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBlockList}` | 人物卡技能块列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:237`。

**调用证据**：`OlivaDiceCore/msgReply.py:4236`（`unity_reply`）；`OlivaDiceCore/msgReply.py:4241`（`unity_reply`）。

#### 1.215 `strPcRename`

**用途**：【.nn】指令；对当前人物卡进行重命名

**默认模板**：

```text
[{tPcSelection}]已重命名为[{tPcSelectionNew}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcSelection}` | 当前选中或操作的人物卡名称 | 默认模板字段 |
| `{tPcSelectionNew}` | 人物卡重命名后的名称 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:238`。

**调用证据**：`OlivaDiceCore/msgReply.py:2273`（`unity_reply`）。

#### 1.216 `strPcSkillCheckNone`

**用途**：【.ra】指令；无检定技能

**默认模板**：

```text
请指定需要检定的技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:239`。

**调用证据**：`OlivaDiceCore/msgReply.py:6151`（`unity_reply`）。

#### 1.217 `strPcSkillCheckNoneAtOther`

**用途**：【.ra】代骰指令；无检定技能

**默认模板**：

```text
请指定他人需要检定的技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:240`。

**调用证据**：`OlivaDiceCore/msgReply.py:6147`（`unity_reply`）。

#### 1.218 `strPcSkillCheck`

**用途**：【.ra】指令；技能检定格式

**默认模板**：

```text
[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:241`。

**调用证据**：`OlivaDiceCore/msgReply.py:6476`（`unity_reply`）。

#### 1.219 `strPcSkillCheckWithReason`

**用途**：【.ra】指令；技能检定格式；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:242`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheck` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6476`。

#### 1.220 `strPcSkillCheckHide`

**用途**：【.rah】指令；技能暗检定格式（结果）

**默认模板**：

```text
于群[{tGroupId}]中[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:243`。

**调用证据**：`OlivaDiceCore/msgReply.py:6490`（`unity_reply`）。

#### 1.221 `strPcSkillCheckHideWithReason`

**用途**：【.rah】指令；技能暗检定格式（结果）；带理由

**默认模板**：

```text
因为[{tRollReason}]，于群[{tGroupId}]中[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:244`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHide` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6490`。

#### 1.222 `strPcSkillCheckHideShow`

**用途**：【.rah】指令；技能暗检定格式（群内）

**默认模板**：

```text
[{tName}]进行技能[{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:245`。

**调用证据**：`OlivaDiceCore/msgReply.py:6482`（`unity_reply`）。

#### 1.223 `strPcSkillCheckHideShowWithReason`

**用途**：【.rah】指令；技能暗检定格式（群内）；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tName}]进行技能[{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:246`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideShow` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6482`。

#### 1.224 `strPcSkillCheckWithSkillName`

**用途**：【.ra】指令；技能检定格式；带技能名称

**默认模板**：

```text
[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:247`。

**调用证据**：`OlivaDiceCore/msgReply.py:6455`（`unity_reply`）。

#### 1.225 `strPcSkillCheckWithSkillNameWithReason`

**用途**：【.ra】指令；技能检定格式；带技能名称；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:248`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckWithSkillName` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6455`。

#### 1.226 `strPcSkillCheckHideWithSkillName`

**用途**：【.rah】指令；技能暗检定格式（结果）；带技能名称

**默认模板**：

```text
于群[{tGroupId}]中[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:249`。

**调用证据**：`OlivaDiceCore/msgReply.py:6469`（`unity_reply`）。

#### 1.227 `strPcSkillCheckHideWithSkillNameWithReason`

**用途**：【.rah】指令；技能暗检定格式（结果）；带技能名称；带理由

**默认模板**：

```text
因为[{tRollReason}]，于群[{tGroupId}]中[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:250`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideWithSkillName` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6469`。

#### 1.228 `strPcSkillCheckHideShowWithSkillName`

**用途**：【.rah】指令；技能暗检定格式（群内）；带技能名称

**默认模板**：

```text
[{tName}]进行技能[{tSkillName}:{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:251`。

**调用证据**：`OlivaDiceCore/msgReply.py:6461`（`unity_reply`）。

#### 1.229 `strPcSkillCheckHideShowWithSkillNameWithReason`

**用途**：【.rah】指令；技能暗检定格式（群内）；带技能名称；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tName}]进行技能[{tSkillName}:{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:252`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideShowWithSkillName` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6461`。

#### 1.230 `strPcSkillCheckAtOther`

**用途**：【.ra】代骰指令；技能检定格式

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:253`。

**调用证据**：`OlivaDiceCore/msgReply.py:6418`（`unity_reply`）。

#### 1.231 `strPcSkillCheckAtOtherWithReason`

**用途**：【.ra】代骰指令；技能检定格式；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:254`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckAtOther` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6418`。

#### 1.232 `strPcSkillCheckHideAtOther`

**用途**：【.rah】代骰指令；技能暗检定格式（结果）

**默认模板**：

```text
于群[{tGroupId}]中[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:255`。

**调用证据**：`OlivaDiceCore/msgReply.py:6432`（`unity_reply`）。

#### 1.233 `strPcSkillCheckHideAtOtherWithReason`

**用途**：【.rah】代骰指令；技能暗检定格式（结果）；带理由

**默认模板**：

```text
因为[{tRollReason}]，于群[{tGroupId}]中[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:256`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideAtOther` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6432`。

#### 1.234 `strPcSkillCheckHideShowAtOther`

**用途**：【.rah】代骰指令；技能暗检定格式（群内）

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:257`。

**调用证据**：`OlivaDiceCore/msgReply.py:6424`（`unity_reply`）。

#### 1.235 `strPcSkillCheckHideShowAtOtherWithReason`

**用途**：【.rah】代骰指令；技能暗检定格式（群内）；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:258`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideShowAtOther` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6424`。

#### 1.236 `strPcSkillCheckWithSkillNameAtOther`

**用途**：【.ra】代骰指令；技能检定格式；带技能名称

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:259`。

**调用证据**：`OlivaDiceCore/msgReply.py:6397`（`unity_reply`）。

#### 1.237 `strPcSkillCheckWithSkillNameAtOtherWithReason`

**用途**：【.ra】代骰指令；技能检定格式；带技能名称；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:260`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckWithSkillNameAtOther` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6397`。

#### 1.238 `strPcSkillCheckHideWithSkillNameAtOther`

**用途**：【.rah】代骰指令；技能暗检定格式（结果）；带技能名称

**默认模板**：

```text
于群[{tGroupId}]中[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:261`。

**调用证据**：`OlivaDiceCore/msgReply.py:6411`（`unity_reply`）。

#### 1.239 `strPcSkillCheckHideWithSkillNameAtOtherWithReason`

**用途**：【.rah】代骰指令；技能暗检定格式（结果）；带技能名称；带理由

**默认模板**：

```text
因为[{tRollReason}]，于群[{tGroupId}]中[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillName}:{tSkillValue}]检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:262`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideWithSkillNameAtOther` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6411`。

#### 1.240 `strPcSkillCheckHideShowWithSkillNameAtOther`

**用途**：【.rah】代骰指令；技能暗检定格式（群内）；带技能名称

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillName}:{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:263`。

**调用证据**：`OlivaDiceCore/msgReply.py:6403`（`unity_reply`）。

#### 1.241 `strPcSkillCheckHideShowWithSkillNameAtOtherWithReason`

**用途**：【.rah】代骰指令；技能暗检定格式（群内）；带技能名称；带理由

**默认模板**：

```text
因为[{tRollReason}]，[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行技能[{tSkillName}:{tSkillValue}]暗检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:264`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strPcSkillCheckHideShowWithSkillNameAtOther` 拼出本键。基础调用：`OlivaDiceCore/msgReply.py:6403`。

#### 1.242 `strPcSkillEnhanceCheck`

**用途**：【.en】指令；指定技能成长

**默认模板**：

```text
[{tName}]进行技能[{tSkillName}:{tSkillValue}]成长检定: {tRollResult} {tSkillCheckReasult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:265`。

**调用证据**：`OlivaDiceCore/msgReply.py:6617`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6725`（`unity_reply`）。

#### 1.243 `strPcSkillEnhanceContent`

**用途**：【.en】指令；指定技能成长片段

**默认模板**：

```text

该技能发生了增长: {tRollSubResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:266`。

**调用证据**：`OlivaDiceCore/msgReply.py:6605`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6717`（`unity_reply`）。

#### 1.244 `strPcSkillEnhanceAll`

**用途**：【.en】指令；多项/自动技能成长

**默认模板**：

```text
[{tName}]的技能成长检定结果:
技能列表：{tCheckedSkillList}
共有[{tSkillEnhanceCount}]个技能进行了检定，其中成功[{tSkillEnhanceSucceedCount}]个: {tSkillEnhanceSucceedList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCheckedSkillList}` | 实际参与成长检定的技能列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkillEnhanceCount}` | 参与成长检定的技能数量 | 默认模板字段 |
| `{tSkillEnhanceSucceedCount}` | 成长成功的技能数量 | 默认模板字段 |
| `{tSkillEnhanceSucceedList}` | 成长成功的技能及结果列表 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:267`。

**调用证据**：`OlivaDiceCore/msgReply.py:6567`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6758`（`unity_reply`）。

#### 1.245 `strPcSkillEnhanceSkipped`

**用途**：【.en】指令；0值/特殊技能跳过成长

**默认模板**：

```text

跳过成长(特殊属性或0值): {tSkippedSkillList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tSkippedSkillList}` | 被跳过成长的技能列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:268`。

**调用证据**：`OlivaDiceCore/msgReply.py:6763`（`unity_reply`）。

#### 1.246 `strPcSkillEnhanceNotFound`

**用途**：【.en】指令；未找到技能

**默认模板**：

```text

未找到技能: {tNotFoundSkillList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tNotFoundSkillList}` | 未找到的技能列表 | 默认模板字段 |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:269`。

**调用证据**：`OlivaDiceCore/msgReply.py:6769`（`unity_reply`）。

#### 1.247 `strPcSkillEnhanceOnlySpecial`

**用途**：【.en】指令；0值/特殊技能/未找到技能单独回复

**默认模板**：

```text
[{tName}]的以下技能均为无法成长的特殊属性或0值技能或未找到对应的技能：
{tSkippedSkillList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tSkippedSkillList}` | 被跳过成长的技能列表 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:270`。

**调用证据**：`OlivaDiceCore/msgReply.py:6685`（`unity_reply`）。

#### 1.248 `strPcSkillEnhanceError`

**用途**：【.en】指令；技能成长错误

**默认模板**：

```text
未设置人物卡，无法进行自动成长检定
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:271`。

**调用证据**：`OlivaDiceCore/msgReply.py:6515`（`unity_reply`）。

#### 1.249 `strHiyResult`

**用途**：【.hiy】指令；回复结果

**默认模板**：

```text
[{tPcName}]的骰点统计:
骰点次数：{tTotalRolls}次
普通成功：{tNormalSuccess}次
困难成功：{tHardSuccess}次
极难成功：{tExtremeSuccess}次
大成功：{tGreatSuccess}次
失败：{tFail}次
大失败：{tGreatFail}次
总成功数：{tTotalSuccess}次
总失败数：{tTotalFail}次
成功率：{tSuccessRate}%
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tExtremeSuccess}` | 极难成功次数 | 默认模板字段 |
| `{tFail}` | 失败次数 | 默认模板字段 |
| `{tGreatFail}` | 大失败次数 | 默认模板字段 |
| `{tGreatSuccess}` | 大成功次数 | 默认模板字段 |
| `{tHardSuccess}` | 困难成功次数 | 默认模板字段 |
| `{tNormalSuccess}` | 普通成功次数 | 默认模板字段 |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tSuccessRate}` | 成功率数值文本；模板自行附加百分号 | 默认模板字段 |
| `{tTotalFail}` | 统计中的总失败次数 | 默认模板字段 |
| `{tTotalRolls}` | 统计中的总骰点次数 | 默认模板字段 |
| `{tTotalSuccess}` | 统计中的总成功次数 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:272`。

**调用证据**：`OlivaDiceCore/msgReply.py:6830`（`unity_reply`）。

#### 1.250 `strHiyPcNotFound`

**用途**：【.hiy】指令；未找到人物卡

**默认模板**：

```text
未找到人物卡或未设置人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:273`。

**调用证据**：`OlivaDiceCore/msgReply.py:6788`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6797`（`unity_reply`）。

#### 1.251 `strSanCheck`

**用途**：【.sc】指令；理智检定

**默认模板**：

```text
[{tName}]进行理智检定[{tSkillValue}]:
{tRollResult} {tSkillCheckReasult}
理智减少{tRollSubResult}点,当前剩余[{tSkillValueNew}]点
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tSkillValueNew}` | 技能或理智更新后的数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:274`。

**调用证据**：`OlivaDiceCore/msgReply.py:5593`（`unity_reply`）。

#### 1.252 `strSanCheckGreatFailed`

**用途**：【.sc】指令；理智检定大失败

**默认模板**：

```text
[{tName}]进行理智检定[{tSkillValue}]:
{tRollResult} {tSkillCheckReasult}
理智减少{tRollSubResult}的最大值[{tRollSubResultIntMax}]点,当前剩余[{tSkillValueNew}]点
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tRollSubResultIntMax}` | 理智损失表达式的最大值 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tSkillValueNew}` | 技能或理智更新后的数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:275`。

**调用证据**：`OlivaDiceCore/msgReply.py:5589`（`unity_reply`）。

#### 1.253 `strSanCheckError`

**用途**：【.sc】指令；理智检定错误

**默认模板**：

```text
[{tName}]进行理智检定[{tSkillValue}]:
{tRollResult} {tSkillCheckReasult}
掷骰表达式[{tRollSubResult}]存在错误
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:276`。

**调用证据**：`OlivaDiceCore/msgReply.py:5615`（`unity_reply`）。

#### 1.254 `strSanCheckAtOther`

**用途**：【.sc】代骰指令；理智检定

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行理智检定[{tSkillValue}]:
{tRollResult} {tSkillCheckReasult}
理智减少{tRollSubResult}点,当前剩余[{tSkillValueNew}]点
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tSkillValueNew}` | 技能或理智更新后的数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:277`。

**调用证据**：`OlivaDiceCore/msgReply.py:5584`（`unity_reply`）。

#### 1.255 `strSanCheckGreatFailedAtOther`

**用途**：【.sc】代骰指令；理智检定大失败

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行理智检定[{tSkillValue}]:
{tRollResult} {tSkillCheckReasult}
理智减少{tRollSubResult}的最大值[{tRollSubResultIntMax}]点,当前剩余[{tSkillValueNew}]点
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tRollSubResultIntMax}` | 理智损失表达式的最大值 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tSkillValueNew}` | 技能或理智更新后的数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:278`。

**调用证据**：`OlivaDiceCore/msgReply.py:5580`（`unity_reply`）。

#### 1.256 `strSanCheckErrorAtOther`

**用途**：【.sc】代骰指令；理智检定错误

**默认模板**：

```text
[{tUserName}]帮[{tUserName01}]的人物卡[{tName}]进行理智检定[{tSkillValue}]:
{tRollResult} {tSkillCheckReasult}
掷骰表达式[{tRollSubResult}]存在错误
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollSubResult}` | 附加掷骰、成长或理智损失结果 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:279`。

**调用证据**：`OlivaDiceCore/msgReply.py:5611`（`unity_reply`）。

#### 1.257 `strMHOn`

**用途**：【.mh】指令；神话淬炼效果已开启

**默认模板**：

```text
本群神话淬炼效果已开启
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:280`。

**调用证据**：`OlivaDiceCore/msgReply.py:2308`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2333`（`unity_reply`）。

#### 1.258 `strMHOff`

**用途**：【.mh】指令；神话淬炼效果已关闭

**默认模板**：

```text
本群神话淬炼效果已关闭
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:281`。

**调用证据**：`OlivaDiceCore/msgReply.py:2310`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2356`（`unity_reply`）。

#### 1.259 `strMHAlreadyOn`

**用途**：【.mh】指令；神话淬炼效果已经处于开启状态

**默认模板**：

```text
本群神话淬炼效果已经处于开启状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:282`。

**调用证据**：`OlivaDiceCore/msgReply.py:2322`（`unity_reply`）。

#### 1.260 `strMHAlreadyOff`

**用途**：【.mh】指令；神话淬炼效果已经处于关闭状态

**默认模板**：

```text
本群神话淬炼效果已经处于关闭状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:283`。

**调用证据**：`OlivaDiceCore/msgReply.py:2345`（`unity_reply`）。

#### 1.261 `strMHListEmpty`

**用途**：【.mh list】指令；当前没有处于神话淬炼状态的人物卡

**默认模板**：

```text
当前没有处于神话淬炼状态的人物卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:284`。

**调用证据**：`OlivaDiceCore/msgReply.py:2362`（`unity_reply`）。

#### 1.262 `strMHList`

**用途**：【.mh list】指令；神话淬炼状态人物卡列表

**默认模板**：

```text
神话淬炼状态人物卡列表:
{tCardList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCardList}` | 当前状态下的人物卡列表 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:285`。

**调用证据**：`OlivaDiceCore/msgReply.py:2370`（`unity_reply`）。

#### 1.263 `strMHAdd`

**用途**：【.mh add】指令；添加神话淬炼状态

**默认模板**：

```text
已将人物卡[{tPcName}]添加到神话淬炼状态
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:286`。

**调用证据**：`OlivaDiceCore/msgReply.py:2383`（`unity_reply`）。

#### 1.264 `strMHAddInvalid`

**用途**：【.mh add】指令；人物卡名称无效

**默认模板**：

```text
人物卡名称无效
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:287`。

**调用证据**：`OlivaDiceCore/msgReply.py:2387`（`unity_reply`）。

#### 1.265 `strMHDel`

**用途**：【.mh del】指令；移除神话淬炼状态状态

**默认模板**：

```text
已将人物卡[{tPcName}]从神话淬炼状态中移除
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:288`。

**调用证据**：`OlivaDiceCore/msgReply.py:2403`（`unity_reply`）。

#### 1.266 `strMHDelNotFound`

**用途**：【.mh del】指令；人物卡未在神话淬炼状态中

**默认模板**：

```text
人物卡[{tPcName}]未在神话淬炼状态中
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:289`。

**调用证据**：`OlivaDiceCore/msgReply.py:2407`（`unity_reply`）。

#### 1.267 `strMHNeedName`

**用途**：【.mh add/del】指令；没有指定人物卡名称

**默认模板**：

```text
请指定人物卡名称
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:290`。

**调用证据**：`OlivaDiceCore/msgReply.py:2391`（`unity_reply`）；`OlivaDiceCore/msgReply.py:2411`（`unity_reply`）。

#### 1.268 `strMHClear`

**用途**：【.mh clear】指令；已清空所有神话淬炼状态

**默认模板**：

```text
已清空所有处于神话淬炼状态的角色卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:291`。

**调用证据**：`OlivaDiceCore/msgReply.py:2417`（`unity_reply`）。

#### 1.269 `strMHClearEmpty`

**用途**：【.mh clear】指令；没有需要清空的神话淬炼状态

**默认模板**：

```text
没有需要清空的处于神话淬炼状态的角色卡
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:292`。

**调用证据**：`OlivaDiceCore/msgReply.py:2421`（`unity_reply`）。

#### 1.270 `strMHEffect`

**用途**：【.sc/.teamsc】神话淬炼；理智损失减半提示

**默认模板**：

```text

[神话淬炼]理智损失减半: {tOriginalLoss} -> {tActualLoss}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tActualLoss}` | 神话淬炼等修正后的实际理智损失 | 默认模板字段 |
| `{tOriginalLoss}` | 减半等效果应用前的理智损失 | 默认模板字段 |

**姓名策略**：局部字段表没有 tName / tUserName，不提供两个姓名按钮。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:293`。

**调用证据**：`OlivaDiceCore/msgReply.py:5600`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:3866`（`team_sc`）。

#### 1.271 `strAtOtherPermissionDenied`

**用途**：没有管理员以上权限却触发了代骰指令的提示

**默认模板**：

```text
[{tUserName}]不为群主或管理员，没有代骰权限。
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 被代操作人物卡的角色名称，不是命令发送者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:294`。

**调用证据**：`OlivaDiceCore/msgReply.py:8750`（`parse_at_user`）。

#### 1.272 `strIntPositiveInfinite`

**用途**：正无穷大

**默认模板**：

```text
正无穷大
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：不是通用回复格式化入口；不自动提供 tName / tUserName。

**消费方式与限制**：直接作为理智损失最大值说明填入外层回复，不经过独立 Core 格式化；不启用额外字段与语法按钮。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:295`。

**调用证据**：`OlivaDiceCore/msgReply.py:5527`（`unity_reply`）。

#### 1.273 `strIntNegativeInfinite`

**用途**：负无穷大

**默认模板**：

```text
负无穷大
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：不是通用回复格式化入口；不自动提供 tName / tUserName。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:296`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 1.274 `strPcSkillCheckSucceed`

**用途**：检定结果；成功

**默认模板**：

```text
成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:297`。

**调用证据**：`OlivaDiceCore/msgReply.py:6602`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6714`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:881`（`get_SkillCheckResult`）。

#### 1.275 `strPcSkillCheckHardSucceed`

**用途**：检定结果；困难成功

**默认模板**：

```text
困难成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:298`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:883`（`get_SkillCheckResult`）。

#### 1.276 `strPcSkillCheckExtremeHardSucceed`

**用途**：检定结果；极难成功

**默认模板**：

```text
极难成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:299`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:886`（`get_SkillCheckResult`）。

#### 1.277 `strPcSkillCheckGreatSucceed`

**用途**：检定结果；大成功

**默认模板**：

```text
大成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:300`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:889`（`get_SkillCheckResult`）。

#### 1.278 `strPcSkillCheckFailed`

**用途**：检定结果；失败

**默认模板**：

```text
失败
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:301`。

**调用证据**：`OlivaDiceCore/msgReply.py:6610`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6614`（`unity_reply`）；`OlivaDiceCore/msgReply.py:6722`（`unity_reply`）；`OlivaDiceCore/msgReplyModel.py:891`（`get_SkillCheckResult`）。

#### 1.279 `strPcSkillCheckGreatFailed`

**用途**：检定结果；大失败

**默认模板**：

```text
大失败
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:302`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:893`（`get_SkillCheckResult`）。

#### 1.280 `strPcSkillCheckFate01`

**用途**：FATE规则书检定结果；[-2 拙劣]

**默认模板**：

```text
[-2 拙劣]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:303`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:895`（`get_SkillCheckResult`）。

#### 1.281 `strPcSkillCheckFate02`

**用途**：FATE规则书检定结果；[-1 差劲]

**默认模板**：

```text
[-1 差劲]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:304`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:897`（`get_SkillCheckResult`）。

#### 1.282 `strPcSkillCheckFate03`

**用途**：FATE规则书检定结果；[+0 二流]

**默认模板**：

```text
[+0 二流]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:305`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:899`（`get_SkillCheckResult`）。

#### 1.283 `strPcSkillCheckFate04`

**用途**：FATE规则书检定结果；[+1 一般]

**默认模板**：

```text
[+1 一般]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:306`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:901`（`get_SkillCheckResult`）。

#### 1.284 `strPcSkillCheckFate05`

**用途**：FATE规则书检定结果；[+2 尚可]

**默认模板**：

```text
[+2 尚可]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:307`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:903`（`get_SkillCheckResult`）。

#### 1.285 `strPcSkillCheckFate06`

**用途**：FATE规则书检定结果；[+3 良好]

**默认模板**：

```text
[+3 良好]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:308`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:905`（`get_SkillCheckResult`）。

#### 1.286 `strPcSkillCheckFate07`

**用途**：FATE规则书检定结果；[+4 极佳]

**默认模板**：

```text
[+4 极佳]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:309`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:907`（`get_SkillCheckResult`）。

#### 1.287 `strPcSkillCheckFate08`

**用途**：FATE规则书检定结果；[+5 卓越]

**默认模板**：

```text
[+5 卓越]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:310`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:909`（`get_SkillCheckResult`）。

#### 1.288 `strPcSkillCheckFate09`

**用途**：FATE规则书检定结果；[+6 惊异]

**默认模板**：

```text
[+6 惊异]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:311`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:911`（`get_SkillCheckResult`）。

#### 1.289 `strPcSkillCheckFate10`

**用途**：FATE规则书检定结果；[+7 史诗]

**默认模板**：

```text
[+7 史诗]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:312`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:913`（`get_SkillCheckResult`）。

#### 1.290 `strPcSkillCheckFate11`

**用途**：FATE规则书检定结果；[+8 传奇]

**默认模板**：

```text
[+8 传奇]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:313`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:915`（`get_SkillCheckResult`）。

#### 1.291 `strPcSkillCheckNope`

**用途**：检定结果；需要解释

**默认模板**：

```text
需要解释
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:314`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:917`（`get_SkillCheckResult`）。

#### 1.292 `strPcSkillCheckError`

**用途**：检定结果；发生错误

**默认模板**：

```text
发生错误
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 本次操作的人物卡或角色名称，部分路径无角色名时使用用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:315`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:851`（`get_SkillCheckResult`）；`OlivaDiceCore/msgReplyModel.py:919`（`get_SkillCheckResult`）。

#### 1.293 `strRAVShow`

**用途**：【.rav】指令；对抗检定

**默认模板**：

```text
[{tName}]与[{tName01}]进行技能[{tSkillName}]和技能[{tSkillName01}]的对抗:
[{tSkillValue} - {tSkillValue01}]
[{tName}]: {tRollResult} {tSkillCheckReasult}
[{tName01}]: {tRollResult01} {tSkillCheckReasult01}
{tRAVResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 对抗检定前者的角色名或用户名称 | 默认模板字段 |
| `{tName01}` | 第二个角色或对抗对象的名称 | 默认模板字段 |
| `{tRAVResult}` | 对抗检定的最终胜负说明 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tRollResult01}` | 第二个对象的掷骰结果文本 | 默认模板字段 |
| `{tSkillCheckReasult}` | 当前检定等级或成功失败文本；Reasult 是既有拼写，不能改为 Result | 默认模板字段 |
| `{tSkillCheckReasult01}` | 第二个对象的检定结果；保留既有拼写 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillName01}` | 第二个对象的技能名称 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tSkillValue01}` | 第二个对象的技能数值 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:316`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1388`（`replyRAV_command`）。

#### 1.294 `strRAVResult01`

**用途**：【.rav】指令；前者胜

**默认模板**：

```text
前者，[{tName}]获胜
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 对抗检定前者的角色名或用户名称 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:317`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1378`（`replyRAV_command`）。

#### 1.295 `strRAVResult02`

**用途**：【.rav】指令；后者胜

**默认模板**：

```text
后者，[{tName01}]获胜
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName01}` | 第二个角色或对抗对象的名称 | 默认模板字段 |
| `{tName}` | 对抗检定前者的角色名或用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:318`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1382`（`replyRAV_command`）。

#### 1.296 `strRAVResult03`

**用途**：【.rav】指令；平手

**默认模板**：

```text
平手
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 对抗检定前者的角色名或用户名称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:319`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1386`（`replyRAV_command`）。

#### 1.297 `strHelpdocSet`

**用途**：【.helpdoc】指令；自定义帮助文档已设置

**默认模板**：

```text
自定义帮助文档已设置
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:320`。

**调用证据**：`OlivaDiceCore/msgReply.py:1048`（`unity_reply`）。

#### 1.298 `strHelpdocDel`

**用途**：【.helpdoc】指令；自定义帮助文档已删除

**默认模板**：

```text
自定义帮助文档已删除
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:321`。

**调用证据**：`OlivaDiceCore/msgReply.py:1038`（`unity_reply`）。

#### 1.299 `strObList`

**用途**：【.ob list】指令；当前旁观列表

**默认模板**：

```text
当前旁观列表:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 旁观用户列表 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:322`。

**调用证据**：`OlivaDiceCore/msgReply.py:1788`（`unity_reply`）。

#### 1.300 `strObListNone`

**用途**：【.ob list】指令；当前旁观列表为空

**默认模板**：

```text
当前旁观列表为空
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:323`。

**调用证据**：`OlivaDiceCore/msgReply.py:1792`（`unity_reply`）。

#### 1.301 `strObUserObList`

**用途**：当前无用

**默认模板**：

```text
当前旁观列表:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 旁观用户列表 | 默认模板字段 |

**姓名策略**：当前六模块源码未定位到字面调用，不能宣称有有效姓名；保留模板记录，不自动补姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:324`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 1.302 `strObUserObListNone`

**用途**：当前无用

**默认模板**：

```text
当前旁观列表为空
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：当前六模块源码未定位到字面调用，不能宣称有有效姓名；保留模板记录，不自动补姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:325`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 1.303 `strObJoin`

**用途**：【.ob/.ob join】指令；加入旁观

**默认模板**：

```text
[{tUserName}]现已加入旁观，若你已添加机器人为好友，暗骰结果将发送给你。同时，若你已开启自动群名片功能[.sn auto on]，你的群名片也会被修改为[ob_{tUserName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:326`。

**调用证据**：`OlivaDiceCore/msgReply.py:1858`（`unity_reply`）。

#### 1.304 `strObJoinAlready`

**用途**：【.ob/.ob join】指令；已在旁观中

**默认模板**：

```text
[{tUserName}]已在旁观中
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:327`。

**调用证据**：`OlivaDiceCore/msgReply.py:1883`（`unity_reply`）。

#### 1.305 `strObExit`

**用途**：【.ob/.ob exit】指令；退出旁观

**默认模板**：

```text
[{tUserName}]现已退出旁观，若你已开启自动群名片功能[.sn auto on]，群名片将被修改为[{tUserName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:328`。

**调用证据**：`OlivaDiceCore/msgReply.py:1879`（`unity_reply`）。

#### 1.306 `strObExitAlready`

**用途**：【.ob/.ob exit】指令；不在旁观中

**默认模板**：

```text
[{tUserName}]不在旁观中
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:329`。

**调用证据**：`OlivaDiceCore/msgReply.py:1888`（`unity_reply`）。

#### 1.307 `strObExitAll`

**用途**：【.ob exit all】指令；退出所有旁观

**默认模板**：

```text
[{tUserName}]现已退出所有旁观
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:330`。

**调用证据**：`OlivaDiceCore/msgReply.py:2002`（`unity_reply`）。

#### 1.308 `strObClear`

**用途**：【.ob clear】指令；清空旁观列表

**默认模板**：

```text
已清空旁观列表
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:331`。

**调用证据**：`OlivaDiceCore/msgReply.py:1750`（`unity_reply`）。

#### 1.309 `strTeamCreated`

**用途**：【.team】指令；创建/更新小队成员

**默认模板**：

```text
已创建/更新小队[{tTeamName}]，当前成员数: {tMemberCount}
当前成员列表:
{tMembers}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMemberCount}` | 小队当前成员数量 | 默认模板字段 |
| `{tMembers}` | 格式化后的小队成员列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:332`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2193`（`team_add_me`）；`OlivaDiceCore/msgReplyModel.py:2291`（`team_create`）。

#### 1.310 `strTeamShow`

**用途**：【.team show】指令；展示小队成员

**默认模板**：

```text
小队[{tTeamName}]成员列表 ({tMemberCount}人):
{tMembers}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMemberCount}` | 小队当前成员数量 | 默认模板字段 |
| `{tMembers}` | 格式化后的小队成员列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:333`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2355`（`team_show`）。

#### 1.311 `strTeamList`

**用途**：【.team list】指令；列出所有小队

**默认模板**：

```text
当前群组小队列表 ({tTeamCount}个小队):
{tTeamList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamCount}` | 当前群的小队数量 | 默认模板字段 |
| `{tTeamList}` | 当前群的小队列表 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:334`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2389`（`team_list`）。

#### 1.312 `strMembersRemoved`

**用途**：【.team rm】指令；从小队中移除成员

**默认模板**：

```text
已从小队[{tTeamName}]中移除{tRemovedCount}名成员:
{tRemovedMembers}
剩余成员数: {tMemberCount}，剩余成员列表:
{tMembers}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMemberCount}` | 小队当前成员数量 | 默认模板字段 |
| `{tMembers}` | 格式化后的小队成员列表 | 默认模板字段 |
| `{tRemovedCount}` | 从小队移除的成员数量 | 默认模板字段 |
| `{tRemovedMembers}` | 被移除成员的显示列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:335`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2530`（`team_remove`）。

#### 1.313 `strTeamDeleted`

**用途**：【.team del】指令；删除小队

**默认模板**：

```text
已删除小队[{tTeamName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:336`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2625`（`team_delete`）。

#### 1.314 `strTeamCleared`

**用途**：【.team clear】指令；清空小队成员

**默认模板**：

```text
已清空小队[{tTeamName}]的成员
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:337`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2695`（`team_clear`）。

#### 1.315 `strTeamAt`

**用途**：【.team at】指令；通知小队成员

**默认模板**：

```text
正在通知小队[{tTeamName}]成员:
{tAtMembers}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAtMembers}` | 小队成员的 @ 消息片段 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:338`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2756`（`team_at`）。

#### 1.316 `strTeamSetActive`

**用途**：【.team set】指令；设置活跃小队

**默认模板**：

```text
已设置[{tTeamName}]为当前活跃小队
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:339`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2792`（`team_set`）；`OlivaDiceCore/msgReplyModel.py:2828`（`team_set`）。

#### 1.317 `strTeamSortResult`

**用途**：【.team sort】指令；按照技能排序小队成员

**默认模板**：

```text
小队[{tTeamName}]按技能[{tSkillName}]排序结果:
{tSortResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSortResult}` | 小队按技能排序后的结果文本 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:340`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2930`（`team_sort`）。

#### 1.318 `strTeamSortNeedSkill`

**用途**：【.team sort】指令；无技能名

**默认模板**：

```text
请指定要排序的技能名称
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:341`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2883`（`team_sort`）。

#### 1.319 `strTeamRenamed`

**用途**：【.team rename】指令；小队重命名成功

**默认模板**：

```text
已将小队[{tOldTeamName}]重命名为[{tNewTeamName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tNewTeamName}` | 小队重命名后的名称 | 默认模板字段 |
| `{tOldTeamName}` | 小队重命名前的名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:342`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3016`（`team_rename`）。

#### 1.320 `strTeamRenameNeedNewName`

**用途**：【.team rename】指令；无新小队名称

**默认模板**：

```text
请指定新的小队名称
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:343`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2967`（`team_rename`）。

#### 1.321 `strTeamNameExists`

**用途**：【.team rename】指令；小队名称已存在

**默认模板**：

```text
小队名称[{tTeamName}]已存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:344`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2986`（`team_rename`）。

#### 1.322 `strTeamSkillUpdate`

**用途**：【.team st】指令；小队技能值更改

**默认模板**：

```text
小队[{tTeamName}]的技能更新，本次录入了{tEntryCount}条:
{tResults}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tEntryCount}` | 本次录入、修改的条目数量 | 默认模板字段 |
| `{tResults}` | 小队技能更新的逐项结果集合 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:345`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3308`（`team_st`）。

#### 1.323 `strTeamCheckResult`

**用途**：【.team ra】指令；小队技能检定

**默认模板**：

```text
小队[{tTeamName}]进行技能[{tSkillName}]检定:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 各小队成员的技能检定结果列表 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:346`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3596`（`team_ra`）。

#### 1.324 `strTeamCheckResultWithReason`

**用途**：【.team ra】指令；小队技能检定；带理由

**默认模板**：

```text
因为[{tRollReason}]，小队[{tTeamName}]进行技能[{tSkillName}]检定:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 各小队成员的技能检定结果列表 | 默认模板字段 |
| `{tRollReason}` | 本次掷骰或检定的理由 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：由 skill_check_custom 按 base_key + WithReason 动态选择，复用基础回复的上下文。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:347`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:86-92` 在有理由时从 `strTeamCheckResult` 拼出本键。基础调用：`OlivaDiceCore/msgReplyModel.py:3596`。

#### 1.325 `strTeamCheckResultNone`

**用途**：【.team ra】指令；小队技能检定未指定技能

**默认模板**：

```text
请指定小队需要检定的技能
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:348`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3384`（`team_ra`）。

#### 1.326 `strTeamSCResult`

**用途**：【.team sc】指令；小队理智检定

**默认模板**：

```text
小队[{tTeamName}]进行理智检定:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 各小队成员的理智检定结果列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:349`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3895`（`team_sc`）。

#### 1.327 `strTeamRoll`

**用途**：【.team r】指令；小队掷骰

**默认模板**：

```text
小队[{tTeamName}]掷骰:
{tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRollResult}` | 小队逐成员掷骰结果列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:350`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:4125`（`team_r`）。

#### 1.328 `strTeamRollWithReason`

**用途**：【.team r】指令；小队带原因掷骰

**默认模板**：

```text
小队[{tTeamName}]由于[{tReason}]掷骰:
{tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tReason}` | 小队掷骰理由 | 默认模板字段 |
| `{tRollResult}` | 小队逐成员掷骰结果列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:351`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:4123`（`team_r`）。

#### 1.329 `strTeamSetRecommend`

**用途**：【.team set】指令；模糊搜索小队推荐列表

**默认模板**：

```text
未找到小队[{tTeamName}]，你是想找以下小队吗？
{tSearchResult}
请输入序号以切换对应小队
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tSearchResult}` | 模糊搜索候选列表 | 默认模板字段 |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:352`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2805`（`team_set`）。

#### 1.330 `strNoActiveTeam`

**用途**：【.team】指令相关；无活跃小队

**默认模板**：

```text
当前群组没有活跃小队
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:353`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2319`（`team_show`）；`OlivaDiceCore/msgReplyModel.py:2448`（`team_remove`）；`OlivaDiceCore/msgReplyModel.py:2573`（`team_delete`）；`OlivaDiceCore/msgReplyModel.py:2668`（`team_clear`）；`OlivaDiceCore/msgReplyModel.py:2725`（`team_at`）；`OlivaDiceCore/msgReplyModel.py:2872`（`team_sort`）；`OlivaDiceCore/msgReplyModel.py:2972`（`team_rename`）；`OlivaDiceCore/msgReplyModel.py:3052`（`team_st`）；`OlivaDiceCore/msgReplyModel.py:3347`（`team_ra`）；`OlivaDiceCore/msgReplyModel.py:3658`（`team_sc`）；`OlivaDiceCore/msgReplyModel.py:3931`（`team_r`）。

#### 1.331 `strTeamNotFound`

**用途**：【.team】指令相关；未找到小队

**默认模板**：

```text
小队[{tTeamName}]不存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:354`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2327`（`team_show`）；`OlivaDiceCore/msgReplyModel.py:2455`（`team_remove`）；`OlivaDiceCore/msgReplyModel.py:2580`（`team_delete`）；`OlivaDiceCore/msgReplyModel.py:2675`（`team_clear`）；`OlivaDiceCore/msgReplyModel.py:2734`（`team_at`）；`OlivaDiceCore/msgReplyModel.py:2806`（`team_set`）；`OlivaDiceCore/msgReplyModel.py:2835`（`team_set`）；`OlivaDiceCore/msgReplyModel.py:2979`（`team_rename`）；`OlivaDiceCore/msgReplyModel.py:3069`（`team_st`）；`OlivaDiceCore/msgReplyModel.py:3354`（`team_ra`）；`OlivaDiceCore/msgReplyModel.py:3666`（`team_sc`）；`OlivaDiceCore/msgReplyModel.py:3939`（`team_r`）。

#### 1.332 `strNoTeams`

**用途**：【.team】指令相关；当前群组没有小队

**默认模板**：

```text
当前群组没有创建任何小队
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:355`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2383`（`team_list`）。

#### 1.333 `strNoMembersRemoved`

**用途**：【.team rm】指令相关；没有移除小队成员

**默认模板**：

```text
没有移除任何成员
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:356`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2488`（`team_remove`）。

#### 1.334 `strTeamEmpty`

**用途**：【.team】指令相关；小队中没有成员

**默认模板**：

```text
小队[{tTeamName}]中没有成员
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tTeamName}` | 当前小队名称 | 默认模板字段 |
| `{tName}` | 当前命令的操作对象名；常为角色名，初始值来自发送者，不能固定解释为操作者昵称 | 普通上下文候选 [INFERENCE] |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 普通上下文候选 [INFERENCE] |

**姓名策略**：[INFERENCE] Core 普通指令及传入同一 dictTValue 的辅助路径可提供 tName / tUserName；tName 指当前操作对象，分支改写时以对应场景为准。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:357`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2273`（`team_create`）；`OlivaDiceCore/msgReplyModel.py:2335`（`team_show`）；`OlivaDiceCore/msgReplyModel.py:2464`（`team_remove`）；`OlivaDiceCore/msgReplyModel.py:2510`（`team_remove`）；`OlivaDiceCore/msgReplyModel.py:2741`（`team_at`）；`OlivaDiceCore/msgReplyModel.py:2891`（`team_sort`）；`OlivaDiceCore/msgReplyModel.py:3410`（`team_ra`）；`OlivaDiceCore/msgReplyModel.py:3573`（`team_ra`）；`OlivaDiceCore/msgReplyModel.py:3699`（`team_sc`）；`OlivaDiceCore/msgReplyModel.py:3947`（`team_r`）。

#### 1.335 `strTeamMemberFormat`

**用途**：【.team】指令；基本成员显示格式；用于控制小队成员的基础显示样式

**默认模板**：

```text
[{tUserName}] - [{tPcName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tUserName}` | 当前被格式化的小队成员昵称，不是执行命令的人 | 默认模板字段 |

**姓名策略**：tUserName 为当前成员；不提供 tName，角色名使用 tPcName。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:359`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:1981`（`format_team_member_display`）；`OlivaDiceCore/msgReplyModel.py:3419`（`team_ra`）；`OlivaDiceCore/msgReplyModel.py:3717`（`team_sc`）；`OlivaDiceCore/msgReplyModel.py:3967`（`team_r`）。

#### 1.336 `strTeamMemberFormatWithIndex`

**用途**：【.team show】指令；带序号的成员显示格式；用于控制带序号的小队成员显示样式

**默认模板**：

```text
成员{tIndex}: [{tUserName}] - 人物卡: [{tPcName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tIndex}` | 当前成员的显示序号 | 默认模板字段 |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tUserName}` | 当前被格式化的小队成员昵称，不是执行命令的人 | 默认模板字段 |

**姓名策略**：tUserName 为当前成员；不提供 tName，角色名使用 tPcName。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:360`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2185`（`team_add_me`）；`OlivaDiceCore/msgReplyModel.py:2283`（`team_create`）；`OlivaDiceCore/msgReplyModel.py:2347`（`team_show`）；`OlivaDiceCore/msgReplyModel.py:2520`（`team_remove`）。

#### 1.337 `strTeamSortMemberFormat`

**用途**：【.team sort】指令；排序结果成员格式；用于控制按技能排序时成员的显示格式

**默认模板**：

```text
{tIndex}. [{tUserName}] - [{tPcName}]({tSkillName}: {tSkillValue})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tIndex}` | 当前成员的显示序号 | 默认模板字段 |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |
| `{tUserName}` | 当前被格式化的小队成员昵称，不是执行命令的人 | 默认模板字段 |

**姓名策略**：tUserName 为当前成员；不提供 tName，角色名使用 tPcName。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:361`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2921`（`team_sort`）。

#### 1.338 `strTeamCheckMemberFormat`

**用途**：【.team ra】指令；技能检定成员格式；用于控制技能检定时成员结果的显示格式

**默认模板**：

```text
{tDisplayName}({tSkillName}: {tSkillValue}): {tDiceDetail}/{tSkillValue} {tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDiceDetail}` | 本次检定的骰点细节 | 默认模板字段 |
| `{tDisplayName}` | 已格式化的成员显示名 | 默认模板字段 |
| `{tResult}` | 该成员的检定等级或成功失败文本 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |

**姓名策略**：局部字段表没有 tName / tUserName，不提供两个姓名按钮。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:362`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3506`（`team_ra`）。

#### 1.339 `strTeamCheckMemberFormatNoSkill`

**用途**：【.team ra】指令；无技能名的检定格式；用于控制无具体技能名时的检定结果显示格式

**默认模板**：

```text
{tDisplayName}: {tDiceDetail}/{tSkillValue} {tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDiceDetail}` | 本次检定的骰点细节 | 默认模板字段 |
| `{tDisplayName}` | 已格式化的成员显示名 | 默认模板字段 |
| `{tResult}` | 该成员的检定等级或成功失败文本 | 默认模板字段 |
| `{tSkillValue}` | 当前技能数值；多技能查询时可为结果文本 | 默认模板字段 |

**姓名策略**：局部字段表没有 tName / tUserName，不提供两个姓名按钮。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:363`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3520`（`team_ra`）。

#### 1.340 `strTeamSCMemberFormat`

**用途**：【.team sc】指令；理智检定成员格式；用于控制理智检定时成员结果的显示格式

**默认模板**：

```text
{tDisplayName}(SAN:{tCurrentSan}): {tDiceDetail}/{tCurrentSan}
SAN: {tCurrentSan} -> {tNewSan}(损失{tSanLoss}点)
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCurrentSan}` | 理智检定前的 SAN 值 | 默认模板字段 |
| `{tDiceDetail}` | 本次检定的骰点细节 | 默认模板字段 |
| `{tDisplayName}` | 已格式化的成员显示名 | 默认模板字段 |
| `{tNewSan}` | 理智检定后的 SAN 值 | 默认模板字段 |
| `{tSanLoss}` | 成员本次损失的理智点数 | 默认模板字段 |
| `{tSanLossExpr}` | 本次理智损失使用的表达式 | 额外局部字段 |

**姓名策略**：局部字段表没有 tName / tUserName，不提供两个姓名按钮。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:364`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3848`（`team_sc`）。

#### 1.341 `strTeamSkillUpdateMemberFormat`

**用途**：【.team st】指令；技能更新成员开头格式；用于控制技能更新时成员信息的开头显示格式

**默认模板**：

```text
-> [{tUserName}] - [{tPcName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tUserName}` | 当前被格式化的小队成员昵称，不是执行命令的人 | 默认模板字段 |

**姓名策略**：tUserName 为当前成员；不提供 tName，角色名使用 tPcName。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:365`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:2499`（`team_remove`）；`OlivaDiceCore/msgReplyModel.py:3293`（`team_st`）。

#### 1.342 `strTeamSkillUpdateResultFormat`

**用途**：【.team st】指令；技能更新结果格式；用于控制技能更新结果的具体显示格式

**默认模板**：

```text
{tSkillName}: {tDetail}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tDetail}` | 技能更新的细节文本 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |
| `{tOldValue}` | 技能修改前的数值 | 额外局部字段 |
| `{tNewValue}` | 技能修改后的数值 | 额外局部字段 |

**姓名策略**：局部字段表没有 tName / tUserName，不提供两个姓名按钮。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:366`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:3274`（`team_st`）。

#### 1.343 `strTeamRollMemberFormat`

**用途**：【.team r】指令；掷骰成员格式；用于控制小队掷骰时成员结果的显示格式

**默认模板**：

```text
[{tUserName}] - [{tPcName}]: {tRollResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tRollResult}` | 本次完整掷骰结果文本 | 默认模板字段 |
| `{tUserName}` | 当前被格式化的小队成员昵称，不是执行命令的人 | 默认模板字段 |
| `{tRollDetail}` | 小队成员掷骰结果中等号前的表达式部分，无等号时为完整结果 | 额外局部字段 |

**姓名策略**：tUserName 为当前成员；不提供 tName，角色名使用 tPcName。

**消费方式与限制**：Core 格式化子片段；仅本条局部字典中的字段。片段随后拼入外层回复，随机选择是该片段自己的选择，不等于整条消息随机。

**默认值位置**：`OlivaDiceCore/OlivaDiceCore/msgCustom.py:367`。

**调用证据**：`OlivaDiceCore/msgReplyModel.py:4108`（`team_r`）。

### 2. OlivaDiceJoy（4 条）

#### 2.1 `strJoyJrrp`

**用途**：【.jrrp】指令；今日人品

**默认模板**：

```text
[{tUserName}]的今日人品为[{tJrrpResult}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tJrrpResult}` | 今日人品数值 | 默认模板字段 |
| `{tUserName}` | 触发消息或戳一戳的用户昵称；戳一戳可回退到用户 ID | 默认模板字段 |

**姓名策略**：本模块自行赋姓名；戳一戳路径 tUserName 可回退 ID，tName 初始为“你”后可取角色名。本目录只声明本词条默认使用的字段，独立声明所需姓名字段，不从 Core 自动补充。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceJoy/OlivaDiceJoy/msgCustom.py:28`。

**调用证据**：`OlivaDiceJoy/msgReply.py:101`（`poke_jrrp`）；`OlivaDiceJoy/msgReply.py:378`（`unity_reply`）。

#### 2.2 `strJoyZrrp`

**用途**：【.zrrp】指令；昨日人品

**默认模板**：

```text
[{tUserName}]的昨日人品为[{tJrrpResult}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tJrrpResult}` | 昨日人品数值 | 默认模板字段 |
| `{tUserName}` | 触发消息或戳一戳的用户昵称；戳一戳可回退到用户 ID | 默认模板字段 |

**姓名策略**：本模块自行赋姓名；戳一戳路径 tUserName 可回退 ID，tName 初始为“你”后可取角色名。本目录只声明本词条默认使用的字段，独立声明所需姓名字段，不从 Core 自动补充。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceJoy/OlivaDiceJoy/msgCustom.py:29`。

**调用证据**：`OlivaDiceJoy/msgReply.py:398`（`unity_reply`）。

#### 2.3 `strJoyMrrp`

**用途**：【.mrrp】指令；明日人品

**默认模板**：

```text
[{tUserName}]的明日人品为[{tJrrpResult}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tJrrpResult}` | 明日人品数值 | 默认模板字段 |
| `{tUserName}` | 触发消息或戳一戳的用户昵称；戳一戳可回退到用户 ID | 默认模板字段 |

**姓名策略**：本模块自行赋姓名；戳一戳路径 tUserName 可回退 ID，tName 初始为“你”后可取角色名。本目录只声明本词条默认使用的字段，独立声明所需姓名字段，不从 Core 自动补充。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceJoy/OlivaDiceJoy/msgCustom.py:30`。

**调用证据**：`OlivaDiceJoy/msgReply.py:418`（`unity_reply`）。

#### 2.4 `strJoyPokeCustom`

**用途**：戳一戳自定义回复；使用“|”来分割多个回复

**默认模板**：

```text
[{tUserName}]你好，这里是青果核心OlivaDice。
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 触发消息或戳一戳的用户昵称；戳一戳可回退到用户 ID | 默认模板字段 |

**姓名策略**：本模块自行赋姓名；戳一戳路径 tUserName 可回退 ID，tName 初始为“你”后可取角色名。本目录只声明本词条默认使用的字段，独立声明所需姓名字段，不从 Core 自动补充。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceJoy/OlivaDiceJoy/msgCustom.py:31`。

**调用证据**：`OlivaDiceJoy/msgReply.py:134`（`poke_custom`）。

### 3. OlivaDiceMaster（51 条）

#### 3.1 `strMasterReply`

**用途**：模块列表显示

**默认模板**：

```text
{tMasterResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterResult}` | 骰主管理命令的综合结果 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:23`。

**调用证据**：`OlivaDiceMaster/msgReply.py:246`（`unity_reply`）；`OlivaDiceMaster/msgReplyModel.py:166`（`replyOOPM_ShowUpdate_command`）；`OlivaDiceMaster/msgReplyModel.py:199`（`replyOOPM_ShowUpdate_command`）。

#### 3.2 `strMasterOopmApiFailed`

**用途**：【.oopm】指令；更新源访问失败

**默认模板**：

```text
更新源访问失败
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:24`。

**调用证据**：`OlivaDiceMaster/msgReply.py:251`（`unity_reply`）；`OlivaDiceMaster/msgReply.py:263`（`unity_reply`）；`OlivaDiceMaster/msgReplyModel.py:274`（`replyOOPM_ShowUpdate_command`）。

#### 3.3 `strMasterOopmNotMatch`

**用途**：【.oopm】指令；未找到匹配的条目

**默认模板**：

```text
未找到匹配模块条目
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:25`。

**调用证据**：`OlivaDiceMaster/msgReplyModel.py:264`（`replyOOPM_ShowUpdate_command`）。

#### 3.4 `strMasterOopmDownload`

**用途**：【.oopm】指令；模块已下载成功

**默认模板**：

```text
{tMasterOopkNameList}
模块已下载成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：未定位当前消费路径，不自动补充姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:26`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 3.5 `strMasterOopmCopy`

**用途**：【.oopm】指令；模块已安装成功

**默认模板**：

```text
{tMasterOopkNameList}
模块已安装成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：未定位当前消费路径，不自动补充姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:27`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 3.6 `strMasterOopmUpdate`

**用途**：【.oopm update】指令；模块已更新成功

**默认模板**：

```text
{tMasterOopkNameList}
模块已更新成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:28`。

**调用证据**：`OlivaDiceMaster/msgReplyModel.py:231`（`replyOOPM_ShowUpdate_command`）。

#### 3.7 `strMasterOopmUpdateAllDone`

**用途**：【.oopm update】指令；单个更新成功，即将重载

**默认模板**：

```text
所选模块已更新成功，即将重载
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:29`。

**调用证据**：`OlivaDiceMaster/msgReplyModel.py:242`（`replyOOPM_ShowUpdate_command`）。

#### 3.8 `strMasterOopmUpdateNotNeed`

**用途**：【.oopm update】指令；所有模块已为最新版本

**默认模板**：

```text
所有模块已为最新版本，无需更新
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:30`。

**调用证据**：`OlivaDiceMaster/msgReplyModel.py:254`（`replyOOPM_ShowUpdate_command`）。

#### 3.9 `strMasterOopmUpdateNotSkipSrc`

**用途**：【.oopm update】指令；模块为手动部署模式，已跳过

**默认模板**：

```text
{tMasterOopkNameList}
模块为手动部署模式，已跳过
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：未定位当前消费路径，不自动补充姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:31`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 3.10 `strMasterOopmUpdateNotSkipDev`

**用途**：【.oopm update】指令；模块为开发模式，已跳过

**默认模板**：

```text
{tMasterOopkNameList}
模块为开发模式，已跳过
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：未定位当前消费路径，不自动补充姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:32`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 3.11 `strMasterOopmGet`

**用途**：【.oopm get】指令；模块已安装成功

**默认模板**：

```text
{tMasterOopkNameList}
模块已安装成功，请使用[.system restart]应用安装
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:33`。

**调用证据**：`OlivaDiceMaster/msgReply.py:293`（`unity_reply`）。

#### 3.12 `strMasterOopmGetNone`

**用途**：【.oopm get】指令；模块不存在

**默认模板**：

```text
{tMasterOopkNameList}
模块不存在，请先使用[.oopm list]指令查看受支持的模块
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:34`。

**调用证据**：`OlivaDiceMaster/msgReply.py:299`（`unity_reply`）。

#### 3.13 `strMasterOopmGetSkipSrc`

**用途**：【.oopm get】指令；跳过手动部署模块

**默认模板**：

```text
{tMasterOopkNameList}
模块为手动部署模式，已跳过
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:35`。

**调用证据**：`OlivaDiceMaster/msgReply.py:281`（`unity_reply`）。

#### 3.14 `strMasterOopmDownloadFailed`

**用途**：【.oopm】指令；模块下载失败

**默认模板**：

```text
{tMasterOopkNameList}
模块下载失败
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:36`。

**调用证据**：`OlivaDiceMaster/msgReply.py:289`（`unity_reply`）；`OlivaDiceMaster/msgReplyModel.py:220`（`replyOOPM_ShowUpdate_command`）。

#### 3.15 `strMasterOopmCopyFailed`

**用途**：【.oopm】指令；模块安装失败

**默认模板**：

```text
{tMasterOopkNameList}
模块安装失败
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterOopkNameList}` | 插件管理涉及的模块名称列表 | 默认模板字段 |

**姓名策略**：未定位当前消费路径，不自动补充姓名。

**消费方式与限制**：源码保留定义；当前静态索引未找到六模块内的直接消费路径。模板字段只是定义证据，不宣称运行时可用，暂不凭推断启用额外能力。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:37`。

**调用证据**：未在当前六模块静态字面索引中定位，不等于判定无效或死代码；因此不据此扩张字段支持。

#### 3.16 `strMasterSendFromMaster`

**用途**：【.send】指令；来自Master的消息

**默认模板**：

```text
来自Master的消息：
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 骰主发送的消息正文 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:38`。

**调用证据**：`OlivaDiceMaster/msgReply.py:330`（`unity_reply`）。

#### 3.17 `strMasterSendToMaster`

**用途**：【.send】指令；来自用户的消息

**默认模板**：

```text
[{tGroupName}]({tGroupId})中[{tUserName}]({tUserId})发来的消息：
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tGroupId}` | 当前场景的群号或群标识 | 默认模板字段 |
| `{tGroupName}` | 当前场景的群名称 | 默认模板字段 |
| `{tResult}` | 转发给骰主的用户消息正文 | 默认模板字段 |
| `{tUserId}` | 对应场景的用户标识 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:39`。

**调用证据**：`OlivaDiceMaster/msgReply.py:389`（`unity_reply`）。

#### 3.18 `strMasterSendToMasterAlready`

**用途**：【.send】指令；已将消息发送至Master

**默认模板**：

```text
已将消息发送至Master
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:40`。

**调用证据**：`OlivaDiceMaster/msgReply.py:395`（`unity_reply`）。

#### 3.19 `strMasterSendFromMasterSuccess`

**用途**：【.send (user/group) [ID]】指令；Master向指定用户/群发送消息成功时的回复

**默认模板**：

```text
向{tMasterSendTargetType}[{tMasterSendTargetId}]发送消息成功
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterSendTargetId}` | 骰主转发消息的目标标识 | 默认模板字段 |
| `{tMasterSendTargetType}` | 消息目标类型，例如群或用户 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:41`。

**调用证据**：`OlivaDiceMaster/msgReply.py:350`（`unity_reply`）。

#### 3.20 `strMasterSendFromMasterFailedUser`

**用途**：【.send user [ID]】指令；Master向指定用户发送消息失败时的回复；通常是没有对方好友或没有权限

**默认模板**：

```text
向用户[{tMasterSendTargetId}]发送消息失败，可能是没有对方好友或没有权限
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterSendTargetId}` | 骰主转发消息的目标标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:42`。

**调用证据**：`OlivaDiceMaster/msgReply.py:358`（`unity_reply`）。

#### 3.21 `strMasterSendFromMasterFailedGroup`

**用途**：【.send group [ID]】指令；Master向指定群发送消息失败时的回复；通常是不在该群或没有权限

**默认模板**：

```text
向群[{tMasterSendTargetId}]发送消息失败，可能是不在该群或没有权限
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterSendTargetId}` | 骰主转发消息的目标标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:43`。

**调用证据**：`OlivaDiceMaster/msgReply.py:356`（`unity_reply`）。

#### 3.22 `strMasterSendFromMasterPartialUser`

**用途**：【.send user [ID]】指令；Master向指定用户发送的消息超出分页上限、只发出部分页时的回复

**默认模板**：

```text
向用户[{tMasterSendTargetId}]发送消息部分成功，已发送{tMasterSendPageSent}/{tMasterSendPageTotal}页，超出分页上限的部分未发送
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterSendPageSent}` | 实际已发送的消息页数 | 默认模板字段 |
| `{tMasterSendPageTotal}` | 计划发送的消息总页数 | 默认模板字段 |
| `{tMasterSendTargetId}` | 骰主转发消息的目标标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:44`。

**调用证据**：`OlivaDiceMaster/msgReply.py:354`（`unity_reply`）。

#### 3.23 `strMasterSendFromMasterPartialGroup`

**用途**：【.send group [ID]】指令；Master向指定群发送的消息超出分页上限、只发出部分页时的回复

**默认模板**：

```text
向群[{tMasterSendTargetId}]发送消息部分成功，已发送{tMasterSendPageSent}/{tMasterSendPageTotal}页，超出分页上限的部分未发送
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterSendPageSent}` | 实际已发送的消息页数 | 默认模板字段 |
| `{tMasterSendPageTotal}` | 计划发送的消息总页数 | 默认模板字段 |
| `{tMasterSendTargetId}` | 骰主转发消息的目标标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:45`。

**调用证据**：`OlivaDiceMaster/msgReply.py:352`（`unity_reply`）。

#### 3.24 `strMasterTrustSet`

**用途**：【.trust】指令；设置信任相关设置

**默认模板**：

```text
[{tName}]({tId})的{tMasterTrustName}已设置为：{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 被设置信任项目的用户、群或频道标识 | 默认模板字段 |
| `{tMasterTrustName}` | 信任等级或评分等项目的中文名称 | 默认模板字段 |
| `{tName}` | 信任设置的目标用户名称，或群、频道等目标类型名称 | 默认模板字段 |
| `{tResult}` | 设置后的信任项目数值 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:46`。

**调用证据**：`OlivaDiceMaster/msgReply.py:483`（`unity_reply`）。

#### 3.25 `strMasterTrustGet`

**用途**：【.trust】指令；查看信任相关设置

**默认模板**：

```text
[{tName}]({tId})的{tMasterTrustName}为：{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 被设置信任项目的用户、群或频道标识 | 默认模板字段 |
| `{tMasterTrustName}` | 信任等级或评分等项目的中文名称 | 默认模板字段 |
| `{tName}` | 信任设置的目标用户名称，或群、频道等目标类型名称 | 默认模板字段 |
| `{tResult}` | 当前信任项目数值 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:47`。

**调用证据**：`OlivaDiceMaster/msgReply.py:492`（`unity_reply`）。

#### 3.26 `strMasterPlatformNo`

**用途**：该功能在此平台不受支持

**默认模板**：

```text
该功能在此平台不受支持
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:48`。

**调用证据**：`OlivaDiceMaster/msgReply.py:690`（`unity_reply`）。

#### 3.27 `strMasterGroupClearShow`

**用途**：【.group clear】指令；清群列表

**默认模板**：

```text
已检查[{tMasterCount01}]个群:
{tResult}
已经决定清除[{tMasterCount02}]个群
请使用[.group clear do (天数)]指令执行这项操作
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterCount01}` | 群清理操作检查的群数量 | 默认模板字段 |
| `{tMasterCount02}` | 群清理操作选定或已清理的群数量 | 默认模板字段 |
| `{tResult}` | 待清理群的检查详情列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:49`。

**调用证据**：`OlivaDiceMaster/msgReply.py:685`（`unity_reply`）。

#### 3.28 `strMasterGroupClearShowOff`

**用途**：【.group clear】指令；bot off清群列表

**默认模板**：

```text
已检查[{tMasterCount01}]个群:
{tResult}
已经决定清除[{tMasterCount02}]个群
请使用[.group clear do off]指令执行这项操作
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterCount01}` | 群清理操作检查的群数量 | 默认模板字段 |
| `{tMasterCount02}` | 群清理操作选定或已清理的群数量 | 默认模板字段 |
| `{tResult}` | 待清理群的检查详情列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:50`。

**调用证据**：`OlivaDiceMaster/msgReply.py:681`（`unity_reply`）。

#### 3.29 `strMasterGroupClearDoUnit`

**用途**：【.group clear do】指令；已经清除群提示

**默认模板**：

```text
已经清除群:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 已清理的群说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:51`。

**调用证据**：`OlivaDiceMaster/msgReply.py:668`（`unity_reply`）。

#### 3.30 `strMasterGroupClearDoUnitSend`

**用途**：【.group clear do】指令；被清除群内退群前最后的提示

**默认模板**：

```text
检测到在此处最后发言为{tResult}，即将自动退出
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 此群最后发言时间说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:52`。

**调用证据**：`OlivaDiceMaster/msgReply.py:661`（`unity_reply`）。

#### 3.31 `strMasterGroupClearDo`

**用途**：【.group clear do】指令；清除群后的总结

**默认模板**：

```text
已检查[{tMasterCount01}]个群
已经清除[{tMasterCount02}]个群
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tMasterCount01}` | 群清理操作检查的群数量 | 默认模板字段 |
| `{tMasterCount02}` | 群清理操作选定或已清理的群数量 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:53`。

**调用证据**：`OlivaDiceMaster/msgReply.py:674`（`unity_reply`）。

#### 3.32 `strMasterGroupClearUnit`

**用途**：【.group clear】指令；每条群记录的格式

**默认模板**：

```text
[{tName}] - ({tId}): {tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tId}` | 当前被检查的群标识 | 默认模板字段 |
| `{tName}` | 当前被检查的群名称 | 默认模板字段 |
| `{tResult}` | 当前群的检查状态或最后活动说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:54`。

**调用证据**：`OlivaDiceMaster/msgReply.py:596`（`unity_reply`）；`OlivaDiceMaster/msgReply.py:637`（`unity_reply`）；`OlivaDiceMaster/msgReply.py:641`（`unity_reply`）。

#### 3.33 `strMasterBackupStart`

**用途**：【.backup start】指令；开始数据备份

**默认模板**：

```text
正在开始备份数据...
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:55`。

**调用证据**：`OlivaDiceMaster/msgReply.py:705`（`unity_reply`）。

#### 3.34 `strMasterBackupSuccess`

**用途**：【.backup start】指令；数据备份成功

**默认模板**：

```text
数据备份完成：
{tBackupResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBackupResult}` | 备份执行结果或备份信息 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:56`。

**调用证据**：`OlivaDiceMaster/msgReply.py:714`（`unity_reply`）。

#### 3.35 `strMasterBackupFailed`

**用途**：【.backup start】指令；数据备份失败

**默认模板**：

```text
数据备份失败：
{tBackupResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBackupResult}` | 备份执行结果或备份信息 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:57`。

**调用证据**：`OlivaDiceMaster/msgReply.py:718`（`unity_reply`）。

#### 3.36 `strMasterBackupConfigSet`

**用途**：【.backup change】指令；修改配置项

**默认模板**：

```text
配置项 {tConfigKey} 已设置为: {tConfigValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConfigKey}` | 备份配置项名称 | 默认模板字段 |
| `{tConfigValue}` | 备份配置项的值 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:58`。

**调用证据**：`OlivaDiceMaster/msgReply.py:739`（`unity_reply`）。

#### 3.37 `strMasterBackupConfigSetFailed`

**用途**：【.backup change】指令；修改配置项失败

**默认模板**：

```text
配置项设置失败：
{tBackupResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBackupResult}` | 备份执行结果或备份信息 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:59`。

**调用证据**：`OlivaDiceMaster/msgReply.py:746`（`unity_reply`）。

#### 3.38 `strMasterBackupChangeUsage`

**用途**：【.backup change】指令；配置项列表

**默认模板**：

```text
用法: .backup change 配置项 配置值
可用配置项: startDate, passDay, backupTime, maxBackupCount, isBackup
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:60`。

**调用证据**：`OlivaDiceMaster/msgReply.py:751`（`unity_reply`）。

#### 3.39 `strMasterBackupConfigGet`

**用途**：【.backup】指令；查看配置项

**默认模板**：

```text
配置项 {tConfigKey}: {tConfigValue}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConfigKey}` | 备份配置项名称 | 默认模板字段 |
| `{tConfigValue}` | 备份配置项的值 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:61`。

**调用证据**：`OlivaDiceMaster/msgReply.py:763`（`unity_reply`）。

#### 3.40 `strMasterBackupConfigNotFound`

**用途**：【.backup】指令；未找到配置项

**默认模板**：

```text
配置项 {tConfigKey} 不存在或未设置
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tConfigKey}` | 备份配置项名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:62`。

**调用证据**：`OlivaDiceMaster/msgReply.py:769`（`unity_reply`）。

#### 3.41 `strMasterBackupInfo`

**用途**：【.backup】指令；备份相关条目信息

**默认模板**：

```text
{tBackupResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tBackupResult}` | 备份执行结果或备份信息 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:63`。

**调用证据**：`OlivaDiceMaster/msgReply.py:777`（`unity_reply`）。

#### 3.42 `strMasterAccountLinkSuccess`

**用途**：【.account link】指令；已成功建立主从关系

**默认模板**：

```text
已成功建立主从关系：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:64`。

**调用证据**：`OlivaDiceMaster/msgReply.py:798`（`unity_reply`）。

#### 3.43 `strMasterAccountLinkFailed`

**用途**：【.account link】指令；建立主从关系失败

**默认模板**：

```text
建立主从关系失败：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:65`。

**调用证据**：`OlivaDiceMaster/msgReply.py:802`（`unity_reply`）。

#### 3.44 `strMasterAccountUnlinkSuccess`

**用途**：【.account unlink】指令；已成功断开主从关系

**默认模板**：

```text
已成功断开主从关系：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:66`。

**调用证据**：`OlivaDiceMaster/msgReply.py:820`（`unity_reply`）。

#### 3.45 `strMasterAccountUnlinkFailed`

**用途**：【.account unlink】指令；断开主从关系失败

**默认模板**：

```text
断开主从关系失败：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:67`。

**调用证据**：`OlivaDiceMaster/msgReply.py:824`（`unity_reply`）。

#### 3.46 `strMasterAccountList`

**用途**：【.account list】指令；列出所有账号和主从关系

**默认模板**：

```text
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:68`。

**调用证据**：`OlivaDiceMaster/msgReply.py:836`（`unity_reply`）。

#### 3.47 `strMasterAccountShow`

**用途**：【.account show】指令；显示账号详细信息

**默认模板**：

```text
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:69`。

**调用证据**：`OlivaDiceMaster/msgReply.py:853`（`unity_reply`）。

#### 3.48 `strMasterAccountImportSuccess`

**用途**：【.account import】指令；数据导入成功

**默认模板**：

```text
数据导入成功：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:70`。

**调用证据**：`OlivaDiceMaster/msgReply.py:890`（`unity_reply`）；`OlivaDiceMaster/msgReply.py:915`（`unity_reply`）。

#### 3.49 `strMasterAccountImportFailed`

**用途**：【.account import】指令；数据导入失败

**默认模板**：

```text
数据导入失败：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:71`。

**调用证据**：`OlivaDiceMaster/msgReply.py:894`（`unity_reply`）；`OlivaDiceMaster/msgReply.py:919`（`unity_reply`）。

#### 3.50 `strMasterAccountExportSuccess`

**用途**：【.account export】指令；数据导出成功

**默认模板**：

```text
数据导出成功：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:72`。

**调用证据**：`OlivaDiceMaster/msgReply.py:941`（`unity_reply`）。

#### 3.51 `strMasterAccountExportFailed`

**用途**：【.account export】指令；数据导出失败

**默认模板**：

```text
数据导出失败：
{tAccountResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tAccountResult}` | 账号绑定、迁移、导入或导出的结果说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceMaster/OlivaDiceMaster/msgCustom.py:73`。

**调用证据**：`OlivaDiceMaster/msgReply.py:945`（`unity_reply`）。

### 4. OlivaDiceLogger（77 条）

#### 4.1 `strLoggerLogOn`

**用途**：【.log on】指令；开始日志记录

**默认模板**：

```text
开始记录日志 [{tLogName}] (UUID: {tLogUUID})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:38`。

**调用证据**：`OlivaDiceLogger/msgReply.py:823`（`unity_reply`）。

#### 4.2 `strLoggerLogAlreadyOn`

**用途**：【.log on】指令；已经正在进行日志记录

**默认模板**：

```text
已经正在记录日志 [{tLogName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:39`。

**调用证据**：`OlivaDiceLogger/msgReply.py:739`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2506`（`unity_reply`）。

#### 4.3 `strLoggerLogContinue`

**用途**：【.log on】指令；继续日志记录

**默认模板**：

```text
继续记录日志 [{tLogName}] (UUID: {tLogUUID})
当前已记录 {tLogLines} 行，日志总时长: {tLogTime})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogLines}` | 已记录的日志行数 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:40`。

**调用证据**：`OlivaDiceLogger/msgReply.py:840`（`unity_reply`）。

#### 4.4 `strLoggerLogInvalidName`

**用途**：【.log on/rename】指令；日志名称不合法

**默认模板**：

```text
日志名称 [{tLogName}] 不合法
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:41`。

**调用证据**：`OlivaDiceLogger/msgReply.py:760`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2235`（`unity_reply`）。

#### 4.5 `strLoggerLogOff`

**用途**：【.log off】指令；暂停日志记录

**默认模板**：

```text
暂停记录日志 [{tLogName}] (UUID: {tLogUUID})
当前已记录 {tLogLines} 行，日志总时长: {tLogTime}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogLines}` | 已记录的日志行数 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:42`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1234`（`unity_reply`）。

#### 4.6 `strLoggerLogAlreadyOff`

**用途**：【.log off/temp/rename】指令；当前没有正在进行的日志记录

**默认模板**：

```text
没有正在进行的日志
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:43`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1114`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2129`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2251`（`unity_reply`）。

#### 4.7 `strLoggerLogEnd`

**用途**：【.log end】指令；停止日志记录

**默认模板**：

```text
结束记录日志 [{tLogName}] (当前已记录 {tLogLines} 行，日志总时长: {tLogTime})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogLines}` | 已记录的日志行数 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:44`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1438`（`unity_reply`）。

#### 4.8 `strLoggerLogAlreadyEnd`

**用途**：【.log end】指令；当前没有日志记录

**默认模板**：

```text
没有正在进行的日志
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:45`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1300`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:1833`（`unity_reply`）。

#### 4.9 `strLoggerLogEndingInProgress`

**用途**：【.log】指令；正在保存日志记录

**默认模板**：

```text
正在处理日志结束操作，请稍候……
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:46`。

**调用证据**：`OlivaDiceLogger/msgReply.py:204`（`unity_reply`）。

#### 4.10 `strLoggerLogUploadTimeout`

**用途**：【.log end】指令；日志上传超时

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 上传超时，已自动保存。可以稍后使用指令[.log upload {tLogUUID}]手动上传
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:47`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1466`（`unity_reply`）。

#### 4.11 `strLoggerLogSave`

**用途**：【.log end】指令；日志已保存

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 已保存
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:48`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1448`（`unity_reply`）。

#### 4.12 `strLoggerLogUrl`

**用途**：【.log end】指令；日志已上传

**默认模板**：

```text
日志已上传，请在[ {tLogUrl} ]提取日志
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUrl}` | 日志上传后返回的访问地址 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:49`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1473`（`unity_reply`）。

#### 4.13 `strLoggerLogList`

**用途**：【.log list】指令；查询本群日志

**默认模板**：

```text
本群有以下日志:
{tLogList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogList}` | 当前群的日志列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:50`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1781`（`unity_reply`）。

#### 4.14 `strLoggerLogListEmpty`

**用途**：【.log list】指令；本群日志为空

**默认模板**：

```text
本群暂无日志
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:51`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1744`（`unity_reply`）。

#### 4.15 `strLoggerLogStop`

**用途**：【.log stop】指令；强制停止日志

**默认模板**：

```text
已强制停止日志 [{tLogName}] (UUID: {tLogUUID}) (当前已记录 {tLogLines} 行，日志总时长: {tLogTime})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogLines}` | 已记录的日志行数 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:52`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2006`（`unity_reply`）。

#### 4.16 `strLoggerLogStopUnlock`

**用途**：【.log stop】指令；解除日志锁定状态

**默认模板**：

```text
已解除日志结束锁定状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:53`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1815`（`unity_reply`）。

#### 4.17 `strLoggerLogStopError`

**用途**：【.log stop】指令；强制停止日志（日志已损坏）

**默认模板**：

```text
已强制停止日志 [{tLogName}] (UUID: {tLogUUID}) (日志已损坏)
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:54`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2010`（`unity_reply`）。

#### 4.18 `strLoggerLogActiveSwitch`

**用途**：【.log set】指令；切换活跃日志

**默认模板**：

```text
已切换活跃日志为 [{tLogName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:55`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2545`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2580`（`unity_reply`）。

#### 4.19 `strLoggerLogSetRecommend`

**用途**：【.log set】指令；模糊搜索日志推荐列表

**默认模板**：

```text
未找到日志[{tLogSelection}]，你是想找以下日志吗？:
{tSearchResult}
请输入序号以选择对应日志
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogSelection}` | 正在查找或选择的日志名称 | 默认模板字段 |
| `{tSearchResult}` | 模糊搜索候选列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:56`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2558`（`unity_reply`）。

#### 4.20 `strLoggerLogUploadNoName`

**用途**：【.log upload】指令；未指定UUID

**默认模板**：

```text
请指定要上传的日志的UUID
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:57`。

**调用证据**：`OlivaDiceLogger/msgReply.py:216`（`unity_reply`）。

#### 4.21 `strLoggerLogFileNotFound`

**用途**：【.log upload】指令；未找到对应UUID的日志

**默认模板**：

```text
未找到[{tLogUUID}]对应的日志文件
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:58`。

**调用证据**：`OlivaDiceLogger/msgReply.py:239`（`unity_reply`）。

#### 4.22 `strLoggerLogUploadSuccess`

**用途**：【.log upload】指令；日志上传成功

**默认模板**：

```text
日志 [{tLogName}](UUID: {tLogUUID}) 重新上传成功，日志总时长: {tLogTime}，请在[ {tLogUrl} ]提取日志
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tLogUrl}` | 日志上传后返回的访问地址 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:59`。

**调用证据**：`OlivaDiceLogger/msgReply.py:289`（`unity_reply`）。

#### 4.23 `strLoggerLogUploadFailed`

**用途**：【.log upload】指令；日志上传失败

**默认模板**：

```text
日志 [{tLogName}](UUID: {tLogUUID}) 重新上传失败，请稍后再试
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:60`。

**调用证据**：`OlivaDiceLogger/msgReply.py:280`（`unity_reply`）。

#### 4.24 `strLoggerLogGenerateNoUUID`

**用途**：【.log build】指令；未指定UUID

**默认模板**：

```text
请指定要生成日志的UUID
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:61`。

**调用证据**：`OlivaDiceLogger/msgReply.py:300`（`unity_reply`）。

#### 4.25 `strLoggerLogGenerateNotFound`

**用途**：【.log build】指令；未找到指定UUID的日志文件

**默认模板**：

```text
未找到UUID为[{tLogUUID}]的日志文件
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:62`。

**调用证据**：`OlivaDiceLogger/msgReply.py:321`（`unity_reply`）。

#### 4.26 `strLoggerLogGenerateSuccess`

**用途**：【.log build】指令；成功生成trpglog文件

**默认模板**：

```text
已成功为UUID [{tLogUUID}] (日志名称: {tLogName}) 生成trpglog文件
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:63`。

**调用证据**：`OlivaDiceLogger/msgReply.py:352`（`unity_reply`）。

#### 4.27 `strLoggerLogGenerateFailed`

**用途**：【.log build】指令；生成trpglog文件失败

**默认模板**：

```text
为UUID [{tLogUUID}] 生成trpglog文件失败
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:64`。

**调用证据**：`OlivaDiceLogger/msgReply.py:358`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:365`（`unity_reply`）。

#### 4.28 `strLoggerLogNameNotFound`

**用途**：【.log temp】指令；日志名称未找到

**默认模板**：

```text
本群日志列表中未找到名称为[{tLogName}]的日志
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:65`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2148`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:3176`（`get_log_info`）。

#### 4.29 `strLoggerLogTempSuccess`

**用途**：【.log temp】指令；临时日志上传成功

**默认模板**：

```text
临时日志 [{tLogName}] (UUID: {tLogUUID}) 上传成功，日志总时长: {tLogTime}，请在[ {tLogUrl} ]提取日志
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tLogUrl}` | 日志上传后返回的访问地址 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:66`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2213`（`unity_reply`）。

#### 4.30 `strLoggerLogTempFailed`

**用途**：【.log temp】指令；临时日志上传失败

**默认模板**：

```text
临时日志 [{tLogName}] (UUID: {tLogUUID}) 上传失败，请稍后再试
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:67`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2205`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2219`（`unity_reply`）。

#### 4.31 `strLoggerLogNotFound`

**用途**：【.log end/stop】指令；日志未找到

**默认模板**：

```text
未找到日志 [{tLogName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:68`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1333`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:1852`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2300`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2559`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2587`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2927`（`unity_reply`）。

#### 4.32 `strLoggerLogRenameSuccess`

**用途**：【.log rename】指令；日志重命名成功

**默认模板**：

```text
日志 [{tLogOldName}] 已重命名为 [{tLogNewName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogNewName}` | 日志重命名后的名称 | 默认模板字段 |
| `{tLogOldName}` | 日志重命名前的名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:69`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2478`（`unity_reply`）。

#### 4.33 `strLoggerLogRenameActiveSuccess`

**用途**：【.log rename】指令；活跃日志重命名成功

**默认模板**：

```text
当前活动日志 [{tLogOldName}] 已重命名为 [{tLogNewName}]
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogNewName}` | 日志重命名后的名称 | 默认模板字段 |
| `{tLogOldName}` | 日志重命名前的名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:70`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2474`（`unity_reply`）。

#### 4.34 `strLoggerLogRenameSameName`

**用途**：【.log rename】指令；日志重命名重复

**默认模板**：

```text
新名称 [{tLogName}] 与旧日志名称相同
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:71`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2259`（`unity_reply`）。

#### 4.35 `strLoggerLogRenameNameExists`

**用途**：【.log rename】指令；日志重命名的名字已存在

**默认模板**：

```text
日志名称 [{tLogName}] 已存在
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:72`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2308`（`unity_reply`）。

#### 4.36 `strLoggerLogInfo`

**用途**：【.log info】指令；查看当前日志状态

**默认模板**：

```text
[{tLogName}] 日志状态:
UUID: {tLogUUID}
当前状态: {tLogInfo}
日志行数: {tLogLines}
日志总时长: {tLogTime}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogInfo}` | 日志当前状态说明 | 默认模板字段 |
| `{tLogLines}` | 已记录的日志行数 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:73`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3233`（`get_log_info`）。

#### 4.37 `strLoggerLogInfoNoLog`

**用途**：【.log info】指令；当前没有活跃日志

**默认模板**：

```text
当前没有活跃日志
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:74`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2905`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:3161`（`get_log_info`）。

#### 4.38 `strLoggerLogQuote`

**用途**：【.log on/quote】指令；引用结束日志

**默认模板**：

```text
此处为 [{tLogName}] 日志结束消息
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:75`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1079`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2961`（`unity_reply`）。

#### 4.39 `strLoggerLogQuoteError`

**用途**：【.log quote】指令；引用结束日志失败

**默认模板**：

```text
[{tLogName}] 日志引用失败，可能原因是平台不为QQ或者Bot未记录上次结束日志的消息
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:76`。

**调用证据**：`OlivaDiceLogger/msgReply.py:1069`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:1087`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:1094`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2971`（`unity_reply`）。

#### 4.40 `strLoggerLogQuoteOn`

**用途**：【.log quote】指令；开启自动引用上次结束日志功能

**默认模板**：

```text
本群已开启自动引用上次结束日志功能
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:77`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2863`（`unity_reply`）。

#### 4.41 `strLoggerLogQuoteAlreadyOn`

**用途**：【.log quote】指令；自动引用上次结束日志功能已开启

**默认模板**：

```text
本群自动引用上次结束日志功能已处于开启状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:78`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2846`（`unity_reply`）。

#### 4.42 `strLoggerLogQuoteOff`

**用途**：【.log quote】指令；关闭自动引用上次结束日志功能

**默认模板**：

```text
本群已关闭自动引用上次结束日志功能
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:79`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2888`（`unity_reply`）。

#### 4.43 `strLoggerLogQuoteAlreadyOff`

**用途**：【.log quote】指令；自动引用上次结束日志功能已关闭

**默认模板**：

```text
本群自动引用上次结束日志功能已处于关闭状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:80`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2871`（`unity_reply`）。

#### 4.44 `strLoggerLogUsePcNameOn`

**用途**：【.log pcname】指令；开启日志使用角色卡名字功能

**默认模板**：

```text
本群已开启日志使用角色卡名字功能
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:81`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3076`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:3123`（`unity_reply`）。

#### 4.45 `strLoggerLogUsePcNameAlreadyOn`

**用途**：【.log pcname】指令；日志使用角色卡名字功能已开启

**默认模板**：

```text
本群日志使用角色卡名字功能已处于开启状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:82`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3059`（`unity_reply`）。

#### 4.46 `strLoggerLogUsePcNameOff`

**用途**：【.log pcname】指令；关闭日志使用角色卡名字功能

**默认模板**：

```text
本群已关闭日志使用角色卡名字功能
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:83`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3101`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:3127`（`unity_reply`）。

#### 4.47 `strLoggerLogUsePcNameAlreadyOff`

**用途**：【.log pcname】指令；日志使用角色卡名字功能已关闭

**默认模板**：

```text
本群日志使用角色卡名字功能已处于关闭状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:84`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3084`（`unity_reply`）。

#### 4.48 `strLoggerLogForwardHelp`

**用途**：【.log forward】指令；合并转发转写功能的用法说明

**默认模板**：

```text
用法: .log forward on/off
开启后记录日志时将自动把合并转发消息转成正常的消息记录
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:85`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3039`（`unity_reply`）。

#### 4.49 `strLoggerLogForwardOn`

**用途**：【.log forward】指令；开启日志合并转发转写功能；开启后日志记录时将自动把合并转发消息转成正常的消息记录

**默认模板**：

```text
本群已开启日志合并转发转写功能
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:86`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3007`（`unity_reply`）。

#### 4.50 `strLoggerLogForwardAlreadyOn`

**用途**：【.log forward】指令；日志合并转发转写功能已开启

**默认模板**：

```text
本群日志合并转发转写功能已处于开启状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:87`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2990`（`unity_reply`）。

#### 4.51 `strLoggerLogForwardOff`

**用途**：【.log forward】指令；关闭日志合并转发转写功能

**默认模板**：

```text
本群已关闭日志合并转发转写功能
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:88`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3032`（`unity_reply`）。

#### 4.52 `strLoggerLogForwardAlreadyOff`

**用途**：【.log forward】指令；日志合并转发转写功能已关闭

**默认模板**：

```text
本群日志合并转发转写功能已处于关闭状态
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:89`。

**调用证据**：`OlivaDiceLogger/msgReply.py:3015`（`unity_reply`）。

#### 4.53 `strLoggerLogStatNotFound`

**用途**：【.log stat】指令；未找到活跃日志

**默认模板**：

```text
未找到活跃日志
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:90`。

**调用证据**：`OlivaDiceLogger/msgReply.py:426`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:443`（`unity_reply`）。

#### 4.54 `strLoggerLogStatUUIDNotFound`

**用途**：【.log stat】指令；未找到指定UUID的日志数据

**默认模板**：

```text
未找到UUID为[{tLogUUID}]的日志数据，或日志中没有任何统计数据
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:91`。

**调用证据**：`OlivaDiceLogger/msgReply.py:454`（`unity_reply`）。

#### 4.55 `strLoggerLogStatSelf`

**用途**：【.log stat】指令；查看自己的统计数据

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 的统计数据:

[{tUserName}]的数据:
{tStatData}

总成功次数: {tTotalSuccess}
总失败次数: {tTotalFail}
成功率: {tSuccessRate}%
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tStatData}` | 日志骰点统计的完整文本 | 默认模板字段 |
| `{tSuccessRate}` | 成功率数值文本；模板自行附加百分号 | 默认模板字段 |
| `{tTotalFail}` | 统计中的总失败次数 | 默认模板字段 |
| `{tTotalSuccess}` | 统计中的总成功次数 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:92`。

**调用证据**：`OlivaDiceLogger/msgReply.py:552`（`unity_reply`）。

#### 4.56 `strLoggerLogStatSelfEmpty`

**用途**：【.log stat】指令；自己的统计数据为空

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 中没有[{tUserName}]的数据
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tUserName}` | 当前上下文的用户名称；普通指令通常是发送者，成员子模板则是该成员 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:93`。

**调用证据**：`OlivaDiceLogger/msgReply.py:530`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:540`（`unity_reply`）。

#### 4.57 `strLoggerLogStatUser`

**用途**：【.log stat】指令；查看指定用户的统计数据

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 的统计数据:

[{tUserName01}]的数据:
{tStatData}

总成功次数: {tTotalSuccess}
总失败次数: {tTotalFail}
成功率: {tSuccessRate}%
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tStatData}` | 日志骰点统计的完整文本 | 默认模板字段 |
| `{tSuccessRate}` | 成功率数值文本；模板自行附加百分号 | 默认模板字段 |
| `{tTotalFail}` | 统计中的总失败次数 | 默认模板字段 |
| `{tTotalSuccess}` | 统计中的总成功次数 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:94`。

**调用证据**：`OlivaDiceLogger/msgReply.py:518`（`unity_reply`）。

#### 4.58 `strLoggerLogStatUserEmpty`

**用途**：【.log stat】指令；指定用户的统计数据为空

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 中没有[{tUserName01}]的数据
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tUserName01}` | 代骰对象或指定统计用户的名称 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:95`。

**调用证据**：`OlivaDiceLogger/msgReply.py:496`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:506`（`unity_reply`）。

#### 4.59 `strLoggerLogStatAll`

**用途**：【.log stat】指令；查看所有人的统计数据

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 的统计数据:

{tStatData}

全体总成功次数: {tTotalSuccess}
全体总失败次数: {tTotalFail}
全体成功率: {tSuccessRate}%
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |
| `{tStatData}` | 日志骰点统计的完整文本 | 默认模板字段 |
| `{tSuccessRate}` | 成功率数值文本；模板自行附加百分号 | 默认模板字段 |
| `{tTotalFail}` | 统计中的总失败次数 | 默认模板字段 |
| `{tTotalSuccess}` | 统计中的总成功次数 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:96`。

**调用证据**：`OlivaDiceLogger/msgReply.py:482`（`unity_reply`）。

#### 4.60 `strLoggerLogStatEmpty`

**用途**：【.log stat】指令；统计数据为空

**默认模板**：

```text
日志 [{tLogName}] (UUID: {tLogUUID}) 中没有任何统计数据
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:97`。

**调用证据**：`OlivaDiceLogger/msgReply.py:470`（`unity_reply`）。

#### 4.61 `strLoggerStatPcCardFormat`

**用途**：【.log stat】指令；人物卡块格式

**默认模板**：

```text
人物卡 [{tPcName}]:
{tSuccessList}
{tFailList}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tFailList}` | 带失败标题的统计文本 | 默认模板字段 |
| `{tPcName}` | 当前人物卡名称；成员模板中无角色名时可能使用用户名 | 默认模板字段 |
| `{tSuccessList}` | 带成功标题的统计文本 | 默认模板字段 |

**姓名策略**：仅 strLoggerStatUserFormat 明确替换 tUserName，表示统计对象；其他统计子模板不接受姓名，不提供 tName。

**消费方式与限制**：使用指定 .replace() 替换本表列出的字段；不承诺独立执行 Core 随机/转义语法。外层渲染造成的间接效果不作为本词条保证。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:98`。

**调用证据**：`OlivaDiceLogger/logger.py:1163`（`format_user_stat_data`）。

#### 4.62 `strLoggerStatSuccessLabel`

**用途**：【.log stat】指令；成功列表标签格式

**默认模板**：

```text
- 成功:
{tSuccessItems}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tSuccessItems}` | 成功统计条目集合 | 默认模板字段 |

**姓名策略**：仅 strLoggerStatUserFormat 明确替换 tUserName，表示统计对象；其他统计子模板不接受姓名，不提供 tName。

**消费方式与限制**：使用指定 .replace() 替换本表列出的字段；不承诺独立执行 Core 随机/转义语法。外层渲染造成的间接效果不作为本词条保证。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:99`。

**调用证据**：`OlivaDiceLogger/logger.py:1164`（`format_user_stat_data`）。

#### 4.63 `strLoggerStatFailLabel`

**用途**：【.log stat】指令；失败列表标签格式

**默认模板**：

```text
- 失败:
{tFailItems}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tFailItems}` | 失败统计条目集合 | 默认模板字段 |

**姓名策略**：仅 strLoggerStatUserFormat 明确替换 tUserName，表示统计对象；其他统计子模板不接受姓名，不提供 tName。

**消费方式与限制**：使用指定 .replace() 替换本表列出的字段；不承诺独立执行 Core 随机/转义语法。外层渲染造成的间接效果不作为本词条保证。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:100`。

**调用证据**：`OlivaDiceLogger/logger.py:1165`（`format_user_stat_data`）。

#### 4.64 `strLoggerStatSuccessFormat`

**用途**：【.log stat】指令；成功检定单项格式

**默认模板**：

```text
{tSkillName}: {tCount}次
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCount}` | 当前条目的数量或技能统计次数 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |

**姓名策略**：仅 strLoggerStatUserFormat 明确替换 tUserName，表示统计对象；其他统计子模板不接受姓名，不提供 tName。

**消费方式与限制**：使用指定 .replace() 替换本表列出的字段；不承诺独立执行 Core 随机/转义语法。外层渲染造成的间接效果不作为本词条保证。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:101`。

**调用证据**：`OlivaDiceLogger/logger.py:1161`（`format_user_stat_data`）。

#### 4.65 `strLoggerStatFailFormat`

**用途**：【.log stat】指令；失败检定单项格式

**默认模板**：

```text
{tSkillName}: {tCount}次
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCount}` | 当前条目的数量或技能统计次数 | 默认模板字段 |
| `{tSkillName}` | 当前技能名；批量删除等词条中也可表示条目列表 | 默认模板字段 |

**姓名策略**：仅 strLoggerStatUserFormat 明确替换 tUserName，表示统计对象；其他统计子模板不接受姓名，不提供 tName。

**消费方式与限制**：使用指定 .replace() 替换本表列出的字段；不承诺独立执行 Core 随机/转义语法。外层渲染造成的间接效果不作为本词条保证。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:102`。

**调用证据**：`OlivaDiceLogger/logger.py:1162`（`format_user_stat_data`）。

#### 4.66 `strLoggerStatEmptyText`

**用途**：【.log stat】指令；统计数据为空时显示的文本

**默认模板**：

```text
无
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：统计无数据文本或拼接分隔符，直接使用；不用 Core 模板规则。分隔符需要换行时直接输入实际换行。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:103`。

**调用证据**：`OlivaDiceLogger/logger.py:1190`（`format_user_stat_data`）；`OlivaDiceLogger/logger.py:1205`（`format_user_stat_data`）。

#### 4.67 `strLoggerStatPcCardSeparator`

**用途**：【.log stat】指令；人物卡之间的分隔符

**默认模板**：

```text



```

空白说明：实际换行符数量为 2，不是空字符串。

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：统计无数据文本或拼接分隔符，直接使用；不用 Core 模板规则。分隔符需要换行时直接输入实际换行。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:104`。

**调用证据**：`OlivaDiceLogger/logger.py:1166`（`format_user_stat_data`）。

#### 4.68 `strLoggerStatUserFormat`

**用途**：【.log stat all】指令；单个用户块格式

**默认模板**：

```text
[{tUserName}]的数据:
{tUserStatData}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tUserName}` | 当前这段统计所属的用户昵称 | 默认模板字段 |
| `{tUserStatData}` | 单个用户的人物卡统计文本 | 默认模板字段 |

**姓名策略**：仅 strLoggerStatUserFormat 明确替换 tUserName，表示统计对象；其他统计子模板不接受姓名，不提供 tName。

**消费方式与限制**：使用指定 .replace() 替换本表列出的字段；不承诺独立执行 Core 随机/转义语法。外层渲染造成的间接效果不作为本词条保证。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:105`。

**调用证据**：`OlivaDiceLogger/logger.py:1235`（`format_all_stat_data`）。

#### 4.69 `strLoggerStatUserSeparator`

**用途**：【.log stat all】指令；用户之间的分隔符

**默认模板**：

```text



```

空白说明：实际换行符数量为 2，不是空字符串。

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：统计无数据文本或拼接分隔符，直接使用；不用 Core 模板规则。分隔符需要换行时直接输入实际换行。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:106`。

**调用证据**：`OlivaDiceLogger/logger.py:1236`（`format_all_stat_data`）。

#### 4.70 `strLoggerLogCodeNoUUID`

**用途**：【.log code】指令；未指定UUID或hag_id

**默认模板**：

```text
请指定日志UUID
格式: .log code [UUID] (群号[平台])
使用 .uinfo group 查看当前群号/频道号(hag_id)和平台
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:108`。

**调用证据**：`OlivaDiceLogger/msgReply.py:578`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:624`（`unity_reply`）。

#### 4.71 `strLoggerLogCodeNotFound`

**用途**：【.log code】指令；未找到对应UUID的日志文件

**默认模板**：

```text
未找到UUID [{tLogUUID}] 对应的日志文件
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:109`。

**调用证据**：`OlivaDiceLogger/msgReply.py:634`（`unity_reply`）。

#### 4.72 `strLoggerLogCodeGroupInvalid`

**用途**：【.log code】指令；指定群未持有该UUID的日志记录

**默认模板**：

```text
指定的群/频道未找到UUID [{tLogUUID}] 的日志记录，无法生成续接码
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:110`。

**调用证据**：`OlivaDiceLogger/msgReply.py:655`（`unity_reply`）。

#### 4.73 `strLoggerLogCodeSuccess`

**用途**：【.log code】指令；成功生成续接码

**默认模板**：

```text
已为日志 [{tLogName}] 生成续接码
UUID: {tLogUUID}
续接码: {tContinueCode}
一次性，使用后失效
在目标群使用: .log resume {tLogUUID} {tContinueCode}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tContinueCode}` | 日志跨平台续接码；由运行时生成，不在元数据中保存实际值 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:111`。

**调用证据**：`OlivaDiceLogger/msgReply.py:690`（`unity_reply`）。

#### 4.74 `strLoggerLogContinueNoArgs`

**用途**：【.log resume】指令；未指定UUID或续接码

**默认模板**：

```text
请指定UUID和续接码
格式: .log resume [UUID] [续接码]
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:112`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2598`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2604`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2612`（`unity_reply`）。

#### 4.75 `strLoggerLogContinueCodeInvalid`

**用途**：【.log resume】指令；续接码无效或已过期

**默认模板**：

```text
续接码无效或已过期
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:113`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2633`（`unity_reply`）；`OlivaDiceLogger/msgReply.py:2640`（`unity_reply`）。

#### 4.76 `strLoggerLogContinueNotFound`

**用途**：【.log resume】指令；未找到日志文件

**默认模板**：

```text
未找到UUID对应的日志文件，续接码已作废
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:114`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2650`（`unity_reply`）。

#### 4.77 `strLoggerLogContinueSuccess`

**用途**：【.log resume】指令；日志续接成功

**默认模板**：

```text
日志续接成功！
日志 [{tLogName}] (UUID: {tLogUUID})
当前已记录 {tLogLines} 行，累计时长 {tLogTime}
已开始记录
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tLogLines}` | 已记录的日志行数 | 默认模板字段 |
| `{tLogName}` | 当前操作的日志名称 | 默认模板字段 |
| `{tLogTime}` | 日志累计时长文本 | 默认模板字段 |
| `{tLogUUID}` | 日志唯一标识 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceLogger/OlivaDiceLogger/msgCustom.py:115`。

**调用证据**：`OlivaDiceLogger/msgReply.py:2826`（`unity_reply`）。

### 5. OlivaDiceOdyssey（26 条）

#### 5.1 `strOdysseyCnmodsSearch`

**用途**：【.cnmods search】指令；魔都模组搜索

**默认模板**：

```text
魔都模组搜索结果如下:
{tCnmodsResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCnmodsResult}` | 魔都模组查询结果文本 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:29`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:745`（`replyCnmodsList`）。

#### 5.2 `strOdysseyCnmodsRec`

**用途**：【.cnmods rec】指令；魔都模组编辑推荐结果

**默认模板**：

```text
魔都模组编辑推荐结果如下:
{tCnmodsResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCnmodsResult}` | 魔都模组查询结果文本 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:30`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:754`（`replyCnmodsList`）。

#### 5.3 `strOdysseyCnmodsAuthor`

**用途**：【.cnmods author】指令；作者模组搜索结果

**默认模板**：

```text
作者模组搜索结果如下:
{tCnmodsResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCnmodsResult}` | 魔都模组查询结果文本 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:31`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:763`（`replyCnmodsList`）。

#### 5.4 `strOdysseyCnmodsLuck`

**用途**：【.cnmods luck】指令；魔都模组抽取

**默认模板**：

```text
魔都模组随机如下:
{tCnmodsResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCnmodsResult}` | 魔都模组查询结果文本 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:32`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:787`（`replyCnmodsList`）。

#### 5.5 `strOdysseyCnmodsSearchNotFound`

**用途**：【.cnmods search】指令；未找到相关魔都模组搜索结果

**默认模板**：

```text
未找到相关魔都模组搜索结果
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:33`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:247`（`unity_reply`）。

#### 5.6 `strOdysseyCnmodsRecNotFound`

**用途**：【.cnmods rec】指令；未找到相关魔都模组编辑推荐结果

**默认模板**：

```text
未找到相关魔都模组编辑推荐结果
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:34`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:296`（`unity_reply`）。

#### 5.7 `strOdysseyCnmodsAuthorNotFound`

**用途**：【.cnmods author】指令；未找到该作者的魔都模组

**默认模板**：

```text
未找到该作者的魔都模组
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:35`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:346`（`unity_reply`）。

#### 5.8 `strOdysseyCnmodsLuckNotFound`

**用途**：【.cnmods luck】指令；未找到魔都模组推荐结果

**默认模板**：

```text
未找到魔都模组推荐结果
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:36`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:384`（`unity_reply`）。

#### 5.9 `strOdysseyCnmodsFindNotFound`

**用途**：【.cnmods find】指令；未找到该模组

**默认模板**：

```text
未找到该模组(keyId: {tKeyId})
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tKeyId}` | 魔都模组编号 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:37`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:441`（`unity_reply`）。

#### 5.10 `strOdysseyCnmodsFindError`

**用途**：【.cnmods find】指令；获取模组详情失败

**默认模板**：

```text
获取模组详情失败
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:38`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:443`（`unity_reply`）。

#### 5.11 `strOdysseyCnmodsFindErrorRetry`

**用途**：【.cnmods find】指令；获取模组详情失败

**默认模板**：

```text
获取模组详情失败，请稍后再试
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:39`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:445`（`unity_reply`）。

#### 5.12 `strOdysseyCnmodsFindOnlyNumber`

**用途**：【.cnmods find】指令；非数字提示

**默认模板**：

```text
find命令只接受纯数字keyId
例如: .cnmods find 12345
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:40`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:447`（`unity_reply`）。

#### 5.13 `strOdysseyCnmodsGetCacheNotFound`

**用途**：【.cnmods get】指令；未找到缓存的模组列表

**默认模板**：

```text
未找到缓存的模组列表
或许你应当先试试查找模组
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:41`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:475`（`unity_reply`）；`OlivaDiceOdyssey/msgReply.py:489`（`unity_reply`）。

#### 5.14 `strOdysseyCnmodsGetRangeError`

**用途**：【.cnmods get】指令；序号超出范围

**默认模板**：

```text
序号超出范围(1-{tRange})
或许你应当先试试查找模组
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tRange}` | 合法选择序号的上界 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:42`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:487`（`unity_reply`）。

#### 5.15 `strOdysseyCnmodsGetSearchNotFound`

**用途**：【.cnmods get】指令；未找到相关魔都模组

**默认模板**：

```text
未找到相关魔都模组
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:43`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:567`（`unity_reply`）。

#### 5.16 `strOdysseyCnmodsGetSearchError`

**用途**：【.cnmods get】指令；搜索失败，请稍后再试

**默认模板**：

```text
搜索失败，请稍后再试
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:44`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:569`（`unity_reply`）。

#### 5.17 `strOdysseyCnmodsGetMultiMatch`

**用途**：【.cnmods get】指令；找到多个匹配的模组

**默认模板**：

```text
找到[{tCount}]个匹配的模组:
{tCnmodsResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tCnmodsResult}` | 魔都模组查询结果文本 | 默认模板字段 |
| `{tCount}` | 匹配到的模组数量 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：直接 Python .format(**dictTValue)；只提供确认字段，不提供 Core 通用按钮，其他字面花括号需使用 {{ 和 }}。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:45`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:779`（`replyCnmodsList`）。

#### 5.18 `strOdysseyRulesNone`

**用途**：【.rules】指令；没有找到合适的规则

**默认模板**：

```text
没有找到合适的规则
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:46`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:626`（`replyRULES_command`）。

#### 5.19 `strOdysseyRulesShow`

**用途**：【.rules】指令；规则速查结果

**默认模板**：

```text
规则速查结果如下:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 规则速查正文 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:47`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:712`（`replyRULES_command_getResult`）。

#### 5.20 `strOdysseyRulesList`

**用途**：【.rules】指令；规则速查待选结果

**默认模板**：

```text
规则速查找到如下待选结果:
{tResult}
输入序号以查看对应结果
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 规则速查候选条目列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:48`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:667`（`replyRULES_command`）。

#### 5.21 `strOdysseyRulesSplit`

**用途**：【.rules】指令；待选结果分隔符，默认为一个换行

**默认模板**：

```text


```

空白说明：实际换行符数量为 1，不是空字符串。

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：规则候选之间的分隔符，先经过 Core formatReplySTR 再 join；可用 Core 排版语法，不默认提供图片和独立分条入口。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:49`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:661`（`replyRULES_command`）。

#### 5.22 `strOdysseyRulesError`

**用途**：【.rules】指令；规则速查发生错误

**默认模板**：

```text
规则速查发生错误:
{tResult}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tResult}` | 规则速查的错误说明 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:50`。

**调用证据**：`OlivaDiceOdyssey/msgReply.py:692`（`replyRULES_command`）；`OlivaDiceOdyssey/msgReply.py:698`（`replyRULES_command`）；`OlivaDiceOdyssey/msgReply.py:704`（`replyRULES_command`）。

#### 5.23 `strOdysseyKOOKBotMarketPulseUUID`

**用途**：KOOK机器人服务平台心跳对接UUID

**默认模板**：

```text
-
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：KOOK 上报或展示配置，不是普通回复模板；只允许文本编辑，不显示姓名、通用语法或图片按钮。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:51`。

**调用证据**：`OlivaDiceOdyssey/webTool.py:267`（`sendKOOKManageThread`）。

#### 5.24 `strOdysseyKOOKPlayGameMusicName`

**用途**：KOOK在听音乐名称

**默认模板**：

```text
-
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：KOOK 上报或展示配置，不是普通回复模板；只允许文本编辑，不显示姓名、通用语法或图片按钮。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:52`。

**调用证据**：`OlivaDiceOdyssey/webTool.py:296`（`sendKOOKManageThread`）。

#### 5.25 `strOdysseyKOOKPlayGameMusicSinger`

**用途**：KOOK在听音乐歌手

**默认模板**：

```text
-
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：KOOK 上报或展示配置，不是普通回复模板；只允许文本编辑，不显示姓名、通用语法或图片按钮。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:53`。

**调用证据**：`OlivaDiceOdyssey/webTool.py:299`（`sendKOOKManageThread`）。

#### 5.26 `strOdysseyKOOKPlayGameID`

**用途**：KOOK在玩游戏ID；需要提前了解对应游戏的ID

**默认模板**：

```text
6
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：此词条不是姓名格式化入口，不提供两个姓名字段。

**消费方式与限制**：KOOK 上报或展示配置，不是普通回复模板；只允许文本编辑，不显示姓名、通用语法或图片按钮。

**默认值位置**：`OlivaDiceOdyssey/OlivaDiceOdyssey/msgCustom.py:54`。

**调用证据**：`OlivaDiceOdyssey/webTool.py:313`（`sendKOOKManageThread`）。

### 6. OlivaStoryCore（5 条）

#### 6.1 `strStoryCoreStoryTall`

**用途**：【.story】指令；故事显示及选项显示

**默认模板**：

```text
{tStoryCoreResult}

{tStoryCoreSelection}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tStoryCoreResult}` | 故事当前节点的正文 | 默认模板字段 |
| `{tStoryCoreSelection}` | 故事当前节点可选项 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaStoryCore/OlivaStoryCore/msgCustom.py:22`。

**调用证据**：`OlivaStoryCore/msgReply.py:430`（`getStoryTall`）。

#### 6.2 `strStoryCoreStoryTallNone`

**用途**：【.story】指令；未找到对应故事

**默认模板**：

```text
故事不存在
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaStoryCore/OlivaStoryCore/msgCustom.py:23`。

**调用证据**：`OlivaStoryCore/msgReply.py:287`（`unity_reply`）；`OlivaStoryCore/msgReply.py:401`（`getStoryTall`）。

#### 6.3 `strStoryCoreStoryTallBreak`

**用途**：【.story】指令；故事中断

**默认模板**：

```text
故事中断了
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaStoryCore/OlivaStoryCore/msgCustom.py:24`。

**调用证据**：`OlivaStoryCore/msgReply.py:399`（`getStoryTall`）。

#### 6.4 `strStoryCoreStoryTallEnd`

**用途**：【.story end】指令；故事结束

**默认模板**：

```text
故事结束了
```

**字段**：默认模板没有变量；本条不追加未经核实的变量按钮。

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaStoryCore/OlivaStoryCore/msgCustom.py:25`。

**调用证据**：`OlivaStoryCore/msgReply.py:221`（`unity_reply`）。

#### 6.5 `strStoryCoreStoryRecommend`

**用途**：【.story】指令；故事模糊匹配

**默认模板**：

```text
未找到故事，您可能想要的是：
{tStoryCoreRecommend}
```

| 插入字段 | 中文说明 | 依据 |
| --- | --- | --- |
| `{tStoryCoreRecommend}` | 相似故事名称列表 | 默认模板字段 |

**姓名策略**：本模块的消息入口独立赋姓名，但本词条独立声明所需姓名字段，不从 Core 自动补充；本表仅列实际模板字段，后续加姓名须按本模块调用路径显式登记。

**消费方式与限制**：调用处使用 Core 回复格式化或传入相同上下文的包装函数；语法能力仍需结合最终是消息正文还是拼接片段登记。

**默认值位置**：`OlivaStoryCore/OlivaStoryCore/msgCustom.py:26`。

**调用证据**：`OlivaStoryCore/msgReply.py:283`（`unity_reply`）。

