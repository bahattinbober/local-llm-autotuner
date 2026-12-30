# Phase 2A Candidate Algorithm

**Design only. Not implemented, not validated, not claimed as novel.** The idea combines
known parts: one-sided calibration (MAPS, conformal prediction), sparse-data fallback
(Ponder) and an external peak term (EuroSys 2021). The [decision](PHASE_2A_DECISION.md) is
not to build it now. This document records what it would be and why.

## 1. Question

Before loading configuration *c*, decide ADMIT, REJECT or ABSTAIN so that total dedicated
memory stays within budget *B* for the planned time.

## 2. What is known, and when

| Information | Before loading | Source |
|---|---|---|
| Weights, KV cache | Exact for standard architectures | GGUF header; confirmed for two models |
| Compute buffer | Exact from the engine's `no_alloc` pass; poor from a formula (+44% error in 1B) | `--fit` code path |
| Driver overhead | No; needs calibration | Process counter − buffers |
| External use now | Yes | Adapter counter |
| External use later | No | Past rises only |
| Driver, engine, placement | Yes | Registry, hashes, configuration |

GGUF metadata cannot give the compute buffer, driver overhead or external use.

## 3. Formulation

| Symbol | Meaning (MiB) |
|---|---|
| M(c) | Engine buffers on the GPU: weights + KV + compute |
| E₀ | Highest external use during observation before the start |
| Tᵢ | Highest total use in past run *i* |
| sᵢ | Score: Tᵢ − M(cᵢ) − E₀ᵢ |
| g | Group: same driver, engine, backend and placement class |
| n_g | Number of independent *sessions* in g, not processes |
| α | Accepted miss rate, for example 0.10 |
| m₀ | Fixed fallback margin |
| m | Margin used |
| B | Safety budget, here 6656 MiB (6.5 GiB) |

```
U(c) = M(c) + E₀ + m          admit if U(c) ≤ B
```

**One score, not two margins.** Overhead and external rise are combined in sᵢ. Separate
maxima would count the same uncertainty twice, because both rarely peak together.

**Margin.** Sort the scores of group g:

```
k = ceil((n_g + 1)(1 − α))
m = k-th smallest score          if k ≤ n_g
m = max(m₀, largest score)       otherwise
```

The second line is normal, not an exception: α = 0.10 needs at least 9 scores, 0.05 needs
19, and 0.01 needs 99.

**Update.** Add the new score after each run. A run stopped by the watchdog gives only a
lower bound: record it as censored and use at least that value. For drift, the accepted rate
may follow adaptive conformal inference, `α ← α + γ(α − miss)`; this targets long-run
frequency only and is pointless with few sessions.

## 4. Pseudocode

```
input : configuration c, budget B, history H, fingerprint f, accepted rate α
output: decision, projected total U, margin m, reasons

M ← engine buffer sizes for c (no_alloc)
if M unavailable                      → ABSTAIN "no size prediction"
S ← external samples for 60 s
if too few samples or counter invalid → ABSTAIN "no telemetry"
E₀ ← max(S)
G ← sessions in H with the same driver, engine, backend, placement class
if G is empty and placement is partial → ABSTAIN "overhead unknown"
m ← margin(G, α, m₀)
U ← M + E₀ + m
if U ≤ B                              → ADMIT
c' ← next configuration in the user's allowed list with smaller M
if c' exists                          → REJECT, suggest c'
otherwise                             → REJECT
after a run: append (f, c, score, censored?) to H; never edit old entries
```

A suggestion is never applied silently. In particular, context capacity is not reduced
without the user's consent.

**Complexity:** O(n log n) for sorting, O(1) for the rule. The cost is the 60 s
observation and one `no_alloc` pass (0.21 s in the 1A log) per configuration.

## 5. Special cases

- **Unseen model, same architecture and full offload:** M comes from the engine; reuse the
  margin, flagged as an extrapolation.
- **Unseen architecture, partial offload, several GPUs, vision or draft models:** fallback
  margin or ABSTAIN. Overhead with partial offload was 335–539 MiB, not ~100.
- **New driver or engine:** start a new group. Old scores may only make the margin larger,
  never smaller.
- **Long sessions:** a rise over 5 minutes says little about 5 hours. Store the duration.

## 6. Assumptions and failure modes

| Assumption | Fails when |
|---|---|
| Future sessions resemble past ones | A game starts after admission; another time of day |
| Scores are exchangeable | Runs in one session are strongly correlated. **Not satisfied by our data** |
| The adapter counter is correct | Driver bug, wrong adapter, missed peaks |
| Engine buffers are complete | Extra models, new backend caches |
| All runs are recorded | Rejected runs give no score: the history favours quiet conditions |

**Do not trust the method** with fewer than the minimum number of independent sessions,
after a driver change, under partial offload, or when a large GPU program may start later.
**No coverage guarantee is claimed**, because exchangeability is not met.

Admission cannot prevent a later rise. A watchdog is still necessary.

## 7. Is it worth building? Evidence against

Scores from the 16 full-offload processes, in MiB: 1A 72–167; 1B **285** (censored, so at
least that); recovery 68–125.

- The current fixed rule reserves 96 + 358 = 454 MiB. Even the largest observed score would
  free only 169 MiB, about **1200 tokens** of KV cache for `qwen3:8b`. That is an upper bound
  on the gain in our data.
- A margin learned from 1A (167 MiB) would have **admitted the 1B run that crossed the
  limit**. Learning from quiet history fails in exactly the case that matters.
- 16 processes come from 3 sessions, with one informative event. A 95% quantile is not even
  defined.
