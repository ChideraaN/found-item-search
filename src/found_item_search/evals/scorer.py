import math

from found_item_search.bag_description_extractor import (
    check_stop_reason_and_parse_result,
)
from found_item_search.evals.cases import CASES
from found_item_search.models import clean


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


results: list = []


for case in CASES[-5:]:
    results.append({"test": case, "result" : check_stop_reason_and_parse_result(case['text'])})

matched = {"colour": 0, "bag_form": 0, "shell": 0, "brand": 0, "weight_kg": 0}
checked = {"colour": 0, "bag_form": 0, "shell": 0, "brand": 0, "weight_kg": 0}
failure_cases_checked = 0
failure_cases_matched = 0

for res in results:
    actual = res.get("result")
    expected = res.get("test").get("expected")
    expected_failure = res.get("test").get("expected_failure")
    comparison_result = {}

    if expected_failure is None:
        if actual.bag is not None:
            comparison_item = actual.bag.model_dump()
            comparison_result = compare(expected, comparison_item)
        else:
            for key in expected.keys():
                comparison_result[key] = False

        for key, value in comparison_result.items():
            checked[key] += 1

            if value is True:
                matched[key] += 1

    else:
        is_expected_failure = text_match(expected_failure, actual.failure_reason)
        failure_cases_checked += 1

        if is_expected_failure:
            failure_cases_matched += 1

print("MATCHED: ", matched)
print("CHECKED:", checked)
print("FAILURE_CASES_CHECKED: ", failure_cases_checked)
print("FAILURE_CASES_MATCHED: ", failure_cases_matched)