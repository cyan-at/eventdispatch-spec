# Recording (optional profile)

An event that **opts in to recording** has its completion written as
a **record** to the dispatch's **recordings field**, where a consumer
reads it. Events that do not opt in run unchanged and are never
recorded.

There are two recording dispatches: one on the
[simulated clock](sim.md) and one on the wall clock. The same
recording event runs on both.

*Reference:* recording.py — `RecordingEvent`, `RecordingMixin`,
`SimClockRecordingDispatch`, `WallClockRecordingDispatch`,
`RecordingLog`.

## Recording protocol

A recording event provides:

- **dispatch** → scheduling only: keep the arguments and return a
  duration quote in the clock's units. Required on the sim clock,
  ignored on the wall clock.
- **run_outcome** → the work: produce and apply the outcome, and
  return it. On the sim clock it runs at completion time; on the wall
  clock it runs on the event's own thread or task.
- **wake** → a flag the event sets (default true; settable from
  run_outcome or on_preempt). A record whose wake is true requests
  the consumer's attention. The dispatch never decides wake.
- **on_preempt** (optional) → called when the event is preempted; it
  may set wake and may return notes for the record. It MUST NOT
  change world state.
- **actual_duration** (optional) → set by run_outcome when the
  outcome took less than the quote.

If run_outcome fails, no record is written; the event is released
and the dispatch carries on ([core.md#errors](core.md#errors)).

The event does not write its record: the recording dispatch does. A
recording event's finish is not part of the protocol; on a dispatch
that does not record, its finish runs run_outcome and records
nothing.

## Deserialize

A recording event's deserialize accepts **zero arguments**: unlike
the default ([queue.md#deserialize](queue.md#deserialize)), an item
with nothing after the name is dispatchable.

## Records

Records land in the recordings field in completion order. A record
is a JSON object ([record.schema.json](../schemas/record.schema.json)):

| Field | Always | Meaning |
|---|---|---|
| `event_id` | yes | the event's id |
| `event` | yes | the event's **registry name** (the name in its queue item) |
| `args` | yes | its dispatch arguments |
| `started_at` | yes | clock time it started |
| `t` | yes | clock time the record was written |
| `wake` | yes | the event's wake flag |
| `outcome` | yes | what run_outcome returned, or `"PREEMPTED"` |
| `duration` | sim clock | the quote |
| `actual_duration` | if set | the event's actual_duration |
| `elapsed` | preempted | time since started_at |
| `progress` | preempted, sim clock | elapsed / quote, when the quote is > 0 |
| `notes` | preempted, if on_preempt returned notes | |
| `partial_outcome` | preempted, wall clock | what run_outcome returned |

## The recordings field

The recordings field is a buffer with exactly one consumer:

- the dispatch appends records;
- **take** blocks until at least one record is buffered, then returns
  and removes everything buffered, in order;
- a non-consuming peek MAY exist for tests and diagnostics.

The dispatch's responsibility stops at the field.

## Settling

Sim clock only. When run_outcome sets `actual_duration` below the
quote, the clock settles back to `started_at + actual_duration`,
after the record is written — but only if:

- **no engine is attached** ([sim.md#world-stepping](sim.md#world-stepping)).
  With an engine attached the world has already been stepped to the
  quote, so settling MUST fail with an error instead;
- no other completion is scheduled before the settled time.

An `actual_duration` at or beyond the quote is recorded and does not
move the clock.

## Preemption

`cancel(event_id)`:

- **Sim clock**: removes the scheduled completion; the event never
  runs. The PREEMPTED record is written **at cancel time**, with
  `elapsed` and `progress`.
- **Wall clock**: asks the running event to stop. Stopping is the
  event's job — run_outcome checks for (or waits on) the preempt
  request and returns its partial outcome. The PREEMPTED record is
  written **when the event returns**, with `partial_outcome`. There is
  no timeout: an event that never returns writes no record.

on_preempt runs before the PREEMPTED record is written (on the wall
clock, after run_outcome returns), so its wake and notes win.

## Wall clock

The wall-clock recording dispatch is a CS queue dispatch whose `now`
is a monotonic clock in seconds. A recording event's dispatch runs
inline (its quote is ignored), then run_outcome runs on the event's
own thread or task; the record is written when it returns. Other
events are dispatched exactly as on a CS dispatch.

## Blackboard keys

`recordings`: the recordings field, registered by the dispatch at
construction.
