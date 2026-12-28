import importlib.util
import ast
import io
import pathlib
import sys
import threading
import time
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "octoprint_crealitycloud" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = load("virtual_realtime")
errors = load("print_errors")


class Printer:
    port = "VIRTUAL"

    def __init__(self, error=0):
        self._error = error
        self.published = {}

    def get_current_connection(self):
        return ("Operational", self.port, 115200, {})

    @property
    def error(self):
        return self._error

    @error.setter
    def error(self, value):
        self._error = value
        self.published["err"] = value


class Clock:
    now = 0.0

    def __call__(self):
        return self.now

    def wait(self, seconds):
        self.now += seconds


class PrintErrorTests(unittest.TestCase):
    def test_cancel_then_new_job_publishes_zero(self):
        p = Printer(1)
        errors.begin_job(p)
        self.assertEqual(p.published, {"err": 0})
        errors.finish_job(p)
        self.assertEqual(p.error, 0)

    def test_new_connection_also_explicitly_clears_cloud_retained_error(self):
        p = Printer(0)
        errors.begin_job(p)
        self.assertEqual(p.published["err"], 0)

    def test_previous_disconnected_job_clears_on_new_start(self):
        p = Printer(3)
        errors.begin_job(p)
        self.assertEqual(p.error, 0)

    def test_completion_does_not_hide_disconnect_or_hardware_fault(self):
        for code in (2, 3, 4, 5, 6, 7, 8, 9, 10):
            p = Printer(code)
            errors.finish_job(p)
            self.assertEqual(p.error, code)
            self.assertEqual(p.published, {})

    def test_start_keeps_hardware_fault(self):
        for code in (4, 6, 7, 8, 9, 10):
            p = Printer(code)
            errors.begin_job(p)
            self.assertEqual(p.error, code)


class RealtimeTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.pacer = rt.RealtimePacer(clock=self.clock, waiter=self.clock.wait)
        self.pacer.start()

    def test_twenty_two_minutes_take_twenty_two_active_minutes(self):
        for target in (39.0, 60.0, 400.0, 800.0, 1320.0):
            self.pacer.wait(target)
            self.assertAlmostEqual(self.clock.now, target)

    def test_no_extra_wait_when_running_late(self):
        self.clock.now = 150
        self.pacer.wait(100)
        self.assertEqual(self.clock.now, 150)

    def test_pause_retains_pending_target_and_does_not_block_control(self):
        def wait_then_pause(seconds):
            self.clock.wait(seconds)
            self.pacer.pause()
        self.pacer._waiter = wait_then_pause
        self.pacer.wait(20)
        self.assertEqual(self.clock.now, 0.25)
        self.clock.now += 30
        self.pacer.resume()
        self.pacer._waiter = self.clock.wait
        self.pacer.wait()
        self.assertAlmostEqual(self.clock.now, 50)

    def test_cancellation_interrupts_pending_wait(self):
        def cancel(seconds):
            self.clock.wait(seconds)
            self.pacer.stop()
        self.pacer._waiter = cancel
        self.pacer.wait(1320)
        self.assertEqual(self.clock.now, 0.25)
        self.pacer.wait(1320)
        self.assertEqual(self.clock.now, 0.25)

    def test_old_wait_cannot_affect_a_new_job(self):
        self.pacer._waiter = lambda _: self.pacer.start()
        self.pacer.wait(1320)
        self.pacer._waiter = self.clock.wait
        self.pacer.wait(1)
        self.assertEqual(self.clock.now, 1)

    def test_real_thread_can_be_cancelled_promptly(self):
        p = rt.RealtimePacer()
        p.start()
        t = threading.Thread(target=lambda: p.wait(1320))
        t.start()
        time.sleep(0.03)
        p.stop()
        t.join(timeout=0.5)
        self.assertFalse(t.is_alive())

    def test_invalid_targets_rejected(self):
        for target in (-1, float("nan"), float("inf"), rt.MAX_SECONDS + 1):
            with self.assertRaises(ValueError):
                self.pacer.wait(target)

    def test_timeline_preserves_gcode_and_inserts_only_host_commands(self):
        data, last = rt.transform_line(b";TIME_ELAPSED:12.500\r\n", 0)
        self.assertEqual(data, b";TIME_ELAPSED:12.500\n@CC_VIRTUAL_TIME 12.500000\n")
        self.assertEqual(last, 12.5)
        self.assertEqual(rt.transform_line(b"G1 X12\n", last), (b"G1 X12\n", last))

    def test_reimport_does_not_duplicate_host_commands(self):
        original = [b";TIME_ELAPSED:10\n", b"@CC_VIRTUAL_TIME 10.000000\n"]
        last, output = 0, []
        for line in original:
            line, last = rt.transform_line(line, last)
            if line:
                output.append(line)
        self.assertEqual(b"".join(output).count(b"@CC_VIRTUAL_TIME"), 1)

    def test_bad_timeline_rejected(self):
        for line in (b";TIME_ELAPSED:9\n", b";TIME_ELAPSED:99999999999\n"):
            with self.assertRaises(ValueError):
                rt.transform_line(line, 10)

    def test_slicer_final_float_rounding_does_not_reject_the_file(self):
        processed, target = rt.transform_line(b";TIME_ELAPSED:1317.248988\n", 1317.249023)
        self.assertEqual(target, 1317.249023)
        self.assertIn(b"@CC_VIRTUAL_TIME 1317.249023", processed)

    def test_rounding_tolerance_does_not_accept_a_reset_timeline(self):
        with self.assertRaises(ValueError):
            rt.transform_line(b";TIME_ELAPSED:1317.0\n", 1317.249023)

    def test_physical_ports_and_disabled_mode_are_untouched(self):
        for port, enabled in (("/dev/ttyUSB0", True), ("VIRTUAL", False)):
            printer = Printer()
            printer.port = port
            plugin = types.SimpleNamespace(_printer=printer, _settings=types.SimpleNamespace(get_boolean=lambda _: enabled))
            integration = rt.VirtualRealtime(plugin)
            self.assertFalse(integration.applies())
            self.assertIsNone(integration.preprocess("test.gcode", object()))

    def test_atcommand_from_outside_job_does_not_wait(self):
        plugin = types.SimpleNamespace(_printer=Printer(), _settings=types.SimpleNamespace(get_boolean=lambda _: True))
        integration = rt.VirtualRealtime(plugin)
        integration.pacer = self.pacer
        integration.on_atcommand(None, "sending", rt.HOST_COMMAND, "1200", tags={"source:api"})
        self.assertEqual(self.clock.now, 0)

    def test_octoprint_stream_wrapper_handles_chunked_reads_and_reimport(self):
        source = ROOT.parent / ".analysis/flowslicer-cassette/realtime-design/fileutil.py"
        if not source.exists():
            self.skipTest("Official OctoPrint fixture not bundled")
        tree = ast.parse(source.read_text(encoding="utf8"))
        names = {"AbstractFileWrapper", "StreamWrapper", "MultiStream", "LineProcessorStream"}
        nodes = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name in names]
        namespace = {"io": io}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), namespace)
        stub = types.ModuleType("octoprint.filemanager.util")
        stub.LineProcessorStream = namespace["LineProcessorStream"]
        stub.StreamWrapper = namespace["StreamWrapper"]
        previous = sys.modules.get("octoprint.filemanager.util")
        sys.modules["octoprint.filemanager.util"] = stub
        try:
            plugin = types.SimpleNamespace(_printer=Printer(), _settings=types.SimpleNamespace(get_boolean=lambda _: True))
            integration = rt.VirtualRealtime(plugin)
            content = b"G1 X1\n;TIME_ELAPSED:10\nG1 X2\n;TIME_ELAPSED:20\n"
            def wrap(data):
                obj = types.SimpleNamespace(filename="test.gcode", stream=lambda: io.BytesIO(data))
                return integration.preprocess("test.gcode", obj).stream()
            stream = wrap(content)
            chunks = []
            while True:
                chunk = stream.read(7)
                if not chunk:
                    break
                chunks.append(chunk)
            stream.close()
            result = b"".join(chunks)
            self.assertEqual(result.count(b"@CC_VIRTUAL_TIME "), 2)
            self.assertTrue(result.endswith(b"@CC_VIRTUAL_TIME 20.000000\n"))
            again = wrap(result)
            self.assertEqual(again.read(), result)
            again.close()
        finally:
            if previous is None:
                del sys.modules["octoprint.filemanager.util"]
            else:
                sys.modules["octoprint.filemanager.util"] = previous

    def test_event_lifecycle_interrupts_pause_and_cancel(self):
        plugin = types.SimpleNamespace(_printer=Printer(), _settings=types.SimpleNamespace(get_boolean=lambda _: True),
                                       _logger=types.SimpleNamespace(info=lambda _: None))
        integration = rt.VirtualRealtime(plugin)
        integration.pacer = self.pacer
        integration.on_event("PrintStarted", {})
        integration.on_event("PrintPausing", {})
        integration.on_atcommand(None, "sending", rt.HOST_COMMAND, "20", tags={"source:file"})
        self.assertEqual(self.clock.now, 0)
        self.clock.now = 30
        integration.on_event("PrintResumed", {})
        integration.on_sending(None, "sending", "G1 X2", None, "G1", tags={"source:file"})
        self.assertEqual(self.clock.now, 50)
        integration.on_event("PrintCancelling", {})
        integration.on_atcommand(None, "sending", rt.HOST_COMMAND, "1000", tags={"source:file"})
        self.assertEqual(self.clock.now, 50)

    def test_all_timestamps_in_actual_cloud_gcode_can_be_paced(self):
        source = ROOT.parent / ".analysis/flowslicer-cassette/submitted-plate-3-result.gcode"
        if not source.exists():
            self.skipTest("Local captured G-code not included in package")
        last, count = 0, 0
        with source.open("rb") as stream:
            for line in stream:
                transformed, last = rt.transform_line(line, last)
                if transformed and b"@CC_VIRTUAL_TIME " in transformed:
                    self.pacer.wait(last)
                    count += 1
        self.assertEqual(count, 348)
        self.assertAlmostEqual(self.clock.now, 3899.137030, places=5)


if __name__ == "__main__":
    unittest.main()
