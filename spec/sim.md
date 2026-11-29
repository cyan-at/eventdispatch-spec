# Simulated clock (optional profile)

A **sim dispatch** is a CS queue dispatch whose events quote
durations instead of occupying threads. It owns a simulated clock,
`now`, that starts at 0 and moves **only when an event completes**,
so the sim profile obeys the clockless rule: time is a consequence of
events, never their cause.

*Reference:* `SimClockCSBQCVED` (sim.py), `SimEvent`.

## Quotes

For every item except `CSWait` and `CSRelease`, the sim dispatch:

1. deserializes and constructs the event, as a queue dispatch does;
2. calls its dispatch **synchronously**; dispatch returns a
   **duration** — the quote — and does nothing else (no outcome, no
   mutation);
3. records `started_at = now` and `quoted_duration = duration`, and
   schedules the completion at `now + duration`.

A quote MUST be a number ≥ 0. A missing or negative quote fails the
item ([queue.md#failed-items](queue.md#failed-items)). Durations are
in the clock's units, whatever they are; the clock is agnostic.

## Ordering

The dispatch fires completions one at a time, on one driver:

- the next completion is the one with the **earliest completion
  time**; completions at the same time fire in the order they were
  quoted;
- firing a completion sets `now` to its completion time, steps the
  world (below), and runs the event's finish;
- items a finish enqueues are quoted at the new `now`.

The driver alternates: drain the queue (quoting everything in it),
fire one completion, repeat. It is idle only when the queue is empty
and nothing is scheduled.

Because one driver fires every completion in a fixed order, a sim
run is deterministic: the same items give the same sequence of
finishes at the same times, in every implementation.

## Cancel

`cancel(event_id)` removes a scheduled completion. The event never
reaches finish and leaves no effects.

Cancelling an id that is not scheduled — already fired, already
cancelled, or never used — MUST do nothing. In particular it MUST
NOT affect a later event that is given the same id after ids wrap.

`cancel` MAY be called from any thread or task (a carrier's `control`
channel delivers cancels from outside the driver). Taking an event to
fire and cancelling it MUST be atomic with respect to each other: a
cancel lands either before (the event never fires) or after (it is a
no-op, and on a recording dispatch no PREEMPTED record is written).

## World stepping

Before each completion fires, the dispatch steps the world from the
old `now` to the completion time. By default there is no world: the
clock alone is the mechanism. Engine adapters (a physics engine, a
hand-written simulator) override only this step.

An implementation MUST make "an engine is attached" (world stepping
is overridden) an explicit property;
[recording.md#settling](recording.md#settling) depends on it.

*Reference:* `step_world(from_t, to_t)`; Python detects the override
by comparing methods.

## CS

`CSWait` and `CSRelease` complete by condition, not duration, so they
stay outside the simulated clock:

- CSWaits are dispatched as on a [CS dispatch](queue.md#cs-gate), on
  their own threads or tasks.
- Instead of blocking until the CSWaits register, the gate is a
  verdict: while any accepted CSWait is unregistered, the drain is
  deferred (the rest of the queue stays queued) and the driver keeps
  firing scheduled completions.
- Once the gate is open, `CSRelease` items are taken out of the queue
  and dispatched on their own threads or tasks, never quoted.

What enters the sim is the consequence: the CSWait's finish enqueues
its pending item, which the driver quotes at the current `now`.
