# -*- encoding: utf-8 -*-
'''
这里是 msgCustom.py 的自定义回复管理器，保留 NativeGUI 注入并可选注册 WebUI 字段说明。
'''

import OlivOS
import OlivaDiceCore
import YourPluginName
import os
import json
import sys

has_NativeGUI = False
try:
    import OlivaDiceNativeGUI
    has_NativeGUI = True
except ImportError:
    has_NativeGUI = False

def initMsgCustom(bot_info_dict):
    for bot_info_dict_this in bot_info_dict:
        if bot_info_dict_this not in OlivaDiceCore.msgCustom.dictStrCustomDict:
            OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this] = {}
        for dictStrCustom_this in YourPluginName.msgCustom.dictStrCustom:
            if dictStrCustom_this not in OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this]:
                OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this][dictStrCustom_this] = YourPluginName.msgCustom.dictStrCustom[dictStrCustom_this]
        for dictHelpDoc_this in YourPluginName.msgCustom.dictHelpDocTemp:
            if dictHelpDoc_this not in OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this]:
                OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this][dictHelpDoc_this] = YourPluginName.msgCustom.dictHelpDocTemp[dictHelpDoc_this]
        if has_NativeGUI:
            for dictStrCustomNote_this in YourPluginName.msgCustom.dictStrCustomNote:
                if dictStrCustomNote_this not in OlivaDiceNativeGUI.msgCustom.dictStrCustomNote:
                    OlivaDiceNativeGUI.msgCustom.dictStrCustomNote[dictStrCustomNote_this] = YourPluginName.msgCustom.dictStrCustomNote[dictStrCustomNote_this]   
    OlivaDiceCore.msgCustom.dictStrConst.update(YourPluginName.msgCustom.dictStrConst)
    OlivaDiceCore.msgCustom.dictGValue.update(YourPluginName.msgCustom.dictGValue)
    OlivaDiceCore.msgCustom.dictTValue.update(YourPluginName.msgCustom.dictTValue)
    if has_NativeGUI:
        OlivaDiceNativeGUI.msgCustom.dictStrCustomNote.update(YourPluginName.msgCustom.dictStrCustomNote)


def register_webui_reply_fields(Proc):
    """只向已启用且支持 v1 接口的 WebUI 注册；不主动加载 WebUI。"""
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
            # 重命名插件时，此 owner 与 app.json 的 namespace 一并替换。
            register('YourPluginName', YourPluginName.msgCustom.dictReplyFields)
        except (TypeError, ValueError) as exc:
            Proc.log(3, 'YourPluginName: %s 回复字段说明注册失败：%s' % (namespace, exc))
