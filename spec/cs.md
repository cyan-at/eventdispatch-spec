# Composite semaphore: CSWait / CSRelease (base profile)

The composite semaphore lets events wait on **sets of signals**
without any event hard-coding what runs next: a `CSWait` holds a
pending queue item until every one of its lefts has been released,
and `CSRelease` items release lefts.

*Reference:* composite_semaphore.py.

## Composite semaphore

A composite semaphore has:

- **lefts**: a set of keys;
- **rights**: any number of waiters, each with a unique identifier
  and a status.

Behavior:

- **acquire(identifier)** registers a right and blocks it until a
  full round completes. An identifier MUST NOT be waiting twice at
  once: a second acquire with a waiting identifier fails.
- **release(key, status)** releases one left for the current round.
  A key that is not a left does nothing.

## Rounds

- A **round** completes when every left has been released at least
  once in it. A second release of the same left in one round does
  not count.
- When a round completes, every waiting right is released, and each
  right's status is set to the status of the release that completed
  the round (1 if that release gave none). Then a new round begins.
- **The cut point:** a right that acquires before a round completes
  is released by it; a right that acquires after waits for the next
  round. A released right is forgotten, so the same identifier may
  acquire again. Implementations SHOULD take a round's rights in O(1)
  (swap the set of waiting rights for an empty one, under its lock),
  never iterate a set of rights that acquire may be changing, and
  never re-release rights from earlier rounds.
- Lefts MAY be added or cleared **between** rounds; the next round
  uses the new set. Changing the lefts in the middle of a round is
  undefined.
- Rounds MUST keep working indefinitely. *Reference:* the round
  counter rolls over at 100.

## Lefts

A CSWait's and CSRelease's lefts are written as one string of
comma-separated keys. They are normalized by splitting on `,`,
removing duplicates and sorting: `"b,a,b"` is the lefts `a` and `b`.
The normalized string (`"a,b"`) is the CSWait's **identifier**.

Lefts SHOULD be non-empty strings.

## CSWait

Queue item: `["CSWait", lefts, requester, <pending item...>]`

- `lefts`: the lefts string.
- `requester`: the right identifier this wait acquires with. It MUST
  be unique among the waits on the same lefts.
- the rest: the **pending item**, flattened — e.g.
  `["CSWait", "a,b", "r1", "WorkItem", 3]` holds `["WorkItem", 3]`.

Dispatch:

1. If a live CSWait has the same identifier, join its semaphore.
   Otherwise create a semaphore over the lefts and register it under
   the identifier and each left. The check and the registration are
   one atomic step.
2. Acquire the semaphore with `requester`, blocking until a round
   completes. Once the right is registered with the semaphore — and
   before blocking — signal that this CSWait is waiting (this is what
   the [CS gate](queue.md#cs-gate) waits for). If dispatch fails before
   that, signal anyway: the gate must never wait for it.

Finish:

1. Give back its share of the semaphore. **The last CSWait using a
   semaphore** removes its registration (the identifier, and each
   left that still points at it); while another CSWait still uses it
   — one that joined after this CSWait's round fired — the
   registration stays, so CSReleases still reach it. Once removed, a
   new CSWait on the same lefts creates a new semaphore and needs a
   new round.
2. If the status is -1 (see [clear](#clear)), do nothing more.
3. Otherwise enqueue the pending item.

CSWait does not pass the status to the pending item.

## CSRelease

Queue item: `["CSRelease", lefts, <any>, status]` — exactly three
arguments. The second is unused. `status` is an integer.

Dispatch: for each left with a registered semaphore, release it on
that semaphore with the status. A left with no registered semaphore
is skipped: **a release that arrives before its CSWait has
registered is lost**. Finish does nothing.

*Reference:* the status a right receives is the pair
`(instance, status)`, where `instance` is the releasing event's
instance string (empty for CSRelease). Conformance only checks the
status through [clear](#clear) (-1) and the
[unit scenarios](../conformance/scenarios/cs/).

## Clear

A CS dispatch can **clear** its waits — all of them, or those on one
left. Each cleared right is released with status **-1**; the CSWait
finishes, removes its registration, and enqueues nothing.

*Reference:* `CSBQCVED.clear_cs_waits`.

## Blackboard keys

The CS registry lives under `volatile`: the registry (left →
semaphore), the set of registered identifiers, their locks and the
registration signal.

*Reference:* `volatile.cs_registry`, `cs_registry_l`, `cs_set`,
`cs_cv_l`, `cs_cv`. As with the queue, implementations MAY keep this
state elsewhere.
