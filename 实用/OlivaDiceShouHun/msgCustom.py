# -*- encoding: utf-8 -*-
'''
@File      :   msgReply.py
@Author    :   Desom-fu
@Contact   :   desom233@outlook.com
@License   :   AGPL
@Copyright :   (C) 2020-2025, OlivOS-Team
@Desc      :   None
'''

import OlivOS
import OlivaDiceCore
import OlivaDiceShouHun

dictStrCustomDict = {}

dictStrCustom = {
    'strShResult': '[{tName}]进行狩魂者检定:\n出值: {tFrontResult}\n挑战值: {tBackResult} {tSkillCheckReasult}{tSuccessLevel}{tShmAdd}',
    'strShHideShow': '[{tName}]进行了暗狩魂者检定',
    'strShHide': '于群[{tGroupId}]中[{tName}]进行狩魂者暗检定:\n出值: {tFrontResult}\n挑战值: {tBackResult} {tSkillCheckReasult}{tSuccessLevel}{tShmAdd}',
    'strShResultAtOther': '[{tUserName}]帮[{tName}]进行狩魂者检定:\n出值: {tFrontResult}\n挑战值: {tBackResult} {tSkillCheckReasult}{tSuccessLevel}{tShmAdd}',
    'strShHideShowAtOther': '[{tUserName}]帮[{tName}]进行了狩魂者暗检定',
    'strShHideAtOther': '于群[{tGroupId}]中[{tUserName}]帮[{tName}]进行暗狩魂者检定:\n出值: {tFrontResult}\n挑战值: {tBackResult} {tSkillCheckReasult}{tSuccessLevel}{tShmAdd}',
    'strShSuccessLevel': '\n成功等级: {tSuccessLevelInt}',
    'strShShmAdd': '\nshm: {tShmOld}+{tShmAddValue}={tShmNew}',
    'strShError': '狩魂者检定错误: {tResult}\n查询正确检定指令请使用.help sh查看\n录卡规则请使用.help shst查看',
    'strShSetSuccess': '已将[{tChallengeScope}]的默认挑战值设置为[{tChallengeValue}]',
    'strShSetShow': '[{tChallengeScope}]当前默认挑战值[{tChallengeValue}]',
    'strShSetShowDefault': '[{tChallengeScope}]未设置默认挑战值，当前使用默认挑战值[{tChallengeValue}]',
    'strShSetReset': '已清除[{tChallengeScope}]的默认挑战值，当前已恢复为默认挑战值[{tChallengeValue}]',
    'strShSetInvalid': '默认挑战值设置错误: 请输入合法的解析式。'
}

dictStrConst = {
}

dictGValue = {
}

dictTValue = {
    'tGroupId': '0',
    'tFrontResult': '1D20=10',
    'tBackResult': '10',
    'tSkillCheckReasult': '成功。',
    'tSuccessLevel': '',
    'tSuccessLevelInt': '1',
    'tShmOld': '0',
    'tShmAddValue': '0',
    'tShmNew': '0',
    'tShmAdd': '',
    'tResult': '未知错误',
    'tChallengeScope': '本群',
    'tChallengeValue': '10'
}

dictStrCustomNote = {
    'strShResult': '【.sh】指令\n进行狩魂者检定',
    'strShHideShow': '【.sh】指令\n进行暗狩魂者检定回复词（群内）',
    'strShHide': '【.sh】指令\n进行暗狩魂者检定回复词（结果）',
    'strShResultAtOther': '【.sh】代骰指令\n代他人进行狩魂者检定',
    'strShHideShowAtOther': '【.sh】代骰指令\n代他人进行暗狩魂者检定回复词（群内）',
    'strShHideAtOther': '【.sh】代骰指令\n代他人进行暗狩魂者检定回复词（结果）',
    'strShSuccessLevel': '【.sh】指令\n成功等级',
    'strShShmAdd': '【.sh】指令\nshm增加显示',
    'strShError': '【.sh】指令\n检定错误',
    'strShSetSuccess': '【.sh set】指令\n设置默认挑战值成功',
    'strShSetShow': '【.sh set show】指令\n查看已设置的默认挑战值',
    'strShSetShowDefault': '【.sh set show】指令\n查看未设置时的默认挑战值提示',
    'strShSetReset': '【.sh set reset】指令\n重置默认挑战值',
    'strShSetInvalid': '【.sh set】指令\n默认挑战值参数错误'
}

dictReplyFields = {
    'strShResult': {
        'note': '【.sh】指令；狩魂者检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tFrontResult': {
                'label': '出值结果',
                'description': '前式掷骰过程与最终出值',
            },
            'tBackResult': {
                'label': '挑战值结果',
                'description': '后式掷骰过程与最终挑战值',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '本次狩魂者检定的成功或失败文本',
            },
            'tSuccessLevel': {
                'label': '成功等级片段',
                'description': '检定成功时的成功等级附加文本',
            },
            'tShmAdd': {
                'label': 'SHM变化片段',
                'description': '携带~参数时的SHM累计附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShHideShow': {
        'note': '【.sh】指令；暗狩魂者检定群内提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tGroupId': {
                'label': '群标识',
                'description': '当前场景的群号或群标识',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShHide': {
        'note': '【.sh】指令；暗狩魂者检定私聊结果',
        'fields': {
            'tGroupId': {
                'label': '群标识',
                'description': '当前场景的群号或群标识',
            },
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tFrontResult': {
                'label': '出值结果',
                'description': '前式掷骰过程与最终出值',
            },
            'tBackResult': {
                'label': '挑战值结果',
                'description': '后式掷骰过程与最终挑战值',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '本次狩魂者检定的成功或失败文本',
            },
            'tSuccessLevel': {
                'label': '成功等级片段',
                'description': '检定成功时的成功等级附加文本',
            },
            'tShmAdd': {
                'label': 'SHM变化片段',
                'description': '携带~参数时的SHM累计附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShResultAtOther': {
        'note': '【.sh】代骰指令；代他人狩魂者检定结果',
        'fields': {
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tName': {
                'label': '目标人物卡名称',
                'description': '被代骰对象的人物卡或用户名称',
            },
            'tUserName01': {
                'label': '目标用户名称',
                'description': '被代骰对象的用户名称',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tFrontResult': {
                'label': '出值结果',
                'description': '前式掷骰过程与最终出值',
            },
            'tBackResult': {
                'label': '挑战值结果',
                'description': '后式掷骰过程与最终挑战值',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '本次狩魂者检定的成功或失败文本',
            },
            'tSuccessLevel': {
                'label': '成功等级片段',
                'description': '检定成功时的成功等级附加文本',
            },
            'tShmAdd': {
                'label': 'SHM变化片段',
                'description': '携带~参数时的SHM累计附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShHideShowAtOther': {
        'note': '【.sh】代骰指令；代他人暗检定群内提示',
        'fields': {
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tName': {
                'label': '目标人物卡名称',
                'description': '被代骰对象的人物卡或用户名称',
            },
            'tUserName01': {
                'label': '目标用户名称',
                'description': '被代骰对象的用户名称',
            },
            'tGroupId': {
                'label': '群标识',
                'description': '当前场景的群号或群标识',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShHideAtOther': {
        'note': '【.sh】代骰指令；代他人暗检定私聊结果',
        'fields': {
            'tGroupId': {
                'label': '群标识',
                'description': '当前场景的群号或群标识',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tName': {
                'label': '目标人物卡名称',
                'description': '被代骰对象的人物卡或用户名称',
            },
            'tUserName01': {
                'label': '目标用户名称',
                'description': '被代骰对象的用户名称',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tFrontResult': {
                'label': '出值结果',
                'description': '前式掷骰过程与最终出值',
            },
            'tBackResult': {
                'label': '挑战值结果',
                'description': '后式掷骰过程与最终挑战值',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '本次狩魂者检定的成功或失败文本',
            },
            'tSuccessLevel': {
                'label': '成功等级片段',
                'description': '检定成功时的成功等级附加文本',
            },
            'tShmAdd': {
                'label': 'SHM变化片段',
                'description': '携带~参数时的SHM累计附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShSuccessLevel': {
        'note': '【.sh】指令；成功等级显示片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tFrontResult': {
                'label': '出值结果',
                'description': '前式掷骰过程与最终出值',
            },
            'tBackResult': {
                'label': '挑战值结果',
                'description': '后式掷骰过程与最终挑战值',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '本次狩魂者检定的成功或失败文本',
            },
            'tSuccessLevelInt': {
                'label': '成功等级详情',
                'description': '最终成功等级及奖惩修正计算过程',
            },
        },
        'capabilities': ['core_format'],
    },
    'strShShmAdd': {
        'note': '【.sh】指令；SHM增加显示片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tFrontResult': {
                'label': '出值结果',
                'description': '前式掷骰过程与最终出值',
            },
            'tBackResult': {
                'label': '挑战值结果',
                'description': '后式掷骰过程与最终挑战值',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '本次狩魂者检定的成功或失败文本',
            },
            'tSuccessLevel': {
                'label': '成功等级片段',
                'description': '检定成功时的成功等级附加文本',
            },
            'tShmOld': {
                'label': '原SHM值',
                'description': '更新前人物卡上的SHM数值',
            },
            'tShmAddValue': {
                'label': 'SHM增加值',
                'description': '本次~表达式计算出的SHM增量',
            },
            'tShmNew': {
                'label': '新SHM值',
                'description': '累加更新后人物卡上的SHM数值',
            },
        },
        'capabilities': ['core_format'],
    },
    'strShError': {
        'note': '【.sh】指令；狩魂者检定错误提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tRollPara': {
                'label': '出错表达式',
                'description': '触发检定错误的骰点表达式',
            },
            'tResult': {
                'label': '错误详情',
                'description': '检定解析或掷骰失败的原因说明',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShSetSuccess': {
        'note': '【.sh set】指令；设置默认挑战值成功',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tChallengeValue': {
                'label': '默认挑战值',
                'description': '新保存的默认挑战值表达式',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShSetShow': {
        'note': '【.sh set show】指令；查看当前默认挑战值',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tChallengeValue': {
                'label': '默认挑战值',
                'description': '当前已设置的默认挑战值表达式',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShSetShowDefault': {
        'note': '【.sh set show】指令；未设置时的默认挑战值提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tChallengeValue': {
                'label': '默认挑战值',
                'description': '系统内置的初始默认挑战值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShSetReset': {
        'note': '【.sh set reset】指令；重置默认挑战值',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
            'tChallengeValue': {
                'label': '默认挑战值',
                'description': '重置后恢复的系统默认挑战值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strShSetInvalid': {
        'note': '【.sh set】指令；默认挑战值参数错误',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChallengeScope': {
                'label': '挑战范围',
                'description': '当前场景范围，如本群或当前私聊',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
}

dictHelpDocTemp = {
    '狩魂者': '''【狩魂者模块 - 总帮助】

本模块提供《鬼喊抓鬼》狩魂者跑团规则的检定系统。

检定指令：
• .sh - 狩魂者检定

详细帮助：
• .help sh - 查看狩魂者检定详细说明
• .help shst - 查看人物卡录入帮助''',

    'sh': '''【狩魂者检定】
.sh(a)(h)(m)(s数字(固定值)kh/kl)(b/p数字)(x数字u/d+)(掷骰表达式)(~掷骰表达式)(#)(a)(s数字(固定值)kh/kl)(b/p数字)(x数字u/d+)(掷骰表达式)(@他人)

参数说明：
- h：暗骰
- m：移除默认 D20
- s数量(固定值)(kh/kl)：设置 D20 数量与固定值（可设多个，用逗号分隔），并用 kh（取最高）或 kl（取最低）修饰。
- b/p数字：加/减成功等级（默认1）
- x数字(u/d)：指定 1D20 固定值，可选是否向上/向下修正
- a: D20 中的 1 和 2 均视为大失败
- ~ 表达式：将计算结果累加到前式结果及人物卡 shm 属性
- #：分隔前式与后式
- 技能名：自动替换为对应属性值
- @他人：代骰，需管理员权限

参数优先级：m > s > x > 表达式D20

检定规则：
- 出式默认带有1D20（可用m参数去除）
- 如果没有#分割，默认挑战值为10
- 使用 .sh set [数字/show/reset] 可设置、查看或重置当前上下文的默认挑战值
- 成功等级 = (前式-后式)/5 向上取整
- 使用s参数指定多个D20时，每个D20单独计算大成功/大失败

示例：
- .shp2x15+4d4+3d6#b1d20+2d4
- .shx10u+灵能力d4#15
- .shh9d4~3d6#15
- .shs5(15,20)
- .shas2kh+5d4
- .sh set 12
- .sh set show
- .sh set reset''',

    'shst':'''【狩魂者跑团数据录入帮助文档】
1、将骰子拉入群聊后，请先使用[.set temp shouhun]，让本群套用狩魂者模板（只需输入一次，其他人无需再输入）
2、玩家在填写完角色卡并审核通过后，将附表“角色卡”中的.st数据复制粘贴，输入群内，这样就完成了基础数据的录入。
3、玩家输入[.sn]或者[.sn template]，改变名片格式。
4、玩家输入[.sn auto on]，让名片数据能够自动变化。''',

    'shouhun': '&sh',
    '狩魂': '&狩魂者',
    '鬼喊': '&狩魂者',
    '鬼喊抓鬼': '&狩魂者',
}
