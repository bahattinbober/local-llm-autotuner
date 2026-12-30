# Initial Architecture

**Everything here is PROPOSED. No component is implemented.**

## Data flow

```
experiment plan (file)
        |
        v
  runner -----> llama.cpp process (native Windows, Vulkan)
        |              |
        |         memory sampler (Windows counters)
        v              |
raw results (JSONL, append-only) <-+
        |
        v
  analysis ---> report
```

## Components

| Component | Responsibility | Earliest phase |
|---|---|---|
| Runner | Start one owned process, enforce limits, clean up by PID | 1 (minimal script) |
| Sampler | RAM, dedicated and shared GPU memory; "unavailable" when missing | 1 (minimal script) |
| Result store | Append-only JSONL with full run metadata, including failures | 1–2 |
| Analysis | Ranking, Δ, κ, regret, drift checks | 1–2 |
| Memory estimator | Predict usage from the GGUF header; compare with measurements | 3 |
| Baseline searchers | Random, grid, successive halving, PASHA, Bayesian | 4 |
| Proposed search method | Only if Phase 1 shows a relevant effect | 5 |

## Principles

- **Separate search from measurement.** Search methods request a trial and get a
  result. They can then be compared by replaying recorded data without the GPU.
- **One fresh process per trial**, so one crash cannot corrupt the next trial.
- **JSONL files, not a database.** Enough for thousands of runs and easy to read.
- **Python standard library first.** Add NumPy or SciPy when analysis needs them.
- **Failure is a result**, with a category such as timeout, load failure, device
  lost, or memory stop.

## Where code runs

The runner should run in **native Windows Python**: it must start Windows
processes, stop them by PID, and read Windows counters. WSL would add a boundary
and would also hold up to 7.7 GiB of the 16 GiB RAM. See decision D-003, which
needs owner confirmation because the original preference was WSL.

## Open questions

- Can dedicated and shared memory counters be sampled reliably at 1 Hz?
- Is there a safe, read-only source for GPU clock and temperature?
- Do the Ollama GGUF files load in the pinned llama.cpp build?
