# -*- encoding: utf-8 -*-
'''
LiarBar 插件自定义回复与帮助文档。
所有用户可见文本尽量集中在此文件。
注意：避免在可见文本里使用竖线 | ，否则可能触发 OlivaDice 的随机分割回复机制。
'''

import OlivOS
import OlivaDiceCore
import LiarBar


dictStrCustomDict = {}


dictStrCustom = {
    # 通用/错误
    'strLBErrNotInGroup': '该指令仅支持在群聊中使用。',
    'strLBErrRoomNotFound': '本群未开局，请先使用：.lb join 加入，然后 .lb start 开始。',
    'strLBErrAlreadyStarted': '游戏已开始，无法执行该操作。',
    'strLBErrNotStarted': '当前未在进行[LiarBar]对局。',
    'strLBErrNoPermission': '权限不足，无法执行该操作。',
    'strLBErrNotYourTurn': '现在不是你的回合。',
    'strLBErrNotInGame': '你没有参与本群的本局游戏。',
    'strLBErrRoomFull': '加入失败：人数已满（最多[{tMaxPlayers}]人）。',
    'strLBErrNeedMorePlayers': '开始失败：至少需要[{tMinPlayers}]人。',
    'strLBErrNeedFriendForPrivate': '无法私聊发牌：QQ 平台需要先加 bot 好友。',
    'strLBErrPlayInPrivate': '出牌请私聊 bot 发送：.lb play [牌]（每次最多 3 张；恶魔牌仅能单张）。',
    'strLBErrBadCards': '出牌失败：请输入合法牌（A/Q/K/恶魔）。',
    'strLBErrTooManyCards': '出牌失败：单次最多出[3]张牌。',
    'strLBErrDemonMustSingle': '出牌失败：恶魔牌仅能单张打出。',
    'strLBErrNoLastPlay': '没有上家出牌，因此你现在无法质疑。',
    'strLBErrCannotPlayOnlyDoubt': '其余玩家都已出完牌，你不能再出牌了，只能质疑上家。',

    # 房间/入场
    'strLBJoinSuccess': '玩家[{tName}]{tAt}加入游戏：<座位{tSeatId}>。',
    'strLBJoinFailAlreadyIn': '加入失败：玩家[{tName}]{tAt}已在本局中。',
    'strLBExitSuccess': '已退出：[<座位{tSeatId}>{tSeatName}]{tSeatAt}（{tSeatStatusText}）。',
    'strLBLeaveSuccess': '已离场：[<座位{tSeatId}>{tSeatName}]{tSeatAt}（{tSeatStatusText}）。',
    'strLBEndSuccess': '已强制结束本局游戏。',

    # 开始/发牌
    'strLBStartSuccess': '游戏开始！已洗牌并发牌。\n本轮真牌为：{tRealCardText}\n请[<座位{tTurnSeatId}>{tTurnName}]{tTurnAt}最先出牌。',
    'strLBDealNotice': '发牌已完成，手牌将通过私聊发送；未收到可用：[.lb list]\n{tAtAll}',

    # 私聊手牌
    'strLBPrivateCardsHeader': '来自群: [{tGroupId}]',
    'strLBPrivateCardsLine': '你的手牌: {tHandText}',
    'strLBPrivateCardsFooter': '请在群内进行操作。',

    # 局势面板
    'strLBStatusHeader': 'LiarBar 状态: {tStateText} / 本轮真牌: {tRealCardText}',
    'strLBStatusSeparator': '------------------------------',
    'strLBStatusSeatLine': '座位{tSeatId}: {tSeatName}{tSeatAt}（{tSeatStatusText}）{tSeatTurnMark} / 手牌数: {tHandCount} / 开枪次数: {tAttempts}',
    'strLBStatusTurnLine': '轮到[<座位{tTurnSeatId}>{tTurnName}]{tTurnAt}（{tTurnStatusText}）行动',
    'strLBStatusCmdHint': '指令: {tCmdHint}',
    'strLBStatusBoard': '{tHeader}\n{tSep}\n{tSeatLines}\n{tSep}\n{tTurnLine}\n{tSep}\n{tCmdLine}',

    # 回合提示
    'strLBTurnMark': ' -> 当前回合',
    'strLBStateIdle': '空闲',
    'strLBStateWaiting': '等待开局',
    'strLBStatePlaying': '游戏中',

    # 牌/状态文本
    'strLBCardA': 'A',
    'strLBCardQ': 'Q',
    'strLBCardK': 'K',
    'strLBCardDemon': '恶魔',

    'strLBSeatStatusActive': '在局',
    'strLBSeatStatusDead': '淘汰',
    'strLBSeatStatusLeft': '离场',
    'strLBSeatStatusExit': '退出',
    'strLBSeatStatusFinished': '已出完牌',

    # 出牌/质疑
    'strLBPlayBroadcast': '[<座位{tSeatId}>{tName}]{tAt}已完成出牌，共计{tCardCount}张。\n请[<座位{tNextSeatId}>{tNextName}]{tNextAt}选择出牌或质疑上家。\n群内输入：.lb doubt 质疑上家。',
    'strLBDoubtAnnounce': 'Liar!\n[<座位{tDoubterSeatId}>{tDoubterName}]{tDoubterAt}质疑了他的上家[<座位{tLastSeatId}>{tLastName}]{tLastAt}',
    'strLBDoubtReveal': '上家[<座位{tLastSeatId}>{tLastName}]{tLastAt}出的牌是{tLastCardsText}，真牌是{tRealCardText}',
    'strLBDoubtSuccess': '[<座位{tDoubterSeatId}>{tDoubterName}]{tDoubterAt}的质疑成功了！',
    'strLBDoubtFail': '[<座位{tDoubterSeatId}>{tDoubterName}]{tDoubterAt}的质疑失败了！',

    # 开枪结果
    'strLBShootBlank': '[<座位{tTargetSeatId}>{tTargetName}]{tTargetAt}开了一枪，是空弹。即将洗牌开启新的一轮。',
    'strLBShootReal': '[<座位{tTargetSeatId}>{tTargetName}]{tTargetAt}开了一枪，是实弹，[<座位{tTargetSeatId}>{tTargetName}]{tTargetAt}被淘汰了！即将洗牌开启新的一轮。',

    # 恶魔牌
    'strLBDemonPunishHeader': '[<座位{tDoubterSeatId}>{tDoubterName}]{tDoubterAt}质疑了恶魔牌！\n除上家[<座位{tLastSeatId}>{tLastName}]{tLastAt}外，其他所有玩家都要接受惩罚：自罚一枪。',
    'strLBDemonPunishEach': '[<座位{tTargetSeatId}>{tTargetName}]{tTargetAt}需要自罚一枪。',

    # 结局
    'strLBGameOverWinner': '本局结束：胜者[<座位{tWinSeatId}>{tWinName}]{tWinAt}！',
    'strLBGameOverNoWinner': '本局结束：无人获胜。',

    # 指令提示
    'strLBCmdHintWaiting': '.lb join / .lb exit / .lb start / .lb status',
    'strLBCmdHintPlaying': '.lb status / .lb hand / .lb doubt / （私聊）.lb play [牌] / .lb leave / .lb end',
}


dictStrConst = {}

dictGValue = {
    'gLBMinPlayers': 2,
    'gLBMaxPlayers': 6,
}


dictTValue = {
    'tAt': '',
    'tName': '玩家',
    'tSeatId': '1',
    'tSeatName': '玩家',
    'tSeatAt': '',
    'tSeatStatusText': '在局',
    'tSeatTurnMark': '',
    'tHandCount': '5',
    'tAttempts': '0',

    'tStateText': '等待开局',
    'tRealCardText': 'A',
    'tAtAll': '',

    'tGroupId': '0',
    'tHandText': 'A x 2 / Q x 1 / K x 2',

    'tTurnSeatId': '1',
    'tTurnName': '玩家',
    'tTurnStatusText': '在局',
    'tTurnAt': '',

    'tCmdHint': '',

    'tMinPlayers': '2',
    'tMaxPlayers': '6',

    'tCardCount': '2',
    'tNextSeatId': '2',
    'tNextName': '玩家',
    'tNextAt': '',

    'tDoubterAt': '',
    'tLastAt': '',
    'tDoubterSeatId': '1',
    'tDoubterName': '玩家',
    'tLastSeatId': '2',
    'tLastName': '玩家',
    'tLastCardsText': '[A, Q]',

    'tTargetAt': '',
    'tTargetSeatId': '1',
    'tTargetName': '玩家',

    'tWinSeatId': '1',
    'tWinName': '玩家',
    'tWinAt': '',

    'tNoWinnerText': '无人获胜',
}


dictStrCustomNote = {
    'strLBErrNotInGroup': '【LiarBar】错误\n该指令仅支持群聊',
    'strLBErrRoomNotFound': '【LiarBar】错误\n未开局/未找到房间',
    'strLBErrAlreadyStarted': '【LiarBar】错误\n游戏已开始',
    'strLBErrNotStarted': '【LiarBar】错误\n未在游戏中',
    'strLBErrNoPermission': '【LiarBar】错误\n权限不足',
    'strLBErrNotYourTurn': '【LiarBar】错误\n不是你的回合',
    'strLBErrNotInGame': '【LiarBar】错误\n你未参与本局',
    'strLBErrRoomFull': '【LiarBar】错误\n房间已满',
    'strLBErrNeedMorePlayers': '【LiarBar】错误\n人数不足',
    'strLBErrNeedFriendForPrivate': '【LiarBar】错误\nQQ 平台需加好友才能私聊发牌',
    'strLBErrPlayInPrivate': '【LiarBar】提示\n出牌需要私聊',
    'strLBErrBadCards': '【LiarBar】错误\n出牌输入非法',
    'strLBErrTooManyCards': '【LiarBar】错误\n单次最多出 3 张',
    'strLBErrDemonMustSingle': '【LiarBar】错误\n恶魔牌仅能单张',
    'strLBErrNoLastPlay': '【LiarBar】错误\n无上家出牌',
    'strLBErrCannotPlayOnlyDoubt': '【LiarBar】规则\n仅剩你未出完牌时只能质疑',

    'strLBJoinSuccess': '【LiarBar】入场\n加入成功',
    'strLBJoinFailAlreadyIn': '【LiarBar】入场\n重复加入',
    'strLBExitSuccess': '【LiarBar】入场\n开局前退出',
    'strLBLeaveSuccess': '【LiarBar】操作\n开局后离场',
    'strLBEndSuccess': '【LiarBar】管理\n结束并销毁数据',

    'strLBStartSuccess': '【LiarBar】开局\n开始提示',
    'strLBDealNotice': '【LiarBar】开局\n发牌提示',

    'strLBPrivateCardsHeader': '【LiarBar】私聊\n来自哪个群',
    'strLBPrivateCardsLine': '【LiarBar】私聊\n手牌内容行',
    'strLBPrivateCardsFooter': '【LiarBar】私聊\n尾部提示',

    'strLBStatusHeader': '【LiarBar】局势\n顶部信息',
    'strLBStatusSeparator': '【LiarBar】局势\n分隔线',
    'strLBStatusSeatLine': '【LiarBar】局势\n座位行',
    'strLBStatusTurnLine': '【LiarBar】局势\n轮到谁',
    'strLBStatusCmdHint': '【LiarBar】局势\n指令提示',
    'strLBStatusBoard': '【LiarBar】局势\n整体模板',

    'strLBTurnMark': '【LiarBar】显示\n当前回合标记',
    'strLBStateIdle': '【LiarBar】术语\n状态：空闲',
    'strLBStateWaiting': '【LiarBar】术语\n状态：等待开局',
    'strLBStatePlaying': '【LiarBar】术语\n状态：游戏中',

    'strLBCardA': '【LiarBar】术语\n牌：A',
    'strLBCardQ': '【LiarBar】术语\n牌：Q',
    'strLBCardK': '【LiarBar】术语\n牌：K',
    'strLBCardDemon': '【LiarBar】术语\n牌：恶魔',

    'strLBSeatStatusActive': '【LiarBar】术语\n玩家状态：在局',
    'strLBSeatStatusDead': '【LiarBar】术语\n玩家状态：淘汰',
    'strLBSeatStatusLeft': '【LiarBar】术语\n玩家状态：离场',
    'strLBSeatStatusExit': '【LiarBar】术语\n玩家状态：退出（开局前）',
    'strLBSeatStatusFinished': '【LiarBar】术语\n玩家状态：已出完牌',

    'strLBPlayBroadcast': '【LiarBar】出牌\n群内广播模板',
    'strLBDoubtAnnounce': '【LiarBar】质疑\n质疑宣告',
    'strLBDoubtReveal': '【LiarBar】质疑\n翻牌展示',
    'strLBDoubtSuccess': '【LiarBar】质疑\n质疑成功',
    'strLBDoubtFail': '【LiarBar】质疑\n质疑失败',

    'strLBShootBlank': '【LiarBar】惩罚\n空弹提示',
    'strLBShootReal': '【LiarBar】惩罚\n实弹淘汰提示',

    'strLBDemonPunishHeader': '【LiarBar】恶魔牌\n质疑后果头',
    'strLBDemonPunishEach': '【LiarBar】恶魔牌\n逐个惩罚提示',

    'strLBGameOverWinner': '【LiarBar】结局\n胜者公告',
    'strLBGameOverNoWinner': '【LiarBar】结局\n无人获胜（0存活）',

    'strLBCmdHintWaiting': '【LiarBar】指令\n等待开局阶段提示',
    'strLBCmdHintPlaying': '【LiarBar】指令\n游戏中阶段提示',
}


dictReplyFields = {
    # 通用/错误
    'strLBErrNotInGroup': {
        'note': '【.lb】私聊使用群聊指令时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrRoomNotFound': {
        'note': '【.lb】本群未开局时的预留提示',
        'fields': {},
        'capabilities': [],
    },
    'strLBErrAlreadyStarted': {
        'note': '【.lb join / .lb start】对局已开始时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNotStarted': {
        'note': '【.lb hand / .lb doubt / .lb play】未开局时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNoPermission': {
        'note': '【.lb end】权限不足时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNotYourTurn': {
        'note': '【.lb doubt / .lb play】轮次不符时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNotInGame': {
        'note': '【.lb】未参与本局游戏时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrRoomFull': {
        'note': '【.lb join】房间人数已满时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tMaxPlayers': {'label': '最大人数', 'description': '本局允许加入的玩家人数上限'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNeedMorePlayers': {
        'note': '【.lb start】人数不足无法开局时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tMinPlayers': {'label': '最少人数', 'description': '开始对局所需的最少玩家人数'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNeedFriendForPrivate': {
        'note': '【.lb join】QQ 平台未加好友无法私聊发牌的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrPlayInPrivate': {
        'note': '【.lb play】未在私聊或未绑定群聊时出牌的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrBadCards': {
        'note': '【.lb play】牌面输入非法或手中无对应牌时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrTooManyCards': {
        'note': '【.lb play】单次出牌为空或超过 3 张时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrDemonMustSingle': {
        'note': '【.lb play】恶魔牌与其他牌同出时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrNoLastPlay': {
        'note': '【.lb doubt】没有上家出牌记录时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBErrCannotPlayOnlyDoubt': {
        'note': '【.lb play】其余玩家均已出完牌时仅可质疑的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 房间/入场
    'strLBJoinSuccess': {
        'note': '【.lb join】玩家加入房间成功时的回复',
        'fields': {
            'tName': {'label': '玩家名称', 'description': '加入房间的玩家名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tAt': {'label': '玩家提及', 'description': '艾特加入玩家的 CQ 码文本'},
            'tSeatId': {'label': '座位号', 'description': '分配给该玩家的座位编号'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBJoinFailAlreadyIn': {
        'note': '【.lb join】玩家重复加入房间时的提示',
        'fields': {
            'tName': {'label': '玩家名称', 'description': '已在对局中的玩家名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tAt': {'label': '玩家提及', 'description': '艾特重复加入玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBExitSuccess': {
        'note': '【.lb leave】开局前退出房间成功时的回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tSeatId': {'label': '座位号', 'description': '退出玩家的座位编号'},
            'tSeatName': {'label': '玩家名称', 'description': '退出房间的玩家昵称'},
            'tSeatAt': {'label': '玩家提及', 'description': '艾特退出玩家的 CQ 码文本'},
            'tSeatStatusText': {'label': '座位状态', 'description': '开局前退出状态文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBLeaveSuccess': {
        'note': '【.lb leave】开局后主动离场成功时的回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tSeatId': {'label': '座位号', 'description': '离场玩家的座位编号'},
            'tSeatName': {'label': '玩家名称', 'description': '离场玩家的昵称'},
            'tSeatAt': {'label': '玩家提及', 'description': '艾特离场玩家的 CQ 码文本'},
            'tSeatStatusText': {'label': '座位状态', 'description': '开局后离场状态文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBEndSuccess': {
        'note': '【.lb end / .lb leave】强制结束或人数不足结束本局时的回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 开始/发牌
    'strLBStartSuccess': {
        'note': '【.lb start / .lb doubt】开局或新一轮开始时的公告',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tRealCardText': {'label': '本轮真牌', 'description': '本轮抽取的目标真牌名称'},
            'tTurnSeatId': {'label': '先手座位号', 'description': '本轮最先出牌的座位编号'},
            'tTurnName': {'label': '先手玩家', 'description': '本轮最先出牌的玩家昵称'},
            'tTurnAt': {'label': '先手提及', 'description': '艾特先手玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBDealNotice': {
        'note': '【.lb start / .lb doubt】发牌完成时的群内提醒',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tAtAll': {'label': '全员提及', 'description': '拼接后的所有相关玩家艾特文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 私聊手牌
    'strLBPrivateCardsHeader': {
        'note': '【.lb start / .lb hand / .lb doubt】私聊手牌消息头部行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tGroupId': {'label': '来源群号', 'description': '当前对局所在的群号'},
        },
        'capabilities': ['core_format'],
    },
    'strLBPrivateCardsLine': {
        'note': '【.lb start / .lb hand / .lb play】私聊手牌内容行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tHandText': {'label': '手牌内容', 'description': '按牌面统计后的玩家手牌文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBPrivateCardsFooter': {
        'note': '【.lb start / .lb hand / .lb doubt】私聊手牌消息尾部提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format'],
    },

    # 局势面板
    'strLBStatusHeader': {
        'note': '【.lb status / .lb list】局势面板顶部状态行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tStateText': {'label': '房间状态', 'description': '当前房间所处阶段文本'},
            'tRealCardText': {'label': '本轮真牌', 'description': '本轮目标真牌文本；未开局时为空'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStatusSeparator': {
        'note': '【.lb status / .lb list】局势面板分隔线文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBStatusSeatLine': {
        'note': '【.lb status / .lb list】局势面板单个座位行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tSeatId': {'label': '座位号', 'description': '该玩家的座位编号'},
            'tSeatName': {'label': '玩家名称', 'description': '该座位玩家的昵称'},
            'tSeatAt': {'label': '玩家提及', 'description': '艾特该座位玩家的 CQ 码文本'},
            'tSeatStatusText': {'label': '座位状态', 'description': '该座位当前的对局状态文本'},
            'tSeatTurnMark': {'label': '回合标记', 'description': '当前行动座位的回合高亮标记'},
            'tHandCount': {'label': '手牌数', 'description': '该玩家当前剩余的手牌张数'},
            'tAttempts': {'label': '开枪次数', 'description': '该玩家累计已开枪的次数'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStatusTurnLine': {
        'note': '【.lb status / .lb list】局势面板当前回合提示行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tTurnSeatId': {'label': '行动座位号', 'description': '当前轮到行动的座位编号'},
            'tTurnName': {'label': '行动玩家', 'description': '当前轮到行动的玩家昵称'},
            'tTurnStatusText': {'label': '行动者状态', 'description': '当前行动玩家的座位状态文本'},
            'tTurnAt': {'label': '行动者提及', 'description': '艾特当前行动玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStatusCmdHint': {
        'note': '【.lb status / .lb list】局势面板底部指令提示行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tCmdHint': {'label': '指令提示', 'description': '当前阶段可用的快捷指令文本'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStatusBoard': {
        'note': '【.lb status / .lb list】局势面板整体模板',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tHeader': {'label': '面板顶部', 'description': '拼装后的顶部状态与真牌行'},
            'tSep': {'label': '分隔线', 'description': '面板各区块之间的分隔线文本'},
            'tSeatLines': {'label': '座位列表', 'description': '换行拼接后的全部座位状态行'},
            'tTurnLine': {'label': '回合提示', 'description': '当前行动座位提示行；未开局时为空'},
            'tCmdLine': {'label': '指令提示行', 'description': '拼装后的底部可用指令提示行'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 回合提示
    'strLBTurnMark': {
        'note': '【.lb status / .lb list】当前行动座位的回合标记片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStateIdle': {
        'note': '【.lb status / .lb list】房间空闲状态的显示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStateWaiting': {
        'note': '【.lb status / .lb list】房间等待开局状态的显示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format'],
    },
    'strLBStatePlaying': {
        'note': '【.lb status / .lb list】房间进行中状态的显示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format'],
    },

    # 牌/状态文本
    'strLBCardA': {
        'note': '【LiarBar】真牌 A 的名称文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBCardQ': {
        'note': '【LiarBar】真牌 Q 的名称文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBCardK': {
        'note': '【LiarBar】真牌 K 的名称文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBCardDemon': {
        'note': '【LiarBar】恶魔牌的预留名称文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBSeatStatusActive': {
        'note': '【.lb status / .lb list】玩家在局状态文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBSeatStatusDead': {
        'note': '【.lb status / .lb list】玩家淘汰状态文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBSeatStatusLeft': {
        'note': '【.lb leave / .lb status】玩家离场状态文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBSeatStatusExit': {
        'note': '【.lb leave】开局前退出状态显示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format'],
    },
    'strLBSeatStatusFinished': {
        'note': '【.lb status / .lb list】玩家已出完牌状态文本',
        'fields': {},
        'capabilities': [],
    },

    # 出牌/质疑
    'strLBPlayBroadcast': {
        'note': '【.lb play】玩家出牌后的群内广播',
        'fields': {
            'tName': {'label': '出牌玩家', 'description': '本次出牌的玩家昵称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tSeatId': {'label': '出牌座位号', 'description': '本次出牌玩家的座位编号'},
            'tAt': {'label': '出牌者提及', 'description': '艾特出牌玩家的 CQ 码文本'},
            'tCardCount': {'label': '出牌张数', 'description': '本次打出的手牌数量'},
            'tNextSeatId': {'label': '下家座位号', 'description': '轮到下一位行动的座位编号'},
            'tNextName': {'label': '下家名称', 'description': '下一位行动玩家的昵称'},
            'tNextAt': {'label': '下家提及', 'description': '艾特下一位行动玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBDoubtAnnounce': {
        'note': '【.lb doubt】发起质疑时的宣告回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tDoubterSeatId': {'label': '质疑者座位号', 'description': '发起质疑玩家的座位编号'},
            'tDoubterName': {'label': '质疑者名称', 'description': '发起质疑玩家的昵称'},
            'tDoubterAt': {'label': '质疑者提及', 'description': '艾特质疑玩家的 CQ 码文本'},
            'tLastSeatId': {'label': '上家座位号', 'description': '被质疑上家的座位编号'},
            'tLastName': {'label': '上家名称', 'description': '被质疑上家玩家的昵称'},
            'tLastAt': {'label': '上家提及', 'description': '艾特被质疑上家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBDoubtReveal': {
        'note': '【.lb doubt】质疑后揭晓上家出牌与真牌的回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tLastCardsText': {'label': '上家出牌', 'description': '上家打出的牌面列表文本'},
            'tRealCardText': {'label': '本轮真牌', 'description': '本轮目标真牌名称'},
            'tLastSeatId': {'label': '上家座位号', 'description': '上家玩家的座位编号'},
            'tLastName': {'label': '上家名称', 'description': '上家玩家的昵称'},
            'tLastAt': {'label': '上家提及', 'description': '艾特上家玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBDoubtSuccess': {
        'note': '【.lb doubt】质疑成功时的判定回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tDoubterAt': {'label': '质疑者提及', 'description': '艾特质疑玩家的 CQ 码文本'},
            'tDoubterSeatId': {'label': '质疑者座位号', 'description': '质疑玩家的座位编号'},
            'tDoubterName': {'label': '质疑者名称', 'description': '质疑玩家的昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBDoubtFail': {
        'note': '【.lb doubt】质疑失败时的判定回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tDoubterAt': {'label': '质疑者提及', 'description': '艾特质疑玩家的 CQ 码文本'},
            'tDoubterSeatId': {'label': '质疑者座位号', 'description': '质疑玩家的座位编号'},
            'tDoubterName': {'label': '质疑者名称', 'description': '质疑玩家的昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 开枪结果
    'strLBShootBlank': {
        'note': '【.lb doubt】受罚开枪为空弹存活时的回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tTargetAt': {'label': '受罚者提及', 'description': '艾特受罚玩家的 CQ 码文本'},
            'tTargetSeatId': {'label': '受罚座位号', 'description': '受罚玩家的座位编号'},
            'tTargetName': {'label': '受罚者名称', 'description': '受罚玩家的昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBShootReal': {
        'note': '【.lb doubt】受罚开枪为实弹淘汰时的回复',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tTargetAt': {'label': '受罚者提及', 'description': '艾特受罚玩家的 CQ 码文本'},
            'tTargetSeatId': {'label': '受罚座位号', 'description': '受罚玩家的座位编号'},
            'tTargetName': {'label': '受罚者名称', 'description': '受罚玩家的昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 恶魔牌
    'strLBDemonPunishHeader': {
        'note': '【.lb doubt】质疑恶魔牌触发群体惩罚时的头部宣告',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tDoubterAt': {'label': '质疑者提及', 'description': '艾特质疑玩家的 CQ 码文本'},
            'tDoubterSeatId': {'label': '质疑者座位号', 'description': '质疑玩家的座位编号'},
            'tDoubterName': {'label': '质疑者名称', 'description': '质疑玩家的昵称'},
            'tLastSeatId': {'label': '恶魔牌座位号', 'description': '打出恶魔牌上家的座位编号'},
            'tLastName': {'label': '恶魔牌玩家', 'description': '打出恶魔牌上家的昵称'},
            'tLastAt': {'label': '恶魔牌提及', 'description': '艾特打出恶魔牌玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBDemonPunishEach': {
        'note': '【.lb doubt】恶魔牌群体惩罚中逐人受罚提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tTargetAt': {'label': '受罚者提及', 'description': '艾特受罚玩家的 CQ 码文本'},
            'tTargetSeatId': {'label': '受罚座位号', 'description': '受罚玩家的座位编号'},
            'tTargetName': {'label': '受罚者名称', 'description': '受罚玩家的昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 结局
    'strLBGameOverWinner': {
        'note': '【.lb doubt】仅剩一名存活玩家时的获胜公告',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
            'tWinSeatId': {'label': '胜者座位号', 'description': '最终获胜玩家的座位编号'},
            'tWinName': {'label': '胜者名称', 'description': '最终获胜玩家的昵称'},
            'tWinAt': {'label': '胜者提及', 'description': '艾特获胜玩家的 CQ 码文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strLBGameOverNoWinner': {
        'note': '【.lb doubt】全部玩家淘汰无人获胜时的公告',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '当前上下文的用户名称；通常是发送者。'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },

    # 指令提示
    'strLBCmdHintWaiting': {
        'note': '【.lb status / .lb list】等待开局阶段的指令提示文本',
        'fields': {},
        'capabilities': [],
    },
    'strLBCmdHintPlaying': {
        'note': '【.lb status / .lb list】对局进行中阶段的指令提示文本',
        'fields': {},
        'capabilities': [],
    },
}


dictHelpDocTemp = {
    'liarbar': '''【LiarBar 骗子酒馆】
【入场/开局】
.lb join           加入本群游戏（2-6人）
.lb leave          个人离场（开局前=退出房间；开局后=离场）
.lb start          开始游戏（至少2人）
.lb list           查看当前玩家/座位（未开局也可用）
.lb status         查看局势

【手牌/出牌】
.lb show           群聊触发，bot 私聊返回你的手牌（QQ 平台需加好友）
（私聊）.lb play [牌]  出牌（每次最多 3 张；例如：AAK 或 A Q K；恶魔牌仅能单张）

【质疑】
.lb doubt          质疑上家（仅轮到你时）

【结束】
.lb end            强制结束/解散（权限：管理员/群主/骰主）

规则：使用 .help liarbar_rule 查看。''',

    'liarbar_rule': '''【LiarBar 规则】
【牌与发牌】
- 每轮会随机一个“真牌”（A/Q/K）。
- 每名玩家获得 5 张手牌（牌面只会出现 A/Q/K/恶魔）。
- 牌堆里存在 Joker：发到手里会直接变成本轮真牌（等同真牌）。

【回合与出牌】
- 游戏开始后会随机一个玩家先手。
- 轮到你时：私聊 bot 使用 .lb play [牌] 出牌（每次 1-3 张）。
- 恶魔牌只能单张打出。
- 若其余玩家都已出完牌，仅剩你还有手牌：你不能再出牌，只能在群里质疑上家。

【质疑】
- 质疑只能针对“上家刚出的牌”，且仅在轮到你时才能质疑。
- 若上家出的牌中存在非真牌：质疑成功，上家受罚。
- 若上家出的牌全为真牌：质疑失败，质疑者受罚。

【受罚】
- 受罚者会自罚一枪：空弹则存活；实弹则淘汰。

【恶魔牌】
- 恶魔牌在任何时候都视为真牌。
- 若下家质疑了恶魔牌：除出牌者外，其他所有玩家都要自罚一枪（包括已出完牌者）。

指令入口：使用 .help liarbar 查看。''',

    '骗子纸牌': '&liarbar',
    '骗子酒馆': '&liarbar',
    '骗子纸牌规则': '&liarbar_rule',
    '骗子酒馆规则': '&liarbar_rule',
    'liarbar规则': '&liarbar_rule',
    'lb规则': '&liarbar_rule',
    'lairbar_rule': '&liarbar_rule',
    'lairbar规则': '&liarbar_rule',
    'lairbar': '&liarbar',
    'lb': '&liarbar',
}
