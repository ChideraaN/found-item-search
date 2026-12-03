import math

from found_item_search.bag_description_extractor import (
    check_stop_reason_and_parse_result,
)
from found_item_search.evals.cases import HELD_OUT_CASES
from found_item_search.models import ExtractionResult, clean


def text_match(actual: str | None, expected: str | None) -> bool:
    if actual is None or expected is None:
        return actual == expected

    value_a = clean(actual).lower()
    value_b = clean(expected).lower()

    return value_a == value_b


def weight_match(actual: float | None, expected: float | None) -> bool:
    if actual is None or expected is None:
        return actual == expected

    return math.isclose(actual, expected, abs_tol=0.01)


def compare(expected: dict, comparison_item: dict) -> dict:
    comparison_results = {}
    for key, expected_value in expected.items():
        actual_value = comparison_item.get(key)

        if key != "weight_kg":
            comparison_results[key] = text_match(actual_value, expected_value)

        else:
            comparison_results[key] = weight_match(actual_value, expected_value)

    return comparison_results


def create_eval_items(
    comparison_result: dict,
    actual: ExtractionResult,
    expected: dict,
    comparison_item: dict,
) -> None:
    actual_text = res.get("test").get("text")

    for key, value in comparison_result.items():
        checked[key] += 1

        if value is True:
            matched[key] += 1

        if value is False:
            misses.append(
                {
                    "actual_text": actual_text,
                    "missed_field": key,
                    "expected_value": expected[key],
                    "actual_value": comparison_item.get(key),
                    "failure_reason": actual.failure_reason,
                }
            )


def get_eval_scores(
    matched: dict,
    checked: dict,
    failure_cases_checked: int,
    failure_cases_matched: int,
    cost: float,
    misses: list,
) -> None:
    bag_match_accuracy = 0.0
    failure_case_accuracy = None

    if failure_cases_checked == 0:
        failure_case_accuracy = "N/A"
        print(f"FAILURE CASE ACCURACY: {failure_case_accuracy}")

    else:
        failure_case_accuracy = (failure_cases_matched / failure_cases_checked) * 100
        print(
            f"FAILURE CASE ACCURACY: {failure_case_accuracy:.1f} {failure_cases_matched}/{failure_cases_checked}"
        )

    for key, value in checked.items():
        if value == 0:
            bag_match_accuracy = "N/A"
            print(f"KEY: {key}, ACCURACY: {bag_match_accuracy}")
        else:
            bag_match_accuracy = (matched[key] / value) * 100
            print(
                f"KEY: {key}, ACCURACY: {bag_match_accuracy:.1f} ({matched[key]}/{value})"
            )

    print(f"COST: ${cost:.4f}")

    for miss in misses:
        print("MISS: ", miss)


results: list = []


for case in HELD_OUT_CASES:
    results.append(
        {"test": case, "result": check_stop_reason_and_parse_result(case["text"])}
    )

matched = {"colour": 0, "bag_form": 0, "shell": 0, "brand": 0, "weight_kg": 0}
checked = {"colour": 0, "bag_form": 0, "shell": 0, "brand": 0, "weight_kg": 0}
failure_cases_checked = 0
failure_cases_matched = 0
cost = 0.0
misses = []

for res in results:
    actual = res.get("result")
    expected = res.get("test").get("expected")
    expected_failure = res.get("test").get("expected_failure")
    comparison_result = {}
    comparison_item = {}

    if expected_failure is None:
        if actual.bag is not None:
            comparison_item = actual.bag.model_dump()
            comparison_result = compare(expected, comparison_item)
        else:
            for key in expected:
                comparison_result[key] = False

        create_eval_items(
            comparison_result=comparison_result,
            comparison_item=comparison_item,
            actual=actual,
            expected=expected,
        )

    else:
        is_expected_failure = text_match(expected_failure, actual.failure_reason)
        failure_cases_checked += 1

        if is_expected_failure:
            failure_cases_matched += 1
        else:
            misses.append(
                {
                    "actual_text": res.get("test").get("text"),
                    "expected_value": expected_failure,
                    "failure_reason": actual.failure_reason,
                }
            )

    cost += actual.cost

get_eval_scores(
    matched=matched,
    checked=checked,
    failure_cases_matched=failure_cases_matched,
    failure_cases_checked=failure_cases_checked,
    cost=cost,
    misses=misses,
)
