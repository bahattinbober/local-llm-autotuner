# Contributing

The binding rules are in [AGENTS.md](AGENTS.md). The most important ones:

- No change may start a model or use the GPU by default.
- Never weaken a safety limit or a test to make something pass.
- Missing data stays "unknown". Synthetic data is labelled SYNTHETIC.
- Keep failed and negative results.
- Separate faster inference, lower memory and changed output quality.
- New dependencies need a stated reason. So far there are none.

Before a pull request:

```
python -m unittest discover -s tests
cd experiments/phase_1 && python -m unittest
cd ../phase_2b && python -m unittest
```

The last two need Windows. The native tests are skipped as BLOCKED; do not work around a
security product to run them.

**Benchmark data** is welcome if it contains the manifest, all rows including failures, the
driver version and the engine commit. Clean it first with
`python experiments/sanitize.py SOURCE TARGET`.

The project uses the [MIT license](LICENSE). By contributing you agree that your contribution is
published under it. Do not submit code whose license you cannot name.
