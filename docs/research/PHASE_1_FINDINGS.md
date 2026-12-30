# Phase 1 Findings

Based on [PHASE_1_RESULTS.md](../experiments/PHASE_1_RESULTS.md): one model, one
machine, three profiles, two repetitions.

## Recommendation: NO-GO FOR CURRENT HYPOTHESIS, under the tested conditions

- No ranking reversal, no cliff, and zero regret from choosing at 512 tokens.
- The engine defaults were the best tested profile at every depth. The pilot
  found nothing for a tuner to improve.
- This is not a noise problem for decode: rankings were identical in both blocks.

It is **not** evidence about memory pressure. Peak use was 5.14 of 7.95 GiB and
almost no shared memory was used. H0 is not rejected; it is not proven either.

`INCONCLUSIVE` was considered. It fits the memory question, which was not tested,
but not the tested conditions, where the result was clear and consistent.

## Findings

### F1. The order never changed, but the gap did
- **Observation:** A's decode advantage over B grew from about 7% at 512 tokens to
  about 15% at 4096 and 36–59% at 8192.
- **Plausible explanation:** flash attention. In the engine log, A and B differ
  only in this setting and in the resulting compute buffer.
- **Alternatives:** the `--fit` code path also differs; B was unstable at 8192.
- **Confidence:** high that the gap grows; moderate for the cause.
- **To establish the cause:** repeat A with only `--flash-attn off` added.
- **Meaning:** a 512-token test picks the right profile but calls the difference
  smaller than our 10% margin. This is an observation after the fact, not a
  pre-registered hypothesis.

### F2. Partial offload was expensive when everything already fit
- **Observation:** C decoded 3.6 times slower than A at 512 and 6.2 times slower at
  8192, while saving about 0.7–0.8 GiB of GPU memory.
- **Plausible explanation:** 13 of 37 layers and 429 MiB of KV cache are processed
  from system RAM.
- **Alternatives:** CPU compute limits or transfers; not separated here.
- **Confidence:** high for the effect here; moderate for the cause.
- **Limit:** says nothing about models that do not fit.

### F3. Decode slowed down smoothly for A and C
- **Observation:** κ was 0.97–1.04. Time per token rose almost linearly: about
  9.8, 11.5 and 13.4 ms for A.
- **Interpretation:** consistent with the linear model `t = α + β·d`.
- **Confidence:** moderate; only three depths.

### F4. B at 8192 needs caution
- **Observation:** 47.0 and 54.8 tokens/s; κ of 1.31 and 1.12.
- **Possible explanations:** position in the run, memory placement, driver
  behaviour, clock changes. None was tested.
- **Conclusion:** possible nonlinearity below our threshold. Unexplained.

### F5. The 512-token prefill measurement was not reliable
- **Observation:** block 2 was 33–59% faster than block 1 in all profiles.
- **Plausible explanation:** in block 1 this request came directly after the
  warm-up, in block 2 after a 4096-token request. One short warm-up may not
  finish first-use work such as shader preparation. The request also lasts only
  0.2–0.6 s.
- **Confidence:** high that the cell is unreliable; low for the cause.
- **Meaning:** a badly warmed short benchmark can create a false cliff. In block 1
  alone, all three profiles would have passed the prefill cliff threshold.

### F6. The simple memory formula was exact for the KV cache
- **Observation:** predicted 1188 MiB, engine reported 1188.00 MiB. For flash
  attention off, the attention-score estimate was 528 MiB; the compute buffer was
  493 MiB larger than A's.
- **Limit:** one standard full-attention architecture.

## Design weaknesses

- C was too far behind to compete. Reversals are most likely between close
  profiles, and we had only one close pair.
- One short warm-up was not enough.
- Temperature and clocks were not measured.
- Prefill speed is an average over the whole prompt.

## Open questions

1. Do rankings change when the model nearly fills VRAM?
2. Do they change among close profiles, such as microbatch sizes?
3. What causes the variation of B at 8192?

## Next step to propose

The decision table written in Phase 0 says: if no reversal is found, test **one**
memory-tight model once, then pivot if the result is still negative. The local
`qwen3:8b` fits this purpose without a download. Conditions: longer warm-up, closer
profiles, unchanged decision rules, and no deliberate overflow.

If that is also negative, better-supported directions are memory prediction,
llama.cpp regression detection on AMD/Vulkan, or a reproducible measurement
protocol (F5). The owner decides.
