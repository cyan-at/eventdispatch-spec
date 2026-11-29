# Core (base profile)

## Lifecycle

Every Event goes through four steps, in this order:

1. **Deserialize**: the queue item's arguments become the event's
   constructor arguments and its dispatch arguments. Deserialize
   involves no event instance; it is a property of the event type
   (see [queue.md#deserialize](queue.md#deserialize)).
2. **Construct**: the event is created, with its event id and the
   blackboard.
3. **Dispatch**: the event's work runs with the dispatch arguments.
   Each dispatched event runs concurrently with every other: an
   event that blocks in dispatch MUST NOT block other events'
   dispatch or finish.
4. **Finish**: when dispatch returns, finish runs with the same
   arguments. Finish deals with the outcome and decides what happens
   next — typically by enqueuing queue items. **Only an event's
   finish defines what is dispatched after it**; the dispatch never
   decides.

Finish happens after its own dispatch returns. Nothing else about
two events' relative order is guaranteed unless one causes the
other (see [overview.md](overview.md#the-rule-clockless)).

When finish returns, the event's id is released
([queue.md#event-ids](queue.md#event-ids)).

*Reference:* `Event.deserialize` (static), `Event.dispatch`,
`Event.finish`; `EventDispatch.dispatch` runs dispatch on an
`EventThread` whose completion callback calls finish.

## Errors

Events are expected to handle their own errors. When one escapes:

- **Dispatch fails** (raises, returns an error): finish MUST NOT be
  called, and the event MUST still be **released** — it stops being
  live, and its id is released — exactly as if finish had run.
- **Finish fails**: the event MUST still be released, and the
  dispatch MUST carry on dispatching and finishing other events.
  Whatever finish enqueued before it failed stays enqueued.

Either way the failure SHOULD be logged, and other events are
unaffected. A failing event never stops a dispatch.

## Dispatch switch

A dispatch has a **dispatch switch**, on by default.

- While the switch is off, dispatching an event MUST fail: the event
  is not started, and its queue item is dropped (not retried).
- Any event or actor MAY turn the switch off, and back on.
- Turning it on again resumes dispatching for items that arrive
  afterwards.

The switch is the stop mechanism: it halts all further dispatching
until it is cleared.

*Reference:* `dispatch_switch` / `dispatch_switch_mutex`;
`EventDispatch.dispatch` raises while the switch is off.

## Blackboard

The blackboard is a key/value store shared by events and
dispatches. Values may be of any type. Implementations MUST make
concurrent reads and writes from events safe.

Keys this specification reserves are listed with the profile that
uses them ([queue.md](queue.md#blackboard-keys),
[cs.md](cs.md#blackboard-keys),
[recording.md](recording.md#blackboard-keys)). Everything else
belongs to the application.

*Reference:* the Python `Blackboard` also offers per-key watches
(`register_payload` / `release_cv`); they are not part of v0.1.
