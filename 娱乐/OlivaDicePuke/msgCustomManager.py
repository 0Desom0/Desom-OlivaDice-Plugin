# -*- encoding: utf-8 -*-
'''
@File      :   msgCustomManager.py
@Author    :   Desom-fu
@Contact   :   Desom233@outlook.com
@License   :   AGPL
@Copyright :   (C) 2020-2021, OlivOS-Team
@Desc      :   None
'''

import OlivOS
import OlivaDiceCore
import OlivaDicePuke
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
        for dictStrCustom_this in OlivaDicePuke.msgCustom.dictStrCustom:
            if dictStrCustom_this not in OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this]:
                OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this][dictStrCustom_this] = OlivaDicePuke.msgCustom.dictStrCustom[dictStrCustom_this]
        for dictHelpDoc_this in OlivaDicePuke.msgCustom.dictHelpDocTemp:
            if dictHelpDoc_this not in OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this]:
                OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this][dictHelpDoc_this] = OlivaDicePuke.msgCustom.dictHelpDocTemp[dictHelpDoc_this]
        if has_NativeGUI:
            for dictStrCustomNote_this in OlivaDicePuke.msgCustom.dictStrCustomNote:
                if dictStrCustomNote_this not in OlivaDiceNativeGUI.msgCustom.dictStrCustomNote:
                    OlivaDiceNativeGUI.msgCustom.dictStrCustomNote[dictStrCustomNote_this] = OlivaDicePuke.msgCustom.dictStrCustomNote[dictStrCustomNote_this]   
    OlivaDiceCore.msgCustom.dictStrConst.update(OlivaDicePuke.msgCustom.dictStrConst)
    OlivaDiceCore.msgCustom.dictGValue.update(OlivaDicePuke.msgCustom.dictGValue)
    OlivaDiceCore.msgCustom.dictTValue.update(OlivaDicePuke.msgCustom.dictTValue)
    if has_NativeGUI:
        OlivaDiceNativeGUI.msgCustom.dictStrCustomNote.update(OlivaDicePuke.msgCustom.dictStrCustomNote)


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
            register('OlivaDicePuke', OlivaDicePuke.msgCustom.dictReplyFields)
        except Exception as exc:
            Proc.log(3, 'OlivaDicePuke: %s 回复字段说明注册失败：%s' % (namespace, exc))
