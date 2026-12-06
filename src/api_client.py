"""Small API client for the Calls service."""
from __future__ import annotations

import time
from typing import Any

import requests


class ApiError(AssertionError):
    """Raised when an API response does not match the expected contract."""


class CallsApi:
    def __init__(self, base_url: str, timeout: float = 3.0, session=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()

    def create_call(self, external_id: str, customer_id: str) -> requests.Response:
        return self.session.post(
            f"{self.base_url}/api/v1/calls",
            json={"externalId": external_id, "customerId": customer_id},
            timeout=self.timeout,
        )

    def get_call(self, call_id: str) -> requests.Response:
        return self.session.get(
            f"{self.base_url}/api/v1/calls/{call_id}",
            timeout=self.timeout,
        )

    def send_event(
        self, call_id: str, event_id: str, duration_sec: int
    ) -> requests.Response:
        return self.session.post(
            f"{self.base_url}/api/v1/calls/{call_id}/events",
            json={
                "eventId": event_id,
                "type": "CALL_COMPLETED",
                "durationSec": duration_sec,
            },
            timeout=self.timeout,
        )

    def wait_for_status(
        self,
        call_id: str,
        expected_status: str,
        timeout_seconds: float = 3.0,
        poll_interval: float = 0.1,
    ) -> dict[str, Any]:
        """Poll until status is reached; fail clearly on timeout or bad responses."""
        deadline = time.monotonic() + timeout_seconds
        last_status = None

        while time.monotonic() < deadline:
            response = self.get_call(call_id)
            if response.status_code != 200:
                raise ApiError(
                    f"GET call failed: HTTP {response.status_code}; "
                    f"body={response.text[:300]}"
                )
            try:
                payload = response.json()
            except ValueError as exc:
                raise ApiError("GET call returned invalid JSON") from exc

            last_status = payload.get("status")
            if last_status == expected_status:
                return payload
            time.sleep(poll_interval)

        raise TimeoutError(
            f"Call {call_id} did not reach {expected_status!r} "
            f"within {timeout_seconds}s; last status={last_status!r}"
        )


def require_status(response: requests.Response, expected: int) -> dict[str, Any]:
    """Validate HTTP status and JSON response."""
    if response.status_code != expected:
        raise ApiError(
            f"Expected HTTP {expected}, got {response.status_code}; "
            f"body={response.text[:300]}"
        )
    try:
        return response.json()
    except ValueError as exc:
        raise ApiError(f"Expected JSON response for HTTP {expected}") from exc
