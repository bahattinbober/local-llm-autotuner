# MVP Hardware Validation Plan

# EXECUTED ONCE on 2026-12-30: [results](FINAL_BENCHMARK_RESULTS.md)

The text below is the plan as approved. The evaluation was frozen in decision D-041.

## Question

Does the live path work on the real machine, and is the recommended configuration for
`qwen3:8b` clearly better than the engine default? The default was never measured for this
model.

## Session

| Item | Value |
|---|---|
| Model | `qwen3:8b`, installed; no download |
| Context, prompt, generated | 2304, 1024, 128 tokens |
| Candidates | Engine default (baseline); microbatch 512, 256, 128 with explicit settings |
| Design | 3 rounds, reversed order in round 2; at most 12 measurements |
| Goal | `balanced`; `speed` and `low-memory` are evaluated from the same data |

```
python -m autotuner optimize --live --model qwen3:8b --context 2304 --prompt 1024 --vram-limit 6656 --min-free-ram 2048 --out runs/validation-1 --authorize "MVP HARDWARE VALIDATION ON"
```

## Resources

| Resource | Expected |
|---|---|
| VRAM | About 5.1 GiB for the process, 5.8 GiB in total; stop at 6.5 GiB |
| Idle VRAM needed | At most about 1.06 GiB, otherwise the harness refuses to start |
| RAM | At least 7.5 GiB free at the start; stop below 2 GiB |
| Duration | About 10–15 minutes (estimate from the recovery run); limit 30 minutes |

Close games and video. No native helper is started, no setting is changed.

## Rules fixed in advance

- **Success of the tool:** all rounds complete, limits hold, memory prediction not below the
  measured process peak, and a recommendation or an honest refusal.
- **"Better than the default"** only if latency is clearly better (10%) or memory clearly lower
  (5%) under the documented rule. The recovery data suggest a tie.
- One attempt. A stopped session is reported and not repeated.
- One session on one machine supports no general claim.

## Afterwards

Add the run to the catalog, report prediction error and result, then decide about a first
public release. No further experiment is needed for version 0.1.
