# Divergences

Where an implementation departs from the specification. Each entry
says what the specification requires, what the implementation does,
and whether a scenario checks it.

## python-eventdispatch 0.3.2

### Record event name

*Spec:* [recording.md#records](spec/recording.md#records) — `event` is
the registry name.

*0.3.2:* `event` is the class name (`type(event).__name__`). They are
the same whenever an event is registered under its class name, as
every fixture is.

*Scenario:* none.

### Engine detection

*Spec:* [sim.md#world-stepping](spec/sim.md#world-stepping) — "an
engine is attached" is an explicit property.

*0.3.2:* detected by comparing `step_world` with the base method.
Equivalent in behavior.

*Scenario:* none.

### Gate wait backstop

*Spec:* [overview.md](spec/overview.md#the-rule-clockless) — no
timeouts in the framework.

*0.3.2:* `SimClockCSBQCVED.run` waits on `cs_cv` with a 0.1 s timeout
when the CS gate is closed and nothing is scheduled, as a backstop
for shutdown. It changes no outcome.

*Scenario:* none.
## Fixed in python-eventdispatch 0.3.2

### Overlap

*Spec:* [queue.md#cs-gate](spec/queue.md#cs-gate) — a rejected CSWait
is dropped and MUST NOT be waited for.

*0.3.1 (fixed in 0.3.2):* `CSBQCVED._dispatch_cs_waits` adds every CSWait's identifier
to the expected set, including rejected ones. When a batch holds an
accepted CSWait and a rejected one, the blocking `prior_cb` waits for
the rejected identifier, which never registers: the drain blocks
forever, holding the queue lock. A batch with only rejected CSWaits
is unaffected (the wait is skipped). `SimClockCSBQCVED` already
excludes rejected identifiers.

*Scenario:* `cs/overlap-rejected-mixed`.

### Registry lock

*Spec:* [cs.md#cswait](spec/cs.md#cswait) — a CSWait's registry check
and registration are one atomic step.

*0.3.1 (fixed in 0.3.2):* `with a and b:` acquires only `b` (Python's `and` returns its
second operand), so `CSWait.dispatch`, `CSWait.cleanup` and
`_dispatch_cs_waits` hold `cs_cv_l` but not `cs_registry_l`, while
`CSRelease.dispatch` reads the registry under `cs_registry_l` only.
A CSRelease can read the registry while a CSWait modifies it.

*Scenario:* none (a race; not reliably observable).

### Overlap in batch

*Spec:* [queue.md#cs-gate](spec/queue.md#cs-gate) — a CSWait is
rejected if its lefts overlap a live CSWait's **or an earlier CSWait's
in the same batch**.

*0.3.1 (fixed in 0.3.2):* overlap was only checked against the
registry of live CSWaits. Two overlapping CSWaits in one batch were
both accepted, and both registered semaphores under their shared
left.

*Scenario:* `cs/overlap-in-batch`.

### Empty item on a CS dispatch

*Spec:* [queue.md#failed-items](spec/queue.md#failed-items) — an empty
item is skipped and the drain continues.

*0.3.1 (fixed in 0.3.2):* the CS gate's partition read `instance[0]`
without a check, so an empty item raised inside the drain and stopped
the dispatch.

*Scenario:* `cs/empty-item`.

### Failed events

*Spec:* [core.md#errors](spec/core.md#errors) — a failed dispatch
still releases its event; a failing finish (or run_outcome) never
stops the dispatch.

*0.3.1 (fixed in 0.3.2):* a dispatch that raised killed its thread
before the completion callback, so the event stayed in
`thread_registry` and its id was never released. On the sim clock,
finish and run_outcome run on the one driver thread, so one that
raised killed the driver: no later completion ever fired.

*Scenarios:* `sim/finish-error`, `recording/outcome-error`
(`queue/finish-error` passed on 0.3.1 too).

### Stale cancel

*Spec:* [sim.md#cancel](spec/sim.md#cancel) — cancelling an id that is
not scheduled does nothing.

*0.3.1 (fixed in 0.3.2):* `cancel` remembered any id, so after ids
wrapped, the next event given a cancelled-but-finished id was
silently dropped.

*Scenario:* none (needs the ids to wrap); the reference's unit tests
force the wrap.

### Rights during a completing round

*Spec:* [cs.md#rounds](spec/cs.md#rounds) — the cut point; a released
right is forgotten.

*0.3.1 (fixed in 0.3.2):* a completing round iterated the dict of
rights under `left_lock` while `acquire` inserted into it under
`right_lock`: a right acquiring at that moment raised "dictionary
changed size during iteration" partway through the release, leaving
the semaphore wedged mid-round. Released rights were never removed,
so every round re-released every past right, and a released
identifier could not acquire again ("right identifier already
exists").

*Scenario:* `cs/unit-reacquire`; the reference's unit tests include a
stress test for the race.

### Cancel from another thread

*Spec:* [sim.md#cancel](spec/sim.md#cancel) — taking an event to fire
and cancelling it are atomic with respect to each other.

*0.3.1 (fixed in 0.3.2):* `cancel` changed the pending map without a
lock while the driver popped the heap and then the map. A cancel in
between made the driver's map pop raise `KeyError`, killing it. On
the recording sim, a cancel racing the completion could write a
PREEMPTED record for an event that then fired.

*Scenario:* none (a race); the reference's unit tests force the
interleaving.

### Gate signalled too early

*Spec:* [cs.md#cswait](spec/cs.md#cswait) — a CSWait signals the gate
once its right is waiting.

*0.3.1 (fixed in 0.3.2):* CSWait signalled the gate when it registered
its semaphore, then ran its `prior_cb` hook, then acquired. A CSRelease
in the same batch could complete the round in between: the CSWait
missed it and its pending item never ran.

*Scenario:* none (timing); the reference's unit tests force it with a
slow `prior_cb`.

### Gate missed a fast CSWait

*Spec:* [queue.md#cs-gate](spec/queue.md#cs-gate) — the gate does not
judge "waiting" by registration.

*0.3.1 (fixed in 0.3.2):* the gate waited until each identifier was in
`cs_set`. A CSWait whose round an outside CSRelease completed, and
that cleaned up, before the gate looked was already gone: the base
gate waited forever holding the queue lock, the sim gate stayed
closed.

*Scenario:* none (timing); the reference's unit tests force it.

### Late joiner

*Spec:* [cs.md#cswait](spec/cs.md#cswait) — the last CSWait using a
semaphore removes its registration.

*0.3.1 (fixed in 0.3.2):* every CSWait's cleanup removed its
semaphore's registration. A CSWait that joined after a round fired,
before the earlier CSWait cleaned up, was left waiting on a semaphore
no CSRelease could reach.

*Scenario:* none (timing); the reference's unit tests force it.

