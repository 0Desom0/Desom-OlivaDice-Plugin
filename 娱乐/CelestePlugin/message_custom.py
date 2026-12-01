# -*- encoding: utf-8 -*-
"""CelestePlugin 默认帮助与提示文本。"""


help_text = '''【CelestePlugin 帮助】
前缀：.clst / 。clst / /clst（中英文命令都能用）

【查询 Query】      .clst 帮助 查询
【推荐 Picks】      .clst 帮助 推荐
【挑图池 Pools】    .clst 帮助 池子
【无尽 Endless】    .clst 帮助 无尽
【金榜 Golden】     .clst 帮助 金榜 / .clst help golden
【难图 Hist】       .clst 帮助 难图 / .clst help hist
【管理 Manage】     .clst 帮助 管理

有按钮时也可以直接点消息下面的按钮。'''


golden_help_commands = (
    ('地图金榜（国内 + 国外）', ('.clst 金榜 <图名>', '.clst gb <图名>', '.clst gist <图名>')),
    ('按地图 ID 或链接直查', ('.clst 金榜 编号 <ID/链接>', '.clst gb id <ID/链接>')),
    ('玩家金榜', ('.clst 金榜 玩家 <名称>', '.clst gb player <名称>')),
    ('国内在线玩家（可加页码）', ('.clst 在线 [页码]', '.clst online [页码]')),
    ('国内 + 国外在线玩家（可加页码）', ('.clst 在线 全部 [页码]', '.clst online all [页码]')),
    ('在线玩家帮助', ('.clst 在线 帮助', '.clst online help')),
)


online_help_commands = (
    ('国内在线玩家（十人一页）', ('.clst 在线 [页码]', '.clst online [页码]')),
    ('国内 + 国外在线玩家（十人一页）', ('.clst 在线 全部 [页码]', '.clst online all [页码]')),
    ('查看本帮助', ('.clst 在线 帮助', '.clst online help', '.clst online all help')),
)


hist_help_commands = (
    ('难图榜（国内 + 国外）', ('.clst 难图 <图名>', '.clst 难图榜 <图名>', '.clst hist <图名>')),
    ('仅国外难图榜', ('.clst 国外难图 <图名>', '.clst hisy <图名>')),
    ('仅国内难图榜', ('.clst 国内难图 <图名>', '.clst cnhist <图名>', '.clst histcn <图名>')),
    ('按地图 ID 或链接直查', ('.clst 难图 编号 <ID/链接>', '.clst hist id <ID/链接>')),
    ('难图榜玩家查询', ('.clst 难图 玩家 <名称>', '.clst hist player <名称>')),
)


help_topic_plain = {
    'query': '''【查询 Query】
.clst <关键词> / keyword      标题搜索
.clst id <数字>               按 GameBanana ID 精确查询 / exact lookup
.clst 作者 <名称> / author    按投稿者查询
.clst 分类 <名称> / category  按主分类、子分类查询
.clst 标签 <名称> / tag       按子分类、标题与简介查询
翻页：.clst 上一页 / .clst 下一页 / .clst 跳页 3
搜索列表可直接回复序号看详情。''',
    'picks': '''【推荐 Picks】
.clst 随机 [1-10] / random    全库随机抽图；多个只显示概要
.clst 发现 / pools            六个挑图池总入口
.clst today                   今日 Mod，每人每天随机一图，当天固定
.clst 更新 / update           骰主限定：手动重建本地索引''',
    'pools': '''【挑图池 Pools】
.clst 发现 / pools            挑图池总入口（显示每个池子多少张）
.clst 新图|老图|热门|冷门|好图|小众图 [1-10]
      / new|old|hot|cold|good|bad   在对应池子里随机抽图
池子里张数不够时按实际数量给。''',
    'endless': '''【无尽挑战 Endless】
.clst 无尽 开始 / endless start [0-10]   开始挑战
.clst 无尽 状态 / endless status         查看分数、跳过与当前地图
.clst 无尽 详情 / endless detail         当前地图完整信息
.clst 无尽 帮助 / endless help           完整玩法与结算命令''',
    'manage': '''【群管理 Manage】
.clst status                  查看本群开关
.clst on / off                开启 / 关闭插件
.clst 更新 / update           骰主限定：手动重建本地索引
群主、群管或骰主可修改开关。''',
    'golden': '\n'.join(
        [
            '【金榜 Golden】',
            '查询 goldberries / cngist 双榜与在线玩家；图名支持「<图名> by <作者>」：',
            *(f'{" / ".join(commands)}  {label}' for label, commands in golden_help_commands),
            '难图榜请发：.clst 帮助 难图 / .clst help hist',
        ]
    ),
    'online': '\n'.join(
        [
            '【在线玩家 Online】',
            '以图片形式展示实时在线玩家与混合难度定档（优先 CN 定档，双榜不同时显示 oTx / cnTx / gbTx）：',
            *(f'{" / ".join(commands)}  {label}' for label, commands in online_help_commands),
            '金榜完整命令请发：.clst 帮助 金榜 / .clst help golden',
        ]
    ),
    'hist': '\n'.join(
        [
            '【难图 Hist (Hardlist)】',
            '查询 hardclears（Hisy）与 celemiao（CNHist）难图榜；图名支持中文与「<图名> by <作者>」：',
            *(f'{" / ".join(commands)}  {label}' for label, commands in hist_help_commands),
            '金榜请发：.clst 帮助 金榜 / .clst help golden',
        ]
    ),
}


def help_topic_text(topic: str) -> str:
    """纯文本回退：按分类给对应说明，拿不到就回首页。"""
    return help_topic_plain.get(topic, help_text)


endless_help_text = '''【Celeste Endless 帮助】
地图从 WEGFan 镜像抽取，每次抽图都会展示封面；中英文命令都能用。

【开始与查看 Start & Status】
.clst 无尽 开始 / endless start [0-10]   开始挑战，默认 1 次跳过
.clst 无尽 状态 / endless status         查看分数、跳过次数和当前地图
.clst 无尽 详情 / endless detail         查看当前地图完整 Mod 信息

【结算当前地图 Settle】
.clst 无尽 通关 / endless clear          分数 +1，并抽取下一图
.clst 无尽 全收集 / endless fc           分数 +1、跳过次数 +1，并抽取下一图
.clst 无尽 跳过 / endless skip           消耗 1 次跳过；次数不足则本局失败
.clst 无尽 坏图 / endless reroll         免费重抽，不计分也不消耗跳过

【挑战管理 Manage】
.clst 无尽 继续 / endless continue       抽图失败后重新请求下一图
.clst 无尽 撤销 / endless undo           撤销上一步操作
.clst 无尽 放弃 / endless giveup         立即失败并记录本局分数
.clst 无尽 结束 / endless end            主动结束、记录分数并清除进度
.clst 无尽 记录 / endless record         查看上次、最佳分数和记录局数'''


golden_no_map = '没有对应的图。'
golden_no_player = '没有对应的玩家。'
golden_unavailable = '金榜或难图榜数据暂不可用，请稍后再试。'
golden_stale = '数据稍旧。'
