"""Bounded server-sent-event backlog.

The database is the durable activity record. This in-memory backlog exists only
so browser clients can catch up after a reconnect, so it must never grow with
the length of an overnight or persistent run.
"""
import json
import os


def _int_env(name, default):
    try:
        return max(100, int(os.environ.get(name, default)))
    except (TypeError, ValueError):
        return default


def event_size(event):
    try:
        return len(json.dumps(event, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    except (TypeError, ValueError):
        return len(str(event).encode('utf-8', errors='replace'))


_BULKY_EVENT_TYPES = {'tool_start', 'tool_result', 'tool_progress', 'source_access'}


def _bounded_value(value, depth=0):
    if isinstance(value, str) and len(value) > 4000:
        return value[:4000] + chr(10) + '… live display truncated; full event remains in the activity log'
    if depth >= 8:
        return value
    if isinstance(value, dict):
        return {key: _bounded_value(item, depth + 1) for key, item in value.items()}
    if isinstance(value, list):
        return [_bounded_value(item, depth + 1) for item in value]
    if isinstance(value, tuple):
        return tuple(_bounded_value(item, depth + 1) for item in value)
    return value


def memory_event(event):
    if isinstance(event, dict) and event.get('type') in _BULKY_EVENT_TYPES:
        return _bounded_value(dict(event))
    return event


class EventBuffer:
    """Absolute-sequence bounded backlog for one run.

    Delta tokens dominate long runs and are redundant once the final message
    arrives, so eviction prefers them. Non-delta status, proof and final-message
    events are retained whenever the configured byte/event budget permits it.
    """

    def __init__(self, max_events=None, max_bytes=None):
        self.max_events = max_events or _int_env('MCCODE_EVENT_BUFFER_EVENTS', 4000)
        self.max_bytes = max_bytes or _int_env('MCCODE_EVENT_BUFFER_BYTES', 2 * 1024 * 1024)
        self.max_finished_events = _int_env('MCCODE_EVENT_BUFFER_FINISHED_EVENTS', 300)
        self.entries = []
        self.next_index = 0
        self.base = 0
        self.bytes = 0
        self.dropped = 0
        self.dropped_delta = 0
        self.type_counts = {}
        self.finished = False

    def append(self, event):
        stored = memory_event(event)
        size = event_size(stored)
        kind = str(event.get('type', 'event')) if isinstance(event, dict) else 'event'
        self.type_counts[kind] = self.type_counts.get(kind, 0) + 1
        self.entries.append((self.next_index, stored, size))
        self.next_index += 1
        self.bytes += size
        self._evict()
        return self.next_index - 1

    def _evict(self):
        while self.entries and (len(self.entries) > self.max_events or self.bytes > self.max_bytes):
            # Delta events are the only high-volume event type and are safely
            # replaceable by the final message event. Remove the oldest delta,
            # even if a small amount of older low-volume context remains.
            index = next((i for i, (_, event, _) in enumerate(self.entries[:400])
                          if isinstance(event, dict) and event.get('type') == 'delta'), None)
            if index is None:
                index = 0
            _, event, size = self.entries.pop(index)
            self.bytes -= size
            self.dropped += 1
            if isinstance(event, dict) and event.get('type') == 'delta':
                self.dropped_delta += 1
        self.base = self.entries[0][0] if self.entries else self.next_index


    def __iter__(self):
        return (event for _, event, _ in self.entries)

    def __len__(self):
        return len(self.entries)

    def __getitem__(self, index):
        return [event for _, event, _ in self.entries][index]

    def items_from(self, index):
        return [(sequence, event) for sequence, event, _ in self.entries if sequence >= index]

    def count(self, kind):
        return self.type_counts.get(kind, 0)

    def finish(self):
        """Drop streaming-token backlog once a run is complete."""
        if self.finished:
            return
        kept = []
        for sequence, event, size in self.entries:
            if isinstance(event, dict) and event.get('type') == 'delta':
                self.bytes -= size
                self.dropped += 1
                self.dropped_delta += 1
            else:
                kept.append((sequence, event, size))
        if len(kept) > self.max_finished_events:
            overflow = len(kept) - self.max_finished_events
            self.dropped += overflow
            kept = kept[-self.max_finished_events:]
        self.entries = kept
        self.bytes = sum(size for _, _, size in self.entries)
        self.base = self.entries[0][0] if self.entries else self.next_index
        self.finished = True

    def stats(self):
        return {
            'events': len(self.entries),
            'bytes': self.bytes,
            'base': self.base,
            'next_index': self.next_index,
            'dropped': self.dropped,
            'dropped_delta': self.dropped_delta,
            'finished': self.finished,
        }
