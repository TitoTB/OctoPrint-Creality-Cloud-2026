"""Exercise the real permission import without loading cloud services."""
import ast
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / 'octoprint_crealitycloud' / '__init__.py'


class PermissionCompatibilityTests(unittest.TestCase):
    def permission_import(self):
        tree = ast.parse(SOURCE.read_text(encoding='utf8'))
        branch = next(n for n in tree.body if isinstance(n, ast.Try)
                      and any(isinstance(i, ast.ImportFrom)
                              and i.module == 'octoprint.access.permissions' for i in n.body))
        return compile(ast.Module(body=[branch], type_ignores=[]), str(SOURCE), 'exec')

    def test_octoprint_2_does_not_import_removed_server_alias(self):
        modern = object()
        permissions = ModuleType('octoprint.access.permissions')
        permissions.Permissions = SimpleNamespace(ADMIN=modern)
        server = ModuleType('octoprint.server')  # 2.0 deliberately has no alias
        with patch.dict(sys.modules, {'octoprint.access.permissions': permissions, 'octoprint.server': server}):
            ns = {}; exec(self.permission_import(), ns)
        self.assertIs(ns['admin_permission'], modern)

    def test_modern_permission_is_preferred_on_octoprint_1(self):
        modern, legacy = object(), object()
        permissions = ModuleType('octoprint.access.permissions')
        permissions.Permissions = SimpleNamespace(ADMIN=modern)
        server = ModuleType('octoprint.server'); server.admin_permission = legacy
        with patch.dict(sys.modules, {'octoprint.access.permissions': permissions, 'octoprint.server': server}):
            ns = {}; exec(self.permission_import(), ns)
        self.assertIs(ns['admin_permission'], modern)

    def test_pre_1_4_keeps_original_administrative_permission(self):
        legacy = object()
        server = ModuleType('octoprint.server'); server.admin_permission = legacy
        with patch.dict(sys.modules, {'octoprint.access.permissions': None, 'octoprint.server': server}):
            ns = {}; exec(self.permission_import(), ns)
        self.assertIs(ns['admin_permission'], legacy)

    def test_missing_permissions_fail_closed(self):
        server = ModuleType('octoprint.server')
        with patch.dict(sys.modules, {'octoprint.access.permissions': None, 'octoprint.server': server}):
            with self.assertRaises(ImportError): exec(self.permission_import(), {})

    def test_both_administrative_endpoints_keep_the_403_guard(self):
        tree = ast.parse(SOURCE.read_text(encoding='utf8'))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'CrealitycloudPlugin')
        for name in ('get_token', 'get_status'):
            method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
            guard = next(d for d in method.decorator_list if isinstance(d, ast.Call)
                         and isinstance(d.func, ast.Attribute) and d.func.attr == 'require')
            self.assertEqual(guard.func.value.id, 'admin_permission')
            self.assertEqual(guard.args[0].value, 403)


if __name__ == '__main__': unittest.main()
