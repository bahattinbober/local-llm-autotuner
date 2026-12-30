# Phase 1 Methodology

**Status: AUTHORIZED by the owner on 2026-12-29.** See section 10 for corrections
made before the run, and [PHASE_1_RESULTS.md](PHASE_1_RESULTS.md) for the outcome.
Fixed on 2026-12-29, before any measurement. Replaces the configuration matrix,
tool and time budget in [PHASE_1_EXPERIMENT_PLAN.md](PHASE_1_EXPERIMENT_PLAN.md),
which is kept as the original record.

## 1. Tool and model

| Item | Value |
|---|---|
| Engine | `llama-server` bundled with the installed Ollama 0.40.26 |
| Engine identity | Reports commit `868803eb5`; this commit exists upstream (2026-12-23). Ollama may have added patches: UNKNOWN |
| File hashes | Stored in `pilot.json`; the harness refuses to run if they change |
| Backend | Native Windows Vulkan; `--list-devices` shows `Vulkan0: AMD Radeon RX 9060 XT (8144 MiB, 7272 MiB free)` |
| Model | `qwen3:4b` blob, Qwen3 4B Thinking 2507, Q4_K_M, Apache-2.0, SHA-256 verified |
| Download | None |

**Why not `llama-bench`:** it is not installed, and it sets
`n_ctx = prompt + generated + depth`, so capacity changes together with depth.
`llama-server` with a fixed `--ctx-size` keeps capacity constant. The cost: this
is a server measurement, not directly comparable with published `llama-bench`
tables.

## 2. Profiles

| | A: engine defaults | B: explicit GPU | C: partial offload |
|---|---|---|---|
| GPU layers | automatic (expected 37/37) | 99 (37/37) | 24/37 |
| Flash attention | auto | **off** | on |
| `--fit` | on (default) | off | off |
| Batch / microbatch | default (2048 / 512) | 2048 / 512 | 2048 / 512 |
| CPU threads | default | 8 | 8 |

Same for all: capacity 8448, one slot, f16 KV cache, no prompt cache, no
speculative decoding, no layers added to the Vulkan driver, localhost only.

What each comparison can show:

- **A–B:** mainly flash attention, if the log confirms that A resolves to full GPU
  with flash attention on. Thread count and `--fit` also differ.
- **A–C:** mainly GPU layer placement, under the same condition.
- **B–C:** two settings differ; descriptive only.

## 3. Workload

- Depths 512, 4096, 8192 populated prompt tokens; 128 generated tokens.
- Prompts are seeded random token IDs. All profiles in a block get the same
  prompt. Output text is meaningless, so **quality is not evaluated**.
- Greedy sampling, end-of-text ignored, so the output length is constant.
- Block 1: A, B, C with depths 512, 8192, 4096. Block 2: C, B, A with depths 4096,
  512, 8192. A is measured first and last, which exposes drift.
- One fresh process per profile and block, with one discarded 512-token warm-up.
- **18 measured requests, 6 warm-ups, 1 smoke test.**

## 4. Metrics

| Metric | Definition |
|---|---|
| Prefill tokens/s | Prompt tokens / engine `prompt_ms`; an average over the whole prompt, not the speed at its end |
| Decode tokens/s | (Generated − 1) / engine `predicted_ms`; starts after the prefill |
| Engine total | `prompt_ms + predicted_ms` |
| Client time | HTTP request to complete response |
| Load time | Process start to healthy; reported separately |
| Memory | Dedicated total, dedicated and shared for our process, process RAM, free RAM |

Not measured: time to first token at the client, GPU temperature, clock, power.
Counters update about every 1.4 s, so short peaks can be missed.

A run is invalid if the prompt was not fully processed, came from a cache, was
truncated, or produced the wrong token count. A process with an unexpected GPU
layer count stops the session: there is no silent CPU fallback.

## 5. Decision rules

- **Practical margin: 10%**, raised from the provisional 5%. With two repetitions
  small effects cannot be separated from noise, and a user would hardly notice
  them. It is not a confidence level.
- **Candidate reversal:** opposite signs at 512 and 8192, difference ≥ 10% at both
  depths, the same in both blocks.
- **Candidate cliff:** time per token at 8192 is ≥ 1.5 × the straight line through
  512 and 4096, in both blocks.
- **Drift:** a block-to-block change above 10% marks the cell as unreliable.
- Two blocks can only produce candidates. Confirmation needs a separately
  approved run.

The rules are implemented in `experiments/phase_1/analysis.py` and tested with
synthetic data.

## 6. Memory feasibility

Calculated for capacity 8448; not measured.

| Part | GiB |
|---|---|
| Weights | 2.33 |
| KV cache, 144 KiB × 8448 | 1.16 |
| Attention scores, B only (8448 × 512 × 32 heads × 4 bytes) | ~0.52 |
| Other buffers | UNKNOWN |
| Desktop, already in use | ~0.9 |
| **Worst case (B), without unknown buffers** | **~4.9** |

The stop limit is 6.5 GiB and the card has 7.95 GiB. C moves about a third of the
layers to RAM. Rejected as unsafe or uninformative now: `qwen3:8b`, capacity
above 8448, and any setting meant to force an overflow.

**Limitation:** this model stays away from the VRAM limit. The pilot cannot
answer what happens under real memory pressure.

## 7. Stop conditions

Free RAM < 2 GiB; dedicated GPU memory > 6.5 GiB; shared GPU memory of our process
\> 2 GiB; load > 120 s; request > 240 s; no telemetry for 20 s; server exit;
unexpected GPU layers; background GPU use above 10% that does not settle within
3 min; session > 25 min. No automatic retry. Ctrl+C stops the run and the server.
A Windows job object also ends the server if the harness crashes.

## 8. Duration

No speed is known yet. With **ILLUSTRATIVE** speeds (800/50 tokens/s on GPU,
150/10 for C), the session takes about 9–12 min. Hard limit: 25 min.

## 9. Commands

```
cd experiments/phase_1
python harness.py plan
python harness.py run --authorize "BENCHMARK MODE ON"
python harness.py analyze raw/<run>
```

## 10. Final checks and corrections before execution

Made after authorization and before any model was loaded. Matrix, thresholds and
decision rules are unchanged.

| Check | Result |
|---|---|
| Server, Vulkan library and model hashes | Match `pilot.json` |
| Decode accounting | Upstream source at `868803eb5` defines `n_gen_steps = n_gen - 1` ("the first token is free, it comes from the logits of the last prompt batch") and uses it for its own rate. N − 1 is correct |
| Prompt token IDs | All 99,000 IDs in the range used are of type NORMAL. The first other ID is 151,643 |
| Populated depth, output length, cache use | Checked for every request; a mismatch makes the run invalid |

Corrections:

1. **Watchdog.** Telemetry silence and the session limit were only checked between
   requests. A separate thread now enforces both during a request.
2. **Blind telemetry.** Samples without a GPU memory value counted as a sign of
   life. They no longer do.
3. **Rate cross-check.** A decode rate that differs from the engine's own value by
   more than 0.1% makes the run invalid. Raw engine timings are always stored.
4. **Effective settings.** Batch size, threads and device lines from the engine
   log are recorded, and an unexpected context capacity stops the session.

Interpretation limits, fixed in advance: profiles that differ in more than one
effective setting are compared descriptively. This 4B model is unlikely to create
real VRAM pressure, so a negative result says nothing about memory-related cliffs.
