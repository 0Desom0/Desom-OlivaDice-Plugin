# -*- encoding: utf-8 -*-
'''
这里写你的自定义回复
'''

import OlivOS
import OlivaDiceCore
import YourPluginName

dictStrCustomDict = {}

dictStrCustom = {
    'strTemple': '这里写自定义回复',
}

dictStrConst = {
}

dictGValue = {
}

dictTValue = {
    'tTempleResult': '这里写默认值'
}

dictStrCustomNote = {
    'strTemple': '【temple】命令\n这里写自定义回复对应的说明',
}

# WebUI 字段说明：每条回复独立声明完整 fields；声明不赋值，也不改变已保存的回复。
# 姓名和结果以 msgReply.py 的实际赋值为准；新增命令时同步维护对应条目。
dictReplyFields = {
    'strTemple': {
        'note': '【testcommand / testcommand2】示例命令的回复',
        'fields': {
            'tName': {
                'label': '当前对象名称',
                'description': '本模板入口取发送者名称，不读取人物卡；命令内部若覆盖则使用覆盖后的名称',
            },
            'tUserName': {
                'label': '用户昵称',
                'description': '触发示例命令的用户昵称，由本模板入口取发送者名称',
            },
            'tTempleResult': {
                'label': '示例结果',
                'description': '示例命令发送前写入的结果文本；当前示例固定为 123456',
            },
        },
        # 示例使用 Core formatReplySTR 格式化，并由 replyMsg 进入 Core 分条发送流程。
        # 改用其他格式化或发送方式时，应移除不再支持的能力，不能仅凭消息正文声明分条。
        'capabilities': ['core_format', 'message_output', 'message_split'],
    },
}

dictHelpDocTemp = {
    'help参考': '''【help参考】
这是一个help模板，您可以在这里添加你想写的help。''',
}
