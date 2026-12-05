# -*- encoding: utf-8 -*-
'''
安价插件自定义文本。
'''

import OlivOS
import OlivaDiceCore
import OlivaDiceAnKa

dictStrCustomDict = {}

dictStrCustom = {
    'strAnkaNoData': '本群暂无安价。你可以用 .anka create 创建。',
    'strAnkaNoActive': '当前没有活跃安价。你可以用 .anka on 开启一个。',
    'strAnkaListTitle': '本群安价列表：',
    'strAnkaListLine': '- {tAnkaName} (选项:{tAnkaCount}){tAnkaCurrent}{tAnkaActive}',

    'strAnkaCreateOn': '已创建/开启安价[{tAnkaName}]，并切换为当前安价。',
    'strAnkaOffSuccess': '已关闭当前活跃安价[{tAnkaName}]。',
    'strAnkaOffNoActive': '当前没有活跃安价可关闭。',
    'strAnkaSetUsage': '用法：.anka set [安价名字]',
    'strAnkaSetNotFound': '未找到安价[{tAnkaQueryName}]。',
    'strAnkaSetRecommend': '请从推荐候选中选择要切换的安价\n{tSearchResult}',
    'strAnkaSetSuccess': '已切换当前安价为[{tAnkaName}]。',

    'strAnkaAddUsage': '用法：.anka add (安价名字) [选项内容]',
    'strAnkaOptionEmpty': '选项内容不能为空。',
    'strAnkaAddSuccess': '已向安价[{tAnkaName}]添加选项 #{tAnkaIndex}：{tAnkaOption}',

    'strAnkaRmUsage': '用法：.anka rm (安价名字) [第几个选项]',
    'strAnkaNotExist': '安价[{tAnkaName}]不存在。',
    'strAnkaNoOptionToRm': '安价[{tAnkaName}]没有可删除的选项。',
    'strAnkaRmIndexNotNumber': '删除序号必须是阿拉伯数字。',
    'strAnkaRmIndexOutOfRange': '序号超出范围，当前共有 {tAnkaCount} 个选项。',
    'strAnkaRmSuccess': '已从安价[{tAnkaName}]删除第{tAnkaIndex}个选项：{tAnkaOption}',

    'strAnkaEndNotFound': '未找到安价[{tAnkaQueryName}]。',
    'strAnkaEndSuccess': '已删除安价[{tAnkaName}]。',
    'strAnkaClrSuccess': '已清空安价[{tAnkaName}]的全部选项。',

    'strAnkaDrawNotFound': '未找到安价[{tAnkaQueryName}]。',
    'strAnkaNoOptionToDraw': '安价[{tAnkaName}]没有可抽取的选项。',
    'strAnkaDrawErrNoCount': '选项数量不足。',
    'strAnkaDrawErrOneDice': 'onedice异常：{tAnkaError}',
    'strAnkaDrawErrOneDiceResult': 'onedice结果异常。',
    'strAnkaDrawWithReturn': '安价[{tAnkaName}]抽取结果：#{tAnkaIndex} {tAnkaOption}',
    'strAnkaDrawNoReturn': '安价[{tAnkaName}]抽取结果（不放回）：#{tAnkaIndex} {tAnkaOption}\n已移除该选项，剩余 {tAnkaCount} 项。',
    'strAnkaDrawMultiTitle': '安价[{tAnkaName}]抽取结果（共{tAnkaDrawCount}次）：',
    'strAnkaDrawMultiLine': '{tAnkaHistoryNo}. #{tAnkaIndex} {tAnkaOption}',
    'strAnkaDrawMultiTailNoReturn': '已移除 {tAnkaDrawCount} 项，剩余 {tAnkaCount} 项。',

    'strAnkaHistoryUsage': '用法：.anka history (安价名字) (条数)',
    'strAnkaHistoryNotFound': '未找到安价[{tAnkaQueryName}]。',
    'strAnkaNoHistory': '安价[{tAnkaName}]暂无抽取历史。',
    'strAnkaHistoryTitle': '安价[{tAnkaName}]抽取历史（显示最近{tAnkaHistoryShow}条 / 共{tAnkaHistoryTotal}条）：',
    'strAnkaHistoryLine': '{tAnkaHistoryNo}. [{tAnkaHistoryTime}] ({tAnkaHistoryMode}) #{tAnkaIndex} {tAnkaOption} - {tAnkaHistoryUser}',

    'strAnkaShowNotFound': '未找到安价[{tAnkaQueryName}]。',
    'strAnkaNoOptionToShow': '安价[{tAnkaName}]当前没有选项。',
    'strAnkaShowTitle': '安价[{tAnkaName}]选项列表（共{tAnkaCount}项）：',
    'strAnkaShowLine': '{tAnkaIndex}. {tAnkaOption}',

    'strAnkaListEmpty': '本群暂无安价。',
    'strAnkaUnknownSubCommand': '未知子命令。可用：create/on, off, set, add, rm, del/end/clr, draw, show, history, list'
}

dictStrConst = {
}

dictGValue = {
}

dictTValue = {
    'tAnkaName': 'default',
    'tAnkaQueryName': 'default',
    'tAnkaCount': '0',
    'tAnkaCurrent': '',
    'tAnkaActive': '',
    'tAnkaIndex': '1',
    'tAnkaOption': '',
    'tAnkaError': '',
    'tAnkaHistoryNo': '1',
    'tAnkaHistoryTime': '1970-01-01 00:00:00',
    'tAnkaHistoryMode': '放回',
    'tAnkaHistoryUser': '玩家',
    'tAnkaHistoryTotal': '0',
    'tAnkaHistoryShow': '0',
    'tAnkaDrawCount': '1'
}

dictStrCustomNote = {
    'strAnkaNoData': '【.anka】指令\n当前群没有安价时的提示',
    'strAnkaNoActive': '【.anka 通用】指令\n当前没有活跃安价时的提示',
    'strAnkaListTitle': '【.anka / .anka list】指令\n安价列表标题',
    'strAnkaListLine': '【.anka / .anka list】指令\n安价列表明细',
    'strAnkaCreateOn': '【.anka create / .anka on】指令\n创建或开启安价后的提示',
    'strAnkaOffSuccess': '【.anka off】指令\n关闭当前活跃安价成功提示',
    'strAnkaOffNoActive': '【.anka off】指令\n没有活跃安价可关闭时的提示',
    'strAnkaSetUsage': '【.anka set】指令\n切换安价命令用法提示',
    'strAnkaSetNotFound': '【.anka set】指令\n未找到目标安价时的提示',
    'strAnkaSetRecommend': '【.anka set】指令\n模糊匹配推荐提示',
    'strAnkaSetSuccess': '【.anka set】指令\n切换安价成功提示',
    'strAnkaAddUsage': '【.anka add】指令\n添加选项命令用法提示',
    'strAnkaOptionEmpty': '【.anka add】指令\n选项内容为空时的提示',
    'strAnkaAddSuccess': '【.anka add】指令\n添加选项成功提示',
    'strAnkaRmUsage': '【.anka rm】指令\n删除选项命令用法提示',
    'strAnkaNotExist': '【安价通用】提示\n目标安价不存在时的提示',
    'strAnkaNoOptionToRm': '【.anka rm】指令\n没有可删除选项时的提示',
    'strAnkaRmIndexNotNumber': '【.anka rm】指令\n删除序号不是阿拉伯数字时的提示',
    'strAnkaRmIndexOutOfRange': '【.anka rm】指令\n删除序号越界时的提示',
    'strAnkaRmSuccess': '【.anka rm】指令\n删除选项成功提示',
    'strAnkaEndNotFound': '【.anka del / end / clr】指令\n未找到目标安价时的提示',
    'strAnkaEndSuccess': '【.anka del / end】指令\n删除安价成功提示',
    'strAnkaClrSuccess': '【.anka clr】指令\n清空安价选项成功提示',
    'strAnkaDrawNotFound': '【.anka draw】指令\n未找到目标安价时的提示',
    'strAnkaNoOptionToDraw': '【.anka draw】指令\n没有可抽取选项时的提示',
    'strAnkaDrawErrNoCount': '【.anka draw】指令\n选项数量不足时的提示',
    'strAnkaDrawErrOneDice': '【.anka draw】指令\nonedice掷骰异常提示',
    'strAnkaDrawErrOneDiceResult': '【.anka draw】指令\nonedice结果异常提示',
    'strAnkaDrawWithReturn': '【.anka draw】指令\n放回抽取结果提示',
    'strAnkaDrawNoReturn': '【.anka draw】指令\n不放回抽取结果提示',
    'strAnkaDrawMultiTitle': '【.anka draw】指令\n多次抽取结果标题',
    'strAnkaDrawMultiLine': '【.anka draw】指令\n多次抽取结果明细',
    'strAnkaDrawMultiTailNoReturn': '【.anka draw】指令\n多次不放回抽取尾部提示',
    'strAnkaHistoryUsage': '【.anka history】指令\n查看历史命令用法提示',
    'strAnkaHistoryNotFound': '【.anka history】指令\n未找到目标安价时的提示',
    'strAnkaNoHistory': '【.anka history】指令\n没有历史记录时的提示',
    'strAnkaHistoryTitle': '【.anka history】指令\n历史记录标题',
    'strAnkaHistoryLine': '【.anka history】指令\n历史记录明细',
    'strAnkaShowNotFound': '【.anka show】指令\n未找到目标安价时的提示',
    'strAnkaNoOptionToShow': '【.anka show】指令\n没有可展示选项时的提示',
    'strAnkaShowTitle': '【.anka show】指令\n选项列表标题',
    'strAnkaShowLine': '【.anka show】指令\n选项列表明细',
    'strAnkaListEmpty': '【.anka list】指令\n安价列表为空时的提示',
    'strAnkaUnknownSubCommand': '【.anka】指令\n子命令不存在时的提示'
}

dictReplyFields = {
    'strAnkaNoData': {
        'note': '【.anka】当前群没有安价时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaNoActive': {
        'note': '【.anka】当前没有活跃安价时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaListTitle': {
        'note': '【.anka / .anka list】安价列表标题',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaListLine': {
        'note': '【.anka / .anka list】安价列表明细行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '该条安价的名称'},
            'tAnkaCount': {'label': '选项数量', 'description': '该条安价当前的选项总数'},
            'tAnkaCurrent': {'label': '当前标记', 'description': '选中为当前安价时的标记文本'},
            'tAnkaActive': {'label': '状态标记', 'description': '处于编辑中状态时的标记文本'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaCreateOn': {
        'note': '【.anka create / on】创建或开启安价成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '已创建或开启的安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaOffSuccess': {
        'note': '【.anka off】关闭当前活跃安价成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '已关闭的安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaOffNoActive': {
        'note': '【.anka off】没有活跃安价可关闭时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaSetUsage': {
        'note': '【.anka set】切换安价用法提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaSetNotFound': {
        'note': '【.anka set】未找到目标安价时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaQueryName': {'label': '查询名称', 'description': '用户输入的安价查询名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaSetRecommend': {
        'note': '【.anka set】模糊匹配候选推荐提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaQueryName': {'label': '查询名称', 'description': '用户输入的安价查询名称'},
            'tSearchResult': {'label': '候选列表', 'description': '带编号的模糊匹配候选列表'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaSetSuccess': {
        'note': '【.anka set】切换当前安价成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '切换后的当前安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaAddUsage': {
        'note': '【.anka add】添加选项用法提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaOptionEmpty': {
        'note': '【.anka add】选项内容为空时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaAddSuccess': {
        'note': '【.anka add】添加选项成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '添加选项的目标安价名称'},
            'tAnkaIndex': {'label': '选项序号', 'description': '新增选项的编号'},
            'tAnkaOption': {'label': '选项内容', 'description': '新添加的选项文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaRmUsage': {
        'note': '【.anka rm】删除选项用法提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaNotExist': {
        'note': '【.anka】目标安价不存在时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '不存在的目标安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaNoOptionToRm': {
        'note': '【.anka rm】安价没有可删除选项时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '当前操作的目标安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaRmIndexNotNumber': {
        'note': '【.anka rm】删除序号非数字时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaRmIndexOutOfRange': {
        'note': '【.anka rm】删除序号超出范围时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaCount': {'label': '选项总数', 'description': '当前安价的选项总数'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaRmSuccess': {
        'note': '【.anka rm】删除选项成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '删除选项的目标安价名称'},
            'tAnkaIndex': {'label': '选项序号', 'description': '被删除选项的原编号'},
            'tAnkaOption': {'label': '选项内容', 'description': '被删除的选项文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaEndNotFound': {
        'note': '【.anka del / end / clr】未找到目标安价提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaQueryName': {'label': '查询名称', 'description': '用户输入的安价查询名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaEndSuccess': {
        'note': '【.anka del / end】删除安价成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '已删除的安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaClrSuccess': {
        'note': '【.anka clr】清空安价选项成功提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '已清空选项的安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawNotFound': {
        'note': '【.anka draw】未找到目标安价时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaQueryName': {'label': '查询名称', 'description': '用户输入的安价查询名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaNoOptionToDraw': {
        'note': '【.anka draw】没有可抽取选项时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '尝试抽取的目标安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawErrNoCount': {
        'note': '【.anka draw】选项数量不足时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawErrOneDice': {
        'note': '【.anka draw】掷骰异常提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaError': {'label': '错误详情', 'description': '掷骰返回的具体错误信息'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawErrOneDiceResult': {
        'note': '【.anka draw】掷骰结果异常提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawWithReturn': {
        'note': '【.anka draw】单次放回抽取结果',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '本次抽取的目标安价名称'},
            'tAnkaIndex': {'label': '中选序号', 'description': '抽中选项的编号'},
            'tAnkaOption': {'label': '中选内容', 'description': '抽中的选项文本'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawNoReturn': {
        'note': '【.anka draw】单次不放回抽取结果',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '本次抽取的目标安价名称'},
            'tAnkaIndex': {'label': '中选序号', 'description': '抽中选项的编号'},
            'tAnkaOption': {'label': '中选内容', 'description': '抽中的选项文本'},
            'tAnkaCount': {'label': '剩余数量', 'description': '移除抽中项后剩余的选项数'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaDrawMultiTitle': {
        'note': '【.anka draw】多次抽取结果标题',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '本次抽取的目标安价名称'},
            'tAnkaDrawCount': {'label': '抽取次数', 'description': '本次连续抽取的总次数'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaDrawMultiLine': {
        'note': '【.anka draw】多次抽取结果明细行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '本次抽取的目标安价名称'},
            'tAnkaDrawCount': {'label': '抽取次数', 'description': '本次连续抽取的总次数'},
            'tAnkaHistoryNo': {'label': '结果序号', 'description': '本次多次抽取的顺序编号'},
            'tAnkaIndex': {'label': '中选序号', 'description': '抽中选项的编号'},
            'tAnkaOption': {'label': '中选内容', 'description': '抽中的选项文本'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaDrawMultiTailNoReturn': {
        'note': '【.anka draw】多次不放回抽取尾部提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '本次抽取的目标安价名称'},
            'tAnkaDrawCount': {'label': '抽取次数', 'description': '本次移除的选项次数'},
            'tAnkaCount': {'label': '剩余数量', 'description': '抽取后剩余的选项总数'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaHistoryUsage': {
        'note': '【.anka his】查看历史用法预留文案',
        'fields': {},
        'capabilities': [],
    },
    'strAnkaHistoryNotFound': {
        'note': '【.anka his】未找到目标安价时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaQueryName': {'label': '查询名称', 'description': '用户输入的安价查询名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaNoHistory': {
        'note': '【.anka his】没有抽取历史时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '暂无历史记录的安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaHistoryTitle': {
        'note': '【.anka his】抽取历史标题',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '查询历史的目标安价名称'},
            'tAnkaHistoryShow': {'label': '显示条数', 'description': '本次展示的历史记录条数'},
            'tAnkaHistoryTotal': {'label': '历史总数', 'description': '该安价累计的历史记录总数'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaHistoryLine': {
        'note': '【.anka his】抽取历史明细行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '所属安价的名称'},
            'tAnkaHistoryNo': {'label': '记录序号', 'description': '当前历史条目的列表编号'},
            'tAnkaHistoryTime': {'label': '抽取时间', 'description': '该次抽取发生的时间文本'},
            'tAnkaHistoryMode': {'label': '抽取模式', 'description': '放回或不放回的模式标签'},
            'tAnkaIndex': {'label': '中选序号', 'description': '该次抽中选项的编号'},
            'tAnkaOption': {'label': '中选内容', 'description': '该次抽中的选项文本'},
            'tAnkaHistoryUser': {'label': '抽取者', 'description': '执行该次抽取的用户信息'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaShowNotFound': {
        'note': '【.anka show】未找到目标安价时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaQueryName': {'label': '查询名称', 'description': '用户输入的安价查询名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaNoOptionToShow': {
        'note': '【.anka show】没有可展示选项时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '当前查看的目标安价名称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaShowTitle': {
        'note': '【.anka show】选项列表标题',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '当前查看的目标安价名称'},
            'tAnkaCount': {'label': '选项总数', 'description': '该安价当前的选项总数'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaShowLine': {
        'note': '【.anka show】选项列表明细行',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
            'tAnkaName': {'label': '安价名称', 'description': '所属安价的名称'},
            'tAnkaIndex': {'label': '选项序号', 'description': '该选项的编号'},
            'tAnkaOption': {'label': '选项内容', 'description': '该选项的文本内容'},
        },
        'capabilities': ['core_format'],
    },
    'strAnkaListEmpty': {
        'note': '【.anka list】安价列表为空时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
    'strAnkaUnknownSubCommand': {
        'note': '【.anka】子命令不存在时的提示',
        'fields': {
            'tName': {'label': '发送者名称', 'description': '触发指令的发送者名称'},
            'tUserName': {'label': '用户名称', 'description': '触发指令的发送者昵称'},
        },
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
}

dictHelpDocTemp = {
    'anka': '''【安价插件】
前缀可以是 .anka 或 .安价 或 .ak
.anka create/on (安价名字)
    创建安价并切换为当前活跃安价；已存在则继续该安价。不填名字默认 default。
.anka off
    关闭当前活跃安价。
.anka set [安价名字]
    切换当前安价，支持模糊匹配。
.anka add (安价名字) [选项内容]
    向指定安价（或当前安价）添加选项。
.anka rm (安价名字) [第几个选项]
    删除指定序号选项（从 1 开始）。
.anka del/end (安价名字)
    删除指定安价。
.anka clr (安价名字)
    清空指定安价的选项，不删除该安价。
.anka draw (安价名字) (次数) [不放回参数]
    抽取选项。默认放回、默认1次；支持“不放回/nr/noreturn/remove/pop”。
.anka show (安价名字)
    查看安价所有选项。
.anka his (安价名字) (条数)
    查看安价抽取历史；条数可选，默认20。
.anka list
    查看本群安价列表。''',
    '安价': '&anka',
    'ak': '&anka'
}
