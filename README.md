# eventdispatch-spec

The language-neutral specification and conformance suite for
eventdispatch: Events constructed from serialized queue items,
dispatched concurrently, and finished — where only an event's finish
decides what happens next.

**Version: v0.4** · Reference implementation:
[python-eventdispatch](https://github.com/pontlabsai/python-eventdispatch) 0.3.2

## Contents

- [spec/](spec/) — the specification, starting with the
  [overview](spec/overview.md)
  - base (required): [core](spec/core.md), [queue](spec/queue.md),
    [cs](spec/cs.md)
  - optional: [timed](spec/timed.md), [sim](spec/sim.md),
    [recording](spec/recording.md)
  - informative: [carrier](spec/carrier.md)
- [schemas/](schemas/) — JSON Schemas for queue items, records and
  scenarios
- [conformance/](conformance/) — [how to run it](conformance/README.md),
  the [fixture events](conformance/fixtures.md), and the scenarios
- [DIVERGENCES.md](DIVERGENCES.md) — where implementations depart
  from the spec
- [tools/check_python.py](tools/check_python.py) — the reference
  runner

## Implementations

| Language | Repository | Claims |
|---|---|---|
| Python | [python-eventdispatch](https://github.com/pontlabsai/python-eventdispatch) | v0.3: base, timed, sim, recording (passes v0.4; 0.4.0 to follow) |
| Go | [go-eventdispatch](https://github.com/pontlabsai/go-eventdispatch) | v0.3: base |
| Kotlin / Java | [kotlin-eventdispatch](https://github.com/pontlabsai/kotlin-eventdispatch) | v0.3: base |
| TypeScript | [typescript-eventdispatch](https://github.com/pontlabsai/typescript-eventdispatch) | v0.3: base, sim, recording |
| Rust | [rust-eventdispatch](https://github.com/pontlabsai/rust-eventdispatch) | in progress (v0.4) |
| C++ | [cpp-eventdispatch](https://github.com/pontlabsai/cpp-eventdispatch) | planned (v0.4) |

## Checking the reference

```bash
pip install "eventdispatch>=0.3.2"
python3 tools/check_python.py
```

Stress mode (random delays at every thread hand-off, see
[conformance/README.md](conformance/README.md#stress-mode)):

```bash
python3 tools/check_python.py --stress 10 --seed 1
```

## Using the suite from an implementation

Pin a tag of this repository (as a git submodule, or by downloading
the tag in CI), implement a runner for
[conformance/README.md](conformance/README.md), and run every
scenario of the profiles you claim.

## License

Apache-2.0
