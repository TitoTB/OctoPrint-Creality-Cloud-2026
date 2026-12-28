# Changelog

## 1.0.12 — 2026-12-28

- Use the supported administrative permission on OctoPrint 1.4+ and 2.0, retaining the legacy permission guard on older installations.
- Send activation requests through the OctoPrint JavaScript client so CSRF protection works without exempting the endpoint.
- Add regression coverage for permission selection and denied access; retain the virtual-printer timing and pause/resume tests.
- Verify package installation, plugin discovery, initialization and administrative endpoints with OctoPrint 1.11.7 and 2.0.3 in isolated environments.

## 1.0.11 — 2026-12-28

- Simplify the help text below the virtual-printer timing setting: "Solo se aplica al puerto VIRTUAL, no afecta a impresoras físicas."

## 1.0.10 — 2026-12-28

- Clear retained cancellation errors when a new print starts and on successful completion, while preserving hardware faults for diagnosis.
- Synchronize confirmed pause/resume events with Creality Cloud without issuing duplicate OctoPrint commands.
- Add an optional real-time mode for the VIRTUAL port. New G-code imports with TIME_ELAPSED markers follow the slicer's timeline; pauses are excluded from active time. The option is disabled by default and does not apply to physical serial ports.
- Accept sub-millisecond slicer rounding differences while keeping the virtual timeline monotonic.
- Download software updates from the exact GitHub release tag.
- Add regression tests and document the successful short-plate virtual-printer trial.

See [REALTIME_TESTING.md](REALTIME_TESTING.md) for setup, requirements and measured results, and [ROADMAP.md](ROADMAP.md) for the future OctoPrint-to-cloud investigation.
