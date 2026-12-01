# Changelog

## v0.3.3

- **Trunk:** the dispatches form one chain of named levels —
  `EventDispatch`, `BlackboardQueueCVED`, `CSBQCVED`,
  `SimClockCSBQCVED`, `SimClockRecordingDispatch`,
  `WallClockRecordingDispatch` — and every level is a public base an
  application extends through hooks ([trunk.md](spec/trunk.md)).
  This names the structure the reference already has, so it is part
  of spec 0.3: python-eventdispatch 0.3.3 conforms unchanged, and the
  ports adopt it in their next 0.3.x releases.
- **Events and the blackboard:** every implementation keeps the
  reference's event interface (`deserialize(ed, blackboard, tokens)`,
  the `(event_id, blackboard)` constructor, `dispatch(ed, args)`,
  `finish(ed, args)`, `get_id()`), and the blackboard is the registry
  and holds `<name>_queue`, `<name>_hb` and `<name>_dispatch` (plus
  `_mutex` / `_cv` where the language has them). The drain loop is
  `run(blackboard, prefix, ...)`.
- **Hooks:** `dispatch`, `dispatch_finish`, `reserve_event_id` /
  `release_event_id` (core); the drain cycle `idle`, `prior_cb` (the
  gate verdict), `drain`, `do_dispatch`, `post_cb`, `after_drain`
  (queue); `step_world` (sim).
- **Conformance:** 6 `trunk/` scenarios run branches of the levels
  (fixtures.md#branches), with the new step `dispatch_direct`.
  59 scenarios in all.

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
