# Carriers (informative in v0.3)

eventdispatch is agnostic to the **carrier**: whatever moves queue
items and records between processes (ROS 2, Redis, MQTT, NATS,
WebSocket, an in-process channel). This document fixes what crosses a
carrier, so implementations in different languages interoperate. It
has no conformance scenarios in v0.3.

## Encoding

- A **queue item** crosses as JSON text: the array
  `[name, arg1, ...]` ([queue-item.schema.json](../schemas/queue-item.schema.json)).
- A **record** crosses as a JSON object
  ([record.schema.json](../schemas/record.schema.json)).
- Text is UTF-8. One message carries one item or one record.

Timestamps, message ids and sources are carrier metadata. The
dispatch never reads them: what happens is still decided by events
alone.

## Channels

A carrier connected to a dispatch moves three kinds of message:

| Channel | Direction | Carries |
|---|---|---|
| `events` | into the dispatch | queue items; each is appended to the queue |
| `recordings` | out of the dispatch | records, in the order they land |
| `control` | into the dispatch | `{"op": "cancel", "event_id": n}`, `{"op": "switch", "on": bool}` |

## Carrier interface

An implementation's carrier adapters SHOULD share one small shape:

- `publish(channel, bytes)`
- `subscribe(channel, handler(bytes))`
- `close()`

The adapter moves bytes; encoding and decoding live in the core.

## Delivery

The dispatch assumes at-most-once delivery, with no ordering
guarantee across channels. An adapter documents how it meets or
exceeds that.
