# Fixture events

Every runner implements these test-only events, registered under
these names. They append **trace entries** (JSON arrays) to one
shared, thread-safe list. All fixtures use the default deserialize
unless noted.

## Queue and CS fixtures

| Name | Arguments | dispatch | finish |
|---|---|---|---|
| `FxLog` | `tag` | trace `["dispatch", tag]` | trace `["finish", tag]` |
| `FxThen` | `tag, item...` | trace `["dispatch", tag]` | trace `["finish", tag]`, then enqueue every `item` in one batch |
| `FxId` | `tag` | nothing | trace `["id", tag, event_id]` |
| `FxFail` | `tag` | trace `["dispatch", tag]`, then fail | trace `["finish", tag]` (must never run) |
| `FxLatch` | `tag, key` | trace `["dispatch", tag]`, then block until the runner releases `key` | trace `["finish", tag]` |
| `FxSwitchOff` | `tag` | trace `["dispatch", tag]`, turn the dispatch switch off | trace `["finish", tag]` |
| `FxFinishFail` | `tag, item...` | trace `["dispatch", tag]` | enqueue every `item`, trace `["finish", tag]`, then fail |

## Sim fixtures

| Name | Arguments | dispatch | finish |
|---|---|---|---|
| `FxSim` | `tag, duration, item...` | quote `duration` | trace `["finish", tag, now]`, enqueue every `item` |
| `FxSimCancel` | `tag, duration, target_id` | quote `duration` | trace `["finish", tag, now]`, cancel `target_id` |
| `FxSimFinishFail` | `tag, duration` | quote `duration` | trace `["finish", tag, now]`, then fail |

## Recording fixtures

Recording events (recording deserialize: zero arguments allowed).

| Name | Arguments | dispatch | run_outcome | on_preempt |
|---|---|---|---|---|
| `FxRec` | `tag, duration, outcome, wake[, actual]` | quote `duration` | set wake; set actual_duration if given; return `outcome` | default |
| `FxRecPing` | none | quote 1 | return `"PONG"` | default |
| `FxRecFail` | `tag, duration` | quote `duration` | fail | default |
| `FxRecWall` | `tag, outcome, wake` | no quote | set wake; return `outcome` | default |
| `FxRecWallWait` | `tag` | no quote | trace `["dispatch", tag]`; wait for the preempt request (no timeout); return `"STOPPED"` | set wake false; return notes `{"note": "stopped"}` |

## Branches

Dispatches the runner builds from a [trunk](../spec/trunk.md) level,
overriding only the hooks listed. Every other hook keeps the level's
behavior. Trace entries are appended to the same trace as the events'.

| `dispatch` | Level | Overrides |
|---|---|---|
| `core` | `EventDispatch` | nothing; the runner calls its `dispatch` directly (`dispatch_direct`) |
| `queue-gate-once` | `BlackboardQueueCVED` | `prior_cb`: false on its first call, then the level's; `post_cb`: trace `["post_cb"]`; `after_drain(gate_open)`: trace `["after_drain", gate_open]` |
| `queue-routed` | `BlackboardQueueCVED` | `do_dispatch(item)`: an item named `FxAlias` is renamed `FxLog`; then the level's `do_dispatch` |
| `cs-traced` | `CSBQCVED` | `prior_cb`: trace `["prior_cb"]`, then the level's (the CS gate) |
| `sim-stepped` | `SimClockCSBQCVED` | `step_world(from, to)`: trace `["step", from, to]` |

`FxAlias` is not registered: only the branch's routing makes it run.

