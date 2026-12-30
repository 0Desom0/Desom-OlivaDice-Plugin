# -*- encoding: utf-8 -*-
"""IWannaSearch 静态配置。"""

import os

plugin_name = 'IWannaSearch'

menu_title_open_config = '打开插件配置'
menu_event_open_config = 'IWannaSearch_Menu_001'
webui_event = 'IWannaSearch_WebUI_Config'

plugin_data_dir = os.path.join('plugin', 'data', plugin_name)

global_config_file_name = 'global_config.json'
bot_config_file_name = 'bot_config.json'
message_custom_file_name = 'message_custom.json'
message_variable_file_name = 'message_variable.json'
storage_folder_name = 'storage'

allowed_prefix_list = ['.', '。', '/']

# 导入导出与回复词长度上限，GUI 与 WebUI 共用。
json_import_max_keys = 5000
message_custom_key_max_length = 200
message_custom_value_max_length = 32768

api_default_base_url = 'https://fangame-archive.com'
api_timeout_seconds = 12
api_timeout_min = 3
api_timeout_max = 60
result_page_size = 8
result_page_size_min = 1
result_page_size_max = 50
selection_timeout_seconds = 300
selection_timeout_min = 30
selection_timeout_max = 3600

download_size_limit_bytes = 200 * 1024 * 1024
download_chunk_size_bytes = 1024 * 1024
download_concurrency_default = 5
download_concurrency_min = 1
download_concurrency_max = 100
download_temp_folder_name = 'downloads'

gui_window_title = 'IWannaSearch 设置面板'
gui_global_tab_title = '全局配置'
gui_bot_tab_title = 'Bot 配置'

default_global_config = {
    'global_enable_switch': True,
    'global_debug_mode_switch': False,
    'api_base_url': api_default_base_url,
    'api_timeout_seconds': api_timeout_seconds,
    'result_page_size': result_page_size,
    'selection_timeout_seconds': selection_timeout_seconds,
    'max_download_concurrency': download_concurrency_default,
    'cover_cache_max_items': 100,
    'local_index_enable': True,
    'index_refresh_hours': 24,
    'index_build_timeout_seconds': 180,
}

default_bot_config = {
    'bot_enable_switch': True,
    'configured_master_list': [],
    'merge_forward_enabled': True,
}
