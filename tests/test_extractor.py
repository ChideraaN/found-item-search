from unittest.mock import MagicMock

import pytest
from pytest import MonkeyPatch

from found_item_search.bag_description_extractor import retry_conversation
from found_item_search.models import ExtractionResult, MiniBag


def fake_api_reply(
    reply_text: str,
    stop_reason: str = "end_turn",
    input_tokens: int = 10,
    output_tokens: int = 5,
    cost: float = 0.001,
) -> dict:
    return {
        "reply_text": reply_text,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "stop_reason": stop_reason,
        "cost": cost,
    }


def test_valid_reply_returns_bag(monkeypatch: MonkeyPatch):
    reply_text = """{"colour":"black","bag_form":"suitcase","shell":"hard","brand":"Rimowa","weight_kg":10}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_return
    )

    bag = MiniBag(
        colour="black",
        bag_form="suitcase",
        shell="hard",
        brand="Rimowa",
        weight_kg=10.0,
    )

    assert retry_conversation(
        "black hard-shell suitcase, Rimowa, 10 kg"
    ) == ExtractionResult(
        bag=bag,
        raw_reply=reply_text,
        failure_reason=None,
        error_detail=None,
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
    )


def test_unwanted_stop_reason_gives_expected_failure_reason(monkeypatch: MonkeyPatch):
    reply_text = """{"colour":"black","bag_f"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text, stop_reason="max_tokens")

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_return
    )

    assert retry_conversation(
        "black hard-shell suitcase, Rimowa, 10 kg"
    ) == ExtractionResult(
        bag=None,
        raw_reply=reply_text,
        failure_reason="unwanted_stop_reason",
        error_detail=None,
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
    )


def test_empty_reply(monkeypatch: MonkeyPatch):
    reply_text = """{}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_return
    )

    assert retry_conversation(
        "black hard-shell suitcase, Rimowa, 10 kg"
    ) == ExtractionResult(
        bag=None,
        raw_reply=reply_text,
        failure_reason="not_a_bag",
        error_detail="Not a bag",
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
    )


def test_multiple_bags(monkeypatch: MonkeyPatch):
    reply_text = """{"multiple_bags": true}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_return
    )

    assert retry_conversation("black suitcase and red duffel") == ExtractionResult(
        bag=None,
        raw_reply=reply_text,
        failure_reason="multiple_bags",
        error_detail="More than one bag description provided",
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
    )


def test_missing_required_field(monkeypatch: MonkeyPatch):
    reply_text = """{"colour":null,"bag_form":"suitcase","shell":"hard","brand":"Rimowa","weight_kg":10}"""
    mock_obj = MagicMock(return_value=fake_api_reply(reply_text=reply_text))
    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_obj
    )

    result = retry_conversation("hard-shell suitcase, Rimowa, 10 kg")

    assert result.bag is None
    assert result.failure_reason == "invalid_bag"
    assert result.error_detail is not None
    assert "colour" in result.error_detail
    assert mock_obj.call_count == 1


def test_out_of_range_weight(monkeypatch: MonkeyPatch):
    reply_text = """{"colour":"black","bag_form":"suitcase","shell":"hard","brand":"Rimowa","weight_kg":50}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_return
    )

    bag = MiniBag(
        colour="black",
        bag_form="suitcase",
        shell="hard",
        brand="Rimowa",
        weight_kg=None,
    )

    assert retry_conversation(
        "black hard-shell suitcase, Rimowa, 50 kg"
    ) == ExtractionResult(
        bag=bag,
        raw_reply=reply_text,
        failure_reason=None,
        error_detail=None,
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
    )


def test_zero_weight(monkeypatch: MonkeyPatch):
    reply_text = """{"colour":"black","bag_form":"suitcase","shell":"hard","brand":"Rimowa","weight_kg":0}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_return
    )

    bag = MiniBag(
        colour="black",
        bag_form="suitcase",
        shell="hard",
        brand="Rimowa",
        weight_kg=None,
    )

    assert retry_conversation(
        "black hard-shell suitcase, Rimowa, 50 kg"
    ) == ExtractionResult(
        bag=bag,
        raw_reply=reply_text,
        failure_reason=None,
        error_detail=None,
        input_tokens=10,
        output_tokens=5,
        cost=0.001,
    )


@pytest.mark.parametrize("bag_description", ["", "   "])
def test_empty_input(monkeypatch: MonkeyPatch, bag_description: str):
    mock_obj = MagicMock(return_value=fake_api_reply(reply_text="{}"))
    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_obj
    )

    assert retry_conversation(bag_description) == ExtractionResult(
        bag=None,
        raw_reply=None,
        failure_reason="empty_input",
        error_detail="Empty Input",
        input_tokens=0,
        output_tokens=0,
        cost=0.0,
    )
    mock_obj.assert_not_called()


def test_retry_recover(monkeypatch: MonkeyPatch):
    mock_obj = MagicMock(
        side_effect=[
            fake_api_reply(
                reply_text='Here is the bag: {"colour"',
                input_tokens=10,
                output_tokens=5,
            ),
            fake_api_reply(
                reply_text='{"colour": "red", "bag_form": "backpack", "shell": null, "brand": null, "weight_kg": null}',
                input_tokens=20,
                output_tokens=10,
                cost=0.002,
            ),
        ]
    )

    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_obj
    )

    result = retry_conversation("a red backpack")

    assert result.bag == MiniBag(
        colour="red", bag_form="backpack", shell=None, brand=None, weight_kg=None
    )
    assert result.raw_reply == (
        '{"colour": "red", "bag_form": "backpack", "shell": null, '
        '"brand": null, "weight_kg": null}'
    )
    assert result.failure_reason is None
    assert result.error_detail is None
    assert result.input_tokens == 30
    assert result.output_tokens == 15
    assert result.cost == pytest.approx(0.003)
    assert mock_obj.call_count == 2
    assert mock_obj.call_args_list[1].args[0] == [
        {"role": "user", "content": "<description>a red backpack</description>"},
        {"role": "assistant", "content": 'Here is the bag: {"colour"'},
        {
            "role": "user",
            "content": "Your reply was not valid JSON. Reply with only the valid JSON object",
        },
    ]


def test_retry_gives_up_after_invalid_json_retries(monkeypatch: MonkeyPatch):
    mock_obj = MagicMock(
        side_effect=[
            fake_api_reply(reply_text="not json"),
            fake_api_reply(reply_text="still not json"),
            fake_api_reply(reply_text="not json again"),
        ]
    )
    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_obj
    )

    result = retry_conversation("a red backpack")

    assert result.bag is None
    assert result.raw_reply == "not json again"
    assert result.failure_reason == "invalid_json"
    assert result.error_detail == (
        "Your reply was not valid JSON. Reply with only the valid JSON object"
    )
    assert result.input_tokens == 30
    assert result.output_tokens == 15
    assert result.cost == pytest.approx(0.003)
    assert mock_obj.call_count == 3
    assert mock_obj.call_args_list[2].args[0] == [
        {"role": "user", "content": "<description>a red backpack</description>"},
        {"role": "assistant", "content": "not json"},
        {
            "role": "user",
            "content": "Your reply was not valid JSON. Reply with only the valid JSON object",
        },
        {"role": "assistant", "content": "still not json"},
        {
            "role": "user",
            "content": "Your reply was not valid JSON. Reply with only the valid JSON object",
        },
    ]


def test_disallowed_value_gives_up_after_retry(monkeypatch: MonkeyPatch):
    reply_text = '{"colour": "red", "bag_form": "holdall"}'
    mock_obj = MagicMock(
        side_effect=[
            fake_api_reply(reply_text=reply_text),
            fake_api_reply(reply_text=reply_text),
        ]
    )
    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_obj
    )

    result = retry_conversation("a red holdall")

    assert result.bag is None
    assert result.raw_reply == reply_text
    assert result.failure_reason == "disallowed_value"
    assert result.input_tokens == 20
    assert result.output_tokens == 10
    assert result.cost == pytest.approx(0.002)
    assert mock_obj.call_count == 2


def test_disallowed_value_recovers_after_retry(monkeypatch: MonkeyPatch):
    holdall_reply = '{"colour": "red", "bag_form": "holdall"}'
    duffel_reply = '{"colour": "red", "bag_form": "duffel"}'
    mock_obj = MagicMock(
        side_effect=[
            fake_api_reply(reply_text=holdall_reply),
            fake_api_reply(reply_text=duffel_reply),
        ]
    )
    monkeypatch.setattr(
        "found_item_search.bag_description_extractor.get_bag_description", mock_obj
    )

    result = retry_conversation("a red holdall")

    assert result.bag == MiniBag(
        colour="red", bag_form="duffel", shell=None, brand=None, weight_kg=None
    )
    assert result.raw_reply == duffel_reply
    assert result.failure_reason is None
    assert result.error_detail is None
    assert result.input_tokens == 20
    assert result.output_tokens == 10
    assert result.cost == pytest.approx(0.002)
    assert mock_obj.call_count == 2
    retry_messages = mock_obj.call_args_list[1].args[0]

    assert retry_messages[:2] == [
        {"role": "user", "content": "<description>a red holdall</description>"},
        {"role": "assistant", "content": holdall_reply},
    ]
    assert retry_messages[2]["role"] == "user"
    assert "bag_form" in retry_messages[2]["content"]
    assert "holdall" in retry_messages[2]["content"]
