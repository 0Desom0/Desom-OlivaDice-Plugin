# -*- encoding: utf-8 -*-
'''
这里写你的自定义回复
'''

import OlivOS
import OlivaDiceCore
import OlivaDiceDH

dictStrCustomDict = {}

dictStrCustom = {
    # .dd 命令相关
    'strDDResult': '[{tName}]{tChallengeReason}进行二元骰检定{tDifficultyDisplay}\n希望骰: {tHopeDice} 恐惧骰: {tFearDice}\n{tModifiersDetail}{tHopeConsume}{tHopeWarning}总点数: {tTotalDisplay}\n{tHelperInfo}{tHopeChange}{tGMFearChange}{tPressureChange}{tFinalResultText}',
    'strChallengeReason': '因为[{tReason}]',
    'strDifficultyDisplay': '，难度: {tDifficulty}',
    'strDDError': '二元骰检定错误: {tResult}\n请通过.help dd查看正确检定格式',
    
    # 检定结果文本
    'strHopeResult': '希望战胜了恐惧！光明指引着前路。|勇气驱散了阴霾，希望之光照亮道路！|内心的光芒战胜了黑暗，前进的道路清晰可见！',
    'strFearResult': '恐惧笼罩了希望...阴霾降临。|黑暗的阴影遮蔽了光明，困难重重...|努力的尝试只带来了恐惧...前路变得模糊不清...',
    
    # 修饰符和希望消耗相关
    'strModifiersDetail': '修饰符: {tModifiers}\n',
    'strHopeConsume': '消耗希望: {tConsumed}({tOld}-{tConsumed}={tNew}/{tMax})\n',
    'strHopeConsumeNoMax': '消耗希望: {tConsumed}({tOld}-{tConsumed}={tNew})\n',
    'strHopeWarning': '[警告] 希望不足,跳过修饰符: {tSkipped}\n',
    'strHopeChange': '希望点: {tNew} ({tNew}/{tMax}) = {tOld}{tDetail}\n',
    'strHopeChangeNoMax': '希望点: {tNew} = {tOld}{tDetail}\n',
    'strHopeAlreadyMax': '希望点: {tOld} ({tOld}/{tMax})(已达上限)\n',
    'strPressureChange': '压力: {tNew} ({tNew}/{tMax}) = {tOld}{tChange}\n',
    'strPressureChangeNoMax': '压力: {tNew} = {tOld}{tChange}\n',
    'strPressureAlreadyZero': '压力已为0\n',
    
    # 帮助者相关
    'strHelperSuccess': '[{tHelperName}]提供帮助! 希望点: {tHelperHopeCurrent}={tHelperHopeChange}\n',
    'strHelperFailNoCard': '[{tHelperName}]无法帮助: 未找到人物卡\n',
    'strHelperFailNoHope': '[{tHelperName}]无法帮助: 希望点不足\n',
    
    # .ddr 命令相关
    'strDDRResult': '[{tName}]{tChallengeReason}进行反应二元骰检定{tDifficultyDisplay}\n希望骰: {tHopeDice} 恐惧骰: {tFearDice}\n{tModifiersDetail}{tHopeConsume}{tHopeWarning}总点数: {tTotalDisplay}\n{tHelperInfo}{tFinalResultText}',
    
    # GM恐惧点变化
    'strGMFearIncrease': '[{tGMName}]的恐惧点: {tGMFearNew}({tGMFearDisplay})={tGMFearOld}+1(恐惧结果)\n',
    'strGMFearMax': '[{tGMName}]的恐惧点: {tGMFearNew}({tGMFearDisplay})={tGMFearOld}+1(已达上限)\n',
    
    # GM管理命令相关
    'strGMSet': '已设置[{tUserName}]为本群GM\n人物卡已切换至: {tCardName}',
    'strGMDel': '已卸任[{tUserName}]的本群GM职位',
    'strGMClear': '已清除本群所有GM记录',
    'strGMError': 'GM管理错误: {tResult}',
    
    # Cook游戏相关
    'strCookStart': '【烹饪开始！】\n出目：\n{tDiceList}\n-----------------\n【第{tRound}轮】\n{tPairResult}\n当前风味：{tCurrentScore}分\n-----------------\n{tNextStep}',
    'strCookContinue': '已移除：{tRemovedDice}\n剩余{tRemainingCount}颗骰子重新投掷：\n{tDiceList}\n-----------------\n【第{tRound}轮】\n{tPairResult}\n当前风味：{tCurrentScore}分（累计）\n-----------------\n{tNextStep}',
    'strCookEnd': '已移除：{tRemovedDice}\n剩余{tRemainingCount}颗骰子重新投掷：\n{tDiceList}\n-----------------\n【第{tRound}轮】\n{tPairResult}\n-----------------\n最终风味：{tFinalScore}分\n{tScoreComment}',
    'strCookError': '错误警告：{tErrorMsg}',
    
    # Cook评价（使用|分隔）
    'strCookScoreLow': '感觉分量有点少...|嗯...很独特的味道...|不管结果怎样，辛苦了...',
    'strCookScoreMid': '🎉 大餐完成了！|🎉 佳肴出炉！|🎉 烹饪大功告成！',
    'strCookScoreHigh': '🌟 杰作！这简直是艺术品！|🌟 完美的料理！太棒了！|🌟 真是美味！堪称大师之作！',
    
    # Cook配对结果
    'strCookPairSuccess': '✓ 配对成功：{tPairCount}组',
    'strCookPairDetail': '• ({tPairValue}, {tPairValue}) → +{tPairValue}分',
    'strCookPairNone': '✓ 配对成功：0组',
    'strCookUnpaired': '✗ 未配对：{tUnpairedCount}颗',
    'strCookAllUsed': '✗ 配对失败，骰子已用尽',
    
    # Cook错误和提示
    'strCookErrorFormat': '参数格式错误\n正确格式：\n  • .cook [ndm]+[ndm]+... - 开始新游戏\n  • .cook [dm]+[dm]+... - dm视为1dm\n  • .cook rm [骰面] - 移除骰子',
    'strCookErrorNoGame': '当前群组没有进行中的烹饪游戏\n请先使用 .cook [ndm]+... 开始游戏',
    'strCookErrorNoDice': '未配对的骰子中没有 d{tRemoveFace}\n可移除的骰面：{tAvailableFaces}',
    'strCookNextStep': '使用 .cook rm [骰面] 移除骰子继续\n可移除：{tAvailableFaces}',
}

dictStrConst = {
}

dictGValue = {
}

dictTValue = {
    'tHopeDice': '0',
    'tFearDice': '0',
    'tModifiersDetail': '',
    'tTotalDisplay': '',
    'tDifficulty': '',
    'tDifficultyDisplay': '',
    'tHopeChange': '',
    'tGMFearChange': '',
    'tPressureChange': '',
    'tFinalResultText': '',
    'tChallengeReason': '',
    'tReason': '',
    'tHelperInfo': '',
    'tHelperName': '',
    'tHelperHopeCurrent': '',
    'tHelperHopeChange': '',
    'tGMName': '',
    'tGMFearOld': '0',
    'tGMFearNew': '0',
    'tGMFearDisplay': '',
    'tResult': '',
    'tCardName': '',
    'tDiceList': '',
    'tRound': '1',
    'tPairResult': '',
    'tPairCount': '0',
    'tPairValue': '0',
    'tUnpairedCount': '0',
    'tCurrentScore': '0',
    'tNextStep': '',
    'tRemovedDice': '',
    'tRemainingCount': '0',
    'tFinalScore': '0',
    'tScoreComment': '',
    'tErrorMsg': '',
    'tGroupId': '',
    'tRemoveFace': '',
    'tAvailableFaces': '',
}

dictStrCustomNote = {
    'strDDResult': '【.dd】指令\n二元骰检定结果',
    'strDDError': '【.dd】指令\n检定错误提示',
    'strDifficultyDisplay': '【.dd/.ddr】指令\n难度显示',
    'strHopeResult': '【.dd】指令\n希望结果文本',
    'strFearResult': '【.dd】指令\n恐惧结果文本',
    'strHelperSuccess': '【.dd】指令\n帮助成功提示',
    'strHelperFailNoCard': '【.dd】指令\n帮助失败-无人物卡',
    'strHelperFailNoHope': '【.dd】指令\n帮助失败-希望点不足',
    'strDDRResult': '【.ddr】指令\n反应二元骰检定结果',
    'strGMFearIncrease': '【.dd】指令\nGM恐惧点增加',
    'strGMFearMax': '【.dd】指令\nGM恐惧点达上限',
    'strChallengeReason': '【.dd/.ddr】指令\n挑战原因文本',
    'strGMSet': '【.gm】指令\n设置GM成功',
    'strGMDel': '【.gm】指令\n卸任GM成功',
    'strGMClear': '【.gm】指令\n清除GM成功',
    'strGMError': '【.gm】指令\nGM管理错误',
    'strCookStart': '【.cook】指令\n烹饪游戏开始',
    'strCookContinue': '【.cook】指令\n烹饪游戏继续',
    'strCookEnd': '【.cook】指令\n烹饪游戏结束',
    'strCookError': '【.cook】指令\n烹饪游戏错误',
    'strCookScoreLow': '【.cook】指令\n低分评价',
    'strCookScoreMid': '【.cook】指令\n中等评价',
    'strCookScoreHigh': '【.cook】指令\n高分评价',
    'strCookPairSuccess': '【.cook】指令\n配对成功',
    'strCookPairDetail': '【.cook】指令\n配对详情',
    'strCookPairNone': '【.cook】指令\n无配对',
    'strCookUnpaired': '【.cook】指令\n未配对骰子',
    'strCookAllUsed': '【.cook】指令\n骰子用尽',
    'strCookErrorFormat': '【.cook】指令\n参数格式错误',
    'strCookErrorNoGame': '【.cook】指令\n无进行中游戏',
    'strCookErrorNoDice': '【.cook】指令\n无此骰面',
    'strCookNextStep': '【.cook】指令\n下一步提示',
    'strModifiersDetail': '【.dd】指令\n修饰符详情',
    'strHopeConsume': '【.dd】指令\n希望消耗显示',
    'strHopeConsumeNoMax': '【.dd】指令\n希望消耗显示(无上限)',
    'strHopeWarning': '【.dd】指令\n希望不足警告',
    'strHopeChange': '【.dd】指令\n希望变化显示',
    'strHopeChangeNoMax': '【.dd】指令\n希望变化显示(无上限)',
    'strHopeAlreadyMax': '【.dd】指令\n希望已达上限提示',
    'strPressureChange': '【.dd】指令\n压力变化显示',
    'strPressureChangeNoMax': '【.dd】指令\n压力变化显示(无上限)',
    'strPressureAlreadyZero': '【.dd】指令\n压力已为0提示',
}

dictReplyFields = {
    'strDDResult': {
        'note': '【.dd】二元骰检定结果',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tChallengeReason': {'label': '检定原因片段', 'description': '本次检定的原因展示文本'},
            'tDifficultyDisplay': {'label': '难度显示片段', 'description': '本次检定的难度展示文本'},
            'tDifficulty': {'label': '难度值', 'description': '本次检定设定的难度数值'},
            'tHopeDice': {'label': '希望骰出目', 'description': '希望骰投掷出的点数'},
            'tFearDice': {'label': '恐惧骰出目', 'description': '恐惧骰投掷出的点数'},
            'tModifiersDetail': {'label': '修饰符详情', 'description': '本次生效修饰符汇总文本'},
            'tHopeConsume': {'label': '希望消耗片段', 'description': '经历消耗希望的展示文本'},
            'tHopeWarning': {'label': '希望不足警告', 'description': '跳过修饰符时的警告文本'},
            'tTotalDisplay': {'label': '总点数显示', 'description': '含希望或恐惧标记的总点数'},
            'tHelperInfo': {'label': '帮助者信息', 'description': '各帮助者消耗与结果汇总'},
            'tHopeChange': {'label': '希望变化片段', 'description': '检定后希望点变化的文本'},
            'tGMFearChange': {'label': 'GM恐惧变化', 'description': '恐惧结果时GM恐惧点变化文本'},
            'tPressureChange': {'label': '压力变化片段', 'description': '大成功时压力点变化的文本'},
            'tFinalResultText': {'label': '结果评价文本', 'description': '检定成败与希望恐惧评价文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strChallengeReason': {
        'note': '【.dd / .ddr】检定原因显示片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tReason': {'label': '检定原因', 'description': '用户输入的本次检定原因'},
        },
        'capabilities': ['core_format'],
    },
    'strDifficultyDisplay': {
        'note': '【.dd / .ddr】难度显示片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tDifficulty': {'label': '难度值', 'description': '本次检定设定的目标难度值'},
        },
        'capabilities': ['core_format'],
    },
    'strDDError': {
        'note': '【.dd / .ddr】检定错误提示',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '人物卡名称；若无人物卡，则为用户名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tResult': {'label': '错误原因', 'description': '检定失败的具体错误说明'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strHopeResult': {
        'note': '【.dd / .ddr】希望大于恐惧时的结果文案',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tHopeDice': {'label': '希望骰出目', 'description': '希望骰投掷出的点数'},
            'tFearDice': {'label': '恐惧骰出目', 'description': '恐惧骰投掷出的点数'},
        },
        'capabilities': ['core_format'],
    },
    'strFearResult': {
        'note': '【.dd / .ddr】恐惧大于希望时的结果文案',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tHopeDice': {'label': '希望骰出目', 'description': '希望骰投掷出的点数'},
            'tFearDice': {'label': '恐惧骰出目', 'description': '恐惧骰投掷出的点数'},
        },
        'capabilities': ['core_format'],
    },
    'strModifiersDetail': {
        'note': '【.dd / .ddr】修饰符详情片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tModifiers': {'label': '修饰符列表', 'description': '本次生效的修饰符汇总文本'},
        },
        'capabilities': ['core_format'],
    },
    'strHopeConsume': {
        'note': '【.dd / .ddr】希望消耗显示片段（含上限）',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tConsumed': {'label': '消耗希望数', 'description': '本次经历消耗的希望点数'},
            'tOld': {'label': '原希望值', 'description': '消耗前的希望点数'},
            'tNew': {'label': '新希望值', 'description': '消耗后的剩余希望点数'},
            'tMax': {'label': '希望上限', 'description': '人物卡记录的希望上限'},
        },
        'capabilities': ['core_format'],
    },
    'strHopeConsumeNoMax': {
        'note': '【.dd / .ddr】希望消耗显示片段（无上限）',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tConsumed': {'label': '消耗希望数', 'description': '本次经历消耗的希望点数'},
            'tOld': {'label': '原希望值', 'description': '消耗前的希望点数'},
            'tNew': {'label': '新希望值', 'description': '消耗后的剩余希望点数'},
        },
        'capabilities': ['core_format'],
    },
    'strHopeWarning': {
        'note': '【.dd / .ddr】希望不足跳过修饰符警告片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tSkipped': {'label': '跳过修饰符', 'description': '因希望不足而跳过的修饰符'},
        },
        'capabilities': ['core_format'],
    },
    'strHopeChange': {
        'note': '【.dd】希望点变化片段（含上限）',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tOld': {'label': '原希望值', 'description': '变化前的希望点数'},
            'tNew': {'label': '新希望值', 'description': '变化后的希望点数'},
            'tMax': {'label': '希望上限', 'description': '人物卡记录的希望上限'},
            'tDetail': {'label': '变化说明', 'description': '本次希望增加的数值与来源'},
        },
        'capabilities': ['core_format'],
    },
    'strHopeChangeNoMax': {
        'note': '【.dd】希望点变化片段（无上限）',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tOld': {'label': '原希望值', 'description': '变化前的希望点数'},
            'tNew': {'label': '新希望值', 'description': '变化后的希望点数'},
            'tDetail': {'label': '变化说明', 'description': '本次希望增加的数值与来源'},
        },
        'capabilities': ['core_format'],
    },
    'strHopeAlreadyMax': {
        'note': '【.dd】希望点已达上限提示片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tOld': {'label': '当前希望值', 'description': '当前已达上限的希望点数'},
            'tMax': {'label': '希望上限', 'description': '人物卡记录的希望上限'},
        },
        'capabilities': ['core_format'],
    },
    'strPressureChange': {
        'note': '【.dd】压力点变化片段（含上限）',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tOld': {'label': '原压力值', 'description': '变化前的压力点数'},
            'tNew': {'label': '新压力值', 'description': '变化后的压力点数'},
            'tMax': {'label': '压力上限', 'description': '人物卡记录的压力上限'},
            'tChange': {'label': '变化量', 'description': '带正负号的压力变化数值'},
        },
        'capabilities': ['core_format'],
    },
    'strPressureChangeNoMax': {
        'note': '【.dd】压力点变化片段（无上限）',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tOld': {'label': '原压力值', 'description': '变化前的压力点数'},
            'tNew': {'label': '新压力值', 'description': '变化后的压力点数'},
            'tChange': {'label': '变化量', 'description': '带正负号的压力变化数值'},
        },
        'capabilities': ['core_format'],
    },
    'strPressureAlreadyZero': {
        'note': '【.dd】压力已为 0 时的提示片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
        },
        'capabilities': ['core_format'],
    },
    'strHelperSuccess': {
        'note': '【.dd / .ddr】玩家帮助成功片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tHelperName': {'label': '帮助者名称', 'description': '提供帮助的角色人物卡名称'},
            'tHelperHopeCurrent': {'label': '当前希望', 'description': '帮助后剩余希望及上限显示'},
            'tHelperHopeChange': {'label': '希望消耗过程', 'description': '帮助者希望点扣减计算过程'},
        },
        'capabilities': ['core_format'],
    },
    'strHelperFailNoCard': {
        'note': '【.dd / .ddr】帮助失败（无人物卡）片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tHelperName': {'label': '帮助者名称', 'description': '缺少人物卡的帮助者昵称'},
        },
        'capabilities': ['core_format'],
    },
    'strHelperFailNoHope': {
        'note': '【.dd / .ddr】帮助失败（希望不足）片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tHelperName': {'label': '帮助者名称', 'description': '希望点不足的帮助者角色名称'},
        },
        'capabilities': ['core_format'],
    },
    'strDDRResult': {
        'note': '【.ddr】反应二元骰检定结果',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tChallengeReason': {'label': '检定原因片段', 'description': '本次检定的原因展示文本'},
            'tDifficultyDisplay': {'label': '难度显示片段', 'description': '本次检定的难度展示文本'},
            'tDifficulty': {'label': '难度值', 'description': '本次检定设定的难度数值'},
            'tHopeDice': {'label': '希望骰出目', 'description': '希望骰投掷出的点数'},
            'tFearDice': {'label': '恐惧骰出目', 'description': '恐惧骰投掷出的点数'},
            'tModifiersDetail': {'label': '修饰符详情', 'description': '本次生效修饰符汇总文本'},
            'tHopeConsume': {'label': '希望消耗片段', 'description': '经历消耗希望的展示文本'},
            'tHopeWarning': {'label': '希望不足警告', 'description': '跳过修饰符时的警告文本'},
            'tTotalDisplay': {'label': '总点数显示', 'description': '含希望或恐惧标记的总点数'},
            'tHelperInfo': {'label': '帮助者信息', 'description': '各帮助者消耗与结果汇总'},
            'tFinalResultText': {'label': '结果评价文本', 'description': '检定成败与希望恐惧评价文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strGMFearIncrease': {
        'note': '【.dd】GM恐惧点增加片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tGMName': {'label': 'GM角色名', 'description': '增加恐惧点的GM人物卡名称'},
            'tGMFearOld': {'label': '原恐惧点', 'description': '增加前的GM恐惧点数'},
            'tGMFearNew': {'label': '新恐惧点', 'description': '增加后的GM恐惧点数'},
            'tGMFearDisplay': {'label': '恐惧点显示', 'description': '当前恐惧点及上限展示文本'},
        },
        'capabilities': ['core_format'],
    },
    'strGMFearMax': {
        'note': '【.dd】GM恐惧点达上限片段',
        'fields': {
            'tName': {'label': '人物卡名称', 'description': '当前检定角色的人物卡名称'},
            'tUserName': {'label': '用户名称', 'description': '触发检定的发送者昵称'},
            'tGMName': {'label': 'GM角色名', 'description': '恐惧点达上限的GM人物卡名'},
            'tGMFearOld': {'label': '原恐惧点', 'description': '变更前的GM恐惧点数'},
            'tGMFearNew': {'label': '新恐惧点', 'description': '变更后的GM恐惧点数'},
            'tGMFearDisplay': {'label': '恐惧点显示', 'description': '当前恐惧点及上限展示文本'},
        },
        'capabilities': ['core_format'],
    },
    'strGMSet': {
        'note': '【.gm】设置本群GM成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '设为本群GM的用户昵称'},
            'tCardName': {'label': 'GM人物卡名', 'description': '自动切换的GM人物卡名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strGMDel': {
        'note': '【.gm del】卸任本群GM成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '卸任本群GM的用户昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strGMClear': {
        'note': '【.gm clr】清除本群所有GM记录提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strGMError': {
        'note': '【.gm】GM管理错误提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tResult': {'label': '错误原因', 'description': 'GM管理失败的具体原因'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookStart': {
        'note': '【.cook】开始烹饪游戏结果',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tDiceList': {'label': '出目列表', 'description': '本轮投掷的全部骰子出目'},
            'tRound': {'label': '当前轮次', 'description': '当前烹饪游戏的轮数'},
            'tPairResult': {'label': '配对结果', 'description': '本轮骰子配对与未配对汇总'},
            'tCurrentScore': {'label': '当前风味分', 'description': '当前累计的烹饪风味得分'},
            'tAvailableFaces': {'label': '可移除骰面', 'description': '未配对骰子的可用骰面列表'},
            'tNextStep': {'label': '下一步提示', 'description': '引导继续移除骰子的提示文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookContinue': {
        'note': '【.cook rm】烹饪游戏继续结果',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tRemovedDice': {'label': '已移除骰子', 'description': '本次移除的骰子面数与点数'},
            'tRemainingCount': {'label': '剩余骰子数', 'description': '本轮重新投掷后剩余的骰子数'},
            'tDiceList': {'label': '重投出目', 'description': '剩余未配对骰子的最新出目'},
            'tRound': {'label': '当前轮次', 'description': '当前烹饪游戏的轮数'},
            'tPairResult': {'label': '配对结果', 'description': '本轮骰子配对与未配对汇总'},
            'tCurrentScore': {'label': '当前风味分', 'description': '当前累计的烹饪风味得分'},
            'tAvailableFaces': {'label': '可移除骰面', 'description': '未配对骰子的可用骰面列表'},
            'tNextStep': {'label': '下一步提示', 'description': '引导继续移除骰子的提示文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookEnd': {
        'note': '【.cook rm】烹饪游戏结束结果',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tRemovedDice': {'label': '已移除骰子', 'description': '本次移除的骰子面数与点数'},
            'tRemainingCount': {'label': '剩余骰子数', 'description': '结束时剩余的未配对骰子数'},
            'tDiceList': {'label': '剩余出目', 'description': '结束时剩余未配对骰子出目'},
            'tRound': {'label': '当前轮次', 'description': '结束时的烹饪游戏总轮数'},
            'tPairResult': {'label': '配对结果', 'description': '最后一轮的配对结果汇总'},
            'tFinalScore': {'label': '最终风味分', 'description': '烹饪结束时的最终总风味分'},
            'tScoreComment': {'label': '风味评价', 'description': '根据最终得分生成的评价文案'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookError': {
        'note': '【.cook】烹饪游戏异常错误提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tErrorMsg': {'label': '错误信息', 'description': '烹饪处理异常时的错误说明'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookScoreLow': {
        'note': '【.cook】低分风味评价文案',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tFinalScore': {'label': '最终风味分', 'description': '烹饪结束时的最终总风味分'},
        },
        'capabilities': ['core_format'],
    },
    'strCookScoreMid': {
        'note': '【.cook】中等风味评价文案',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tFinalScore': {'label': '最终风味分', 'description': '烹饪结束时的最终总风味分'},
        },
        'capabilities': ['core_format'],
    },
    'strCookScoreHigh': {
        'note': '【.cook】高分风味评价文案',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tFinalScore': {'label': '最终风味分', 'description': '烹饪结束时的最终总风味分'},
        },
        'capabilities': ['core_format'],
    },
    'strCookPairSuccess': {
        'note': '【.cook】配对成功汇总片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tPairCount': {'label': '配对组数', 'description': '本轮成功配对的骰子组数'},
        },
        'capabilities': ['core_format'],
    },
    'strCookPairDetail': {
        'note': '【.cook】单组配对详情片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tPairValue': {'label': '配对点数', 'description': '该组配对骰子的点数及得分'},
            'tPairCount': {'label': '配对组数', 'description': '本轮成功配对的骰子组数'},
        },
        'capabilities': ['core_format'],
    },
    'strCookPairNone': {
        'note': '【.cook】本轮无配对提示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format'],
    },
    'strCookUnpaired': {
        'note': '【.cook】未配对骰子数量片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tUnpairedCount': {'label': '未配对数量', 'description': '本轮未能配对的骰子颗数'},
        },
        'capabilities': ['core_format'],
    },
    'strCookAllUsed': {
        'note': '【.cook】骰子全部配对用尽提示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format'],
    },
    'strCookErrorFormat': {
        'note': '【.cook】参数格式错误提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookErrorNoGame': {
        'note': '【.cook rm】无进行中烹饪游戏提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookErrorNoDice': {
        'note': '【.cook rm】未找到指定骰面提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tRemoveFace': {'label': '目标骰面', 'description': '请求移除但不存在的骰子面数'},
            'tAvailableFaces': {'label': '可移除骰面', 'description': '当前允许移除的骰面列表'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strCookNextStep': {
        'note': '【.cook】下一步操作提示片段',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAvailableFaces': {'label': '可移除骰面', 'description': '当前允许移除的骰面列表'},
        },
        'capabilities': ['core_format'],
    },
}

dictHelpDocTemp = {
    '匕首之心': '''【匕首之心模块 - 总帮助】

本模块提供Daggerheart跑团规则的检定系统。

可用命令：
• .dd - 二元骰检定
• .ddr - 反应二元骰检定
• .gm - GM管理
• .cook - 烹饪游戏

详细帮助：
• .help dd - 查看二元骰检定详细说明
• .help ddr - 查看反应二元骰详细说明
• .help gm - 查看GM管理详细说明
• .help cook - 查看烹饪游戏详细说明
• .help dhst - 查看本插件使用说明''',

    'dd': '''【二元骰检定】
支持新版本Core时，Markdown回复中的骰点结果会按代码保护。
.dd [n/m] [修饰符...] [原因]

参数说明：
- n/m：希望骰n面/恐惧骰m面（默认12/12）
- 修饰符类型：
  • ±属性名：使用角色属性值
  • ±经历名：使用具名经历（消耗1点希望）
  • ±经历[N]/±[N]经历：匿名经历（默认+2，消耗1点希望）
  • ±[N]优势/±[N]adv：优势骰（投N个d6取最高）
  • ±[N]劣势/±[N]dis：劣势骰（投N个d6取最低，取负）
  • ±[N]dM：额外骰子
  • ±N：常量修饰符
  • @玩家名：玩家帮助增加优势骰（消耗帮助者1点希望，最多5人）
  • #[N] 或 [N]：设定难度

检定结果：
- 希望骰 = 恐惧骰：大成功（希望+1，压力-1）
- 希望骰 > 恐惧骰：希望结果（希望+1）
- 希望骰 < 恐惧骰：恐惧结果（GM恐惧+1）
- 总点数 > 难度：成功
- 总点数 < 难度：失败

示例：
.dd +敏捷 推门
.dd 12/20 +力量+优势 #15
.dd +锻造-劣势 @Alice [12] 修理武器''',

    'ddr': '''【反应二元骰检定】
.ddr [n/m] [修饰符...] [原因]

说明：与.dd命令相同，但不增加/减少希望/恐惧点，大成功也不减少压力值。
主要用于反应性检定，只消耗希望但不获得希望。

参数格式和规则与.dd完全相同。''',

    'gm': '''【GM管理】
.gm          - 设置当前用户为本群GM
.gm del      - 卸任当前用户的本群GM职位
.gm clr/clear - 清除本群所有GM记录

说明：
- 设置为GM后会自动创建/切换至名为"gm_dh_用户名"的人物卡
- 人物卡自动套用"dhgm"模板
- 当玩家投出恐惧结果时，GM恐惧点自动+1
- GM恐惧点存储在GM人物卡的技能中''',

    'cook': '''【烹饪游戏】
支持新版本Core时，Markdown回复中的骰点结果会按代码保护。
.cook [ndm]+[ndm]+...  - 开始新游戏
.cook rm [骰面]         - 移除骰子

游戏规则：
1. 投掷所有骰子
2. 相同点数的骰子可以两两配对得分
3. 配对成功得分 = 骰子点数
4. 未配对的骰子可以移除一个，剩余骰子重新投掷
5. 剩余 ≤2 个骰子时游戏结束

得分评价：
- < 4分：低分评价
- 4-10分：中等评价
- > 10分：高分评价

示例：
.cook 3d6+6d2
.cook rm 6
.cook rm 2''',

    'dhst':'''【匕首之心跑团数据录入帮助文档】
1、将骰子拉入群聊后，请先使用[.set temp dh]，让本群套用模板（只需输入一次，其他人无需再输入）
2、让GM和玩家均输入[.sn auto on]，让双方名片数据能够自动变化。
3、GM请使用命令[.gm]添加自身为本群GM，一个群内可以有多个GM
4、玩家在填写完角色卡并审核通过后，输入这样的命令：[.st 人物名-技能名1技能值1技能名2技能值2技能名3技能值3……]录入数据。
5、玩家输入[.sn]或者[.sn template]，改变名片格式。''',

    'dh': '&匕首之心',
    'Daggerheart': '&匕首之心',
    '匕心': '&匕首之心',
}
