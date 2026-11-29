# Queue dispatch (base profile)

A **queue dispatch** owns a queue of queue items. Producers (events'
finishes, actors, carriers) append items and notify it; the dispatch
drains the queue and dispatches every item.

*Reference:* `BlackboardQueueCVED` (common1.py); with the CS gate,
`CSBQCVED` (composite_semaphore.py).

## Drain

The dispatch waits until the queue is non-empty, then **drains it
completely**:

1. run the pre-drain hook (the [CS gate](#cs-gate) on a CS dispatch);
2. take items from the front, one at a time, and for each: look up
   its name, deserialize, construct, and dispatch the event;
3. run the post-drain hook.

Items appended while a drain is in progress are taken in that drain
or the next one; which is unspecified. *Reference:* Python holds the
queue lock for the whole drain, so they wait for the next one.
Within a drain, items are taken in queue order; this fixes the order
of their event ids, not the order in which their work completes.

Appending an item MUST be safe from any thread or task, and MUST wake
an idle dispatch.

## Deserialize

The default deserialize (for ordinary events):

- reserves an event id;
- passes the blackboard to the constructor;
- passes the item's arguments, unchanged and in order, as the
  dispatch arguments;
- **rejects an item with no arguments** after the name.

Event types MAY define their own deserialize. Recording events
accept zero arguments ([recording.md](recording.md#deserialize)).

*Reference:* `CommonEvent.deserialize`.

## Failed items

An item fails, and is skipped, if:

- it is empty;
- its name is not in the registry;
- its deserialize rejects it;
- constructing or dispatching it fails (including a dispatch switch
  that is off).

A failed item MUST NOT stop the drain: the rest of the queue is still
dispatched. Failures SHOULD be logged. Failed items are dropped, not
retried.

## Event ids

A queue dispatch reserves event ids **sequentially, starting at 0,
in drain order, wrapping after 29999** (ids are taken modulo 30000).
Releasing an id does nothing on a queue dispatch: ids are not reused
before they wrap.

An id identifies an event within its dispatch while it is live; it
is what [cancel](sim.md#cancel) takes.

## CS gate

A dispatch with the CS registry (see [cs.md](cs.md)) runs the CS gate
as its pre-drain hook:

1. **Partition** the queue. Every `CSWait` item is taken out of the
   queue; the remaining items stay, in order.
2. For each `CSWait`, in order:
   - if a live CSWait, or a CSWait accepted earlier in this batch,
     has **exactly** the same lefts, it is **accepted** (it will
     join that semaphore);
   - else if any of its lefts is held by a live CSWait or by a
     CSWait accepted earlier in this batch, it is **rejected**:
     dropped, never dispatched, and logged;
   - else it is **accepted** (it will create a new semaphore).

   **CSWaits never overlap**: two accepted CSWaits share a left only
   if they have exactly the same lefts. Each check SHOULD cost one
   lookup per left (a hash set of the lefts held by live CSWaits and
   of those claimed in this batch), so a batch costs its total number
   of lefts, whatever the number of live CSWaits.
3. Dispatch every accepted CSWait.
4. **Wait until every accepted CSWait is waiting** on its semaphore —
   its right registered with the semaphore, not merely the semaphore
   with the registry — or has failed. A rejected CSWait MUST NOT be
   waited for. The gate MUST NOT judge this by whether the CSWait is
   still registered: a CSWait whose round completes before the gate
   looks has already cleaned up, and must not be missed.
5. Continue the drain with the remaining items.

The wait in step 4 is what lets a `CSRelease` in the same batch find
its CSWait: a release may only be dispatched after the waits it
could release have registered.

A dispatch without the CS registry treats `CSWait` / `CSRelease` as
ordinary items; their dispatch fails, and they are skipped.

## Blackboard keys

A queue dispatch named `<name>` registers itself on the blackboard
as `<name>_dispatch`.

*Reference:* Python also keeps the queue's own state on the
blackboard (`<name>_queue`, `<name>_cv`, `<name>_mutex`, `<name>_hb`)
and events append to the queue through those keys. Implementations
MAY expose the queue differently (for example an `enqueue` method);
what is required is the behavior above, not the key layout.

## Shutdown

A queue dispatch has a running flag. Clearing it and waking the
dispatch makes it stop after its current drain. Events already
dispatched are not interrupted.
