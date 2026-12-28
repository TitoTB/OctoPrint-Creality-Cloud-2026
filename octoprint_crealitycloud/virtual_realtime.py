"""Optional wall-clock pacing for OctoPrint's VIRTUAL port only.

The host consumes TIME_ELAPSED-derived @ commands. They never reach firmware.
Waiting in the sending phase leaves the receiver and temperature autoreporting
running. Pausing/cancelling interrupts waits, so control commands can proceed.
"""
import math
import re
import threading
import time

HOST_COMMAND = "CC_VIRTUAL_TIME"
MAX_SECONDS = 24 * 60 * 60
ROUNDING_TOLERANCE_SECONDS = 0.001
TIME_PATTERN = re.compile(rb"^;\s*TIME_ELAPSED:\s*([0-9]+(?:\.[0-9]+)?)\s*$")


def transform_line(line, previous):
    """Return processed bytes and the last monotonic slicer timestamp."""
    if line.lstrip().startswith(("@" + HOST_COMMAND + " ").encode("ascii")):
        return None, previous  # avoid duplicates when a file is imported again
    match = TIME_PATTERN.match(line.strip())
    if not match:
        return line, previous
    target = float(match.group(1))
    if not math.isfinite(target) or target > MAX_SECONDS or target < previous - ROUNDING_TOLERANCE_SECONDS:
        raise ValueError("Invalid or non-monotonic virtual timeline")
    # Slicers can round a layer timestamp above their final double-precision
    # total by a few microseconds. Keep the host timeline monotonic in that case.
    target = max(previous, target)
    marker = ("@%s %.6f\n" % (HOST_COMMAND, target)).encode("ascii")
    return line.rstrip(b"\r\n") + b"\n" + marker, target


class RealtimePacer:
    def __init__(self, clock=None, waiter=None):
        self._clock = clock or time.monotonic
        self._condition = threading.Condition(threading.RLock())
        self._waiter = waiter or self._condition.wait
        self._active = False
        self._generation = 0
        self._started = 0.0
        self._paused_at = None
        self._paused_total = 0.0
        self._pending = 0.0

    def start(self):
        with self._condition:
            self._generation += 1
            self._active = True
            self._started = self._clock()
            self._paused_at = None
            self._paused_total = 0.0
            self._pending = 0.0
            self._condition.notify_all()

    def stop(self):
        with self._condition:
            self._active = False
            self._generation += 1
            self._pending = 0.0
            self._condition.notify_all()

    def pause(self):
        with self._condition:
            if self._active and self._paused_at is None:
                self._paused_at = self._clock()
            self._condition.notify_all()

    def resume(self):
        with self._condition:
            if self._active and self._paused_at is not None:
                self._paused_total += self._clock() - self._paused_at
                self._paused_at = None
            self._condition.notify_all()

    def wait(self, target=None):
        if target is not None:
            target = float(target)
            if not math.isfinite(target) or not 0 <= target <= MAX_SECONDS:
                raise ValueError("Invalid virtual timeline target")
        with self._condition:
            if not self._active:
                return
            generation = self._generation
            if target is not None:
                self._pending = max(self._pending, target)
            while self._active and generation == self._generation:
                # Do not hold the sending thread while pause/cancel scripts need
                # it. Retain the target for the first file command after resume.
                if self._paused_at is not None:
                    return
                elapsed = self._clock() - self._started - self._paused_total
                remaining = self._pending - elapsed
                if remaining <= 0:
                    self._pending = 0.0
                    return
                self._waiter(min(remaining, 0.25))


def is_virtual(printer):
    try:
        return printer.get_current_connection()[1] == "VIRTUAL"
    except (AttributeError, IndexError, TypeError):
        return False


class VirtualRealtime:
    def __init__(self, plugin):
        self.plugin = plugin
        self.pacer = RealtimePacer()

    def enabled(self):
        return self.plugin._settings.get_boolean(["virtual_realtime_enabled"])

    def applies(self):
        return self.enabled() and is_virtual(self.plugin._printer)

    def preprocess(self, path, file_object, **kwargs):
        if not self.applies() or not path.lower().endswith((".gcode", ".gco", ".g")):
            return None
        from octoprint.filemanager.util import LineProcessorStream, StreamWrapper

        class TimelineStream(LineProcessorStream):
            last_target = 0.0

            def process_line(self, line):
                processed, self.last_target = transform_line(line, self.last_target)
                return processed

            def close(self):
                self.input_stream.close()
                super().close()

        return StreamWrapper(file_object.filename, TimelineStream(file_object.stream()))

    def on_event(self, event, payload):
        if event == "PrintStarted":
            self.pacer.stop()
            if self.applies():
                self.pacer.start()
                self.plugin._logger.info("Virtual real-time pacing started")
        elif event in ("PrintPausing", "PrintPaused"):
            self.pacer.pause()
        elif event == "PrintResumed":
            self.pacer.resume()
        elif event in ("PrintCancelling", "PrintCancelled", "PrintFailed",
                       "PrintDone", "Disconnected", "Disconnecting", "Error"):
            self.pacer.stop()

    def on_atcommand(self, comm, phase, command, parameters, tags=None):
        if phase != "sending" or command != HOST_COMMAND or "source:file" not in (tags or ()):
            return
        if not self.applies():
            self.pacer.stop()
            return
        self.pacer.wait(float(parameters.strip()))

    def on_sending(self, comm, phase, cmd, cmd_type, gcode, *args, **kwargs):
        if phase == "sending" and "source:file" in (kwargs.get("tags") or ()):
            if self.applies():
                self.pacer.wait()  # resume an interrupted timeline wait
            else:
                self.pacer.stop()
        return None
