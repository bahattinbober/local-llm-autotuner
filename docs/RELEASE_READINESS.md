# Release Readiness

2026-12-30. **Published as v0.1.0:** https://github.com/bahattinbober/local-llm-autotuner

| Area | State |
|---|---|
| Offline MVP | Complete |
| Hardware validation | Complete for the approved scope: one model, one workload, one session |
| Package | Complete on Linux. Windows: works through `python -m autotuner`; the launcher may be blocked |
| GitHub CI | [First run passed](https://github.com/bahattinbober/local-llm-autotuner/actions/runs/52720594555), 4 of 4 jobs; 8 native tests skipped as BLOCKED |
| Release preparation | Complete: MIT license, reviewed files |
| Public release | v0.1.0, approved by the owner on 2026-12-30 |

## Open items

None required for this release. Later: update the two GitHub actions when versions for a newer
Node.js are chosen.

## Licensing review

| Part | Origin | Consequence |
|---|---|---|
| Python, PowerShell, C++ and tests | Written for this project with an AI assistant; no copied source is recorded | MIT, confirmed by the owner |
| `native/vk_min.h` | Own declarations; names, order and values follow the Khronos registry (`vk.xml`, Apache-2.0 OR MIT) | Source named in the file and in the README |
| Memory formulas | Own code; behaviour read from llama.cpp (MIT) | No source included |
| Runtime dependencies | None | None |
| Models, engine | Not included. The Qwen3 file carries an Apache-2.0 license layer | Users obtain them separately |

This is an engineering review, not legal advice.

## Privacy and hygiene

- No keys, tokens, email addresses, account names, computer name or model files in the public
  files. The owner's name appears on purpose in the license and package data. No file is larger than 100 KB.
- Names of background programs were found in four recovery files. The originals are unchanged
  and ignored by Git; cleaned copies are in `experiments/phase_1b_recovery/public/`.
- Research notes mention Chrome and Steam as possible causes of measurement noise. They stay,
  because they explain decisions.
- The exact PC model, driver and measurement times are published on purpose.

## Files for the public repository

`git ls-files` lists exactly these groups:

| Path | Content |
|---|---|
| `autotuner/`, `tests/`, `examples/`, `pyproject.toml` | The tool |
| `experiments/` | Harness, configurations, cleaned data; without `raw/` and `build/` |
| `docs/` | Reports, decisions, learning notes |
| `.github/`, `README.md`, `CONTRIBUTING.md`, `LICENSE`, `.gitignore` | Project files |
| `AGENTS.md`, `CLAUDE.md`, `SESSION_HANDOFF.md` | Working rules and status; optional for readers |

Not public: `runs/`, `experiments/*/raw/`, the four original files, `.claude/` local settings.

## GitHub texts

**Description:** Explainable llama.cpp configuration tuning for local LLMs: memory prediction, Pareto selection and honest benchmarks. Windows, AMD, Vulkan.

**Topics:** `llama-cpp`, `local-llm`, `llm-inference`, `benchmarking`, `performance-tuning`, `vulkan`, `amd-gpu`, `gguf`, `pareto`, `python`

**Release notes, v0.1.0:**

> First version of an explainable configuration tuner for `llama-server`.
>
> - Predicts GPU memory from the GGUF header and rejects settings that do not fit
> - Compares measured configurations and recommends one for speed, low memory or balance
> - Bounded live search with memory limits, a time limit and required authorization
> - Includes 55 valid measurements and all negative results
>
> **Known limits:** measured on one Windows PC with a Radeon RX 9060 XT and two Qwen3 models.
> No configuration clearly beat the engine's own choice. Output quality is not evaluated. On
> Windows, use `python -m autotuner`, because Smart App Control may block the launcher.
