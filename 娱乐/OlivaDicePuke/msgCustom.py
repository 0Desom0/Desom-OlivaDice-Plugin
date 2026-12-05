# -*- encoding: utf-8 -*-
'''
@File      :   msgCustom.py
@Author    :   Desom-fu
@Contact   :   Desom233@outlook.com
@License   :   AGPL
@Copyright :   (C) 2020-2021, OlivOS-Team
@Desc      :   None
'''

import OlivOS
import OlivaDiceCore
import OlivaDicePuke

dictStrCustomDict = {}

# 扑克牌功能回复文本
dictStrCustom = {
    'strPukeDraw': '[{tName}]抽出了 {tDrawCount} 张牌，获得了: \n{tDrawnCards}。',
    'strPukeDrawError': '抽牌失败！你想抽的牌({tDrawCount}张)比牌堆里剩下的({tDeckCount}张)还多。',
    'strPukeDeckEmpty': '你的牌堆已经空了，请使用 .puke reset 重置。',
    'strPukeInvalidNumber': '请输入一个有效的抽牌数量，例如: .puke 5',
    'strPukeReset': '[{tName}]的牌堆、随机池和手牌已经重置，现在是全新的54张牌了。',
    'strPukeShowSuit': '[{tName}]的持有手牌如下:\n{tHandCards}',
    'strPukeShowEmpty': '无',
    'strPukeDeckHeader': '[{tName}]的剩余牌堆详情如下({tDeckCount}张):',
    'strPukeDeckSuit': '\n{tSuit}：{tCards}',
    'strPukeDrawSpecific': '[{tName}]尝试抽取指定牌: {tCardsToDraw}\n结果: {tDrawnCards} 已放入手牌。\n剩余牌堆: {tDeckCount}张。',
    'strPukeDrawSpecificNotFound': '指定的牌 {tCardsToDraw} 不在牌堆中。',
    'strPukeDrawSpecificPartial': '[{tName}]尝试抽取指定牌: {tCardsToDraw}\n成功抽取并放入手牌: {tDrawnCards}\n未找到的牌: {tNotFoundCards}\n剩余牌堆: {tDeckCount}张。',
    'strPukeInvalidCard': '无效的牌名: {tInvalidCard}。可用花色: 黑桃、红心(红桃)、梅花(草花)、方片；大小王。',
    'strPukeAddCard': '[{tName}]将牌 {tAddedCards} 放入了手牌。\n剩余牌堆: {tDeckCount}张。',
    'strPukeAddCardNotFound': '指定的牌 {tCardsToAdd} 不在牌堆中，无法添加到手牌。',
    'strPukeAddCardPartial': '[{tName}]成功添加 {tAddedCards} 到手牌，但未找到 {tNotFoundCards}。\n剩余牌堆: {tDeckCount}张。',
    'strPukeAddCardDuplicate': '牌 {tDuplicateCards} 已经在随机池中，无法重复添加。',
    'strPukeEnd': '[{tName}]结束了本轮抽牌，随机池已清空，手牌已重新加入牌堆。',
    'strPukeClr': '[{tName}]的随机池和手牌已清空。',
    'strPukeRandomPoolHeader': '[{tName}]的随机池中的牌:',
    'strPukeRandomPoolEmpty': '随机池为空',
    'strPukeCheck': '[{tName}]的牌况如下：\n手牌: {tHandCards}\n随机池: {tRandomPool}',
    'strPukeChangeSuccess': '[{tName}]已将手牌 {tHandCard} 与牌库 {tDeckCard} 交换。',
    'strPukeChangeNotInHand': '你的手牌中没有 {tHandCard}，无法交换。',
    'strPukeChangeNotInDeck': '牌库中没有 {tDeckCard}，无法交换。',
    'strPukeRemoveCard': '[{tName}]已将 {tRemovedCards} 放回牌堆。剩余牌堆: {tDeckCount}张。',
    'strPukeRemoveCardNotInHand': '你手牌中没有这些牌: {tCardsToRemove}，无法移除。剩余牌堆: {tDeckCount}张。',
    'strPukeRemoveCardPartial': '成功移除: {tRemovedCards}，但未找到: {tNotInHand}。剩余牌堆: {tDeckCount}张。',
    'strPukeAddCardNeedSpecify': '请指定要添加的牌名，例如: .puke add 红心5',
    'strPukeRemoveCardNeedSpecify': '请指定要移除的牌名，例如: .puke rm 红心5',
    'strPukeChangeNeedSpecify': '请指定要交换的两张牌，例如: .puke change 红心5 黑桃A',
}

dictStrConst = {
}

dictGValue = {
}

# GUI备注（如有）
dictStrCustomNote = {
    'strPukeDraw': '【.puke】指令\n抽牌结果',
    'strPukeDrawError': '【.puke】指令\n抽牌数量错误',
    'strPukeDeckEmpty': '【.puke】指令\n牌堆为空',
    'strPukeInvalidNumber': '【.puke】指令\n无效数字',
    'strPukeReset': '【.puke reset】指令\n重置成功',
    'strPukeShowSuit': '【.puke hand】指令\n手牌展示',
    'strPukeShowEmpty': '【.puke hand】指令\n手牌为空',
    'strPukeDeckHeader': '【.puke deck】指令\n牌堆详情',
    'strPukeDeckSuit': '【.puke deck】指令\n牌堆花色分组',
    'strPukeDrawSpecific': '【.puke】指令\n指定抽牌成功',
    'strPukeDrawSpecificNotFound': '【.puke】指令\n指定抽牌未找到',
    'strPukeDrawSpecificPartial': '【.puke】指令\n部分指定抽牌成功',
    'strPukeInvalidCard': '【.puke】指令\n无效牌名',
    'strPukeAddCard': '【.puke add】指令\n添加牌到手牌',
    'strPukeAddCardNotFound': '【.puke add】指令\n添加牌未找到',
    'strPukeAddCardPartial': '【.puke add】指令\n部分添加牌成功',
    'strPukeAddCardDuplicate': '【.puke add】指令\n添加重复牌',
    'strPukeEnd': '【.puke end】指令\n结束本轮抽牌',
    'strPukeClr': '【.puke clr】指令\n清空随机池和手牌',
    'strPukeRandomPoolHeader': '【.puke pool】指令\n随机池展示',
    'strPukeRandomPoolEmpty': '【.puke pool】指令\n随机池为空',
    'strPukeCheck': '【.puke ck】指令\n查看手牌和随机池',
    'strPukeChangeSuccess': '【.puke change】指令\n手牌与牌库交换成功',
    'strPukeChangeNotInHand': '【.puke change】指令\n手牌中没有指定牌',
    'strPukeChangeNotInDeck': '【.puke change】指令\n牌库中没有指定牌',
    'strPukeRemoveCard': '【.puke rm】指令\n移除手牌到牌堆',
    'strPukeRemoveCardNotInHand': '【.puke rm】指令\n手牌中没有指定牌',
    'strPukeRemoveCardPartial': '【.puke rm】指令\n部分移除成功',
    'strPukeAddCardNeedSpecify': '【.puke add】指令\n未指定添加牌名',
    'strPukeRemoveCardNeedSpecify': '【.puke rm】指令\n未指定移除牌名',
    'strPukeChangeNeedSpecify': '【.puke change】指令\n未指定两张牌',
}

dictReplyFields = {
    'strPukeDraw': {
        'note': '【.puke】随机抽牌成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDrawCount': {
                'label': '抽牌数量',
                'description': '本次尝试抽取的扑克牌张数',
            },
            'tDrawnCards': {
                'label': '抽到的牌',
                'description': '本次成功抽出的扑克牌列表',
            },
            'tRandomPool': {
                'label': '随机池牌面',
                'description': '当前随机池中的扑克牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeDrawError': {
        'note': '【.puke】抽牌数量超过剩余牌堆张数时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDrawCount': {
                'label': '抽牌数量',
                'description': '本次尝试抽取的扑克牌张数',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '当前个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeDeckEmpty': {
        'note': '【.puke】个人牌堆已空时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeInvalidNumber': {
        'note': '【.puke】抽牌数量超出 1 至 54 范围时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeReset': {
        'note': '【.puke reset】重置牌堆、随机池与手牌后的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeShowSuit': {
        'note': '【.puke hand】展示当前持有手牌时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tHandCards': {
                'label': '手牌列表',
                'description': '当前持有的全部手牌列表',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeShowEmpty': {
        'note': '【.puke hand / deck】手牌或花色分组为空时的显示文本',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeDeckHeader': {
        'note': '【.puke deck】查看剩余牌堆详情时的标题片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '当前个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format'],
    },
    'strPukeDeckSuit': {
        'note': '【.puke deck】剩余牌堆按花色展示的单项片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '当前个人牌堆中剩余的牌数',
            },
            'tSuit': {
                'label': '花色名称',
                'description': '当前分组对应的扑克花色名称',
            },
            'tCards': {
                'label': '花色牌面',
                'description': '该花色下剩余的牌面列表或空提示',
            },
        },
        'capabilities': ['core_format'],
    },
    'strPukeDrawSpecific': {
        'note': '【.puke <牌名>】指定抽牌全部成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tCardsToDraw': {
                'label': '目标牌名',
                'description': '本次指定抽取的扑克牌列表',
            },
            'tDrawnCards': {
                'label': '抽到的牌',
                'description': '本次成功抽出的扑克牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeDrawSpecificNotFound': {
        'note': '【.puke <牌名>】指定抽牌均不在牌堆中时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tCardsToDraw': {
                'label': '目标牌名',
                'description': '本次指定抽取的扑克牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '当前个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeDrawSpecificPartial': {
        'note': '【.puke <牌名>】指定抽牌仅部分成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tCardsToDraw': {
                'label': '目标牌名',
                'description': '本次指定抽取的扑克牌列表',
            },
            'tDrawnCards': {
                'label': '抽到的牌',
                'description': '本次成功抽出的扑克牌列表',
            },
            'tNotFoundCards': {
                'label': '未找到的牌',
                'description': '当前牌堆中缺失的目标牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeInvalidCard': {
        'note': '【.puke】输入的牌名无效时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tInvalidCard': {
                'label': '无效牌名',
                'description': '格式错误的扑克牌名称列表',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeAddCard': {
        'note': '【.puke add】添加指定牌到手牌全部成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tAddedCards': {
                'label': '已添加手牌',
                'description': '本次成功加入手牌的扑克牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeAddCardNotFound': {
        'note': '【.puke add】待添加的牌均不在牌堆中时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tCardsToAdd': {
                'label': '目标牌名',
                'description': '牌堆中缺失的待添加牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '当前个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeAddCardPartial': {
        'note': '【.puke add】添加指定牌仅部分成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tAddedCards': {
                'label': '已添加手牌',
                'description': '本次成功加入手牌的扑克牌列表',
            },
            'tNotFoundCards': {
                'label': '未找到的牌',
                'description': '当前牌堆中缺失的目标牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeAddCardDuplicate': {
        'note': '【.puke add】添加重复牌时的保留提示',
        'fields': {},
        'capabilities': [],
    },
    'strPukeEnd': {
        'note': '【.puke end】结束本轮抽牌并将手牌放回牌堆时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeClr': {
        'note': '【.puke clr】清空随机池与手牌时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeRandomPoolHeader': {
        'note': '【.puke pool】展示随机池牌面时的标题片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format'],
    },
    'strPukeRandomPoolEmpty': {
        'note': '【.puke pool】随机池为空时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeCheck': {
        'note': '【.puke ck】同时查看手牌与随机池时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tHandCards': {
                'label': '手牌列表',
                'description': '当前持有的全部手牌列表',
            },
            'tRandomPool': {
                'label': '随机池牌面',
                'description': '当前随机池中的扑克牌列表',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeChangeSuccess': {
        'note': '【.puke change】手牌与牌库交换成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tHandCard': {
                'label': '手牌名称',
                'description': '参与交换的指定手牌名称',
            },
            'tDeckCard': {
                'label': '牌库牌名',
                'description': '参与交换的指定牌库牌名称',
            },
        },
        'capabilities': ['message_output'],
    },
    'strPukeChangeNotInHand': {
        'note': '【.puke change】指定手牌缺失时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tHandCard': {
                'label': '手牌名称',
                'description': '参与交换的指定手牌名称',
            },
            'tDeckCard': {
                'label': '牌库牌名',
                'description': '参与交换的指定牌库牌名称',
            },
        },
        'capabilities': ['message_output'],
    },
    'strPukeChangeNotInDeck': {
        'note': '【.puke change】指定牌库牌缺失时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tHandCard': {
                'label': '手牌名称',
                'description': '参与交换的指定手牌名称',
            },
            'tDeckCard': {
                'label': '牌库牌名',
                'description': '参与交换的指定牌库牌名称',
            },
        },
        'capabilities': ['message_output'],
    },
    'strPukeRemoveCard': {
        'note': '【.puke rm】移除手牌放回牌堆全部成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRemovedCards': {
                'label': '已放回牌名',
                'description': '本次从手牌放回牌堆的牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeRemoveCardNotInHand': {
        'note': '【.puke rm】待移除牌均不在手牌中时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tCardsToRemove': {
                'label': '未持有牌名',
                'description': '手牌中缺失的待移除牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '当前个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeRemoveCardPartial': {
        'note': '【.puke rm】移除手牌仅部分成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRemovedCards': {
                'label': '已放回牌名',
                'description': '本次从手牌放回牌堆的牌列表',
            },
            'tNotInHand': {
                'label': '未持有牌名',
                'description': '手牌中未找到的待移除牌列表',
            },
            'tDeckCount': {
                'label': '剩余牌堆张数',
                'description': '操作后个人牌堆中剩余的牌数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeAddCardNeedSpecify': {
        'note': '【.puke add】未填写待添加牌名时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeRemoveCardNeedSpecify': {
        'note': '【.puke rm】未填写待移除牌名时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strPukeChangeNeedSpecify': {
        'note': '【.puke change】未提供两张牌名时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
}

dictTValue = {}

# 帮助文档
dictHelpDocTemp = {
    'puke': '''【扑克牌】
.puke (数字) - 从你的个人牌堆中抽取指定数量的牌(默认为5)放入随机池。
.puke (牌名) - 抽取指定的牌(如: .puke 红心5 梅花3 小王 大王 黑桃K)放入手牌。
.puke show - 展示你当前持有的全部手牌(分类显示)。
.puke ck - 同时查看手牌和随机池中的牌。
.puke deck - 查看当前牌堆中剩余的牌。
.puke pool - 查看随机池中的牌。
.puke add (牌名) - 将指定牌放入手牌(如: .puke add 红心5)。
.puke rm (牌名) - 将指定的手牌放回牌堆(如: .puke rm 红心5)。
.puke clr - 清空随机池和手牌。
.puke end - 结束本轮抽牌，清空随机池并将手牌重新加入牌堆。
.puke reset - 重置你的个人牌堆和手牌。'''
}