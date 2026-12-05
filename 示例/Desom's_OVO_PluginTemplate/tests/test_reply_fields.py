import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


PLUGIN = Path(__file__).resolve().parents[1] / 'YourPluginName'
WEBUIS = ('OlivaDiceWebUI', 'OlivaDiceWebUIStandalone')


class ReplyFieldInitializationTest(unittest.TestCase):
    def setUp(self):
        self.modules = patch.dict(sys.modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        for name in list(sys.modules):
            if name == 'YourPluginName' or name.startswith('YourPluginName.'):
                del sys.modules[name]
        sys.modules['OlivOS'] = ModuleType('OlivOS')
        self.core = ModuleType('OlivaDiceCore')
        self.core.msgCustom = SimpleNamespace(
            dictStrCustomDict={'bot': {'strTemple': '用户已保存的回复'}},
            dictStrConst={}, dictGValue={}, dictTValue={},
        )
        self.core.helpDocData = SimpleNamespace(dictHelpDoc={'bot': {}})
        sys.modules['OlivaDiceCore'] = self.core
        sys.modules['OlivaDiceNativeGUI'] = None
        self.proc = SimpleNamespace(
            Proc_data={'bot_info_dict': {'bot': object()}},
            get_plugin_list=lambda: list(WEBUIS), log=Mock(),
        )
        spec = importlib.util.spec_from_file_location('YourPluginName', PLUGIN / '__init__.py')
        self.plugin = importlib.util.module_from_spec(spec)
        sys.modules['YourPluginName'] = self.plugin
        spec.loader.exec_module(self.plugin)

    def test_optional_failure_preserves_initialization_and_other_edition(self):
        for failed in WEBUIS:
            for error_type in (TypeError, ValueError, RuntimeError, OSError, AttributeError):
                with self.subTest(edition=failed, error=error_type.__name__):
                    registrations = {}
                    self.proc.log.reset_mock()
                    for name in WEBUIS:
                        register = Mock(side_effect=error_type('registration failed') if name == failed else None)
                        registrations[name] = register
                        sys.modules[name] = SimpleNamespace(
                            REPLY_FIELD_API_VERSION=1, register_reply_fields=register,
                        )
                    self.plugin.main.Event.init_after(None, self.proc)
                    self.assertEqual(self.core.msgCustom.dictStrCustomDict['bot']['strTemple'], '用户已保存的回复')
                    self.assertEqual(self.core.helpDocData.dictHelpDoc['bot']['help参考'],
                                     self.plugin.msgCustom.dictHelpDocTemp['help参考'])
                    for register in registrations.values():
                        register.assert_called_once_with('YourPluginName', self.plugin.msgCustom.dictReplyFields)
                    self.proc.log.assert_called_once()
                    level, message = self.proc.log.call_args.args
                    self.assertEqual(level, 3)
                    self.assertIn(failed, message)
                    self.assertIn('registration failed', message)

    def test_absent_and_old_webui_do_not_block_core_initialization(self):
        legacy_register = Mock()
        sys.modules[WEBUIS[0]] = None
        sys.modules[WEBUIS[1]] = SimpleNamespace(
            REPLY_FIELD_API_VERSION=0, register_reply_fields=legacy_register,
        )
        self.plugin.main.Event.init_after(None, self.proc)
        self.assertIn('help参考', self.core.helpDocData.dictHelpDoc['bot'])
        legacy_register.assert_not_called()
        self.proc.log.assert_not_called()

    def test_control_exceptions_are_not_swallowed(self):
        for error_type in (KeyboardInterrupt, SystemExit):
            with self.subTest(error=error_type.__name__):
                sys.modules[WEBUIS[0]] = SimpleNamespace(
                    REPLY_FIELD_API_VERSION=1,
                    register_reply_fields=Mock(side_effect=error_type()),
                )
                with self.assertRaises(error_type):
                    self.plugin.main.Event.init_after(None, self.proc)


if __name__ == '__main__':
    unittest.main()
