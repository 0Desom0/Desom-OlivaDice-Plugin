# -*- encoding: utf-8 -*-
'''
这里写你的自定义回复
'''

import OlivOS
import OlivaDiceCore
import FroniaSign

dictStrCustomDict = {}

dictStrCustom = {
    'strSignResult': '【签到】\n{tSignText}\n[{tUserName}]获得了灵币{tCoinDelta}个！\n当前灵币：{tCoinTotal}\n今日人品：{tJrrpResult}',
    'strSignAlready': '【签到】\n哎呀，[{tUserName}]今天已经签到过了呢！是这时候签到的：{tLastSignTime}\n当前灵币：{tCoinTotal}\n今日人品：{tJrrpResult}',
    'strCoinInfo': '【灵币】\n当前灵币：{tCoinTotal}',
    'strCoinRankGroup': '【本群灵币排行】\n{tRankList}\n\n小芙查到了[{tUserName}]的排名：{tSelfRank} / {tRankTotal}（{tCoinTotal}）',
    'strCoinRankGlobal': '【灵币总榜】\n{tRankList}\n\n小芙查到了[{tUserName}]的排名：{tSelfRank} / {tRankTotal}（{tCoinTotal}）',
    'strQdBindOk': '【绑定】\nQQ {tQdTargetQq} 已经并进你的账号啦~\n本次转入灵币：{tQdDelta}\n当前灵币：{tCoinTotal}',
    'strQdBindDup': '【绑定】\nQQ {tQdTargetQq} 已经被绑定过了哦，不能重复绑定~',
    'strQdBindSelf': '【绑定】\n不能把自己绑给自己啦，小芙可不吃这套~',
    'strQdBindOwner': '【绑定】\nQQ {tQdTargetQq} 名下还挂着别的绑定呢，先让它解绑再说~',
    'strQdUnbindOk': '【解绑】\n已解除 QQ {tQdTargetQq} 的绑定\n退回灵币：{tQdRefund}\n它从现在开始独立记账~',
    'strQdUnbindNone': '【解绑】\nQQ {tQdTargetQq} 没有绑定记录哦，是不是记错了？',
    'strQdUnbindDeny': '【解绑】\n这条绑定不是你建的，解不掉呢~',
    'strQdUsage': '【绑定】\n用法：\n.qdbind <QQ号> 把该 QQ 号的灵币并入你的账号\n.qdunbind <QQ号> 解除绑定',
}

dictStrConst = {
}

dictGValue = {
}

dictTValue = {
    'tSignText': '',
    'tCoinDelta': '0',
    'tCoinTotal': '0',
    'tJrrpResult': '0',
    'tLastSignTime': '',
    'tRankList': '',
    'tSelfRank': '-',
    'tRankTotal': '0',
    'tQdTargetQq': '',
    'tQdDelta': '0',
    'tQdRefund': '0'
}

dictStrCustomNote = {
    'strSignResult': '【签到】命令\n签到获得灵币与今日人品',
    'strSignAlready': '【签到】命令\n重复签到提示',
    'strCoinInfo': '【灵币】命令\n查询自己的灵币数量',
    'strCoinRankGroup': '【灵币排行】命令\n查看本群灵币排行',
    'strCoinRankGlobal': '【灵币总榜】命令\n查看全局灵币排行',
    'strQdBindOk': '【绑定】命令\n绑定成功，数据已并入',
    'strQdBindDup': '【绑定】命令\n该 QQ 号已被绑定过',
    'strQdBindSelf': '【绑定】命令\n不能绑定自己',
    'strQdBindOwner': '【绑定】命令\n目标账号名下还有绑定',
    'strQdUnbindOk': '【解绑】命令\n解除绑定成功，退回当初并入的灵币',
    'strQdUnbindNone': '【解绑】命令\n该 QQ 号没有绑定记录',
    'strQdUnbindDeny': '【解绑】命令\n无权解除他人的绑定',
    'strQdUsage': '【绑定】命令\n用法提示',
}

dictReplyFields = {
    'strSignResult': {
        'note': '【.签到 / .打卡】每日首次签到成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tSignText': {
                'label': '签到文案',
                'description': '本次签到生成的问候短句',
            },
            'tCoinDelta': {
                'label': '本次灵币',
                'description': '本次签到获得的灵币数量',
            },
            'tCoinTotal': {
                'label': '当前灵币',
                'description': '当前账号累计持有的灵币数量',
            },
            'tJrrpResult': {
                'label': '今日人品',
                'description': '今日计算得出的人品数值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strSignAlready': {
        'note': '【.签到 / .打卡】当日重复签到时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tLastSignTime': {
                'label': '签到时间',
                'description': '今日首次签到的时间记录',
            },
            'tCoinTotal': {
                'label': '当前灵币',
                'description': '当前账号累计持有的灵币数量',
            },
            'tJrrpResult': {
                'label': '今日人品',
                'description': '今日计算得出的人品数值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCoinInfo': {
        'note': '【.灵币】查询当前账号灵币数量时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tCoinTotal': {
                'label': '当前灵币',
                'description': '当前账号累计持有的灵币数量',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCoinRankGroup': {
        'note': '【.灵币排行】查看本群灵币排行时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRankList': {
                'label': '排行列表',
                'description': '灵币排行前十名的格式化列表',
            },
            'tSelfRank': {
                'label': '自身排名',
                'description': '当前账号在排行榜中的名次',
            },
            'tRankTotal': {
                'label': '上榜总人数',
                'description': '参与本次排行的账号总数',
            },
            'tCoinTotal': {
                'label': '当前灵币',
                'description': '当前账号累计持有的灵币数量',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCoinRankGlobal': {
        'note': '【.灵币总榜】查看全局灵币排行时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRankList': {
                'label': '排行列表',
                'description': '灵币排行前十名的格式化列表',
            },
            'tSelfRank': {
                'label': '自身排名',
                'description': '当前账号在排行榜中的名次',
            },
            'tRankTotal': {
                'label': '上榜总人数',
                'description': '参与本次排行的账号总数',
            },
            'tCoinTotal': {
                'label': '当前灵币',
                'description': '当前账号累计持有的灵币数量',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdBindOk': {
        'note': '【.qdbind】绑定目标 QQ 号并合并灵币成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
            'tQdDelta': {
                'label': '转入灵币',
                'description': '本次绑定并入归属账号的灵币数',
            },
            'tCoinTotal': {
                'label': '当前灵币',
                'description': '当前账号累计持有的灵币数量',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdBindDup': {
        'note': '【.qdbind】目标 QQ 号已存在绑定记录时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdBindSelf': {
        'note': '【.qdbind】尝试绑定自身账号时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdBindOwner': {
        'note': '【.qdbind】目标账号名下尚有其他绑定时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdUnbindOk': {
        'note': '【.qdunbind】解除绑定并退回灵币成功时的回复',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
            'tQdRefund': {
                'label': '退回灵币',
                'description': '本次解绑退还给原账号的灵币数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdUnbindNone': {
        'note': '【.qdunbind】目标 QQ 号无绑定记录时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdUnbindDeny': {
        'note': '【.qdunbind】无权解除他人绑定关系时的提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标 QQ 号',
                'description': '命令中指定的目标 QQ 号文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strQdUsage': {
        'note': '【.qdbind / .qdunbind】未提供有效 QQ 号时的用法提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tQdTargetQq': {
                'label': '目标参数',
                'description': '命令后附带的原始参数文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
}

dictHelpDocTemp = {
    'FroniaSign': '''【FroniaSign】
.签到 / .打卡 进行签到（每天一次）
.灵币 查询自己的灵币
.灵币排行 查看本群灵币排行（仅群聊）
.灵币总榜 查看灵币总榜
.qdbind <QQ号> 把该 QQ 号的灵币并入你的账号（每个 QQ 只能绑一次；QQ 号按 OneBot/QQ 平台识别）
.qdunbind <QQ号> 解除绑定，并入的灵币退回原号
''',
}
