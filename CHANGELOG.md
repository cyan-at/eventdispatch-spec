# Changelog

## Unreleased

- Reference implementation is python-eventdispatch 0.3.2, which fixes
  the overlap and registry-lock divergences; it passes every scenario.

## v0.1.0 (2026-11-28)

- First version. Profiles: base (core, queue, cs; required), timed,
  sim, recording. Carrier encoding and channels (informative).
- 46 conformance scenarios, fixture events, JSON Schemas.
- Reference runner `tools/check_python.py`: python-eventdispatch 0.3.1
  passes all scenarios except one listed divergence (DIVERGENCES.md).
