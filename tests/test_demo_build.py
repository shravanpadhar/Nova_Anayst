"""The synthetic demo must build exactly once and never be visible half-written to concurrent requests."""
from __future__ import annotations

import threading

from backend.config import get_settings
from backend.data import loader


def test_concurrent_first_requests_see_the_complete_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("DEMO_DIR", str(tmp_path / "no-real-demo"))
    get_settings.cache_clear()
    try:
        results: list[list[str]] = []
        errors: list[BaseException] = []
        start = threading.Barrier(8)

        def first_request() -> None:
            try:
                start.wait()
                results.append(sorted(t["table_name"] for t in loader.demo_tables()))
            except BaseException as e:  # noqa: BLE001 - collected and asserted below
                errors.append(e)

        threads = [threading.Thread(target=first_request) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors
        assert len(results) == 8
        assert all(r == results[0] for r in results)
        assert {"customers", "orders", "order_items", "payments", "reviews"} <= set(results[0])
        assert not [p for p in tmp_path.iterdir() if ".tmp-" in p.name]  # temporary build folders cleaned up
    finally:
        get_settings.cache_clear()
