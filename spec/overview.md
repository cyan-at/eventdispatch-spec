# eventdispatch specification v0.3 — overview

eventdispatch is a framework for running work as **Events**. An
Event is constructed from a serialized queue item, dispatched, and
finished; its finish decides what happens next. This specification
defines the behavior every language implementation shares, so that
the same queue items produce the same outcomes everywhere.

The reference implementation is
[python-eventdispatch](https://github.com/pontlabsai/python-eventdispatch)
0.3.3. Where it departs from this text, the departure is listed in
[DIVERGENCES.md](../DIVERGENCES.md).

## The rule: clockless

**In the base profile, nothing happens because time passes.
Something happens only because an Event finished.**

- Order is causal. B runs after A because A's finish enqueued B, or
  because a CSRelease completed the round a CSWait was waiting on.
- The base profile has no timer, tick, timeout or sleep. An
  implementation's base packages MUST NOT schedule work on a clock.
- Where two events are concurrent (neither causes the other), their
  relative order is unspecified, and conformance never tests it.
- Time is a capability some dispatches provide (the `timed`, `sim`
  and `recording` profiles). Even the simulated clock moves only when
  an event completes.

## Profiles

| Profile | Status | Documents | Scenarios |
|---|---|---|---|
| **base** | required | [core](core.md), [queue](queue.md), [cs](cs.md), [trunk](trunk.md) | `queue/`, `cs/`, `trunk/` |
| timed | optional | [timed](timed.md) | `timed/` |
| sim | optional | [sim](sim.md) | `sim/` |
| recording | optional | [recording](recording.md) | `recording/` |

An implementation is an eventdispatch implementation only if it
passes **base**. It may claim any optional profile whose scenarios
it also passes. `recording` scenarios use the sim clock and the wall
clock; an implementation that claims `recording` claims `sim` too.

The [carrier](carrier.md) document is informative in v0.3: it fixes
the wire encoding of queue items and records, and names the channels
a carrier moves them on, without conformance scenarios.

The dispatches form one chain, the [trunk](trunk.md): `EventDispatch`,
`BlackboardQueueCVED`, `CSBQCVED`, then `SimClockCSBQCVED` and the
recording dispatches. Every level is a public base that applications
extend through hooks.

## Terms

- **Queue item**: a JSON array `[name, arg1, arg2, ...]`. `name` is a
  string; arguments are JSON values. See
  [queue-item.schema.json](../schemas/queue-item.schema.json).
- **Registry**: the map from names to Event constructors.
- **Blackboard**: the key/value store events and dispatches share.
- **Dispatch** (noun): the object that turns queue items into running
  events. **Dispatch** (verb): start an event's work.
- **Left / right**: the two sides of a composite semaphore — the keys
  released, and the waiters released by a full round of them.

## Conformance language

MUST, MUST NOT, SHOULD and MAY are used as in RFC 2119. Text marked
*Reference:* describes python-eventdispatch's names and layout for
orientation; it is not a requirement.

## Versioning

This is specification **v0.3**. Implementations match its major and
minor version; patch versions are independent.

- An implementation versioned **0.3.x** implements spec 0.3 —
  python-eventdispatch 0.3.3, go-eventdispatch 0.3.0, and so on. Each
  releases its own patches (bug fixes) without a spec change.
- A spec change that implementations must follow — a new or changed
  rule — bumps the minor version (0.4.0), and implementations that
  adopt it release 0.4.x.
- A spec patch (0.3.1) only clarifies wording, adds scenarios for
  rules that already exist, or names structure the reference already
  has (0.3.3, the trunk); the reference needs no new release, and a
  port that lacks the structure adopts it in its next patch.

An implementation states the profiles it implements with the version,
e.g. "eventdispatch spec v0.3: base, sim".
