# Phase 1B Recovery Results

Run `20261230-102753`, 2026-12-30. Measured values only; interpretation is in
[PHASE_1B_RECOVERY_FINDINGS.md](../research/PHASE_1B_RECOVERY_FINDINGS.md), method in
[PHASE_1B_RECOVERY_METHODOLOGY.md](PHASE_1B_RECOVERY_METHODOLOGY.md).

## 1. Execution

- Status: complete on the single allowed attempt, 6 min 12 s including the file checks
  and the 60 s admission observation. No stop condition reached.
- 27 of 27 measured requests valid; 18 warm-ups and 1 smoke test. No retries, no
  exclusions.
- Background GPU use during measurements: at most 1.1% (limit 10%).
- All servers were stopped. Their exit code 1 comes from our termination.
- No line containing "warn", "error" or "fail" in the engine logs.

**Changed since 1A and 1B:** GPU driver 32.0.32031.5009 (Radeon Software 26.12.1),
before 32.0.31044.16. Engine, Vulkan library and model hashes are unchanged. The harness
does not record the driver; it was read from the registry minutes before the run and
added to the shareable manifest.

## 2. Admission

| | Preparation, 2026-12-29 | Pre-check, 2026-12-30 | In the run |
|---|---|---|---|
| Highest idle VRAM (GiB) | 1.233 | 0.579 | 0.681 |
| Projected total with margin (GiB) | 6.618 | 5.964 | 6.066 |
| Lowest free RAM (GiB) | 8.74 | 10.64 | 10.52 |
| Admitted (≤ 6.5) | No | Yes | Yes |

## 3. Effective settings reported by the engine

All profiles: 37/37 GPU layers, capacity 2304, batch 2048, flash attention enabled, GPU
weights 4643.78 MiB, KV cache 324.00 MiB.

| | U128 | U256 | U512 |
|---|---|---|---|
| Microbatch | 128 | 256 | 512 |
| GPU compute buffer (MiB) | 22.57 | 45.13 | 90.26 |

## 4. Decode, tokens/s

| Depth | U128 | U256 | U512 |
|---|---|---|---|
| 512 | 57.83–57.97 → **57.90** | 57.70–57.84 → **57.76** | 57.14–57.54 → **57.39** |
| 1024 | 57.07–57.26 → **57.15** | 56.94–57.07 → **57.01** | 56.57–56.79 → **56.71** |
| 2048 | 55.56–55.59 → **55.57** | 55.32–55.49 → **55.40** | 55.09–55.20 → **55.14** |

Each cell in sections 4 to 6: minimum–maximum of three blocks → mean.

## 5. Prefill, tokens/s (average over the whole prompt)

| Depth | U128 | U256 | U512 |
|---|---|---|---|
| 512 | 2145–2232 → **2191** | 2290–2317 → **2308** | 2289–2341 → **2310** |
| 1024 | 2188–2197 → **2193** | 2315–2342 → **2328** | 2334–2352 → **2341** |
| 2048 | 2123–2151 → **2138** | 2267–2278 → **2272** | 2280–2306 → **2295** |

## 6. Engine time per request (prefill + 128 tokens), ms

| Depth | U128 | U256 | U512 |
|---|---|---|---|
| 512 | 2424–2432 → **2427** | 2417–2425 → **2421** | 2426–2445 → **2435** |
| 1024 | 2685–2693 → **2689** | 2668–2668 → **2668** | 2672–2683 → **2677** |
| 2048 | 3238–3250 → **3243** | 3190–3196 → **3194** | 3189–3202 → **3196** |

Largest block-to-block spread in any cell: prefill 4.1%, decode 0.7%, engine time 0.8%.
None exceeds the 10% drift limit.

## 7. Memory and sensors (peaks)

| | U128 | U256 | U512 |
|---|---|---|---|
| Dedicated GPU memory, our process (GiB) | 4.96 | 5.02 | 5.06 |

- Highest card total: 5.77 GiB (limit 6.5). Memory outside our process: 0.68–0.71 GiB.
- Shared GPU memory of our process: at most 0.04 GiB. Lowest free RAM: 5.77 GiB.
- GPU at most 60 °C, hotspot 76 °C, memory 70 °C, board power 157 W. Chip-only power is
  unavailable.
- Each measured request has only 1 to 3 telemetry samples; short peaks can be missed.

## 8. Pre-registered decisions

Advantage of the first profile, blocks 1 / 2 / 3:

| Pair, metric | At 512 | At 2048 | Candidate reversal |
|---|---|---|---|
| U128–U256 decode | 0.0 / +0.4 / +0.4% | +0.4 / +0.4 / +0.1% | No |
| U128–U512 decode | +0.5 / +0.8 / +1.4% | +0.7 / +0.9 / +0.8% | No |
| U256–U512 decode | +0.5 / +0.4 / +1.0% | +0.2 / +0.5 / +0.7% | No |
| U128–U256 prefill | −3.8 / −5.6 / −6.7% | −5.9 / −6.8 / −6.2% | No |
| U128–U512 prefill | −4.9 / −4.3 / −7.2% | −7.2 / −7.4 / −7.5% | No |
| U256–U512 prefill | −1.1 / +1.2 / −0.4% | −1.2 / −0.6 / −1.2% | No |
| U128–U256 engine time | −0.4 / −0.2 / −0.3% | −1.3 / −1.7 / −1.7% | No |
| U128–U512 engine time | 0.0 / +0.3 / +0.6% | −1.5 / −1.5 / −1.5% | No |
| U256–U512 engine time | +0.4 / +0.5 / +0.8% | −0.2 / +0.2 / +0.2% | No |

- No difference reaches the 10% practical margin.
- **Regret of choosing at 512 tokens: 0%** in all three metrics.
- **No candidate cliff:** κ is 0.99–1.09 for prefill and 1.00–1.01 for decode (limit 1.5).
- U128 and U512 change order in engine time between 512 and 2048 tokens. The
  difference is at most 1.5%, so it is not a reversal under the fixed rule.

## 9. Warm-up requests (not part of the decisions)

The first request of each measured process decoded at 28.7–29.2 tokens/s, the second at
56.6–57.2. The first process with microbatch 128 also had a slow first prefill: 1076
tokens/s, against 1924 and 1925 in its later processes.

## 10. Chart

![Decode, prefill, engine time and GPU memory by context depth](../../experiments/phase_1b_recovery/plots/20261230-102753.svg)

The curves overlap because the profiles are nearly equal.

## 11. Files

In `experiments/phase_1b_recovery/`: `raw/20261230-102753/` (unmodified, local only),
`manifests/` (redacted manifest, order, hashes, driver), `processed/` (statistics, rows,
admission observations), `plots/`.
