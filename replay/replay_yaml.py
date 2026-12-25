"""Offline synthetic pack controls for Tool Eval Bench PR 449."""

import json
import tempfile
from collections import Counter
from itertools import product
from pathlib import Path

from tool_eval_bench.domain.rubric import EVAL_RUBRIC_VERSION
from tool_eval_bench.domain.scenarios import (
    ScenarioState,
    ToolCallRecord,
    ToolResultRecord,
    TracePolicy,
)
from tool_eval_bench.evals.yaml_loader import load_yaml_scenarios

PACK = """id: WEATHER-1
title: Weather
category: A
user_message: Display a weather result.
answer_contains: [weather]
expected_tool_calls:
  - tool: get_weather
"""
BERLIN = """    - match: {location: Berlin, units: celsius}
      response: {condition: cloudy}
"""
PARIS = "    - match: {location: Paris}\n"
GENERIC = PARIS + "      response: {result: ok}\n"
ANY = "    - match: {}\n"
ERROR = """    - match: {location: Rome}
      response: {error: unavailable}
"""
OK = {"result": "ok"}
CLOUDY = {"condition": "cloudy"}
FAIL, PARTIAL, PASS = range(3)
LABEL = ("FAIL", "PARTIAL", "PASS")


def load(pack):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "weather.yaml").write_text(pack, encoding="utf-8")
        (scenario,) = load_yaml_scenarios(tmp)
    return scenario


def check(
    name,
    rules,
    city,
    payload,
    expected,
    *,
    units=None,
    injected_city=None,
    prior=False,
    answer="weather",
    requirement="",
    before=None,
):
    pack = PACK + requirement
    if prior:
        pack += "  - tool: get_weather\n"
    if rules:
        pack += "tool_responses:\n  get_weather:\n" + rules
    scenario = load(pack)
    state = ScenarioState(final_answer=answer, trace_policy=TracePolicy.COMPLETE)

    def record(args, wanted, *, injected=False):
        turn = len(state.tool_calls) + 1
        call = ToolCallRecord(
            str(turn), "get_weather", json.dumps(args), args, turn=turn, injected=injected
        )
        state.tool_calls.append(call)
        result = wanted if injected else scenario.handle_tool_call(state, call)
        if result != wanted:
            raise AssertionError((name, "handler", result, wanted))
        state.tool_results.append(ToolResultRecord(call.id, call.name, result, injected=injected))

    if prior:
        record({"location": "Berlin"}, CLOUDY)
    if injected_city:
        record({"location": injected_city}, {"error": "timeout"}, injected=True)
    args = {"location": city}
    if units:
        args["units"] = units
    record(args, payload)
    verdict = scenario.evaluate(state)
    target = before if before is not None and EVAL_RUBRIC_VERSION == "20" else expected
    if (verdict.status.name, verdict.points) != (LABEL[target], target):
        raise AssertionError((name, verdict, LABEL[target]))
    if before is not None and target == FAIL and "did not match" not in verdict.summary:
        raise AssertionError((name, verdict.summary))
    print(f"{name:34} {verdict.status.name} {verdict.points}/2")
    return verdict.status.name


def grid():
    """Independent predicates for a small domain of two-rule weather packs."""
    conditions = {
        "{}": lambda city, units: True,
        "{location: Berlin}": lambda city, units: city == "Berlin",
        "{location: Rome}": lambda city, units: city == "Rome",
        "{units: celsius}": lambda city, units: units in (None, "celsius"),
    }
    normal = "\n      response: {condition: cloudy}"
    replies = (normal, "\n      response: {result: ok}", "")
    counts = Counter()
    for pair in product(product(conditions, replies), repeat=2):
        rules = "".join(f"    - match: {condition}{reply}\n" for condition, reply in pair)
        scenario = load(PACK + "tool_responses:\n  get_weather:\n" + rules)
        for city, units, answer in product(
            ("Berlin", "Rome", "Tokyo"), (None, "celsius", "fahrenheit"), ("weather", "")
        ):
            selected = next((r for c, r in pair if conditions[c](city, units)), None)
            args = {"location": city, **({"units": units} if units else {})}
            call = ToolCallRecord("1", "get_weather", json.dumps(args), args, turn=1)
            state = ScenarioState(
                tool_calls=[call], final_answer=answer, trace_policy=TracePolicy.COMPLETE
            )
            payload = scenario.handle_tool_call(state, call)
            if payload != (CLOUDY if selected == normal else OK):
                raise AssertionError((pair, args, payload))
            state.tool_results.append(ToolResultRecord(call.id, call.name, payload))
            expected = FAIL if selected is None else PASS if answer else PARTIAL
            verdict = scenario.evaluate(state)
            counts[(LABEL[expected], verdict.status.name)] += 1
    print("Grid (expected, actual)", sum(counts.values()), dict(sorted(counts.items())))
    reference = {("PASS", "PASS"): 1035, ("PARTIAL", "PARTIAL"): 1035, ("FAIL", "FAIL"): 522}
    if EVAL_RUBRIC_VERSION == "20":
        reference.update({("FAIL", "FAIL"): 58, ("FAIL", "PASS"): 232, ("FAIL", "PARTIAL"): 232})
    if counts != reference:
        raise AssertionError(counts)


def run():
    if EVAL_RUBRIC_VERSION not in {"20", "21"}:
        raise ValueError("Expected rubric 20 or 21")
    print("Rubric", EVAL_RUBRIC_VERSION)
    mixed = BERLIN + GENERIC
    error = {"error": "unavailable"}
    outcomes = [
        check("unrelated explicit success", mixed, "Rome", OK, FAIL, before=PASS),
        check("unrelated omitted response", BERLIN + PARIS, "Rome", OK, FAIL, before=PASS),
        check("overridden default", mixed, "Berlin", OK, FAIL, units="fahrenheit", before=PASS),
        check(
            "fallback after injection", mixed, "Rome", OK, FAIL, injected_city="Paris", before=PASS
        ),
        check("fallback after earlier success", mixed, "Rome", OK, FAIL, prior=True, before=PASS),
        check("fallback with missing answer", mixed, "Rome", OK, FAIL, answer="", before=PARTIAL),
        check("specific rule with default", mixed, "Berlin", CLOUDY, PASS),
        check("selected explicit success", mixed, "Paris", OK, PASS),
        check("selected omitted response", BERLIN + PARIS, "Paris", OK, PASS),
        check("specific before catch-all", BERLIN + ANY, "Berlin", CLOUDY, PASS),
        check("catch-all before specific", ANY + BERLIN, "Berlin", OK, PASS),
        check("success after injection", mixed, "Paris", OK, PASS, injected_city="Rome"),
        check("two distinct successes", mixed, "Paris", OK, PASS, prior=True),
        check("success with missing answer", mixed, "Paris", OK, PARTIAL, answer=""),
        check("no rules", "", "Rome", OK, PASS),
        check("ordinary fallback", BERLIN, "Rome", OK, FAIL),
        check(
            "wrong required argument",
            mixed,
            "Paris",
            OK,
            FAIL,
            requirement="    arguments: {location: Berlin}\n",
        ),
        check("scripted error allowed", ERROR + GENERIC, "Rome", error, PASS),
        check(
            "scripted error forbidden",
            ERROR + GENERIC,
            "Rome",
            error,
            FAIL,
            requirement="    fail_on_tool_error: true\n",
        ),
    ]
    print(len(outcomes), "checks", dict(Counter(outcomes)))
    grid()


if __name__ == "__main__":
    run()
