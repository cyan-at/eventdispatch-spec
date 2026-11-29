# Changelog

## Unreleased

- Reference implementation is python-eventdispatch 0.3.2, which fixes
  the overlap and registry-lock divergences; it passes every scenario.
- CS gate: a CSWait is also rejected when its lefts overlap an earlier
  CSWait's in the same batch; CSWaits never overlap. Overlap checks
  SHOULD cost one lookup per left.
- New scenarios: `cs/overlap-in-batch`, `cs/same-lefts-in-batch`,
  `cs/empty-item`.
- Errors: a failed dispatch still releases its event, and a failing
  finish or run_outcome never stops the dispatch. Cancelling an id
  that is not scheduled does nothing. Fixtures `FxFinishFail`,
  `FxSimFinishFail`, `FxRecFail`; scenarios `queue/finish-error`,
  `sim/finish-error`, `recording/outcome-error`.
- CS rounds: the cut point (a right that acquires before a round
  completes is released by it), and a released right is forgotten and
  may acquire again; rights SHOULD be taken in O(1). Scenario
  `cs/unit-reacquire` (53 in all).
- Sim cancel MAY come from any thread; taking an event to fire and
  cancelling it are atomic with respect to each other.
- CS registration: the gate waits until each CSWait is waiting on its
  semaphore (not merely registered, and not judged by registration);
  the last CSWait using a semaphore removes its registration.
- Stress mode: runners SHOULD run scenarios under random delays at
  every thread hand-off; the reference runner's `--stress`.

## v0.1.0 (2026-11-28)

- First version. Profiles: base (core, queue, cs; required), timed,
  sim, recording. Carrier encoding and channels (informative).
- 46 conformance scenarios, fixture events, JSON Schemas.
- Reference runner `tools/check_python.py`: python-eventdispatch 0.3.1
  passes all scenarios except one listed divergence (DIVERGENCES.md).
