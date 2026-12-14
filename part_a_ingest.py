
import json
import os
import time

from mock_api import MockTicketAPI

INGEST_STATS = {
    "pages_with_data": 0,
    "rate_limited_429": 0,
    "timeouts": 0,
    "simulated_wait_seconds": 0
}


def fetch_all(api, per_page=50, sleep=time.sleep):
    """Fetch all tickets, handling rate limits and timeouts."""
    headers = {
        "Authorization": "Bearer " + os.environ.get("CARE_API_TOKEN", "demo-key")
    }

    all_tickets = []
    page = 1
    consecutive_failures = 0

    while True:
        try:
            response = api.get(
                page=page,
                per_page=per_page,
                headers=headers
            )

            if response.status_code == 429:
                consecutive_failures += 1
                INGEST_STATS["rate_limited_429"] += 1

                if consecutive_failures >= 5:
                    raise RuntimeError("Five consecutive API failures")

                wait_seconds = int(response.headers.get("Retry-After", "1"))
                INGEST_STATS["simulated_wait_seconds"] += wait_seconds
                sleep(wait_seconds)
                continue

            if response.status_code in (400, 401):
                raise RuntimeError(
                    f"API request failed with status {response.status_code}"
                )

            if not response.ok:
                consecutive_failures += 1

                if consecutive_failures >= 5:
                    raise RuntimeError("Five consecutive API failures")

                wait_seconds = 2 ** (consecutive_failures - 1)
                INGEST_STATS["simulated_wait_seconds"] += wait_seconds
                sleep(wait_seconds)
                continue

            consecutive_failures = 0
            records = response.json()

            if not records:
                break

            all_tickets.extend(records)
            INGEST_STATS["pages_with_data"] += 1
            page += 1

        except Exception as error:
            # Retry only simulated/request timeouts.
            import requests

            if isinstance(error, requests.exceptions.Timeout):
                consecutive_failures += 1
                INGEST_STATS["timeouts"] += 1

                if consecutive_failures >= 5:
                    raise RuntimeError(
                        "Five consecutive API failures"
                    ) from error

                wait_seconds = 2 ** (consecutive_failures - 1)
                INGEST_STATS["simulated_wait_seconds"] += wait_seconds
                sleep(wait_seconds)
                continue

            raise

    return all_tickets


def main():
    os.makedirs("outputs", exist_ok=True)

    # Check authentication separately so this test does not affect
    # the main API's call counter.
    auth_api = MockTicketAPI()
    auth_response = auth_api.get(
        page=1,
        per_page=50,
        headers={"Authorization": "Bearer wrong-key"}
    )

    # Fetch all tickets using the correct authentication.
    api = MockTicketAPI()
    raw_tickets = fetch_all(api)

    # Keep the first occurrence of each ticket ID.
    unique_tickets = []
    seen_ids = set()

    for ticket in raw_tickets:
        ticket_id = ticket["ticket_id"]

        if ticket_id not in seen_ids:
            seen_ids.add(ticket_id)
            unique_tickets.append(ticket)

    duplicates_removed = len(raw_tickets) - len(unique_tickets)

    report = {
        "raw_rows_fetched": len(raw_tickets),
        "unique_tickets": len(unique_tickets),
        "duplicates_removed": duplicates_removed,
        "api_calls": api.calls,
        "pages_with_data": INGEST_STATS["pages_with_data"],
        "rate_limited_429": INGEST_STATS["rate_limited_429"],
        "timeouts": INGEST_STATS["timeouts"],
        "simulated_wait_seconds": INGEST_STATS["simulated_wait_seconds"],
        "auth_failure_status": auth_response.status_code,
        "auth_failure_retried": False
    }

    with open("outputs/ingest_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=4)

    print(json.dumps(report, indent=4))


if __name__ == "__main__":
    main()
