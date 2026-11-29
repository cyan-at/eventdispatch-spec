# Changelog

## v0.3.0 (2026-11-28)

First release. Its version matches the implementations that follow
it: python-eventdispatch 0.3.x and the ports' 0.3.x releases implement
spec 0.3 ([overview.md#versioning](spec/overview.md#versioning)).

- **Profiles:** base (core, queue, cs; required), timed, sim,
  recording. Carriers (encoding and channels) are informative.
- **Clockless base:** nothing happens because time passes; only an
  Event finishing causes what happens next.
- **Errors:** a failed dispatch still releases its event; a failing
  finish or run_outcome never stops the dispatch.
- **CS gate:** CSWaits never overlap, within a batch too (overlap
  checks SHOULD cost one lookup per left); the gate waits until each
  CSWait is waiting on its semaphore, never judged by registration;
  the last CSWait using a semaphore removes its registration.
- **CS rounds:** the cut point (a right that acquires before a round
  completes is released by it); a released right is forgotten and may
  acquire again; rights SHOULD be taken in O(1).
- **Sim:** cancelling an id that is not scheduled does nothing; cancel
  MAY come from any thread, atomically with the driver.
- **Conformance:** 53 scenarios, fixture events, JSON Schemas, and the
  reference runner `tools/check_python.py`, with a stress mode
  (random delays at every thread hand-off) that runners SHOULD offer.
- **Reference implementation:** python-eventdispatch 0.3.2 passes
  every scenario, and 1,325 stressed runs on CPython 3.13 and
  free-threaded 3.14t. The 0.3.1 divergences it fixes are recorded in
  [DIVERGENCES.md](DIVERGENCES.md).
