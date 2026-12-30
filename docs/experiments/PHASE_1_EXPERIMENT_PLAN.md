# Phase 1 Experiment Plan

**Status: SUPERSEDED, never executed.** Tool, matrix and budget were replaced on
2026-12-29 by [PHASE_1_METHODOLOGY.md](PHASE_1_METHODOLOGY.md). Kept as a record.

Goal: test whether configuration rankings change with context depth
([hypothesis](../research/RESEARCH_HYPOTHESIS.md)). Not a goal: finding the
fastest settings or showing that an algorithm works.

## 1. Setup

| Item | Choice |
|---|---|
| Engine | Official llama.cpp Windows Vulkan x64 release, one pinned build |
| GPU | RX 9060 XT, native Windows, concurrency 1 |
| Model | Local `qwen3:4b` (Qwen3 4B Thinking 2507, Q4_K_M), opened read-only |
| KV type | f16 for K and V |
| Depths | 512, 2048, 4096, 8192 |
| Test per depth | 512 prompt tokens; 64 generated tokens; reported separately |
| CPU threads | 8 |

**Why the 4B model:** calculated weights + KV at 8K are 3.45 GiB, well below the
~7.0 GiB available, so the first run is safe. The cost is that it **cannot test
VRAM pressure**. `qwen3:8b` can (5.99 GiB at 8K), and is a later, separately
approved step.

## 2. Configurations

| ID | GPU layers | Microbatch | Flash attention | KV location | Purpose |
|---|---|---|---|---|---|
| C1 | all | 512 | on | GPU | Reference |
| C2 | all | 128 | on | GPU | Microbatch, low |
| C3 | all | 1024 | on | GPU | Microbatch, high |
| C4 | all | 512 | off | GPU | Attention path |
| C5 | 24 | 512 | on | follows layers | Fixed offload cost |
| C6 | all | 512 | on | system RAM | Offload cost that grows with depth |

Batch size is 2048 throughout. Six chosen configurations replace a full grid;
C2–C6 each change exactly one setting from C1. C1 is explicit and is
**not** the llama.cpp default or `--fit` baseline; those are compared in a later
phase.

## 3. Stages

**A. Smoke test (about 2–3 min).** Hash the model file and compare it with its
blob name. Load C1, run depth 512 once, check that all layers are on the GPU, that
output parses, and that memory counters work. Run C1 three times to estimate
noise. Then measure C5 and C6 briefly to project the total duration.

**B. Microbenchmark (main run).** `llama-bench` with JSON output, one fresh
process per configuration, three repetitions after warm-up.
Block 1: C1 → C6. Block 2: C6 → C1. Then C1 once more as a drift check.
Total: 6 configurations × 4 depths × 2 blocks.

```
llama-bench -m <model> -ngl 99 -b 2048 -ub 512 -fa on -ctk f16 -ctv f16 -t 8 \
  -p 512 -n 64 -d 512,2048,4096,8192 -r 3 -o json
```

Flags must be checked against `--help` of the pinned build first.

**C. Confirmation (separate approval).** Only if B shows a candidate reversal:
that pair alone, two depths, at least five fresh processes each, random order.
Two blocks are enough to find a candidate, not to confirm one.

**D. Server requests with fixed capacity (separate approval).** `llama-server`
with constant `-c`, varying only the prompt length, prompt cache off. This
separates capacity from depth, which stage B cannot do.

**E. Quality evaluation (deferred).** Weights and KV type are constant here, so
quality is not a variable. It becomes mandatory when KV quantization is tested.

**F. Memory-tight validation (deferred).** `qwen3:8b`, with headroom kept.

## 4. Controls

- Close games and heavy applications. Ollama must have no model loaded.
- Before each process: other programs use < 15% CPU and < 5% GPU for 10 s;
  otherwise wait, and stop after 3 minutes.
- Sample every second: free RAM, process RAM, dedicated and shared GPU memory of
  our process. Sampling is light but not free; it is the same for all runs.
- Set `VK_LOADER_LAYERS_DISABLE=~implicit~` for our process only, to exclude the
  Steam layers. No system setting changes.
- Cooling pause of 10 s between processes. GPU temperature is currently
  UNKNOWN, so heat is controlled only through reverse order and the drift check.
- Discard warm-up runs, which `llama-bench` does by default. Keep every other run.

`llama-bench` saves and restores the KV state between repetitions at the same
depth. This saves time but means that repetitions are not independent.

## 5. Stop conditions

Stop our own process, and only ours, if:

- free RAM < 2 GiB
- total dedicated GPU memory > 6.5 GiB
- shared GPU memory of our process rises > 512 MiB in C1–C4, where no spill is
  expected
- one process runs longer than 6 min
- the whole session exceeds 30 min
- device lost, load failure, or invalid output

No automatic retry. Failures are recorded as results.

## 6. Estimates

| Resource | Estimate | Basis |
|---|---|---|
| VRAM | ~3.5 GiB + compute buffers, plus ~0.9 GiB desktop | Calculated; buffers unknown |
| RAM | Largest in C5/C6: ~1.2 GiB KV and/or part of the weights, plus overhead | Calculated |
| Disk | < 200 MB | 31 MB download, plus extraction and JSON |
| Processes | 13 main + smoke tests | Design |

**Duration.** No speed has been measured on this machine. One process handles
about 14,848 fill tokens, 6,144 measured prompt tokens and 768 generated tokens:

```
time ≈ load + 20,992 / prompt_speed + 768 / decode_speed
```

| **ILLUSTRATIVE** speeds | Per process |
|---|---|
| Fully on GPU: 800 and 50 tokens/s, 10 s load | ~52 s |
| Offloaded: 150 and 10 tokens/s, 10 s load | ~227 s |

With four fast and two slow configurations, that gives about 11 min per block and
22 min for both, plus smoke test and pauses: **roughly 25–30 min**. If the smoke
test projects more than 30 min, reduce repetitions from 3 to 2 for **all**
configurations. If that is not enough, stop and ask. Never drop depths only for
slow configurations, because that would bias the comparison.

## 7. Analysis, fixed in advance

1. Validate completeness, drift, spill and errors.
2. Plot time per token against depth for each configuration.
3. For the pre-registered pairs, compute Δ at 512 and 8192 in each block.
4. **Candidate reversal:** opposite signs at the two depths, |Δ| above the margin
   at both, the same in both blocks.
5. Compute the cliff ratio κ and regret.
6. Report all configurations, including negative and failed results.

## 8. Approvals needed

1. Enter BENCHMARK MODE for stages A and B only.
2. Download one official llama.cpp Windows Vulkan x64 archive (~31 MB; for
   example, build b13791 is 31,223,593 bytes) and extract it inside the ignored
   `bin/` folder.
3. Read the Ollama model file in place, read-only. No model download.
4. A time when the computer is free for about 30–40 minutes.
