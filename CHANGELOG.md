# Changelog

## Unreleased

- Reference implementation is python-eventdispatch 0.3.2, which fixes
  the overlap and registry-lock divergences; it passes every scenario.
- CS gate: a CSWait is also rejected when its lefts overlap an earlier
  CSWait's in the same batch; CSWaits never overlap. Overlap checks
  SHOULD cost one lookup per left.
- New scenarios: `cs/overlap-in-batch`, `cs/same-lefts-in-batch`,
  `cs/empty-item` (49 in all).

## v0.1.0 (2026-11-28)

- First version. Profiles: base (core, queue, cs; required), timed,
  sim, recording. Carrier encoding and channels (informative).
- 46 conformance scenarios, fixture events, JSON Schemas.
- Reference runner `tools/check_python.py`: python-eventdispatch 0.3.1
  passes all scenarios except one listed divergence (DIVERGENCES.md).
