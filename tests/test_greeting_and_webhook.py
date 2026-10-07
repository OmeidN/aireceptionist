import pytest
from agent.app import app
from agent.greeting import AI_DISCLOSURE, RECORDING_DISCLOSURE, with_disclosure
from agent.prompt import NEVER_DO, system_prompt
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator


def test_greeting_always_discloses_ai() -> None:
    spoken = with_disclosure("Thanks for calling Summit HVAC.", records_calls=False)
    assert AI_DISCLOSURE in spoken
    assert "recorded" not in spoken.lower()


def test_greeting_adds_recording_disclosure_once() -> None:
    spoken = with_disclosure("Thanks for calling. This is an AI assistant.", records_calls=True)
    assert spoken.count(RECORDING_DISCLOSURE) == 1
    assert "AI assistant" in spoken


def test_prompt_forbids_prices_diagnosis_and_claiming_to_be_human() -> None:
    text = system_prompt(business_name="Summit HVAC", persona_name="Alex")
    assert "Summit HVAC" in text and "Alex" in text
    assert "Quote prices" in NEVER_DO
    assert NEVER_DO in text
    assert "Claim to be human" in text
    assert "gas smell" in text


def test_webhook_rejects_bad_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TELEPHONY_PROVIDER", "twilio")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "test-auth-token")
    with TestClient(app) as client:
        response = client.post(
            "/twilio/voice",
            data={"CallSid": "CA1", "From": "+15551110000", "To": "+15555550100"},
            headers={"X-Twilio-Signature": "nope"},
        )
    assert response.status_code == 403


def test_webhook_accepts_valid_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "test-auth-token"
    monkeypatch.setenv("TELEPHONY_PROVIDER", "twilio")
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", token)
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://example.test")
    params = {"CallSid": "CA1", "From": "+15551110000", "To": "+15555550100"}
    signature = RequestValidator(token).compute_signature(
        "https://example.test/twilio/voice", params
    )
    with TestClient(app) as client:
        response = client.post(
            "/twilio/voice", data=params, headers={"X-Twilio-Signature": signature}
        )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    assert 'url="wss://example.test/ws"' in response.text
    assert 'name="from"' in response.text
