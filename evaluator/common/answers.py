"""Parse structured answers and check numeric bounds."""

import json
import math


def parse_json_object(answer):
    if not isinstance(answer, str):
        raise ValueError("Missing text answer")
    try:
        value = json.loads(answer)
    except ValueError as exc:
        raise ValueError("Answer must be a JSON object") from exc
    if not isinstance(value, dict):
        raise ValueError("Answer must be a JSON object")
    return value


def finite_number(value):
    return type(value) in (int, float) and (type(value) is int or math.isfinite(value))
