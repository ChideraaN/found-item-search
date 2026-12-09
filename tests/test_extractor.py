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

    monkeypatch.setattr("found_item_search.bag_description_extractor.get_bag_description", mock_return)

    bag = MiniBag(colour="black", bag_form="suitcase", shell="hard", brand="Rimowa", weight_kg=10.0)

    assert retry_conversation("black hard-shell suitcase, Rimowa, 10 kg") == ExtractionResult(
        bag=bag,
        raw_reply=reply_text,
        failure_reason=None,
        error_detail=None,
        input_tokens=10,
        output_tokens=5,
        cost=0.001
    )

def test_unwanted_stop_reason_gives_expected_failure_reason(monkeypatch: MonkeyPatch):
    reply_text = """{"colour":"black","bag_f"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text, stop_reason="max_tokens")

    monkeypatch.setattr("found_item_search.bag_description_extractor.get_bag_description", mock_return)

    assert retry_conversation("black hard-shell suitcase, Rimowa, 10 kg") == ExtractionResult(
            bag=None,
            raw_reply=reply_text,
            failure_reason="unwanted_stop_reason",
            error_detail=None,
            input_tokens=10,
            output_tokens=5,
            cost=0.001
        )

def test_empty_reply(monkeypatch: MonkeyPatch):
    reply_text = """{}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr("found_item_search.bag_description_extractor.get_bag_description", mock_return)

    assert retry_conversation("black hard-shell suitcase, Rimowa, 10 kg") == ExtractionResult(
            bag=None,
            raw_reply=reply_text,
            failure_reason="not_a_bag",
            error_detail="Not a bag",
            input_tokens=10,
            output_tokens=5,
            cost=0.001
        )

def test_multiple_bags(monkeypatch: MonkeyPatch):
    reply_text = """{"multiple_bags": true}"""

    def mock_return(messages):
        return fake_api_reply(reply_text=reply_text)

    monkeypatch.setattr("found_item_search.bag_description_extractor.get_bag_description", mock_return)

    assert retry_conversation("black suitcase and red duffel") == ExtractionResult(
            bag=None,
            raw_reply=reply_text,
            failure_reason="multiple_bags",
            error_detail="More than one bag description provided",
            input_tokens=10,
            output_tokens=5,
            cost=0.001
        )
