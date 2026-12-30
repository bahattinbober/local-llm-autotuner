# Release Readiness

2026-12-30. **Locally ready. Publication needs separate owner approval.**

| Area | State |
|---|---|
| Offline MVP | Complete |
| Hardware validation | Complete for the approved scope: one model, one workload, one session |
| Package | Complete on Linux. Windows: works through `python -m autotuner`; the launcher may be blocked |
| GitHub CI | **Unverified**: never executed by GitHub |
| Release preparation | Complete locally: MIT license, reviewed first commit |
| Public release | Not performed |

## Open items

1. **Owner approval** to create the repository and push.
2. **First CI run** after the push. Do not add a passing badge before that. The harness tests
   may need changes for a hosted Windows runner.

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

## Publication commands

Not executed; each needs explicit approval. `OWNER` is the GitHub account.

```
gh repo create OWNER/local-llm-autotuner --public --source . --remote origin --description "Explainable llama.cpp configuration tuning for local LLMs: memory prediction, Pareto selection and honest benchmarks. Windows, AMD, Vulkan."
git push -u origin main
gh repo edit OWNER/local-llm-autotuner --add-topic llama-cpp,local-llm,llm-inference,benchmarking,performance-tuning,vulkan,amd-gpu,gguf,pareto,python
gh run watch
```

Only after CI was checked:

```
git tag -a v0.1.0 -m "v0.1.0"
git push origin v0.1.0
gh release create v0.1.0 --title "v0.1.0" --notes-file NOTES.md
```

`NOTES.md` is a temporary file with the release notes above.
