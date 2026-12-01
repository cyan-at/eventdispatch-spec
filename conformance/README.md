# Conformance

Each scenario in `scenarios/` is a JSON file
([scenario.schema.json](../schemas/scenario.schema.json)) that checks
one rule of the specification; its `spec` field names the section.
Every implementation runs every scenario of the profiles it claims,
with its own **runner**. The reference runner is
[tools/check_python.py](../tools/check_python.py).

## How a runner works

1. Create a blackboard and register the [fixture events](fixtures.md)
   plus the library's `CSWait`, `CSRelease` and (for `timed`)
   `TimerWait`, each under its name.
2. Create the dispatch the scenario names, called `fx`, and start it:

   | `dispatch` | Dispatch |
   |---|---|
   | `queue` | queue dispatch ([queue.md](../spec/queue.md)) |
   | `cs` | queue dispatch with the CS gate |
   | `sim` | sim dispatch ([sim.md](../spec/sim.md)) |
   | `sim-recording` | recording dispatch on the sim clock |
   | `wall-recording` | recording dispatch on the wall clock |
   | `core`, `queue-gate-once`, `queue-routed`, `cs-traced`, `sim-stepped` | a branch of a trunk level ([fixtures](fixtures.md#branches)) |

3. Run the `steps` in order (below).
4. Tear down: release all latches, clear CS waits, cancel live
   recording events, stop the dispatch.

A scenario with `"unit": "composite_semaphore"` drives a composite
semaphore directly, with no dispatch ([unit steps](#unit-steps)).

## Steps

| `op` | Does |
|---|---|
| `inject` | append `items` to the queue in one batch, and wake the dispatch |
| `settle` | wait until the dispatch is quiet (below) |
| `expect` | check `trace` and/or `records` now |
| `release_latch` | unblock every `FxLatch` waiting on `key` |
| `switch` | set the dispatch switch to `on` |
| `clear_cs_waits` | clear CS waits (all, or on `key`) |
| `cancel` | cancel `event_id` |
| `dispatch_direct` | (`core` only) deserialize and construct `item`, then call the dispatch's `dispatch` with it directly, bypassing any queue; a refusal (switch off) is not a failure of the step |

**Settle** is the only place time appears, and it belongs to the
runner, never the implementation under test: poll the queue length,
trace length, record count, and the number of live and scheduled
events, and return once the queue is empty and nothing has changed
for a short stable period (the reference uses 15 polls 10 ms apart).
A dispatch that never settles (within 5 s in the reference) fails the
scenario. Blocked events (a CSWait waiting for a round, an `FxLatch`)
do not prevent settling: they are quiet.

## Expectations

**Trace**: the list of entries fixtures appended, in the order they
were appended.

| Key | Passes when |
|---|---|
| `equals` | the trace is exactly this list |
| `contains` | every entry is in the trace |
| `absent` | no entry is in the trace |
| `order` | for each `[x, y]`, x's first occurrence comes before y's |
| `length` | the trace has this many entries |

Scenarios use `equals` only where causality fixes the whole order;
concurrent events are checked with `contains` and `order`.

**Records**: the recordings field, read without consuming it.
`equals` lists one object per record, in order; each is a **subset
match** — the listed fields must be equal, `$present` names fields
that must exist, `$absent` names fields that must not.

Numbers compare by value (2 equals 2.0, within 1e-9).

## Unit steps

For `"unit": "composite_semaphore"`, `keys` are the initial lefts.

| `op` | Does |
|---|---|
| `acquire` | acquire with `id` on a new thread or task; return once it is registered. With `expect_error`, the acquire must fail |
| `release` | release `key` with `status` (null: none) |
| `add_left`, `clear_left` | change the lefts between rounds |
| `forget` | drop `id`'s finished waiter, so the id can acquire again |
| `repeat` | run `steps` `n` times |
| `expect` | each id in `released` has been released (with `status`, if given); each id in `waiting` has not |

## Stress mode

Scenarios check causal order, so a correct implementation passes them
under any timing. A runner SHOULD offer a stress mode that runs every
scenario many times with random delays at the points where work moves
between threads or tasks — inside the fixtures' dispatch, finish and
run_outcome, before an event is finished, around the composite
semaphore's acquire and release, in the CSWait / CSRelease hooks, and
between runner steps — and reports any failure with the seed that
produced it.

The reference: `tools/check_python.py --stress N [--seed S]
[--max-delay-ms D] [--jobs J]`. Against python-eventdispatch 0.3.1 it
finds `cs/waits-first` failing in 2 of 5 runs (a CSRelease reaching a
CSWait before it waits), which a normal run never shows; 0.3.2 passes
1,325 stressed runs on CPython 3.13 and free-threaded 3.14t.

## Divergences

A scenario may list implementations that are known to fail it, in
`divergences`, with the reason ([DIVERGENCES.md](../DIVERGENCES.md)).
A runner reports those as expected failures, and reports an
unexpected pass, so the entry is removed once fixed.

## Claiming conformance

An implementation claims a profile when every scenario of it passes
(or is a listed divergence of that implementation). `base` is the
`queue` and `cs` scenarios together. State the claim with the spec
version: "eventdispatch spec v0.3: base, sim, recording".
