# Changelog

All notable changes to this project. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-26

First release: regression testing for LLM apps, with a judge you can check.

### Added
- Test cases in YAML with deterministic checks (`contains`, `not_contains`, `regex`, `numeric`, `refusal`) and an LLM judge for what code can't check; Ollama provider (#2).
- Runner and the Harborline Bank FAQ example suite, 28 cases tagged by area (#4).
- `compare`: case-by-case comparison of two runs with a paired-bootstrap interval, and a release gate where any regression in a `critical` case blocks (#6).
- Judge calibration against human labels and a position-bias test that judges each pair in both orders (#8); blind interactive scoring for collecting the labels (#16).
- Interactive HTML report and CLI (#10).
- Published runs v1, v2 and v3 on `llama3.2:3b` with a `qwen2.5:7b` judge: pass rate 82% → 89%, critical failures 1 → 0, gate passed (#14, #18).

### Fixed
- "I don't have that information" is now counted as a refusal (#12).

### Found
- The judge kept its pick in only 55% of swapped pairs, so the gate uses absolute 1–5 scores, not side-by-side comparisons.

[Unreleased]: https://github.com/Enoch-Nemili/evalforge/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Enoch-Nemili/evalforge/releases/tag/v0.1.0
