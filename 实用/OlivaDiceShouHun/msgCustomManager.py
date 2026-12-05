# -*- encoding: utf-8 -*-
'''
@File      :   msgCustomManager.py
@Author    :   Desom-fu
@Contact   :   desom233@outlook.com
@License   :   AGPL
@Copyright :   (C) 2020-2021, OlivOS-Team
@Desc      :   None
'''

import OlivOS
import OlivaDiceCore
import OlivaDiceShouHun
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
        for dictStrCustom_this in OlivaDiceShouHun.msgCustom.dictStrCustom:
            if dictStrCustom_this not in OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this]:
                OlivaDiceCore.msgCustom.dictStrCustomDict[bot_info_dict_this][dictStrCustom_this] = OlivaDiceShouHun.msgCustom.dictStrCustom[dictStrCustom_this]
        if has_NativeGUI:
            for dictStrCustomNote_this in OlivaDiceShouHun.msgCustom.dictStrCustomNote:
                if dictStrCustomNote_this not in OlivaDiceNativeGUI.msgCustom.dictStrCustomNote:
                    OlivaDiceNativeGUI.msgCustom.dictStrCustomNote[dictStrCustomNote_this] = OlivaDiceShouHun.msgCustom.dictStrCustomNote[dictStrCustomNote_this]
        for dictHelpDoc_this in OlivaDiceShouHun.msgCustom.dictHelpDocTemp:
            if dictHelpDoc_this not in OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this]:
                OlivaDiceCore.helpDocData.dictHelpDoc[bot_info_dict_this][dictHelpDoc_this] = OlivaDiceShouHun.msgCustom.dictHelpDocTemp[dictHelpDoc_this]
    OlivaDiceCore.msgCustom.dictStrConst.update(OlivaDiceShouHun.msgCustom.dictStrConst)
    OlivaDiceCore.msgCustom.dictGValue.update(OlivaDiceShouHun.msgCustom.dictGValue)
    OlivaDiceCore.msgCustom.dictTValue.update(OlivaDiceShouHun.msgCustom.dictTValue)
    if has_NativeGUI:
        OlivaDiceNativeGUI.msgCustom.dictStrCustomNote.update(OlivaDiceShouHun.msgCustom.dictStrCustomNote)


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
            register('OlivaDiceShouHun', OlivaDiceShouHun.msgCustom.dictReplyFields)
        except Exception as exc:
            Proc.log(3, 'OlivaDiceShouHun: %s 回复字段说明注册失败：%s' % (namespace, exc))