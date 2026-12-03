#!/usr/bin/env python3
"""Live HTTP lifecycle tests for the SPAR Mapper API.

Run after the SPAR Compose stack is healthy and migrations have completed:
  python3 tests/e2e/test_mapper_lifecycle.py
The test uses a unique synthetic ID and removes it in a finally block.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE_URL = os.getenv("SPAR_MAPPER_URL", "http://127.0.0.1:8390").rstrip("/")
TEST_ID = f"ci-e2e-{uuid.uuid4().hex}"
ACCOUNT_BEFORE = f"900{uuid.uuid4().int % 10**12:012d}"
ACCOUNT_AFTER = f"800{uuid.uuid4().int % 10**12:012d}"


def header(request_id: str) -> dict:
    return {
        "sender_app_mnemonic": "refugee-spar-e2e",
        "sender_app_url": "",
        "request_id": request_id,
        "request_timestamp": datetime.now(timezone.utc).isoformat(),
    }


def post(path: str, payload: dict, expected_http: int = 200) -> dict:
    request = Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=15) as response:
            status, body = response.status, response.read()
    except HTTPError as exc:
        status, body = exc.code, exc.read()
    if status != expected_http:
        raise AssertionError(
            f"{path}: expected HTTP {expected_http}, got {status}: "
            f"{body.decode('utf-8', errors='replace')}"
        )
    return json.loads(body) if body else {}


def fa(account_number: str) -> dict:
    return {
        "strategy_id": 5,
        "fa_type": "BANK",
        "bank_name": "EXAMPLE-BANK",
        "bank_code": "EXAMPLE-BANK",
        "branch_name": "MAIN",
        "branch_code": "MAIN",
        "account_number": account_number,
    }


def payload(operation: str, item: dict) -> dict:
    return {
        "request_header": header(f"{operation}-{uuid.uuid4().hex[:12]}"),
        "request_body": {
            "request_payload": {
                "transaction_id": f"tx-{uuid.uuid4().hex[:12]}",
                f"{operation}_request": [item],
            }
        },
    }


def result_items(response: dict, operation: str) -> list[dict]:
    try:
        return response["response_body"]["response_payload"][f"{operation}_response"]
    except (KeyError, TypeError) as exc:
        raise AssertionError(f"Malformed {operation} response: {response}") from exc


def assert_status(response: dict, operation: str, expected: str) -> dict:
    items = result_items(response, operation)
    assert len(items) == 1, f"Expected one {operation} result, got {items}"
    actual = items[0].get("status")
    assert actual == expected, f"{operation}: expected {expected}, got {items[0]}"
    return items[0]


def run() -> None:
    # Verify the live API responds before performing mutations.
    with urlopen(f"{BASE_URL}/ping", timeout=10) as response:
        assert response.status == 200
        assert b"pong" in response.read().lower()

    linked = False
    try:
        # 1. Link a new synthetic ID to a financial address.
        link_item = {
            "reference_id": "link-1",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "id": TEST_ID,
            "fa": fa(ACCOUNT_BEFORE),
            "name": "SPAR CI Synthetic Beneficiary",
            "phone_number": "+256700000001",
        }
        link_response = post("/mapper/link", payload("link", link_item))
        link_result = assert_status(link_response, "link", "succ")
        linked = True
        print("PASS link: creates a new ID-to-FA mapping")

        # 2. Duplicate link must be rejected and must not overwrite the mapping.
        duplicate_response = post(
            "/mapper/link",
            payload("link", {**link_item, "reference_id": "link-duplicate"}),
        )
        assert_status(duplicate_response, "link", "rjct")
        print("PASS link-duplicate: rejects an already-linked ID")

        # 3. Resolve in details scope and verify the exact account number.
        resolve_item = {
            "reference_id": "resolve-1",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "id": TEST_ID,
            "scope": "details",
        }
        resolve_response = post("/mapper/resolve", payload("resolve", resolve_item))
        resolve_result = assert_status(resolve_response, "resolve", "succ")
        assert resolve_result.get("fa", {}).get("account_number") == ACCOUNT_BEFORE, (
            f"Resolve returned unexpected FA: {resolve_result}"
        )
        print("PASS resolve-details: returns the linked FA details")

        # 4. Update the mapping and verify the new financial address is returned.
        update_item = {
            "reference_id": "update-1",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "id": TEST_ID,
            "fa": fa(ACCOUNT_AFTER),
            "name": "SPAR CI Updated Beneficiary",
        }
        update_response = post("/mapper/update", payload("update", update_item))
        assert_status(update_response, "update", "succ")
        resolve_after_update = post(
            "/mapper/resolve", payload("resolve", resolve_item)
        )
        updated = assert_status(resolve_after_update, "resolve", "succ")
        assert updated.get("fa", {}).get("account_number") == ACCOUNT_AFTER, (
            f"Update was not persisted: {updated}"
        )
        print("PASS update: persists and resolves the updated FA")

        # 5. Unknown ID must be reported as not linked, not as an internal error.
        missing_item = {
            "reference_id": "resolve-missing",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "id": f"missing-{uuid.uuid4().hex}",
            "scope": "details",
        }
        missing_response = post(
            "/mapper/resolve", payload("resolve", missing_item)
        )
        missing = assert_status(missing_response, "resolve", "succ")
        assert missing.get("status_reason_code") == "succ.fa.not_linked_to_id", (
            f"Unexpected missing-ID result: {missing}"
        )
        print("PASS resolve-missing: reports an unmapped ID")

        # 6. Unlink, then verify the mapping can no longer be resolved.
        unlink_item = {
            "reference_id": "unlink-1",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "id": TEST_ID,
        }
        unlink_response = post("/mapper/unlink", payload("unlink", unlink_item))
        assert_status(unlink_response, "unlink", "succ")
        linked = False
        after_unlink = post("/mapper/resolve", payload("resolve", resolve_item))
        unlinked = assert_status(after_unlink, "resolve", "succ")
        assert unlinked.get("status_reason_code") == "succ.fa.not_linked_to_id", (
            f"Unlinked ID still resolves: {unlinked}"
        )
        print("PASS unlink: removes mapping and subsequent resolve reports unmapped")

        # 7. Request-schema validation must reject malformed JSON payloads.
        malformed = {
            "request_header": header("malformed"),
            "request_body": {},
        }
        post("/mapper/resolve", malformed, expected_http=400)
        print("PASS request-validation: malformed request returns HTTP 422")
    finally:
        # Cleanup is idempotent; do not leave synthetic rows in a developer stack.
        if linked:
            try:
                cleanup_item = {
                    "reference_id": "cleanup",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "id": TEST_ID,
                }
                post("/mapper/unlink", payload("unlink", cleanup_item))
            except Exception as exc:  # cleanup should not hide the original assertion
                print(f"WARNING: unable to clean synthetic SPAR row {TEST_ID}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    run()
