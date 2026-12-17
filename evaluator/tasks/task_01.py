"""Evaluate the Beijing coordinates answer."""

from evaluator.common.answers import finite_number, parse_json_object

FIELDS = ("longitude", "latitude")


def validate(success):
    check, = success["all"]
    params = check["params"]
    bounds = params["fields"]
    if check["input"] != {"source": "agent_answer"} or set(bounds) != set(FIELDS):
        raise ValueError("Expected agent_answer and longitude/latitude bounds")
    if type(params["inclusive"]) is not bool:
        raise ValueError("inclusive must be a boolean")
    for interval in bounds.values():
        low, high = interval["min"], interval["max"]
        if not finite_number(low) or not finite_number(high) or low >= high:
            raise ValueError("Expected finite, ordered bounds")


def evaluate(evidence, success):
    validate(success)
    check, = success["all"]
    params = check["params"]
    result = {"id": check["id"], "status": "fail", "parse_fail": False,
              "expected": params}
    answer = evidence["answer"]
    if answer is None:
        return {**result, "reason": "missing_answer"}
    try:
        coordinates = parse_json_object(answer)
        if set(coordinates) != set(FIELDS) or not all(map(finite_number, coordinates.values())):
            raise ValueError("Expected exactly two finite numeric coordinates")
    except ValueError as exc:
        return {**result, "parse_fail": True, "reason": str(exc)}
    field_pass = {}
    for field, value in coordinates.items():
        low = params["fields"][field]["min"]
        high = params["fields"][field]["max"]
        field_pass[field] = low <= value <= high if params["inclusive"] else low < value < high
    passed = all(field_pass.values())
    return {**result, "status": "pass" if passed else "fail",
            "reason": "in_bounds" if passed else "out_of_bounds",
            "coordinates": coordinates, "field_pass": field_pass}
