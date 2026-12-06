import os
import uuid

import pytest

from src.api_client import CallsApi


@pytest.fixture
def base_url():
    return os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")


@pytest.fixture
def api(base_url):
    return CallsApi(base_url=base_url, timeout=float(os.getenv("HTTP_TIMEOUT", "2")))


@pytest.fixture
def unique_ids():
    token = uuid.uuid4().hex
    return {
        "external_id": f"ext-{token}",
        "customer_id": f"customer-{token[:10]}",
        "event_id": f"event-{token}",
    }
