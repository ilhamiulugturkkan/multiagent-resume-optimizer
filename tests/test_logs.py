"""The JSON log format. The request and access logs are tested through the app in test_api."""
import json
import logging
import sys

from backend.api.logs import JsonFormatter, request_id, run_id


def record(msg="hello", level=logging.INFO, **extra):
    r = logging.LogRecord("test", level, __file__, 1, msg, None, None)
    r.__dict__.update(extra)
    return r


def test_a_line_is_one_json_object_with_the_standard_fields():
    line = JsonFormatter().format(record())
    entry = json.loads(line)
    assert "\n" not in line
    assert {"time", "level", "logger", "message"} <= set(entry)
    assert entry["level"] == "INFO" and entry["logger"] == "test"
    assert entry["time"].endswith("+00:00")  # UTC


def test_extra_fields_are_fields_not_text():
    entry = json.loads(JsonFormatter().format(record("llm call", agent="critic", cost_usd=0.01)))
    assert entry["agent"] == "critic" and entry["cost_usd"] == 0.01


def test_the_current_request_and_run_are_on_every_line():
    tokens = request_id.set("req1"), run_id.set("run1")
    try:
        entry = json.loads(JsonFormatter().format(record()))
    finally:
        request_id.reset(tokens[0])
        run_id.reset(tokens[1])
    assert entry["request_id"] == "req1" and entry["run_id"] == "run1"
    assert "request_id" not in json.loads(JsonFormatter().format(record()))  # outside: absent


def test_exceptions_keep_their_traceback_inside_the_one_line():
    try:
        raise ValueError("boom")
    except ValueError:
        r = record("failed", level=logging.ERROR, exc_info=sys.exc_info())
    entry = json.loads(JsonFormatter().format(r))
    assert "ValueError: boom" in entry["exception"] and "Traceback" in entry["exception"]


def test_values_json_cannot_hold_are_written_as_text():
    entry = json.loads(JsonFormatter().format(record(ids={"rw0"})))
    assert entry["ids"] == "{'rw0'}"
