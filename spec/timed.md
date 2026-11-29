# Timed events (optional profile)

The base profile never waits on a clock. The `timed` profile adds
events that do — they are Events that happen to use a timer, not part
of the dispatch machinery, and run on any queue dispatch.

## TimerWait

Queue item: `["TimerWait", seconds, key, <pending item...>]`

- Dispatch waits `seconds` of wall time on the event's own thread or
  task, and creates the blackboard entry `<key>_timer` holding its
  timer and a status (timeout by default).
- Finish: if the status is still *timeout*, enqueue the pending item
  (flattened, as with [CSWait](cs.md#cswait)); if an actor set the
  status to *bailed* in the meantime, do nothing. Then remove
  `<key>_timer`.

A TimerWait is a timed `CSRelease`-like trigger: its pending item is
commonly a `CSRelease`.

*Reference:* `TimerWait` (common1.py); statuses
`TIMERWAIT_TIMEOUT = -1`, `TIMERWAIT_BAILED = 1`.
