"""Contract tests using an HTTP mock; no backend server is required."""
import json
import time

import pytest
import responses

from src.api_client import ApiError, CallsApi, require_status


BASE = "http://mocked-service"


@pytest.fixture
def mock_api():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as rsps:
        yield rsps, CallsApi(BASE, timeout=0.5)


def test_happy_path_call_completes_asynchronously(mock_api):
    rsps, api = mock_api
    state = {"status": "CREATED", "get_count": 0}

    def create_callback(request):
        body = json.loads(request.body)
        assert body["externalId"]
        assert body["customerId"]
        return (201, {}, json.dumps({"id": "call-generated-1", "status": "CREATED"}))

    def event_callback(request):
        body = json.loads(request.body)
        assert body == {
            "eventId": "event-1",
            "type": "CALL_COMPLETED",
            "durationSec": 65,
        }
        # Simulate asynchronous queue consumption: accepted first, then completion.
        return (202, {}, json.dumps({"accepted": True}))

    def get_callback(request):
        state["get_count"] += 1
        if state["get_count"] >= 2:
            state["status"] = "COMPLETED"
        return (200, {}, json.dumps({"id": "call-generated-1", "status": state["status"]}))

    rsps.add_callback(responses.POST, f"{BASE}/api/v1/calls", callback=create_callback)
    rsps.add_callback(responses.POST, f"{BASE}/api/v1/calls/call-generated-1/events",
                      callback=event_callback)
    rsps.add_callback(responses.GET, f"{BASE}/api/v1/calls/call-generated-1",
                      callback=get_callback)

    ### WIll be changed to 200 instead of 201 if required #
    created = require_status(api.create_call("ext-1", "customer-1"), 201)
    call_id = created["id"]
    call_status = created["status"]
    assert call_id == "call-generated-1"
    assert created["status"] == "CREATED"

    require_status(api.send_event(call_id, "event-1", 65), 202)
    completed = api.wait_for_status(call_id, "COMPLETED", timeout_seconds=1, poll_interval=0.01)
    assert completed["status"] == "COMPLETED"
    assert state["get_count"] >= 2


def test_duplicate_external_id_returns_conflict(mock_api):
    rsps, api = mock_api
    rsps.add(responses.POST, f"{BASE}/api/v1/calls",
             json={"error": "externalId already exists"}, status=409)
    response = api.create_call("ext-duplicate", "customer-1")
    assert response.status_code == 409


def test_invalid_duration_returns_bad_request(mock_api):
    rsps, api = mock_api
    rsps.add(responses.POST, f"{BASE}/api/v1/calls/call-1/events",
             json={"error": "durationSec must be positive"}, status=400)
    response = api.send_event("call-1", "event-bad", -1)
    assert response.status_code == 400


def test_unknown_call_returns_not_found(mock_api):
    rsps, api = mock_api
    rsps.add(responses.GET, f"{BASE}/api/v1/calls/missing-call",
             json={"error": "not found"}, status=404)
    response = api.get_call("missing-call")
    assert response.status_code == 404


def test_duplicate_event_is_idempotent_and_stored_once(mock_api):
    rsps, api = mock_api
    stored_event_ids = set()
    insert_count = {"value": 0}

    def event_callback(request):
        body = json.loads(request.body)
        event_id = body["eventId"]
        if event_id in stored_event_ids:
            return (200, {}, json.dumps({"duplicate": True}))
        stored_event_ids.add(event_id)
        insert_count["value"] += 1
        return (202, {}, json.dumps({"duplicate": False}))

    rsps.add_callback(
        responses.POST, f"{BASE}/api/v1/calls/call-1/events",
        callback=event_callback
    )
    first = api.send_event("call-1", "same-event", 65)
    second = api.send_event("call-1", "same-event", 65)

    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert insert_count["value"] == 1
    assert len(stored_event_ids) == 1


def test_wait_for_status_times_out_when_queue_does_not_complete(mock_api):
    rsps, api = mock_api
    rsps.add(responses.GET, f"{BASE}/api/v1/calls/call-stuck",
             json={"id": "call-stuck", "status": "CREATED"}, status=200)

    with pytest.raises(TimeoutError, match="did not reach"):
        api.wait_for_status(
            "call-stuck", "COMPLETED", timeout_seconds=0.05, poll_interval=0.01
        )


def test_wait_for_status_fails_on_unexpected_http_response(mock_api):
    rsps, api = mock_api
    rsps.add(responses.GET, f"{BASE}/api/v1/calls/call-1",
             json={"error": "temporary failure"}, status=503)

    with pytest.raises(ApiError, match="HTTP 503"):
        api.wait_for_status("call-1", "COMPLETED", timeout_seconds=0.2)
