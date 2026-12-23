"""The JSON log format. The request and access logs are tested through the app in test_api."""
import json
import logging
import sys

from backend.api.logs import JsonFormatter, request_id, run_id
from backend.schemas import Resume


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


def logged(fn) -> str:
    try:
        fn()
    except Exception:
        return JsonFormatter().format(record("failed", level=logging.ERROR, exc_info=sys.exc_info()))


def test_exceptions_say_what_and_where_but_not_their_message():
    def fail():
        try:
            raise KeyError("Jane Doe, 555-0100")
        except KeyError as e:
            raise ValueError("bad resume: Jane Doe") from e
    line = logged(fail)
    assert "\n" not in line and "Jane" not in line and "555" not in line
    trace = json.loads(line)["exception"]
    assert trace.index("KeyError") < trace.index("ValueError")  # the cause first
    assert "test_logs.py" in trace and "in fail" in trace


def test_validation_errors_name_the_fields_not_the_values():
    line = logged(lambda: Resume.model_validate({"name": ["Jane Doe"], "contact_info": {}}))
    assert "Jane" not in line and "name: string_type" in json.loads(line)["exception"]


def test_api_errors_keep_the_codes_needed_to_debug_them():
    class APIError(Exception):
        status_code, request_id = 529, "req_1"
        body = {"error": {"type": "overloaded_error", "message": "Jane Doe"}}

    def fail():
        raise APIError("Jane Doe")
    line = logged(fail)
    assert "status_code=529" in line and "req_1" in line and "overloaded_error" in line and "Jane" not in line


def test_values_json_cannot_hold_are_written_as_text():
    entry = json.loads(JsonFormatter().format(record(ids={"rw0"})))
    assert entry["ids"] == "{'rw0'}"
