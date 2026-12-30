# Engineering Rules

Permanent rules for every contributor, human or AI. This file is the single
source of truth. `CLAUDE.md` adds only the Claude Code workflow; if the two ever
conflict, this file wins and the conflict must be reported.

## 1. Purpose

Technical depth, correctness, reproducibility and education come before feature
count. No monetization, SaaS, or marketing work.

The project must not become only a wrapper around `llama-bench` or Ollama, a GUI
for existing flags, a random-search script, or a generic Optuna integration.

## 2. Working modes

**DEVELOPMENT MODE is the default.** Allowed: reading, research, documentation,
design, small scripts, light unit tests, non-destructive inspection.
Not allowed: loading models, GPU workloads, heavy CPU benchmarks, large
downloads, heavy compilation, unattended jobs.

**BENCHMARK MODE needs explicit owner approval for each session.** Before asking,
state what will run, the expected resources and duration, and whether other
applications should be closed. Never switch modes automatically.

## 3. Machine safety

- Never change overclocking, voltage, fans, power limits, BIOS, Resizable BAR,
  drivers, kernel parameters, pagefile, or Windows power/security settings.
- Never restart or shut down the machine.
- Terminate only processes this project started, by PID.
- No intentional out-of-memory tests; keep RAM and VRAM safety margins.
- Every benchmark process needs a time limit, a known owner, resource
  monitoring where supported, failure handling, and cleanup.
- Never modify Ollama's model storage. Read-only access is allowed.

## 4. Measurement rules

- Keep separate: GPU utilization, dedicated memory, shared memory, allocated
  memory, resident memory.
- Unavailable telemetry is recorded as unavailable, never as zero.
- Distinguish context **capacity** (`n_ctx`) from **populated depth**.
- Distinguish prompt processing from generation. Never derive a decode rate from
  a time that includes prefill.
- Exit code zero does not mean that a benchmark is valid.
- Keep raw observations, including failed runs. No cherry-picking.
- Mark invented example numbers as `ILLUSTRATIVE`.
- Record for each run: CPU, GPU, OS, driver, backend, engine build and commit,
  model name, file hash, architecture, quantization, context capacity, populated
  depth, prompt and generated tokens, sampling, GPU layers, batch, microbatch,
  threads, flash attention, KV types, cold/warm state, prefix-cache behaviour,
  available RAM and VRAM, warnings and errors, duration.

## 5. Claims

- Separate hypotheses, observations, interpretations and conclusions.
- Keep these improvements separate: faster inference, lower memory, faster
  tuning, better stability, changed output quality.
- Never lower the context requirement to get a better number.
- Attribute existing techniques. A novelty claim needs prior-art analysis and
  experimental evidence.
- Report evidence against our hypothesis as prominently as evidence for it.
- Comparisons use the same hardware, backend, model, quantization, workload,
  quality requirement, budget and method.

## 6. Software

- Simple, maintainable code. No premature abstraction, services, or Docker.
- Prefer explicit failure over silent fallback. Do not hide warnings.
- Tests verify meaningful behaviour. Never weaken a test to make it pass.
- Add a dependency only when there is a stated need.

## 7. Languages

English: code, comments, identifiers, commits, public documentation.
Turkish: learning reports, phase reports, explanations to the owner.

## 8. Git and privacy

- No remote, push, publication, or history rewriting without approval.
- Do not commit model weights, credentials, personal information, large
  binaries, or raw logs that contain local paths, user names, or host names.
- Review benchmark artifacts for private information before publication.

## 9. Phases

Each phase ends with a report and stops until the owner approves the next one.
Every phase follows
[LEARNING_PROTOCOL.md](docs/learning/LEARNING_PROTOCOL.md).
