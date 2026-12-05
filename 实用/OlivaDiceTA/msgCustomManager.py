# -*- encoding: utf-8 -*-
'''
这里不要动，这是msgCustom.py的自定义回复管理器，是往GUI中注入自定义回复的地方。
'''

import OlivOS
import OlivaDiceCore
import OlivaDiceTA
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
        for dictStrCustom_this in OlivaDiceTA.msgCustom.dictStrCustom:
            if dictStrCustom_this not in OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this]:
                OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this][dictStrCustom_this] = OlivaDiceTA.msgCustom.dictStrCustom[dictStrCustom_this]
        for dictHelpDoc_this in OlivaDiceTA.msgCustom.dictHelpDocTemp:
            if dictHelpDoc_this not in OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this]:
                OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this][dictHelpDoc_this] = OlivaDiceTA.msgCustom.dictHelpDocTemp[dictHelpDoc_this]
        if has_NativeGUI:
            for dictStrCustomNote_this in OlivaDiceTA.msgCustom.dictStrCustomNote:
                if dictStrCustomNote_this not in OlivaDiceNativeGUI.msgCustom.dictStrCustomNote:
                    OlivaDiceNativeGUI.msgCustom.dictStrCustomNote[dictStrCustomNote_this] = OlivaDiceTA.msgCustom.dictStrCustomNote[dictStrCustomNote_this]   
    OlivaDiceCore.msgCustom.dictStrConst.update(OlivaDiceTA.msgCustom.dictStrConst)
    OlivaDiceCore.msgCustom.dictGValue.update(OlivaDiceTA.msgCustom.dictGValue)
    OlivaDiceCore.msgCustom.dictTValue.update(OlivaDiceTA.msgCustom.dictTValue)
    if has_NativeGUI:
        OlivaDiceNativeGUI.msgCustom.dictStrCustomNote.update(OlivaDiceTA.msgCustom.dictStrCustomNote)

def formatReplySTR(tmp_str, dictTValue):
    """
    格式化回复字符串，替换其中的模板变量
    """
    return OlivaDiceCore.msgCustomManager.formatReplySTR(tmp_str, dictTValue)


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
            register('OlivaDiceTA', OlivaDiceTA.msgCustom.dictReplyFields)
        except Exception as exc:
            Proc.log(3, 'OlivaDiceTA: %s 回复字段说明注册失败：%s' % (namespace, exc))