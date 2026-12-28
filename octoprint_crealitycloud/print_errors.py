"""Clear errors belonging to a previous job without hiding hardware faults."""


def begin_job(printer):
    # 1 = cancelled, 3 = disconnected job. Other codes may describe hardware.
    if getattr(printer, "_error", 0) in (0, 1, 3):
        printer.error = 0


def finish_job(printer):
    # A successful completion must not retain an earlier cancellation. A fresh
    # disconnect or hardware error must remain visible for diagnosis.
    if getattr(printer, "_error", 0) in (0, 1):
        printer.error = 0
