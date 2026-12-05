# -*- encoding: utf-8 -*-
'''
这里写你的自定义回复
'''

import OlivOS
import OlivaDiceCore
import OlivaDiceTA

dictStrCustomDict = {}

dictStrCustom = {
    'strTAResult': '[{tName}]进行三角机构检定\n骰子: {tDiceResult}\n{tBurnout}{tThreeCount}{tSkillCheckReasult}{tChaosChange}',
    'strTAResultMulti': '[{tName}]进行{tRollTimes}次三角机构检定\n{tMultiResults}{tChaosChange}',
    'strTAResultAtOther': '[{tUserName}]帮[{tName}]进行三角机构检定\n骰子: {tDiceResult}\n{tBurnout}{tThreeCount}{tSkillCheckReasult}{tChaosChange}',
    'strTAResultMultiAtOther': '[{tUserName}]帮[{tName}]进行{tRollTimes}次三角机构检定\n{tMultiResults}{tChaosChange}',
    'strTAError': '三角机构检定错误: {tResult}\n请通过.help ta查看正确检定格式',
    'strTAInvalidSelection': '输入了无效的选项或超时，请重新投掷',
    'strCSShow': '当前群组混沌值: {tChaosValue}',
    'strCSChange': '混沌值: {tOldChaos} -> {tNewChaos}{tExprDetail}',
    'strFSShow': '当前群组现实改写失败次数: {tFailValue}',
    'strFSChange': '现实改写失败次数: {tOldFail} -> {tNewFail}{tExprDetail}',
    'strThreeCount': '本次骰出了{tThreeNum}个3\n',
    'strThreeCountWithBurnout': '本次投出了{tThreeBefore}个3，过载{tBurnoutNum}个，剩下{tThreeAfter}个3\n',
    'strChaosChange': '\n混沌值+{tChaosGen}: {tOldChaos}->{tNewChaos}',
    'strFailChange': '\n现实改写失败+{tFailGen}: {tOldFail}->{tNewFail}',
    'strTraceChange': '\n踪迹+{tTraceGen}: {tOldTrace}->{tNewTrace}',
    'strD6Bonus': '\nD6增益: {tD6Result}{tD6Effect}',
    'strTAResultSimple': '[{tName}]进行D10三角检定\nD10: {tD10Result}\n{tSkillCheckReasult}{tChaosChange}',
    'strTAResultSimpleAtOther': '[{tUserName}]帮[{tName}]进行D10三角检定\nD10: {tD10Result}\n{tSkillCheckReasult}{tChaosChange}',
    'strTRAResult': '[{tName}]进行D20资质检定: {tSkillName}\n{tDiceExpr}\n{tSkillCheckReasult}{tChaosChange}',
    'strTRAResultAtOther': '[{tUserName}]帮[{tName}]进行D20资质检定: {tSkillName}\n{tDiceExpr}\n{tSkillCheckReasult}{tChaosChange}',
    'strTRAResultMulti': '[{tName}]进行{tRollTimes}次D20资质检定: {tSkillName}\n{tMultiResults}{tChaosChange}',
    'strTRAResultMultiAtOther': '[{tUserName}]帮[{tName}]进行{tRollTimes}次D20资质检定: {tSkillName}\n{tMultiResults}{tChaosChange}',
    'strTRAError': 'D20检定错误: {tResult}\n请通过.help tra查看正确检定格式',
    'strMSShow': '当前群组踪迹值: {tTraceValue}',
    'strMSChange': '踪迹值: {tOldTrace} -> {tNewTrace}{tExprDetail}',
    'strMBShow': '当前群组修正值: {tModValue}',
    'strMBChange': '修正值: {tOldMod} -> {tNewMod}{tExprDetail}',
    'strFRResult': '[{tName}]进行知情人检定\n骰子: {tDiceResult}\n{tBurnout}{tThreeCount}{tSkillCheckReasult}{tTraceChange}',
    'strFRResultAtOther': '[{tUserName}]帮[{tName}]进行知情人检定\n骰子: {tDiceResult}\n{tBurnout}{tThreeCount}{tSkillCheckReasult}{tTraceChange}',
    'strFRResultMulti': '[{tName}]进行{tRollTimes}次知情人检定\n{tMultiResults}{tTraceChange}',
    'strFRResultMultiAtOther': '[{tUserName}]帮[{tName}]进行{tRollTimes}次知情人检定\n{tMultiResults}{tTraceChange}',
    'strFRError': '知情人检定错误: {tResult}\n请通过.help fr查看正确检定格式',
}

dictStrConst = {
}

dictGValue = {
}

dictTValue = {
    'tDiceResult': '0',
    'tBurnout': '',
    'tSkillCheckReasult': '',
    'tChaosChange': '',
    'tChaosValue': '0',
    'tOldChaos': '0',
    'tNewChaos': '0',
    'tFailValue': '0',
    'tOldFail': '0',
    'tNewFail': '0',
    'tResult': '',
    'tRollTimes': '1',
    'tMultiResults': '',
    'tExprDetail': '',
    'tThreeCount': '',
    'tThreeNum': '0',
    'tChaosGen': '0',
    'tFailGen': '0',
    'tTraceValue': '0',
    'tOldTrace': '0',
    'tNewTrace': '0',
    'tTraceGen': '0',
    'tTraceChange': '',
    'tModValue': '0',
    'tOldMod': '0',
    'tNewMod': '0',
    'tSkillDetail': '',
    'tD6Result': '',
    'tD6Effect': '',
    'tD10Result': '',
    'tD20Result': '',
    'tAptitude': '0',
    'tTotalResult': '0',
    'tSkillName': ''
}

dictStrCustomNote = {
    'strTAResult': '【.ta/.tr】指令\n进行三角机构检定',
    'strTAResultMulti': '【.ta/.tr】指令\n进行多次三角机构检定',
    'strTAResultAtOther': '【.ta/.tr】指令\n代骰三角机构检定',
    'strTAResultMultiAtOther': '【.ta/.tr】指令\n代骰多次三角机构检定',
    'strTAError': '【.ta/.tr】指令\n检定错误提示',
    'strTAInvalidSelection': '【.ta/.tr】指令\n无效选择提示',
    'strCSShow': '【.tcs】指令\n显示混沌值',
    'strCSChange': '【.tcs】指令\n混沌值变化',
    'strFSShow': '【.tcs】指令\n显示现实改写失败次数',
    'strFSChange': '【.tcs】指令\n现实改写失败次数变化',
    'strThreeCount': '【.ta/.tr】指令\n显示本次骰出的3的数量',
    'strThreeCountWithBurnout': '【.ta/.tr】指令\n显示本次投出的3、过载和剩余的3的数量(有过载时)',
    'strChaosChange': '【.ta/.tr/.tra】指令\n混沌值变化提示',
    'strFailChange': '【.tr】指令\n现实改写失败变化提示',
    'strTraceChange': '【民间扩展：知情人】\n【.fr】指令\n踪迹变化提示',
    'strD6Bonus': '【.ta/.tr】指令\ng参数D6增益显示',
    'strTAResultSimple': '【.ta/.tr】指令\ns参数D10检定结果',
    'strTAResultSimpleAtOther': '【.ta/.tr】指令\ns参数代骰D10检定结果',
    'strTRAResult': '【.tra】指令\nD20检定结果',
    'strTRAResultAtOther': '【.tra】指令\n代骰D20检定结果',
    'strTRAResultMulti': '【.tra】指令\n多次D20检定结果',
    'strTRAResultMultiAtOther': '【.tra】指令\n代骰多次D20检定结果',
    'strTRAError': '【.tra】指令\nD20检定错误提示',

    'strMSShow': '【民间扩展：知情人】\n【.ms】指令\n显示踪迹值',
    'strMSChange': '【民间扩展：知情人】\n【.ms】指令\n踪迹值变化',
    'strMBShow': '【民间扩展：知情人】\n【.mb】指令\n显示修正值',
    'strMBChange': '【民间扩展：知情人】\n【.mb】指令\n修正值变化',

    'strFRResult': '【民间扩展：知情人】\n【.fr】指令\n知情人检定结果',
    'strFRResultAtOther': '【民间扩展：知情人】\n【.fr】指令\n代骰知情人检定结果',
    'strFRResultMulti': '【民间扩展：知情人】\n【.fr】指令\n多次知情人检定结果',
    'strFRResultMultiAtOther': '【民间扩展：知情人】\n【.fr】指令\n代骰多次知情人检定结果',
    'strFRError': '【民间扩展：知情人】\n【.fr】指令\n知情人检定错误提示',
}

dictReplyFields = {
    'strTAResult': {
        'note': '【.ta/.tr】指令；三角机构检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDiceResult': {
                'label': '骰子结果',
                'description': '本次6D4或D10的掷骰与修正过程',
            },
            'tBurnout': {
                'label': '过载提示',
                'description': '存在过载或惩罚骰时的过载次数文本',
            },
            'tThreeCount': {
                'label': '3计数片段',
                'description': '本次检定骰出3与过载剩余的统计文本',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '检定成败及三重升华、三角稳定文案',
            },
            'tChaosChange': {
                'label': '混沌与失败变化',
                'description': '混沌值及现实改写失败增量的附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTAResultMulti': {
        'note': '【.ta/.tr】指令；多次三角机构检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRollTimes': {
                'label': '检定次数',
                'description': '本次连续执行的三角机构检定次数',
            },
            'tMultiResults': {
                'label': '多次结果列表',
                'description': '逐次检定的骰点、3计数与成败明细',
            },
            'tChaosChange': {
                'label': '混沌与失败变化',
                'description': '累计混沌值与现实改写失败的附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTAResultAtOther': {
        'note': '【.ta/.tr】代骰指令；代他人三角机构检定结果',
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
            'tDiceResult': {
                'label': '骰子结果',
                'description': '本次6D4或D10的掷骰与修正过程',
            },
            'tBurnout': {
                'label': '过载提示',
                'description': '存在过载或惩罚骰时的过载次数文本',
            },
            'tThreeCount': {
                'label': '3计数片段',
                'description': '本次检定骰出3与过载剩余的统计文本',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '检定成败及三重升华、三角稳定文案',
            },
            'tChaosChange': {
                'label': '混沌与失败变化',
                'description': '混沌值及现实改写失败增量的附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTAResultMultiAtOther': {
        'note': '【.ta/.tr】代骰指令；代他人多次三角机构检定',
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
            'tRollTimes': {
                'label': '检定次数',
                'description': '本次连续执行的三角机构检定次数',
            },
            'tMultiResults': {
                'label': '多次结果列表',
                'description': '逐次检定的骰点、3计数与成败明细',
            },
            'tChaosChange': {
                'label': '混沌与失败变化',
                'description': '累计混沌值与现实改写失败的附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTAError': {
        'note': '【.ta/.tr/.tcs/.tfs/.ms/.mb】错误提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tResult': {
                'label': '错误详情',
                'description': '命令参数或表达式执行失败的原因说明',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTAInvalidSelection': {
        'note': '【.ta/.tr】保留的无效选择提示',
        'fields': {},
        'capabilities': [],
    },
    'strCSShow': {
        'note': '【.tcs】指令；查看当前混沌值',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChaosValue': {
                'label': '当前混沌值',
                'description': '当前群组或会话保存的混沌数值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCSChange': {
        'note': '【.tcs】指令；混沌值变更结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tOldChaos': {
                'label': '原混沌值',
                'description': '变更前的混沌数值',
            },
            'tNewChaos': {
                'label': '新混沌值',
                'description': '变更后的混沌数值',
            },
            'tExprDetail': {
                'label': '表达式详情',
                'description': '使用表达式变更时的计算过程附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFSShow': {
        'note': '【.tfs】指令；查看现实改写失败次数',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tFailValue': {
                'label': '当前失败次数',
                'description': '当前保存的现实改写失败累计次数',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFSChange': {
        'note': '【.tfs】指令；现实改写失败次数变更结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tOldFail': {
                'label': '原失败次数',
                'description': '变更前的现实改写失败次数',
            },
            'tNewFail': {
                'label': '新失败次数',
                'description': '变更后的现实改写失败次数',
            },
            'tExprDetail': {
                'label': '表达式详情',
                'description': '使用表达式变更时的计算过程附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strThreeCount': {
        'note': '【.ta/.tr/.fr】无过载时的3计数片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDiceResult': {
                'label': '骰子结果',
                'description': '本次检定的骰子展开与修正结果',
            },
            'tBurnout': {
                'label': '过载提示',
                'description': '过载次数展示文本',
            },
            'tThreeNum': {
                'label': '3的数量',
                'description': '本次检定最终统计出的3的个数',
            },
        },
        'capabilities': ['core_format'],
    },
    'strThreeCountWithBurnout': {
        'note': '【.ta/.tr/.fr】有过载时的3计数片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDiceResult': {
                'label': '骰子结果',
                'description': '本次检定的骰子展开与修正结果',
            },
            'tBurnout': {
                'label': '过载提示',
                'description': '过载次数展示文本',
            },
            'tThreeBefore': {
                'label': '过载前3数量',
                'description': '应用过载前骰出的3的个数',
            },
            'tBurnoutNum': {
                'label': '过载次数',
                'description': '本次检定生效的过载次数',
            },
            'tThreeAfter': {
                'label': '过载后3数量',
                'description': '应用过载后剩余或最终的3的个数',
            },
        },
        'capabilities': ['core_format'],
    },
    'strChaosChange': {
        'note': '【.ta/.tr/.tra】混沌值增加提示片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tChaosGen': {
                'label': '混沌增量',
                'description': '本次检定新产生的混沌点数',
            },
            'tOldChaos': {
                'label': '原混沌值',
                'description': '累加前的混沌数值',
            },
            'tNewChaos': {
                'label': '新混沌值',
                'description': '累加后的当前混沌数值',
            },
        },
        'capabilities': ['core_format'],
    },
    'strFailChange': {
        'note': '【.tr】现实改写失败次数增加提示片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tFailGen': {
                'label': '失败增量',
                'description': '本次检定新增的现实改写失败次数',
            },
            'tOldFail': {
                'label': '原失败次数',
                'description': '累加前的现实改写失败次数',
            },
            'tNewFail': {
                'label': '新失败次数',
                'description': '累加后的现实改写失败次数',
            },
        },
        'capabilities': ['core_format'],
    },
    'strTraceChange': {
        'note': '【.fr】知情人检定踪迹变化提示片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tSkillDetail': {
                'label': '资质详情',
                'description': '本次检定解析出的资质值过程文本',
            },
            'tTraceGen': {
                'label': '踪迹增量',
                'description': '本次知情人检定新增加的踪迹点数',
            },
            'tOldTrace': {
                'label': '原踪迹值',
                'description': '累加前的踪迹数值',
            },
            'tNewTrace': {
                'label': '新踪迹值',
                'description': '累加后的当前踪迹数值',
            },
        },
        'capabilities': ['core_format'],
    },
    'strD6Bonus': {
        'note': '【.ta/.tr】g参数D6增益显示片段',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tD6Result': {
                'label': 'D6点数',
                'description': '增益骰1D6掷出的点数',
            },
            'tD6Effect': {
                'label': 'D6效果说明',
                'description': '增益骰带来的加3或加混沌效果文本',
            },
        },
        'capabilities': ['core_format'],
    },
    'strTAResultSimple': {
        'note': '【.ta/.tr】保留的s参数D10检定结果',
        'fields': {},
        'capabilities': [],
    },
    'strTAResultSimpleAtOther': {
        'note': '【.ta/.tr】保留的s参数代骰D10检定结果',
        'fields': {},
        'capabilities': [],
    },
    'strTRAResult': {
        'note': '【.tra】指令；D20资质检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tDiceExpr': {
                'label': '掷骰算式',
                'description': '1D20加资质表达式的完整计算过程',
            },
            'tD20Result': {
                'label': 'D20点数',
                'description': '本次1D20掷出的原始点数',
            },
            'tAptitude': {
                'label': '资质数值',
                'description': '解析后的资质加值数值',
            },
            'tTotalResult': {
                'label': '总结果',
                'description': 'D20点数与资质数值相加的总和',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '成败文案及三重升华、命定失败提示',
            },
            'tChaosChange': {
                'label': '混沌变化片段',
                'description': '检定失败时产生的混沌增量附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTRAResultAtOther': {
        'note': '【.tra】代骰指令；代他人D20资质检定结果',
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
            'tDiceExpr': {
                'label': '掷骰算式',
                'description': '1D20加资质表达式的完整计算过程',
            },
            'tD20Result': {
                'label': 'D20点数',
                'description': '本次1D20掷出的原始点数',
            },
            'tAptitude': {
                'label': '资质数值',
                'description': '解析后的资质加值数值',
            },
            'tTotalResult': {
                'label': '总结果',
                'description': 'D20点数与资质数值相加的总和',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '成败文案及三重升华、命定失败提示',
            },
            'tChaosChange': {
                'label': '混沌变化片段',
                'description': '检定失败时产生的混沌增量附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTRAResultMulti': {
        'note': '【.tra】指令；多次D20资质检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRollTimes': {
                'label': '检定次数',
                'description': '本次连续执行的D20资质检定次数',
            },
            'tMultiResults': {
                'label': '多次结果列表',
                'description': '逐次D20检定的计算与成败明细',
            },
            'tSkillExpr': {
                'label': '资质表达式',
                'description': '替换技能后的资质表达式展示文本',
            },
            'tAptitude': {
                'label': '初始资质值',
                'description': '预解析得到的初始资质加值数值',
            },
            'tChaosChange': {
                'label': '混沌变化片段',
                'description': '多次检定累计产生的混沌增量文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTRAResultMultiAtOther': {
        'note': '【.tra】代骰指令；代他人多次D20资质检定',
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
            'tRollTimes': {
                'label': '检定次数',
                'description': '本次连续执行的D20资质检定次数',
            },
            'tMultiResults': {
                'label': '多次结果列表',
                'description': '逐次D20检定的计算与成败明细',
            },
            'tSkillExpr': {
                'label': '资质表达式',
                'description': '替换技能后的资质表达式展示文本',
            },
            'tAptitude': {
                'label': '初始资质值',
                'description': '预解析得到的初始资质加值数值',
            },
            'tChaosChange': {
                'label': '混沌变化片段',
                'description': '多次检定累计产生的混沌增量文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strTRAError': {
        'note': '【.tra】指令；D20资质检定错误提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '当前检定对象的人物卡或用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tResult': {
                'label': '错误详情',
                'description': 'D20资质检定解析或执行失败的原因',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strMSShow': {
        'note': '【.ms】知情人扩展；查看当前踪迹值',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tTraceValue': {
                'label': '当前踪迹值',
                'description': '当前群组或会话保存的踪迹数值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strMSChange': {
        'note': '【.ms】知情人扩展；踪迹值变更结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tOldTrace': {
                'label': '原踪迹值',
                'description': '变更前的踪迹数值',
            },
            'tNewTrace': {
                'label': '新踪迹值',
                'description': '变更后的踪迹数值',
            },
            'tExprDetail': {
                'label': '表达式详情',
                'description': '使用表达式变更时的计算过程附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strMBShow': {
        'note': '【.mb】知情人扩展；查看当前修正值',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tModValue': {
                'label': '当前修正值',
                'description': '当前群组或会话保存的修正数值',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strMBChange': {
        'note': '【.mb】知情人扩展；修正值变更结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tOldMod': {
                'label': '原修正值',
                'description': '变更前的修正数值',
            },
            'tNewMod': {
                'label': '新修正值',
                'description': '变更后的修正数值',
            },
            'tExprDetail': {
                'label': '表达式详情',
                'description': '使用表达式变更时的计算过程附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFRResult': {
        'note': '【.fr】知情人扩展；知情人检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tSkillDetail': {
                'label': '资质详情',
                'description': '本次检定解析出的资质值过程文本',
            },
            'tDiceResult': {
                'label': '骰子结果',
                'description': '4D4掷骰、过载变化及补骰D4详情',
            },
            'tBurnout': {
                'label': '过载提示',
                'description': '存在过载时的过载次数展示文本',
            },
            'tThreeCount': {
                'label': '3计数片段',
                'description': '本次检定骰出3与过载变化的统计文本',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '知情人检定成败及完美凝固判定文案',
            },
            'tTraceChange': {
                'label': '踪迹变化片段',
                'description': '本次检定产生踪迹变化时的附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFRResultAtOther': {
        'note': '【.fr】知情人扩展；代他人知情人检定结果',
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
            'tSkillDetail': {
                'label': '资质详情',
                'description': '本次检定解析出的资质值过程文本',
            },
            'tDiceResult': {
                'label': '骰子结果',
                'description': '4D4掷骰、过载变化及补骰D4详情',
            },
            'tBurnout': {
                'label': '过载提示',
                'description': '存在过载时的过载次数展示文本',
            },
            'tThreeCount': {
                'label': '3计数片段',
                'description': '本次检定骰出3与过载变化的统计文本',
            },
            'tSkillCheckReasult': {
                'label': '检定结果',
                'description': '知情人检定成败及完美凝固判定文案',
            },
            'tTraceChange': {
                'label': '踪迹变化片段',
                'description': '本次检定产生踪迹变化时的附加文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFRResultMulti': {
        'note': '【.fr】知情人扩展；多次知情人检定结果',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tRollTimes': {
                'label': '检定次数',
                'description': '本次连续执行的知情人检定次数',
            },
            'tMultiResults': {
                'label': '多次结果列表',
                'description': '逐次知情人检定的骰点与成败明细',
            },
            'tSkillDetail': {
                'label': '资质详情',
                'description': '本次检定解析出的资质值过程文本',
            },
            'tTraceChange': {
                'label': '踪迹变化片段',
                'description': '多次检定累计产生的踪迹增量文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFRResultMultiAtOther': {
        'note': '【.fr】知情人扩展；代他人多次知情人检定',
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
            'tRollTimes': {
                'label': '检定次数',
                'description': '本次连续执行的知情人检定次数',
            },
            'tMultiResults': {
                'label': '多次结果列表',
                'description': '逐次知情人检定的骰点与成败明细',
            },
            'tSkillDetail': {
                'label': '资质详情',
                'description': '本次检定解析出的资质值过程文本',
            },
            'tTraceChange': {
                'label': '踪迹变化片段',
                'description': '多次检定累计产生的踪迹增量文本',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strFRError': {
        'note': '【.fr】知情人扩展；知情人检定错误提示',
        'fields': {
            'tName': {
                'label': '人物卡名称',
                'description': '人物卡名称；若无人物卡，则为用户名称',
            },
            'tUserName': {
                'label': '用户名称',
                'description': '当前上下文的用户名称；通常是发送者。',
            },
            'tResult': {
                'label': '错误详情',
                'description': '知情人检定解析或执行失败的原因说明',
            },
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
}

dictHelpDocTemp = {
    'ta': '''【三角机构检定】
.ta(c)(g)(s)(b数字)(p数字)(资质/数值) (@其他人)
.tr(c)(f)(g)(s)(b数字)(p数字)(资质/数值) (@其他人)
.ta数字#资质/数值 (@其他人) - 多次投掷

参数说明：
- c：不增加混沌值
- f：不增加现实改写失败次数（仅.tr有效，.ta本身就不产生失败）
- g：额外投掷D6增益骰，D6=3增加1个3，D6=6增加2个3，其他结果增加1点混沌
- s：D10检定模式，用1D10代替6D4，结果决定3的个数和混沌值
- b数字：强制将数字个非3的骰子改为3
- p数字：强制将数字个3的骰子改为非3并增加混沌值（过载增加，可以燃掉g参数的3）
- 资质/数值：资质称或数值，默认为0（无过载检定）
- @其他人：代其他人投掷

参数组合：
- g和s可以同时使用（D10+D6增益）
- 过载会燃掉所有3（包括D6增益的3）

命令区别：
- .ta：普通检定，不产生现实改写失败
- .tr：现实改写检定，失败时会增加现实改写失败次数

例子：
.ta 专注 - 使用专注技能检定
.ta g 专注 - 额外投掷D6增益骰
.ta s - 使用D10检定模式
.ta sg - D10模式+D6增益
.ta3#专注@张三 - 代张三进行3次专注检定''',

    'tcs': '''【混沌值消耗】
.tcs - 查看当前混沌值
.tcs 数值 - 消耗指定数值的混沌值
.tcs +/-数值 - 增减混沌值
.tcs st 数值 - 设置混沌值''',

    'tfs': '''【现实改写失败管理】
.tfs - 查看当前现实改写失败次数
.tfs +/-数值 - 增减失败次数''',

    'ms': '''【民间扩展：知情人】
【踪迹管理】
.ms - 查看当前踪迹
.ms 数值 - 消耗指定数值的踪迹
.ms +/-数值 - 增减踪迹
.ms st 数值 - 设置踪迹''',

    'mb': '''【民间扩展：知情人】
【修正值管理】
.mb - 查看当前修正值
.mb 数值 - 增加指定数值的修正值
.mb +/-数值 - 增减修正值
.mb st 数值 - 设置修正值''',

    'fr': '''【民间扩展：知情人】
【知情人检定】
.fr(c)(b数字)(p数字)(资质/数值) (@其他人)
.fr数字#(c)(b数字)(p数字)(资质/数值) (@其他人) - 多次投掷

检定规则：
- 投掷4D4，按“3”的数量判定
- <2：成功，获得等于3数量的踪迹
- =2：额外投掷1D4，2/4成功，1/3失败；不增加踪迹
- >2：失败，获得等于3数量的踪迹
- 过载：将任意不是3的骰子转化为3
- 完美凝固：原始骰子为“1个1+两个2”或“4个4”，且无b/p修改时，直接大成功，不增加踪迹
- 4个3：触发大失败，额外+5踪迹

参数说明：
- c：不增加踪迹
- b数字：强制将数字个非3的骰子改为3
- p数字：强制将数字个3的骰子改为非3
- 资质/数值：资质称或数值，默认为0（裸放无过载）

例子：
.fr 专注
.fr c 专注
.fr b2p1 专注
.fr3#专注@张三''',

    'tra': '''【D20检定】
.tra(c)(资质/数值) (@其他人)
.tra数字#(c)(资质/数值) (@其他人) - 多次投掷

检定规则：
- 投掷D20 + 资质点数，总数>10为成功
- 成功不增加混沌值
- 失败增加D20骰出点数的混沌值

特殊判定：
- D20=3 - 三重升华（大成功），不增加混沌
- D20=7 - 必定失败（无论总数多少）

参数说明：
- c：失败也不增加混沌值
- 资质/数值：资质或数值，默认为0

例子：
.tra 专注 - 使用专注技能进行D20检定
.tra c 10 - 失败不增加混沌，资质为10
.tra @张三 - 代张三进行D20检定
.tra3#专注 - 进行3次专注D20检定''',

    '三角机构': '''【三角机构TRPG系统指令汇总】

检定指令：
.ta(c)(g)(s)(b数字)(p数字)(资质/数值) (@其他人) - 普通检定
.tr(c)(f)(g)(s)(b数字)(p数字)(资质/数值) (@其他人) - 现实改写检定
.tra(c)(资质/数值) (@其他人) - D20检定
.ta数字#资质/数值 (@其他人) - 多次检定
.tra数字#资质/数值 (@其他人) - 多次D20检定

数据管理：
.tcs - 混沌值管理（查看/消耗/修改）
.tfs - 现实改写失败管理
.ms - 踪迹管理（查看/消耗/修改）【民间扩展：知情人】
.mb - 修正值管理（查看/增加/修改）【民间扩展：知情人】
.tcsst 数值 - 设置混沌值

参数说明：
- c：不增加混沌值
- f：不增加现实改写失败次数（仅.tr有效）
- g：额外投掷D6增益骰（可与s同时使用，过载可燃掉增益的3）
- s：D10检定模式（1D10代替6D4，可与g同时使用）
- b数字：强制将数字个非3的骰子改为3
- p数字：强制将数字个3的骰子改为非3并增加混沌值

详细帮助：
.help ta - 查看检定详细说明
.help fr - 查看知情人检定说明
.help tra - 查看D20检定说明
.help tcs - 查看混沌值消耗说明
.help tfs - 查看现实改写失败说明''',

    'tr': '&ta',

    '三角机构st':'''【三角机构跑团数据录入帮助文档】
1、将骰子拉入群聊后，请先使用[.set temp ta]，让本群套用三角机构模板（只需输入一次，其他人无需再输入）
2、玩家在填写完角色卡并审核通过后，录入属性，按照这样的格式：[.st 人物名-属性1数值1属性2数值2……]这样就完成了基础数据的录入。
3、玩家输入[.sn]或者[.sn template]，改变名片格式。
4、玩家输入[.sn auto on]，让名片数据能够自动变化。（三角机构只有名字无需.sn auto on）''',

    'tast': '&三角机构st'
}