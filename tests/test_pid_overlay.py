import json
import re

import pytest

from mccode.pid_overlay import badge_rect, window_message, same_target


_EPSILON = 1e-6


def _rects_intersect(first, second):
    return (
        first[0] < second[2]
        and first[2] > second[0]
        and first[1] < second[3]
        and first[3] > second[1]
    )


def _assert_valid_badge_bounds(result, rect, scale):
    assert result is not None
    assert len(result) == 4

    left, top, right, bottom = result
    window_left, window_top, window_right, window_bottom = rect

    assert left < right
    assert top < bottom
    assert left >= window_left
    assert right <= window_right - (145 * scale) + _EPSILON
    assert top >= window_top
    assert bottom <= window_top + (40 * scale) + _EPSILON
    assert bottom <= window_bottom


def _target(**overrides):
    target = {
        "hwnd": 0x10001,
        "pid": 256,
        "title": "Example window",
        "exe": r"C:\Apps\example.exe",
    }
    target.update(overrides)
    return target


def test_badge_rect_happy_path_stays_within_title_band_and_control_clearance():
    rect = (100, 80, 900, 500)

    result = badge_rect(rect, [], 1.0)

    _assert_valid_badge_bounds(result, rect, 1.0)


@pytest.mark.parametrize("scale", [1.25, 1.5, 2.0])
def test_badge_rect_honors_dpi_scaled_band_and_control_reserve(scale):
    rect = (40, 30, 1640, 700)

    result = badge_rect(rect, [], scale)

    _assert_valid_badge_bounds(result, rect, scale)


def test_badge_rect_supports_negative_multi_monitor_coordinates():
    rect = (-1920, -240, -760, 260)

    result = badge_rect(rect, [], 1.0)

    _assert_valid_badge_bounds(result, rect, 1.0)
    assert all(coordinate < 0 for coordinate in result)


def test_badge_rect_avoids_multiple_overlapping_higher_windows():
    rect = (0, 0, 900, 400)
    blocked = [
        (350, -20, 620, 90),
        (600, -30, 890, 80),
    ]

    result = badge_rect(rect, blocked, 1.0)

    _assert_valid_badge_bounds(result, rect, 1.0)
    assert all(not _rects_intersect(result, blocker) for blocker in blocked)
    assert result[2] <= 350


def test_badge_rect_returns_none_when_higher_window_leaves_no_room():
    rect = (0, 0, 800, 300)
    blocked = [(-10, -10, 810, 70)]

    assert badge_rect(rect, blocked, 1.0) is None


@pytest.mark.parametrize("width", [1, 80, 145])
def test_badge_rect_returns_none_when_window_is_too_narrow(width):
    rect = (200, 100, 200 + width, 500)

    assert badge_rect(rect, [], 1.0) is None


def test_badge_rect_returns_none_when_scaled_controls_consume_window_width():
    rect = (0, 0, 250, 200)

    assert badge_rect(rect, [], 2.0) is None


def test_same_target_returns_true_for_same_window_details():
    assert same_target(_target(), _target()) is True


@pytest.mark.parametrize(
    "field,replacement",
    [
        ("hwnd", 0x10002),
        ("pid", 257),
        ("title", "Different window"),
        ("exe", r"C:\Apps\other.exe"),
    ],
)
def test_same_target_returns_false_for_any_mismatched_detail(field, replacement):
    original = _target()
    changed = _target(**{field: replacement})

    assert same_target(original, changed) is False
    assert same_target(changed, original) is False


def test_same_target_returns_false_when_target_is_missing():
    target = _target()

    assert same_target(None, target) is False
    assert same_target(target, None) is False
    assert same_target(None, None) is False


def test_window_message_includes_pid_hex_hwnd_and_json_encoded_fields():
    row = {
        "hwnd": 0x00000BAD,
        "pid": 256,
        "title": "Quarterly report",
        "exe": r"C:\Program Files\Demo\demo.exe",
    }

    message = window_message(row)

    assert isinstance(message, str)
    assert "PID 256" in message
    assert re.search(r"\b0x0*bad\b", message, re.IGNORECASE)
    assert json.dumps(row["title"]) in message
    assert json.dumps(row["exe"]) in message
    assert re.search(
        r"(?:\btitle\b.{0,80}\buntrusted\b|\buntrusted\b.{0,80}\btitle\b)",
        message,
        re.IGNORECASE,
    )


def test_window_message_does_not_emit_raw_newline_from_title():
    row = {
        "hwnd": 0x00000BAD,
        "pid": 256,
        "title": "first line\nsecond line",
        "exe": r"C:\Program Files\Demo\demo.exe",
    }

    message = window_message(row)

    assert json.dumps(row["title"]) in message
    assert row["title"] not in message
    assert "\n" not in message
