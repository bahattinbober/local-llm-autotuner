# Prior Art

All sources inspected 2026-12-29. Performance numbers below are **reported by
their authors**. We reproduced none of them.

Verification levels:

- **CODE**: relevant source files were read (not a full audit)
- **DOCS**: README or documentation only
- **ABSTRACT**: paper abstract only
- **PARTIAL**: selected passages of the full text

## 1. Conclusion

1. The broad idea "staged, memory-aware, context-aware tuning for llama.cpp" is
   **already implemented** by others.
2. The observation that cheap fidelities can mislead multi-fidelity search on
   LLM systems is **already published** (LLMSYS-HPOBench).
3. Context-length-dependent optimal placement is **already published** (Norn).
4. A narrower question still looks open: how often, and by how much, does
   short-context screening pick the wrong llama.cpp configuration on
   memory-constrained AMD/Vulkan hardware, and what is the cheapest check that
   prevents it? We found no source that measures this. That is an absence of
   evidence from a limited search, **not proof of novelty**.

## 2. Local autotuners

| Project | Search | Memory estimate | Context-aware | Long-context validation | Quality checks | AMD | Level |
|---|---|---|---|---|---|---|---|
| [troehrig/llama-cpp-autotune](https://github.com/troehrig/llama-cpp-autotune) `f12ea67` | Staged screening; only top candidates advance | Yes, incl. KV | Yes; weighted geometric mean over contexts plus worst-context score | Yes, for finalists | Response validity, not a quality benchmark | Tested mainly on one CUDA GPU | CODE + DOCS |
| [Najafu/llama-autotune](https://github.com/Najafu/llama-autotune) `0e66e62` | Screening, then successive halving | Yes, detailed RAM model | Partly | Winner re-measured once at ≤2,048 tokens; flash attention compared on/off there | No | CPU tuning only; no GPU tuning | DOCS |
| [DaWasteh/Auto-Tuner](https://github.com/DaWasteh/Auto-Tuner) `1203e1a` | Mostly rules and calibrated heuristics, plus measured winner confirmation | Yes, extensive | Yes, hand-coded | Not established | Not established | Yes, ROCm and Vulkan | DOCS + partial CODE |
| [streetquant/supergemma-autotune](https://github.com/streetquant/supergemma-autotune) `22a69c9` | Gaussian process + expected improvement | Prefilter for likely OOM | Context size is a search variable | Long-context recall probe | Yes: JSON, tool, code, recall | Not established; validated on RTX 3090 | CODE + DOCS |
| [tonbistudio/llamacpp-autotune](https://github.com/tonbistudio/llamacpp-autotune) `1281aeb` | One knob at a time, driven by an AI agent; keep only if gain > noise | No | No | No | Perplexity corpus available | Clock telemetry is NVIDIA-only | DOCS |
| [tanavc1/local-llm-autotune](https://github.com/tanavc1/local-llm-autotune) `97db502` | Not a search: per-request KV sizing middleware | KV sizing | Sizes context per request | Not established | Not established | Not established | DOCS |

llama.cpp itself ([ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp),
`master`) has `--fit`, on by default in `llama-server`. It adjusts unset
arguments to free device memory with a 1,024 MiB default margin and a 4,096
minimum context. It fits memory; its documentation does not describe measuring
speed. `llama-bench` supports `--n-depth`. Level: CODE + DOCS.

### Closest competitor

`troehrig/llama-cpp-autotune`. It covers staged promotion, context growth,
memory headroom, repeated validation and robust scoring across contexts.

One relevant detail from its source: the shared `llama-bench` command builder
passes prompt and generation sizes but **no `--n-depth`**. Batch, microbatch,
flash attention and thread candidates are therefore ranked without prefilled
context, and only survivors reach long-context stages. If rankings reverse with
depth, this design can discard the right candidate. Whether that happens in
practice is exactly what Phase 1 tests.

## 3. Research papers

| Work | Relevance | Level |
|---|---|---|
| [LLMSYS-HPOBench, 2605.08305](https://arxiv.org/abs/2605.08305) | 364,450 configurations, multi-factor fidelity including prompt length. Reports that the benefit of Hyperband/BOHB is "not universal": on vLLM and LightRAG single-fidelity baselines stay highly competitive, with non-monotonic fidelity as a likely reason. **Overlaps strongly with our motivation.** RTX 5090, server workloads. | PARTIAL |
| [Norn, 2611.32295](https://arxiv.org/abs/2611.32295) | Precomputes several CPU/GPU placement plans and switches as context grows. **Shows that the best placement depends on context length.** Changes the runtime; does not tune llama.cpp flags. | PARTIAL |
| [Pipelined sharding, 2604.26334](https://arxiv.org/abs/2604.26334) | Profile-guided CPU–GPU scheduling for VRAM-limited clients, compared with llama.cpp | ABSTRACT |
| [SCOOT, 2408.04323](https://arxiv.org/abs/2408.04323) | Bayesian optimization for inference engines, with known and learned hidden constraints | ABSTRACT |
| [SLO-Guard, 2604.17627](https://arxiv.org/abs/2604.17627) | Crash-aware tuning for vLLM. Statistically tied with random search on best latency: a warning that random search is a strong baseline | ABSTRACT |
| [AIConfigurator, 2601.06288](https://arxiv.org/abs/2601.06288) | Performance modelling instead of GPU search. The [repository](https://github.com/ai-dynamo/aiconfigurator) is in maintenance mode, moving to AISimulate | ABSTRACT + DOCS |
| [Online black-box tuning, 2603.11340](https://arxiv.org/abs/2603.11340) | Hill climbing on short segments to maximize goodput | ABSTRACT |
| [Hydra, 2608.25053](https://arxiv.org/abs/2608.25053), [repository](https://github.com/amirtaherin/hydra) | Separates prefill from decode; released corpus of 107,110 records on NVIDIA Jetson. A methodology reference, not a tuner | ABSTRACT + DOCS |
| [Hyperband, 1603.06560](https://arxiv.org/abs/1603.06560) | Many cheap trials, few expensive ones | ABSTRACT |
| [BOHB, 1807.01774](https://arxiv.org/abs/1807.01774) | Hyperband + Bayesian optimization | ABSTRACT |
| [ASHA, 1810.05934](https://arxiv.org/abs/1810.05934) | Asynchronous successive halving | ABSTRACT |
| [PASHA, 2207.06940](https://arxiv.org/abs/2207.06940) | Grows the maximum resource only as needed; secondary sources describe a ranking-stability rule. **Closest algorithmic ancestor of "verify deeper only when the ranking is unstable".** Must be a baseline | ABSTRACT |
| [KVQuant, 2401.18079](https://arxiv.org/abs/2401.18079), [KIVI, 2402.02750](https://arxiv.org/abs/2402.02750) | KV cache quantization; relevant when KV type becomes a variable | ABSTRACT |
| [Speculative decoding, 2211.17192](https://arxiv.org/abs/2211.17192) | Out of scope for Phase 1 | ABSTRACT |

**WA-Tuner: UNVERIFIED.** Two web searches, an arXiv query (0 results) and a
GitHub search found nothing under this name. It may be a wrong or informal name.
It is not cited anywhere in this project.

## 4. Issues

State read from the GitHub API. "Open" does not mean the bug still exists.

| Issue | State | Relevance |
|---|---|---|
| [#27623](https://github.com/ggml-org/llama.cpp/issues/27623) decode collapse beyond ~80K | Open, stale | **A cautionary case.** Reported as a ~25× decode cliff. The reporter later found that an apparent collapse came from a metric that included prefill, and could not reproduce the cliff; others failed to reproduce it on CUDA, Vulkan and HIP |
| [#30039](https://github.com/ggml-org/llama.cpp/issues/30039) prompt processing regression, RDNA1 | Open, stale | Commenters report that the build-to-build gap is small at 4K and larger at long context (RDNA1 and RDNA2, Windows). The best indirect evidence that shallow tests can mislead. It compares builds, not configurations |
| [#30688](https://github.com/ggml-org/llama.cpp/issues/30688) compute buffer moved to GTT | Open | On RDNA4/Linux, a buffer outside VRAM makes decode ~4× slower with no error. Shows why residency must be monitored |
| [#30838](https://github.com/ggml-org/llama.cpp/issues/30838) FlashAttention, head size 512, ROCm | Open, unconfirmed | Kernel choice changes the depth cost. A commenter reproduced it on an RX 9060 XT (Linux HIP). Our models use head size 128, so it does not apply directly |
| [#33270](https://github.com/ggml-org/llama.cpp/issues/33270) MoE decode, RDNA4 Vulkan | Open | GPU ~92% busy but ~25% of bandwidth used: utilization is not efficiency. A commenter measured about half, not a quarter. MoE only |
| [#27425](https://github.com/ggml-org/llama.cpp/issues/27425) autotune op-offload batch size | Closed, not planned (stale) | Users want measured thresholds; hardware-dependent crossover |
| [#30568](https://github.com/ggml-org/llama.cpp/issues/30568) draft length 3 → 4 | Closed, not planned (stale) | Throughput halves on one parameter step: a cliff in parameter space, not context |
| [#30695](https://github.com/ggml-org/llama.cpp/issues/30695) decode regression with large `-c` | Closed, completed | Same build fast at `-c 8192`, slow at `-c 196608`: context **capacity** matters separately from depth |
| [#27097](https://github.com/ggml-org/llama.cpp/issues/27097) slow with Resizable BAR off | Closed, completed | Our card appears to have it on |
| [ollama#18557](https://github.com/ollama/ollama/issues/18557) Vulkan crash, AMD | Open | One affected user fixed it on 2026-12-28 by disabling implicit Vulkan layers. This machine has two such layers (Steam) |
| [ollama#14439](https://github.com/ollama/ollama/issues/14439) HIP failure, RX 9060 XT 8 GB | Closed, completed | Same GPU and VRAM as ours on Windows; Vulkan was the workaround. Supports starting with Vulkan |

## 5. Other infrastructure

| Project | Note | Level |
|---|---|---|
| [ollama/ollama](https://github.com/ollama/ollama) | Active; the local install bundles `llama-server` | Repository metadata + local files |
| [ROCm/TheRock](https://github.com/ROCm/TheRock) | Build system for HIP/ROCm; relevant only if HIP is evaluated later | Repository metadata |
| [kryptic-sh/infr](https://github.com/kryptic-sh/infr) | Independent Rust engine, Vulkan-first; pre-1.0 | DOCS |
| [wici-ai/inferssd](https://github.com/wici-ai/inferssd) | Streams MoE experts from SSD; not relevant to dense models that fit | DOCS |

## 6. Already done versus possibly open

**Already done by others; never present as ours:** hardware detection, GGUF
inspection, KV memory formulas, grid/random/Bayesian search, successive halving,
staged promotion, OOM prefilters, crash-aware search, context-weighted scoring,
context-dependent placement.

**Possibly open, to be tested in this order:**

1. A public, reproducible measurement of ranking stability across context depth
   for llama.cpp Vulkan on an 8 GB RDNA4 GPU.
2. Separating reversals that a memory formula predicts from those it does not.
3. A cheap test for when shallow screening can be trusted, compared fairly with
   PASHA, successive halving and random search.

Item 1 is useful even if the answer is "rankings are stable".

## 7. Limits of this review

- Papers were read mostly at abstract level, and code only in part.
- The search was in English and lasted one session.
- Many projects are weeks to months old and change quickly.
