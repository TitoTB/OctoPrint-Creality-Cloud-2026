"""Exercise the actual bridge properties without loading OctoPrint dependencies."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "octoprint_crealitycloud"


class PauseSyncTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse((SOURCE / "crealityprinter.py").read_text(encoding="utf8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "CrealityPrinter")
        cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in ("state", "pause", "sync_pause_state")]
        ns = {}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(SOURCE / "crealityprinter.py"), "exec"), ns)
        self.bridge = ns["CrealityPrinter"]()
        self.bridge._pause = 0
        self.bridge._state = 1
        self.bridge._attributes_msg = {}
        self.calls = []
        self.bridge.printer = SimpleNamespace(is_paused=lambda: False,
            pause_print=lambda: self.calls.append("pause"), resume_print=lambda: self.calls.append("resume"))

    def test_confirmed_pause_and_resume_publish_both_fields_without_control_loop(self):
        self.bridge.sync_pause_state(True)
        self.assertEqual(self.bridge._attributes_msg, {"state": 5, "pause": 1})
        # OctoPrint already resumed when its confirmation reaches the bridge.
        self.bridge.sync_pause_state(False)
        self.assertEqual(self.bridge._attributes_msg, {"state": 1, "pause": 0})
        self.assertEqual(self.calls, [])

    def test_repeated_confirmation_is_idempotent(self):
        for _ in range(3):
            self.bridge.sync_pause_state(True)
            self.bridge.sync_pause_state(False)
        self.assertEqual(self.bridge.pause, 0)
        self.assertEqual(self.bridge.state, 1)
        self.assertEqual(self.calls, [])

    def test_cloud_commands_still_control_octoprint(self):
        self.bridge.pause = 1
        self.bridge.printer.is_paused = lambda: True
        self.bridge.pause = 0
        self.assertEqual(self.calls, ["pause", "resume"])

    def test_confirmed_events_use_sync_instead_of_request_setter(self):
        tree = ast.parse((SOURCE / "crealitycloud.py").read_text(encoding="utf8"))
        for event, expected in (("PRINT_PAUSED", True), ("PRINT_RESUMED", False)):
            branch = next(n for n in ast.walk(tree) if isinstance(n, ast.If) and
                isinstance(n.test, ast.Compare) and any(isinstance(c, ast.Attribute) and c.attr == event for c in n.test.comparators))
            statement = branch.body[0]
            self.assertIsInstance(statement, ast.Expr)
            self.assertEqual(statement.value.func.attr, "sync_pause_state")
            self.assertEqual(statement.value.args[0].value, expected)


if __name__ == "__main__":
    unittest.main()
