# Phase 2B-2 Hardware Results

2026-12-30. **State: BLOCKED before Stage 1. No hardware measurement exists.**

## 1. What happened

The offline safety review required small source changes, so the native helpers were rebuilt.
Windows **Smart App Control** (state: on) then refused to start the new, unsigned
`selftest.exe`: Code Integrity events 3077 and 3118, 2026-12-30 11:18. The previous build,
which had passed, was overwritten by the rebuild.

The self-test is a critical safety test, so the hardware stages were not started. The block
was not bypassed: no Windows setting was changed, the program was not rebuilt to obtain
another verdict, and its code was not run through another program. Whether the rebuilt
`vg_probe.exe` and `vg_hold.exe` are blocked too is unknown; they were not started.

| Stage | Result |
|---|---|
| Offline review | Done, except for the native tests |
| Admission, Stages 1–3 | **Not started** |
| Guarded rule, registered rule | No result |
| Valid, invalid, skipped measurements | 0, 0, 0 |
| Raw data | None |

The single authorized attempt was not used: no live probe and no allocation took place.

## 2. Offline review

| Check | Result |
|---|---|
| Vulkan declarations against the Khronos registry: size, offset and size of every field, constants | 78/78, by compiling only (`native/check_abi.py`). The control check with a wrong value fails as it should |
| Function signatures, `pNext` chains | Compared by reading; no difference in ABI. x64 Windows has one calling convention |
| Python tests without native programs | 30/30 new tool, 13/13 fingerprint, 30/30 harness |
| Native self-test, 45 checks | **Blocked** for the current build |
| Tests with real helper processes | **Not run** for the current build |

## 3. Safety gaps found and closed (simulator only)

| Gap | Change |
|---|---|
| A failed probe, a different adapter or a missing budget was only recorded as missing | The run stops; the snapshot is kept |
| The holder could wait longer than 15 s for a command if several calls were slow | Heartbeat between all slow calls; tested with every call near its 8 s timeout |
| A watchdog stop was reported as "telemetry unavailable" | The real reason is reported |
| NONLINEAR was only a warning | Own outcome, defined in D-033 before any measurement |
| The holder did not report its adapter | It reads the LUID back from the created device. **Compiled, not run** |

## 4. Still open before a run

- A way to run the helpers that the owner accepts (see `DECISION_LOG.md`, D-034).
- One 25-minute limit across all stages, the pilot configuration, the automatic admission
  and pilot checks, and the check of helper hashes. The criteria are frozen in D-033; the
  code is not written.
- Rebuild from the current source, then all native and process tests.
