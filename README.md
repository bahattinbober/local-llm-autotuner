# Local LLM AutoTuner

Recommends `llama-server` settings for a local model and explains why. It predicts whether a
configuration fits in GPU memory, compares **measured** results, and picks one for your goal:
speed, low memory, or balanced.

**Main result so far: on the tested machine, no configuration was faster than the engine's own choice by
more than the 10% threshold.** The tool reports that instead of inventing a gain. Version
0.1.0, a learning and portfolio project.

## Why tuning matters

A local model must fit in GPU memory, and the fit depends on context length, offloaded layers
and buffers. A bad setting costs a lot: in our data, moving 13 of 37 layers to the CPU made a
request 3.4 times slower. A good default may already be optimal. Only measuring tells.

## Quick start

Python 3.12, no other packages. Run from the repository root; nothing needs to be installed:

```
python -m autotuner recommend --results phase-1a --goal low-memory --prompt 4096
```

Real output from recorded measurements (shortened):

```
ID        Profile  Decode tok/s      Prefill tok/s     GPU MiB           Latency s            State
c62376d1  A        86.9 [86.7-87.1]  2544 [2369-2719]  3744 [3744-3744]  3.08 [2.97-3.19]     candidate
cb761271  B        75.7 [75.4-76.1]  1975 [1885-2065]  4291 [4291-4291]  3.76 [3.67-3.84]     dominated by A
cb0dbc37  C        17.5 [17.3-17.6]  1338 [1301-1376]  2930 [2827-3032]  10.34 [10.18-10.49]  SELECTED

RECOMMENDED: cb0dbc37 (C)
  - goal low-memory: smallest GPU memory is 2930 MiB (C)
  - cost: 3.4 times the latency of A. Use --min-decode to set a floor
  - against the engine default (A): latency +236%, GPU memory -22%
```

With `--goal speed` or `balanced` the answer is A, the engine default, and the tool says that
tuning brought no improvement.

## Commands

| Command | Purpose | Uses the GPU? |
|---|---|---|
| `inspect` | Hardware, model header, recorded results | No; reads Windows counters |
| `plan --model M --context N` | Generate candidates, predict memory, give reasons for rejection | No |
| `compare --results R [R ...]` | Table per dataset; explains why datasets are not comparable | No |
| `recommend --results R --goal G` | Choose a measured configuration | No |
| `explain --configuration ID` | Why a configuration was chosen or not | No |
| `export --configuration ID` | `llama-server` arguments or JSON | No |
| `optimize --offline --results R` | Replay the bounded search on recorded data | No |
| `optimize --live` | Measure new configurations | **Yes**; refuses without an authorization phrase |

A model is a `.gguf` file, an installed Ollama name (`qwen3:8b`) or saved metadata:

```
python -m autotuner plan --model examples/qwen3-8b.json --context 8192 --hardware examples/hardware-rx9060xt.json --out plan.json
python -m autotuner explain --plan plan.json --configuration ID
python -m autotuner export  --plan plan.json --configuration ID
```

For your own machine, `inspect --save-hardware my.json` writes what can be detected. Then set
`vram_limit_mib` and `min_free_ram_mib`: safety limits are never guessed.

Exit codes: 0 success, 2 wrong input, 3 no configuration can be recommended.

**Install:** `pip install .` works on Windows and Linux (tested from a local wheel) and adds an
`autotuner` command. On Windows, Smart App Control may block that unsigned launcher; use
`python -m autotuner` instead of changing the security setting. An installed copy cannot use
the recorded data, hardware detection or live runs. These need the repository checkout.

## How it decides

1. **Fits?** Weights and KV cache are calculated from the GGUF header, compute buffer and
   driver overhead from measurements. Anything unknown gives `NEEDS_MEASUREMENT`.
2. **Enough evidence?** At least two valid repetitions at the needed prompt depth.
3. **Clearly inferior?** Pareto filter over decode speed, prefill speed and memory.
4. **Goal.** One documented rule per goal. Practically equal results are called a tie.

Details: [MVP_ARCHITECTURE.md](docs/MVP_ARCHITECTURE.md).

## Measured results

`qwen3:8b`, context 2304, prompt 1024, 128 generated tokens, three repetitions:

| Setting | Decode tok/s | Prefill tok/s | GPU MiB |
|---|---|---|---|
| Engine chooses (baseline) | 57.0 | 2351 | 5193 |
| Microbatch 256 (recommended) | 57.0 | 2362 | 5106 |
| Microbatch 128 | 57.1 | 2210 | 5075 |

Practical equivalence: every difference is below the thresholds of 10% speed and 5% memory.
Context, slots and caches were fixed for all, so the baseline is not the untouched default.
Details: [FINAL_BENCHMARK_RESULTS.md](docs/FINAL_BENCHMARK_RESULTS.md).

## Support

| Platform | State |
|---|---|
| Windows 11, Radeon RX 9060 XT, Vulkan, llama.cpp `868803eb5` | Measured |
| Other AMD GPUs on Windows with Vulkan | Experimental |
| NVIDIA, Intel, ROCm, Metal, CPU only | Unsupported; never tested |
| Linux | Offline commands pass the tests; no hardware detection, no live runs |
| Architecture `qwen3` | Full memory prediction |
| `llama`, `qwen2` | Weights and KV cache only, unvalidated |
| Vision, hybrid and multi-GPU setups | Unsupported |

## Limitations

- Recorded data: one computer, two models, four sessions, 55 valid measurements.
- The live path has completed one session, with one model. Partial offload and larger contexts
  were never run through it.
- The compute buffer formula was fitted to the models it is checked with.
- A prediction is not a guarantee. Other programs can take GPU memory at any time.
- KV quantization and output quality are not evaluated; quantization is off by default.
- The native VRAMGuard helpers in `experiments/phase_2b` are blocked and unverified. The
  AutoTuner does not use them.

## Safety

- No command loads a model by default. `optimize --live` needs an authorization phrase.
- You set the limits for GPU memory and free RAM; without them nothing counts as feasible.
- A watchdog stops the engine if a limit is crossed. At most 30 minutes and 12 measurements
  per session, no retry. Other programs are never closed.
- Close games and video first, and read the plan before you authorize anything.

## Reproduce

```
python -m unittest discover -s tests
cd experiments/phase_1 && python -m unittest
```

Recorded data is listed in [experiments/catalog.json](experiments/catalog.json). Raw logs stay
local, because they contain local paths. Published copies were cleaned with
[sanitize.py](experiments/sanitize.py), which changes no measurement.

## Research history

| Phase | Result |
|---|---|
| [1A](docs/experiments/PHASE_1_RESULTS.md) | Does the best configuration change with context depth? 18/18 valid, no |
| [1B](docs/experiments/PHASE_1B_RESULTS.md) | Stopped by our memory limit, no data |
| [1B Recovery](docs/experiments/PHASE_1B_RECOVERY_RESULTS.md) | 27/27 valid, no. The hypothesis was closed, not refuted |
| [2A](docs/experiments/PHASE_2A_DECISION.md) | An adaptive memory margin was designed and rejected |
| [2B](docs/experiments/PHASE_2B_HARDWARE_RESULTS.md) | Native memory diagnostics; hardware test blocked and deferred |
| MVP | This tool: [report](docs/FINAL_PROJECT_REPORT_TR.md) and [learning notes](docs/FINAL_LEARNING_TR.md) (Turkish), [tests](docs/FINAL_TEST_REPORT.md) |
| Validation | [10/10 valid](docs/FINAL_BENCHMARK_RESULTS.md), practical equivalence with the engine default |

Similar tools exist, see [PRIOR_ART.md](docs/research/PRIOR_ART.md). The methods here are
established; no novelty is claimed. Decisions: [DECISION_LOG.md](docs/decisions/DECISION_LOG.md).

## How this project was made

Developed with Claude Code, an AI coding assistant by Anthropic. The assistant wrote most of
the code, tests and documents and ran the experiments. Bahattin Böber set the goals and limits,
made the strategic decisions and approved each phase and every GPU session. The decisions are in the
[decision log](docs/decisions/DECISION_LOG.md).

## License

[MIT](LICENSE), Copyright (c) 2026 Bahattin Böber. It covers the original code and documents of
this project. There are no runtime dependencies. llama.cpp, Ollama and the models are not
included and keep their own licenses. `experiments/phase_2b/native/vk_min.h` declares interfaces
that follow the [Khronos Vulkan registry](https://github.com/KhronosGroup/Vulkan-Docs)
(Apache-2.0 OR MIT). See [CONTRIBUTING.md](CONTRIBUTING.md).
