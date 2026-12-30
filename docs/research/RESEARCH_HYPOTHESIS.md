# Research Hypothesis

Version 1, 2026-12-29. Written before any measurement.

## 1. Question

**RQ1 (existence).** On this machine, with a fixed model and quantization, does
the ranking of feasible llama.cpp configurations change between shallow and deep
populated context by more than measurement noise?

**RQ2 (relevance).** If so, how much performance is lost by choosing the
configuration at shallow depth?

**RQ3 (method, only if RQ1 and RQ2 are positive).** Can a search method avoid
that loss with fewer expensive tests than random search, successive halving,
PASHA and Bayesian optimization?

Phase 1 addresses RQ1 and gives a first look at RQ2.

## 2. Two kinds of reversal

- **Type F (feasibility).** A configuration stops fitting in memory at greater
  depth or capacity. Largely predictable from a memory formula; no clever search
  is needed.
- **Type P (performance).** Both configurations still fit, but their speed order
  flips.

Only Type P would justify a new search method. If all reversals are Type F, the
honest conclusion is "use a good memory model", and the project should pivot.

## 3. Hypotheses

For configurations *a*, *b* and depth *d*, let `T(c, d)` be throughput and

```
Δ(d) = (T(a,d) − T(b,d)) / min(T(a,d), T(b,d))
```

- **H0:** for no pre-registered pair does Δ change sign between the shallow and
  the deep depth with |Δ| above the practical margin at both.
- **H1:** for at least one pre-registered pair, Δ changes sign, |Δ| > 5% at both
  depths, and the result holds in an independent confirmation run.

The 5% margin is provisional. If noise measured in the smoke test is higher, the
margin becomes twice the measured relative standard deviation. It may only be
raised, and only before the main run.

### Pre-registered pairs

| Pair | Metric | Why a reversal is plausible |
|---|---|---|
| Fewer GPU layers vs. all layers on GPU with the KV cache in system RAM | Decode | Fixed cost from CPU layers versus a cost that grows with the KV cache |
| Microbatch 512 vs. 128 | Prompt processing | Kernel efficiency versus attention cost per batch |
| Flash attention on vs. off | Prompt processing, decode | Different attention kernels scale differently |

Reversals in other pairs are exploratory and need a new confirmation run.

## 4. Variables

- **Independent:** populated depth; configuration (GPU layers, microbatch, flash
  attention, KV placement).
- **Dependent:** prompt tokens/s, decode tokens/s, dedicated and shared GPU
  memory, process RAM, failures.
- **Controlled:** machine, driver, build, model file, quantization, f16 KV,
  concurrency 1, 8 CPU threads, batch size, token counts.

## 5. Provisional definition of a performance cliff

Throughput always falls as context grows, so a decline alone is not a cliff. Use
time per token, `t(d) = 1 / T(d)`. Each decoded token reads all weights (constant)
and the KV cache filled so far (proportional to depth), so the simplest
expectation is linear:

```
t(d) ≈ α + β·d
```

Fit α and β on the depths up to `d_i`, predict `t̂(d_{i+1})`, and define

```
cliff ratio  κ = t(d_{i+1}) / t̂(d_{i+1})
```

A **cliff** is κ ≥ 1.5 in both blocks, with the excess greater than noise.

Worked example, **ILLUSTRATIVE**: 20 ms at 512 tokens and 23 ms at 2,048 give
β ≈ 0.00195 ms/token, so 27 ms is expected at 4,096. A measured 29 ms gives
κ ≈ 1.07: normal decline. A measured 54 ms gives κ = 2.0: a cliff.

Limits: the 1.5 threshold is a convention, not derived. Fits on two or three
points are fragile. The linear model is weaker for prompt processing and when
buffers move between memory types. Revise it with real data, before the next
experiment and never after seeing the result it judges.

## 6. Suspected causes and alternatives

| Suspected cause | Alternative explanation | How to tell them apart |
|---|---|---|
| VRAM pressure | Normal linear KV cost | Shared GPU memory counter; κ |
| CPU offload cost | CPU contention from other programs | Idle check; repeat in reverse order |
| KV growth | Larger allocated capacity, not depth | Fix capacity, change only depth |
| Attention kernel choice | A regression in one build | Repeat on a second build |
| Microbatch effect | Larger compute buffer pushes memory out of VRAM | Compare memory counters |
| Driver behaviour | Implicit Vulkan layers or overlays | Disable layers for our process only |
| Depth-dependent slowdown | Heat or clock changes later in the run | Reverse order; repeat the baseline at the end |
| Decode cliff | Prefill time included in the metric (as in #27623) | Use separate prefill and decode timers |

## 7. Confounders to control

- `llama-bench` sets `n_ctx = n_prompt + n_gen + n_depth`, so **capacity grows
  with depth**. A `llama-bench` result alone cannot say which one is responsible.
- Repetitions inside one process are not independent samples.
- Desktop, browser, game and Ollama activity.
- Shader compilation and file cache on the first run.

## 8. Decision criteria

| Outcome | Action |
|---|---|
| Confirmed Type P reversal, regret ≥ 5% | Continue towards RQ3 |
| Reversal, regret < 5% | Real but unimportant; reconsider |
| Only Type F | Pivot to memory estimation accuracy |
| No reversal | H0 not rejected for this setup. Test one memory-tight model once, then pivot if still negative |
| Noise larger than effects | Inconclusive; fix the measurement first |

Regret at target depth `d*`, where `best(d)` is the winner at depth `d`:

```
regret = 1 − T(best(d_shallow), d*) / T(best(d*), d*)
```

The experiment itself **fails** if the baseline drifts more than 10% between start
and end, telemetry is missing, or unexpected memory spill occurs. A failed
experiment is reported and does not count for or against H0.

Failing to reject H0 on six configurations of one small model does not prove that
reversals never happen.

## 9. Revision 2 (2026-12-29, before any measurement)

- The practical margin is 10% instead of 5%.
- The pilot uses profiles A (engine defaults), B (flash attention off) and C
  (24 GPU layers). Pre-registered comparisons: A–B and A–C, for prefill, decode
  and total engine time. B–C is descriptive because two settings differ.
- The microbatch and KV-in-RAM pairs from section 3 are postponed.
- The alternative hypothesis for the pilot also includes a cliff as defined in
  section 5, with κ ≥ 1.5 at 8192 tokens in both blocks.
- The pilot can only yield *candidates*. H0 is not rejected without a separate
  confirmation run.
- Capacity is fixed at 8448, so the capacity confounder in section 7 does not
  apply to this pilot.

## 10. Revision 3 (2026-12-29, before any Phase 1B measurement)

- Hypotheses and thresholds are unchanged. The model is `qwen3:8b`.
- Pre-registered comparisons: all pairs of explicit microbatch profiles, for prefill,
  decode and engine time. Engine defaults are a practical reference.
- With three blocks, a candidate must appear in all three.
