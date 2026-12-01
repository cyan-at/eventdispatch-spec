#!/usr/bin/env python3
"""Run the conformance scenarios against python-eventdispatch.

The reference check: every scenario in conformance/scenarios is
run against the installed eventdispatch package. A scenario that
lists the reference in "divergences" is expected to fail there;
the check fails if it passes (the divergence is gone and the
scenario file should be updated).

Usage:
  python3 tools/check_python.py [scenario.json ...]
  python3 tools/check_python.py --verbose
  python3 tools/check_python.py --stress 20 [--seed 1] [--max-delay-ms 5] [--jobs 3]

--stress N runs every scenario N times with random delays (up to
--max-delay-ms) injected wherever the framework hands off between
threads: inside every fixture's dispatch / finish / run_outcome, before
dispatch_finish, CompositeSemaphore.acquire / release, the CSWait and
CSRelease hooks, and each runner step. On a GIL build the switch
interval is also cut to 10 us. Delays only perturb timing; every
scenario must still pass. A failure prints its seed and repetition so
it can be replayed.

Requires: pip install eventdispatch (>= 0.3.2)
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import io
import json
import pathlib
import random
import sys
import threading
import time

from eventdispatch.common1 import BlackboardQueueCVED, CommonEvent, TimerWait
from eventdispatch.composite_semaphore import (
    CompositeSemaphore, CSBQCVED, CSRelease, CSWait)
from eventdispatch.core import Blackboard, EventDispatch
from eventdispatch.recording import (
    RecordingEvent, SimClockRecordingDispatch, WallClockRecordingDispatch)
from eventdispatch.sim import SimClockCSBQCVED, SimEvent

REFERENCE = "python-eventdispatch"
ROOT = pathlib.Path(__file__).resolve().parent.parent
SCENARIOS = ROOT / "conformance" / "scenarios"

# harness timing: polling only, never inside the framework
POLL_S = 0.01
SETTLE_POLLS = 15
SETTLE_LIMIT_S = 5.0


class ScenarioFailure(Exception):
    pass


# ---------------------------------------------------------------------
# fixture events (conformance/fixtures.md)
# ---------------------------------------------------------------------

def _trace(bb, entry):
    with bb["fx_trace_lock"]:
        bb["fx_trace"].append(entry)


def _enqueue(bb, ed, items, timeout=-1):
    if not items:
        return
    cv = bb[ed.cv_name]
    if not cv.acquire(timeout=timeout):
        raise ScenarioFailure("queue lock held (drain blocked)")
    try:
        bb[ed.queue_name].extend([list(i) for i in items])
        cv.notify(1)
    finally:
        cv.release()


class FxLog(CommonEvent):
    def dispatch(self, ed, tag, *rest):
        _trace(self.blackboard, ["dispatch", tag])

    def finish(self, ed, tag, *rest):
        _trace(self.blackboard, ["finish", tag])


class FxThen(CommonEvent):
    def dispatch(self, ed, tag, *items):
        _trace(self.blackboard, ["dispatch", tag])

    def finish(self, ed, tag, *items):
        _trace(self.blackboard, ["finish", tag])
        _enqueue(self.blackboard, ed, items)


class FxId(CommonEvent):
    def dispatch(self, ed, tag, *rest):
        pass

    def finish(self, ed, tag, *rest):
        _trace(self.blackboard, ["id", tag, self.get_id()])


class FxFail(CommonEvent):
    def dispatch(self, ed, tag, *rest):
        _trace(self.blackboard, ["dispatch", tag])
        raise RuntimeError("FxFail: dispatch error (expected)")

    def finish(self, ed, tag, *rest):
        _trace(self.blackboard, ["finish", tag])


class FxLatch(CommonEvent):
    def dispatch(self, ed, tag, key, *rest):
        _trace(self.blackboard, ["dispatch", tag])
        self.blackboard["fx_latches"].setdefault(
            key, threading.Event()).wait()

    def finish(self, ed, tag, key, *rest):
        _trace(self.blackboard, ["finish", tag])


class FxSwitchOff(CommonEvent):
    def dispatch(self, ed, tag, *rest):
        _trace(self.blackboard, ["dispatch", tag])
        with ed.dispatch_switch_mutex:
            ed.dispatch_switch = False

    def finish(self, ed, tag, *rest):
        _trace(self.blackboard, ["finish", tag])


class FxFinishFail(CommonEvent):
    def dispatch(self, ed, tag, *items):
        _trace(self.blackboard, ["dispatch", tag])

    def finish(self, ed, tag, *items):
        _enqueue(self.blackboard, ed, items)
        _trace(self.blackboard, ["finish", tag])
        raise RuntimeError("FxFinishFail: finish error (expected)")


class FxSimFinishFail(SimEvent):
    def dispatch(self, ed, tag, duration):
        return duration

    def finish(self, ed, tag, duration):
        _trace(self.blackboard, ["finish", tag, ed.now])
        raise RuntimeError("FxSimFinishFail: finish error (expected)")


class FxRecFail(RecordingEvent):
    def dispatch(self, ed, tag, duration):
        return duration

    def run_outcome(self, ed, tag, duration):
        raise RuntimeError("FxRecFail: run_outcome error (expected)")


class FxSim(SimEvent):
    def dispatch(self, ed, tag, duration, *items):
        return duration

    def finish(self, ed, tag, duration, *items):
        _trace(self.blackboard, ["finish", tag, ed.now])
        _enqueue(self.blackboard, ed, items)


class FxSimCancel(SimEvent):
    def dispatch(self, ed, tag, duration, target_id):
        return duration

    def finish(self, ed, tag, duration, target_id):
        _trace(self.blackboard, ["finish", tag, ed.now])
        ed.cancel(target_id)


class FxRec(RecordingEvent):
    def dispatch(self, ed, tag, duration, outcome, wake, actual=None):
        return duration

    def run_outcome(self, ed, tag, duration, outcome, wake, actual=None):
        self.wake = wake
        if actual is not None:
            self.actual_duration = actual
        return outcome


class FxRecPing(RecordingEvent):
    def dispatch(self, ed):
        return 1

    def run_outcome(self, ed):
        return "PONG"


class FxRecWall(RecordingEvent):
    def run_outcome(self, ed, tag, outcome, wake):
        self.wake = wake
        return outcome


class FxRecWallWait(RecordingEvent):
    def run_outcome(self, ed, tag):
        _trace(self.blackboard, ["dispatch", tag])
        self.wait_preempt()          # no timeout: ends only by cancel
        return "STOPPED"

    def on_preempt(self, ed):
        self.wake = False
        return {"note": "stopped"}


FIXTURES = {
    "FxLog": FxLog, "FxThen": FxThen, "FxId": FxId, "FxFail": FxFail,
    "FxLatch": FxLatch, "FxSwitchOff": FxSwitchOff,
    "FxFinishFail": FxFinishFail, "FxSimFinishFail": FxSimFinishFail,
    "FxRecFail": FxRecFail,
    "FxSim": FxSim, "FxSimCancel": FxSimCancel,
    "FxRec": FxRec, "FxRecPing": FxRecPing,
    "FxRecWall": FxRecWall, "FxRecWallWait": FxRecWallWait,
    "CSWait": CSWait, "CSRelease": CSRelease, "TimerWait": TimerWait,
}

# -- branches of trunk levels (fixtures.md#branches) ---------------------

class QueueGateOnce(BlackboardQueueCVED):
    def __init__(self, blackboard, name):
        super().__init__(blackboard, name)
        self._closed_once = False

    def prior_cb(self, blackboard):
        if not self._closed_once:
            self._closed_once = True
            return False
        return super().prior_cb(blackboard)

    def post_cb(self, blackboard):
        _trace(blackboard, ["post_cb"])

    def after_drain(self, blackboard, gate_open):
        _trace(blackboard, ["after_drain", gate_open])


class QueueRouted(BlackboardQueueCVED):
    def do_dispatch(self, blackboard, item):
        if len(item) > 0 and item[0] == "FxAlias":
            item = ["FxLog"] + list(item[1:])
        return super().do_dispatch(blackboard, item)


class CSTraced(CSBQCVED):
    def prior_cb(self, blackboard):
        _trace(blackboard, ["prior_cb"])
        return super().prior_cb(blackboard)


class SimStepped(SimClockCSBQCVED):
    def step_world(self, from_t, to_t):
        _trace(self.blackboard, ["step", from_t, to_t])


DISPATCHES = {
    "queue-gate-once": QueueGateOnce,
    "queue-routed": QueueRouted,
    "cs-traced": CSTraced,
    "sim-stepped": SimStepped,
    "queue": BlackboardQueueCVED,
    "cs": CSBQCVED,
    "sim": SimClockCSBQCVED,
    "sim-recording": SimClockRecordingDispatch,
    "wall-recording": WallClockRecordingDispatch,
}


# ---------------------------------------------------------------------
# matching
# ---------------------------------------------------------------------

def same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= 1e-9
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return a == b


def index_of(seq, entry):
    for i, x in enumerate(seq):
        if same(x, entry):
            return i
    return -1


def check_trace(trace, exp):
    if "equals" in exp and not same(trace, exp["equals"]):
        raise ScenarioFailure(
            "trace != expected\n  got:  {}\n  want: {}".format(
                trace, exp["equals"]))
    for entry in exp.get("contains", []):
        if index_of(trace, entry) < 0:
            raise ScenarioFailure(
                "trace missing {} (trace: {})".format(entry, trace))
    for entry in exp.get("absent", []):
        if index_of(trace, entry) >= 0:
            raise ScenarioFailure(
                "trace has {} (trace: {})".format(entry, trace))
    for a, b in exp.get("order", []):
        ia, ib = index_of(trace, a), index_of(trace, b)
        if ia < 0 or ib < 0 or not ia < ib:
            raise ScenarioFailure(
                "order {} < {} violated (trace: {})".format(a, b, trace))
    if "length" in exp and len(trace) != exp["length"]:
        raise ScenarioFailure("trace length {} != {} (trace: {})".format(
            len(trace), exp["length"], trace))


def match_record(got, want):
    for k, v in want.items():
        if k == "$present":
            for f in v:
                if f not in got:
                    return "missing field {}".format(f)
        elif k == "$absent":
            for f in v:
                if f in got:
                    return "unexpected field {}".format(f)
        elif k not in got:
            return "missing field {}".format(k)
        elif not same(got[k], v):
            return "{}: got {!r}, want {!r}".format(k, got[k], v)
    return None


def check_records(records, exp):
    if "equals" in exp:
        want = exp["equals"]
        if len(records) != len(want):
            raise ScenarioFailure("{} records, want {}: {}".format(
                len(records), len(want), records))
        for i, (g, w) in enumerate(zip(records, want)):
            err = match_record(g, w)
            if err:
                raise ScenarioFailure("record {}: {} ({})".format(i, err, g))


# ---------------------------------------------------------------------
# dispatch scenarios
# ---------------------------------------------------------------------

class Harness:
    def __init__(self, scenario):
        self.sc = scenario
        bb = Blackboard()
        bb["fx_trace"] = []
        bb["fx_trace_lock"] = threading.Lock()
        bb["fx_latches"] = {}
        for name, cls in FIXTURES.items():
            bb[name] = cls
        self.bb = bb
        self.ed = DISPATCHES[scenario["dispatch"]](bb, "fx")
        self.thread = threading.Thread(
            target=self.ed.run, args=(bb, "fx", None, None), daemon=True)

    def records(self):
        if "recordings" in self.bb:
            return self.bb["recordings"].snapshot()
        return []

    def signature(self):
        # a drain that blocks while holding the queue lock is a hang,
        # not a harness deadlock: report it as busy
        lock = self.bb[self.ed.mutex_name]
        if not lock.acquire(timeout=0.5):
            return ("queue lock held",)
        try:
            q = len(self.bb[self.ed.queue_name])
        finally:
            lock.release()
        with self.bb["fx_trace_lock"]:
            t = len(self.bb["fx_trace"])
        with self.ed.dispatch_mutex:
            th = len(self.ed.thread_registry)
        pend = len(getattr(self.ed, "_pending_map", {}))
        return (q, t, th, pend, len(self.records()))

    def settle(self):
        deadline = time.monotonic() + SETTLE_LIMIT_S
        last, stable = None, 0
        while time.monotonic() < deadline:
            sig = self.signature()
            stable = stable + 1 if sig == last else 0
            last = sig
            if stable >= SETTLE_POLLS and len(sig) > 1 and sig[0] == 0:
                return
            time.sleep(POLL_S)
        raise ScenarioFailure("did not settle: {}".format(last))

    def run_step(self, step):
        op = step["op"]
        if op == "inject":
            _enqueue(self.bb, self.ed, step["items"], timeout=5.0)
        elif op == "settle":
            self.settle()
        elif op == "release_latch":
            self.bb["fx_latches"].setdefault(
                step["key"], threading.Event()).set()
        elif op == "switch":
            with self.ed.dispatch_switch_mutex:
                self.ed.dispatch_switch = step["on"]
        elif op == "clear_cs_waits":
            self.ed.clear_cs_waits(self.bb, step.get("key"))
        elif op == "cancel":
            self.ed.cancel(step["event_id"])
        elif op == "expect":
            self.check(step)
        else:
            raise ScenarioFailure("unknown op {}".format(op))

    def check(self, exp):
        with self.bb["fx_trace_lock"]:
            trace = list(self.bb["fx_trace"])
        if "trace" in exp:
            check_trace(trace, exp["trace"])
        if "records" in exp:
            check_records(self.records(), exp["records"])

    def teardown(self):
        for ev in list(self.bb["fx_latches"].values()):
            ev.set()
        if hasattr(self.ed, "clear_cs_waits"):
            self.ed.clear_cs_waits(self.bb)
        live = getattr(self.ed, "_live", {})
        for eid in list(live):
            self.ed.cancel(eid)
        self.bb[self.ed.hb_key] = False
        lock = self.bb[self.ed.mutex_name]
        if lock.acquire(timeout=1.0):   # a hung drain keeps it: leave it
            try:
                self.bb[self.ed.cv_name].notify_all()
            finally:
                lock.release()
        self.thread.join(2.0)

    def run(self):
        self.thread.start()
        try:
            for step in self.sc["steps"]:
                self.run_step(step)
        finally:
            self.teardown()


class CoreHarness:
    """An EventDispatch with no queue: dispatch_direct calls its
    dispatch with a constructed event (trunk.md#eventdispatch)."""

    def __init__(self, scenario):
        self.sc = scenario
        bb = Blackboard()
        bb["fx_trace"] = []
        bb["fx_trace_lock"] = threading.Lock()
        bb["fx_latches"] = {}
        for name, cls in FIXTURES.items():
            bb[name] = cls
        self.bb = bb
        self.ed = EventDispatch(bb, "fx_dispatch")

    def signature(self):
        with self.bb["fx_trace_lock"]:
            t = len(self.bb["fx_trace"])
        with self.ed.dispatch_mutex:
            th = len(self.ed.thread_registry)
        return (0, t, th)

    def run_step(self, step):
        op = step["op"]
        if op == "dispatch_direct":
            item = step["item"]
            cls = FIXTURES[item[0]]
            ctor_args, dispatch_args = cls.deserialize(self.ed, self.bb, list(item[1:]))
            try:
                self.ed.dispatch(cls(*ctor_args), *dispatch_args)
            except Exception:
                pass  # refused: the switch is off (trunk.md#eventdispatch)
        elif op == "settle":
            Harness.settle(self)
        elif op == "switch":
            with self.ed.dispatch_switch_mutex:
                self.ed.dispatch_switch = step["on"]
        elif op == "expect":
            Harness.check(self, step)
        else:
            raise ScenarioFailure("unknown op {} for core".format(op))

    def run(self):
        for step in self.sc["steps"]:
            self.run_step(step)
        for ev in list(self.bb["fx_latches"].values()):
            ev.set()


# ---------------------------------------------------------------------
# composite semaphore unit scenarios
# ---------------------------------------------------------------------

class CSHarness:
    def __init__(self, scenario):
        self.sc = scenario
        self.cs = CompositeSemaphore(scenario["keys"])
        self.waiters = {}   # id -> (thread, shared, error holder)

    def acquire(self, ident):
        shared = {"status": 0}
        err = []

        def target():
            try:
                self.cs.acquire(ident, shared)
            except Exception as e:  # duplicate identifier
                err.append(str(e))
        t = threading.Thread(target=target, daemon=True)
        t.start()
        deadline = time.monotonic() + SETTLE_LIMIT_S
        while time.monotonic() < deadline:
            if err or (ident in self.cs.semaphores and
                       self.cs.semaphores[ident][0] is shared) or \
                    not t.is_alive():
                break
            time.sleep(POLL_S)
        return t, shared, err

    def released(self, ident, t):
        t.join(0.2)
        return not t.is_alive()

    def run_op(self, step):
        op = step["op"]
        if op == "acquire":
            t, shared, err = self.acquire(step["id"])
            if step.get("expect_error"):
                if not err:
                    raise ScenarioFailure(
                        "acquire {} should fail".format(step["id"]))
                return
            if err:
                raise ScenarioFailure("acquire {}: {}".format(
                    step["id"], err))
            self.waiters[step["id"]] = (t, shared)
        elif op == "release":
            status = step.get("status")
            self.cs.release(step["key"], status)
        elif op == "add_left":
            self.cs.add_left(step["key"])
        elif op == "clear_left":
            self.cs.clear_left(step["key"])
        elif op == "forget":
            # a right is registered for its lifetime in the reference;
            # its waiter is done once released
            self.cs.semaphores.pop(step["id"], None)
            self.waiters.pop(step["id"], None)
        elif op == "repeat":
            for _ in range(step["n"]):
                for s in step["steps"]:
                    self.run_op(s)
        elif op == "expect":
            for ident in step.get("released", []):
                t, shared = self.waiters[ident]
                if not self.released(ident, t):
                    raise ScenarioFailure("{} not released".format(ident))
                if "status" in step and not same(
                        _jsonable(shared["status"]), step["status"]):
                    raise ScenarioFailure("{} status {!r}, want {!r}".format(
                        ident, shared["status"], step["status"]))
            for ident in step.get("waiting", []):
                t, shared = self.waiters[ident]
                if self.released(ident, t):
                    raise ScenarioFailure("{} released early".format(ident))
        else:
            raise ScenarioFailure("unknown op {}".format(op))

    def run(self):
        try:
            for step in self.sc["steps"]:
                self.run_op(step)
        finally:
            for t, shared in self.waiters.values():
                pass
            for s in self.cs.semaphores.values():
                s[1].release()


def _jsonable(x):
    if isinstance(x, tuple):
        return [_jsonable(i) for i in x]
    return x


# ---------------------------------------------------------------------
# stress mode
# ---------------------------------------------------------------------

_STRESS = {"rng": None, "max": 0.0, "lock": threading.Lock()}


def jitter():
    """sleep a random 0..max-delay; no-op unless stress mode is on"""
    if _STRESS["rng"] is None:
        return
    with _STRESS["lock"]:
        d = _STRESS["rng"].uniform(0, _STRESS["max"])
    time.sleep(d)


def _jittered(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        jitter()
        return fn(*args, **kwargs)
    return wrapper


def install_stress(seed, max_delay_ms):
    """patch timing jitter into the hand-off points (this process only)"""
    from eventdispatch.composite_semaphore import CompositeSemaphore
    from eventdispatch.core import EventDispatch
    _STRESS["rng"] = random.Random(seed)
    _STRESS["max"] = max_delay_ms / 1000.0
    if getattr(sys, "_is_gil_enabled", lambda: True)():
        sys.setswitchinterval(1e-5)
    for cls in set(FIXTURES.values()) - {CSWait, CSRelease, TimerWait}:
        for m in ("dispatch", "finish", "run_outcome"):
            if m in cls.__dict__:
                setattr(cls, m, _jittered(cls.__dict__[m]))
    for cls, m in ((EventDispatch, "dispatch_finish"),
                   (CompositeSemaphore, "acquire"),
                   (CompositeSemaphore, "release"),
                   (CSWait, "prior_cb"), (CSWait, "post_cb"),
                   (CSRelease, "prior_cb")):
        setattr(cls, m, _jittered(getattr(cls, m)))


def _stress_task(task):
    """worker: run one (file, repetition) under jitter"""
    path, rep, seed, max_delay_ms = task
    if _STRESS["rng"] is None:
        install_stress(seed, max_delay_ms)
    with _STRESS["lock"]:
        _STRESS["rng"].seed("{}:{}:{}".format(seed, path, rep))
    sc = json.loads(pathlib.Path(path).read_text())
    err = None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            run_scenario(sc)
    except ScenarioFailure as e:
        err = str(e)
    except Exception as e:  # a harness or library crash is a failure too
        err = "{}: {}".format(type(e).__name__, e)
    return path, rep, err


def run_stress(files, n, seed, max_delay_ms, jobs):
    import multiprocessing as mp
    tasks = [(str(f), rep, seed, max_delay_ms)
             for rep in range(n) for f in files]
    failures = {}
    ctx = mp.get_context("spawn")
    with ctx.Pool(jobs) as pool:
        for path, rep, err in pool.imap_unordered(_stress_task, tasks):
            sc = json.loads(pathlib.Path(path).read_text())
            if REFERENCE in sc.get("divergences", {}):
                continue
            if err is not None:
                failures.setdefault(path, []).append((rep, err))
    print("stress: {} scenarios x {} runs, seed {}, delays up to {} ms, "
          "{} jobs".format(len(files), n, seed, max_delay_ms, jobs))
    for path in sorted(failures):
        reps = failures[path]
        print("FAIL   {} ({}/{} runs)".format(
            pathlib.Path(path).relative_to(ROOT), len(reps), n))
        rep, err = reps[0]
        print("       first: rep {}: {}".format(
            rep, err.splitlines()[0][:200]))
    print("{} scenario runs, {} failed".format(
        len(tasks), sum(len(v) for v in failures.values())))
    return 1 if failures else 0


def run_scenario(sc):
    if sc.get("unit") == "composite_semaphore":
        CSHarness(sc).run()
    elif sc.get("dispatch") == "core":
        CoreHarness(sc).run()
    else:
        Harness(sc).run()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--stress", type=int, default=0, metavar="N")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--max-delay-ms", type=float, default=5.0)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    files = [pathlib.Path(f).resolve() for f in a.files] or sorted(
        SCENARIOS.rglob("*.json"))
    if a.stress:
        sys.exit(run_stress(files, a.stress, a.seed, a.max_delay_ms,
                            a.jobs))
    bad = 0
    for f in files:
        sc = json.loads(f.read_text())
        diverges = REFERENCE in sc.get("divergences", {})
        out = io.StringIO()
        err = None
        try:
            with contextlib.redirect_stdout(out):
                run_scenario(sc)
        except ScenarioFailure as e:
            err = str(e)
        name = f.relative_to(ROOT) if f.is_absolute() else f
        if diverges:
            ok = err is not None
            status = "XFAIL" if ok else "XPASS (divergence gone?)"
        else:
            ok = err is None
            status = "PASS" if ok else "FAIL"
        bad += 0 if ok else 1
        print("{:6} {}".format(status.split()[0], name))
        if err and (not ok or a.verbose):
            print("       " + err.replace("\n", "\n       "))
        if a.verbose and out.getvalue():
            print(out.getvalue())
    print("{} scenarios, {} unexpected".format(len(files), bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
