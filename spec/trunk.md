# Trunk

*Profile: base (the sim and recording levels belong to those profiles).*

The dispatches form one chain, the **trunk**. Each level adds one
capability to the level below it, and every level is a public base:
an application builds its own dispatch (a **branch**) by extending
whichever level has what it needs and overriding hooks, never by
rewriting the drain loop.

## Levels

| Level | Extends | Adds | Profile |
|---|---|---|---|
| `EventDispatch` | — | the event lifecycle: dispatch, finish, event ids, the dispatch switch | base |
| `BlackboardQueueCVED` | `EventDispatch` | the blackboard, the queue and the drain loop | base |
| `CSBQCVED` | `BlackboardQueueCVED` | CSWait / CSRelease and the CS gate | base |
| `SimClockCSBQCVED` | `CSBQCVED` | the sim clock and its driver | sim |
| `SimClockRecordingDispatch` | `SimClockCSBQCVED` | records, on the sim clock | recording |
| `WallClockRecordingDispatch` | `CSBQCVED` | records, on the wall clock | recording |

An implementation MUST expose every level of each profile it claims,
under these names, as a type an application can extend or configure:
a subclass, an embedding struct, or a type built with its own hooks,
whichever is idiomatic. Hook names below are canonical; an
implementation spells them in its language's case (`prior_cb`,
`priorCb`, `PriorCB`). In languages with async functions, hooks MAY
be async.

Extending a level MUST NOT require re-implementing the level's own
behavior: a branch overrides a hook and can reach the level's own
version of that hook (`super`, an embedded value, a default method).

## Events

Every implementation keeps the reference's event interface, spelled in
its language:

| Member | Called | Does |
|---|---|---|
| constructor `(event_id, blackboard)` | by the queue level, with what `deserialize` returned | — |
| `deserialize(ed, blackboard, tokens)` | for each queue item, before construction; a function of the event *type*, not an instance | returns the constructor arguments and the dispatch arguments, or rejects the item |
| `dispatch(ed, args)` | in the event's own task | the work |
| `finish(ed, args)` | after `dispatch` returns | decides what is dispatched next |
| `get_id()` | any time | the event id |

`ed` is the dispatch running the event, so an event reaches the
blackboard, the queue and the other events through it. Where a
language cannot pass a type as a value (Kotlin, C++, Go, Rust), an
event type is registered as an entry holding its constructor and its
`deserialize`.

## The blackboard

The blackboard is where a dispatch and its events meet. A queue-level
dispatch named `name` keeps these keys on it:

| Key | Holds |
|---|---|
| `<event type name>` | the event type (or its registered entry): the blackboard **is** the registry |
| `<name>_queue` | the queue: a list of items |
| `<name>_hb` | the heartbeat: true while the dispatch runs; `run` returns once it is false and nothing is left to do |
| `<name>_dispatch` | the dispatch itself |
| `<name>_mutex`, `<name>_cv` | the queue's lock and condition variable, where the language has them |

A producer enqueues by appending items to `<name>_queue` under
`<name>_mutex` and notifying `<name>_cv`. Implementations MAY also
offer an `enqueue` that does exactly that. Two dispatches with different
names can share one blackboard.

## EventDispatch

The lifecycle of [core](core.md), with no queue.

| Hook | Called | Level's behavior |
|---|---|---|
| `dispatch(event, args)` | to start an event | runs `event.dispatch` in the event's own task; then `dispatch_finish` |
| `dispatch_finish(event, args)` | when the event's dispatch returns | `finish`, unless dispatch failed; the event is released either way |
| `reserve_event_id()` / `release_event_id(id)` | around each event | ids unique among live events |

While the dispatch switch is off, `dispatch` refuses the event: it does not run, and the caller is told (an error or a false result). The queue level counts a refused event as a failed item.

## BlackboardQueueCVED

Adds the queue of [queue](queue.md) and one drain loop that every
level above shares. The loop is `run(blackboard, prefix, ...)`, a
blocking call meant as a task's or thread's entry point, as in the
reference. Implementations MAY also offer `start` / `stop`
conveniences that run it on a new task and end it through
`<name>_hb`. The loop runs one **cycle** at a time:

1. Wait while `idle()` is true.
2. `prior_cb()`. Its result is the **gate verdict**: false closes the
   gate for this cycle; anything else (including no result) opens it.
3. If the gate is open: `drain()`, then `post_cb()`.
4. `after_drain(gate_open)`.

| Hook | Level's behavior |
|---|---|
| `idle()` | true when the queue is empty |
| `prior_cb()` | nothing (the gate is open) |
| `drain()` | takes every queued item, in order, and passes each to `do_dispatch` |
| `do_dispatch(item)` | deserializes, constructs and dispatches one item; false if it failed |
| `post_cb()` | nothing |
| `after_drain(gate_open)` | nothing |

Guarantees:

- An enqueue is never lost between `idle()` and the wait: the loop
  either sees the item or is woken by it.
- One cycle runs at a time, on one task.
- When the gate is closed, the queue is left as it is: nothing is
  drained, and `post_cb` does not run.
- `drain` takes at least every item queued when it began.

`queue_length` and `live_events` (or the language's equivalents) are
readable at this level and above.

## CSBQCVED

Overrides `prior_cb` with the CS gate of
[queue](queue.md#cs-gate): it takes this cycle's CSWaits out of the
queue, dispatches the accepted ones, and returns once each is waiting.
The rest of the queue is drained by `drain`. Adds `clear_cs_waits`.

## SimClockCSBQCVED

See [sim](sim.md). Overrides:

| Hook | Behavior at this level |
|---|---|
| `do_dispatch(item)` | quotes the event and schedules its completion; CSWait / CSRelease are dispatched as at `CSBQCVED` |
| `prior_cb()` | the CS gate as a verdict: false while an accepted CSWait is not yet waiting; never blocks |
| `idle()` | the queue is empty and nothing is scheduled |
| `after_drain(gate_open)` | fires the soonest scheduled completion |

Adds `step_world(from, to)`, called before each completion fires
(nothing at this level), `cancel(id)`, and `now`.

## The recording levels

See [recording](recording.md). `SimClockRecordingDispatch` and
`WallClockRecordingDispatch` override `dispatch_finish` (and, on the
sim clock, the completion step) to write records, and add `cancel`
with preemption and the recordings field.

## Conformance

The `trunk/` scenarios run **branches** that the runner builds from a
level, overriding only the hooks the fixture lists
([fixtures](../conformance/fixtures.md#branches)). Each checks that a
hook is called where this document says, and that a branch keeps its
level's behavior.

*Reference:* python-eventdispatch's classes have these names; its
`run()` loop calls the hooks above. Its `EventDispatch` takes a
constructed event; its queue level owns the registry (on the
blackboard).
