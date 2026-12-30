# MVP Architecture

Replaces the proposal in `architecture/INITIAL_ARCHITECTURE.md`.

## Modules

```
cli.py ── model.py        GGUF header, Ollama name -> Model
       ── hardware.py     saved file or read-only detection -> Hardware, support level
       ── candidates.py   Config, validity rules, bounded list
       ── memory.py       Config + Model + Hardware -> FEASIBLE | REJECTED | NEEDS_MEASUREMENT
       ── results.py      harness files -> Dataset (never pooled)
       ── optimizer.py    Dataset + Workload + Policy -> Decision; race() = bounded search
       ── benchmark.py    replay() on recorded data; live() through the harness
                              └─ experiments/phase_1/harness.py (admission, watchdog, limits)
```

Data are plain dataclasses, files are JSON. Only `benchmark.live` can start a model.

## Memory prediction

| Part | Formula | Evidence |
|---|---|---|
| Weights | Sum of tensor sizes on the GPU. The token embedding stays in RAM; with tied weights a second copy is on the GPU | Analytical; within 0.02 MiB of 28 logs |
| KV cache | layers × KV heads × head size × (K + V bytes) × context | Analytical; within 0.01 MiB |
| Compute buffer | 4u(e + 4h + 2f) + 2uc bytes; u microbatch, e embedding, h heads × head size, f feed-forward, c context | **Fitted** to two qwen3 models. Without flash attention an upper estimate: 6% above the one case |
| Driver overhead | 150 MiB full, 539 MiB partial offload | Largest observed value |
| Margin | 358 MiB | Recovery rule |

A candidate is feasible if process + other programs + margin ≤ the limit of this machine, and
free RAM minus the need stays above the reserve. RAM need is an upper estimate: file size +
KV cache in RAM + 256 MiB. A recorded peak of the same configuration, model and driver
replaces the prediction.

The constants come from the same runs as the checks. Agreement is therefore a consistency
test, not independent validation.

## Candidates

At most 16: engine default, microbatch 128 to 1024, flash attention off, and on request KV
type `q8_0` and partial offload. Partial offload is added automatically if nothing else fits.
Context is rounded up to 256, never down. One setting changes at a time; interactions are not
explored.

## Selection

- **Depth:** the smallest measured depth that covers the prompt.
- **Latency:** prompt / prefill speed + (generated − 1) / decode speed. Calculated from the two
  speeds, so it is not a separate Pareto objective; that would count speed twice.
- **Clearly better:** every repetition agrees and the means differ by at least 10% (speed) or
  5% (memory).
- **Dominated:** another configuration is at least as good on average everywhere and clearly
  better somewhere. Comparing means everywhere rules out cycles, so one always remains.

| Goal | Rule |
|---|---|
| speed | Lowest latency; a configuration within 10% wins if it needs clearly less memory |
| low-memory | Least memory; a configuration within 5% wins if it is clearly faster |
| balanced | Highest (best latency / latency)^(1−w) × (least memory / memory)^w, w = 0.5 |

The weight 0.5 means that halving latency is worth as much as halving memory. It is a choice,
not a measurement, and can be changed with `--memory-weight`.

**Uncertainty** is the range over repetitions of one session. It is not a confidence interval
and says nothing about other days.

## Bounded search

Round one measures every candidate once, at the depth the user needs. A candidate is dropped
only if another is at least as good everywhere and better by twice the margin in one
objective. Later rounds repeat the rest in alternating order. Cost: at most candidates ×
blocks. This is a simple form of racing, a known technique.

If the engine reports identical effective settings for two candidates (layers, context, batch,
microbatch, flash attention, threads, buffers), only the first is repeated.

## Safety of the live path

Authorization phrase, feasible candidates only, model hash check, 60 s admission before every
round, harness watchdog, at most 30 minutes and 12
measurements, no combination of rounds if driver or files change, no retry, no overwriting. The generated
configuration never enables the native helper.

## Not included

Output quality, throughput with parallel requests, speculative decoding, multi-GPU, CPU
affinity, automatic application of settings.
