from datetime import UTC, datetime

from collector.config import load
from collector.health import problems

SOURCES = {"elexon": load()[0]["elexon"], "npp": load()[0]["npp"]}
NOW = datetime(2026, 12, 31, 12, tzinfo=UTC)
RECENTLY = "2026-12-31T11:50:00Z"


def report(
    success: str | None, reading: str | None, written: str = "2026-12-31T11:50:00Z"
) -> dict[str, object]:
    state = {"last_success": success, "latest_reading": reading, "last_error": "HTTP 500"}
    return {"generated_at": written, "sources": {"elexon": state}}


def test_a_healthy_day_says_nothing() -> None:
    assert problems(report("2026-12-31T11:50:00Z", "2026-12-31T11:00:00Z"), SOURCES, NOW) == []


def test_a_silent_source_is_named_with_its_error() -> None:
    found = problems(report("2026-12-31T01:00:00Z", "2026-12-31T00:30:00Z"), SOURCES, NOW)
    assert found == ["elexon last answered well at 2026-12-31T01:00:00Z: HTTP 500"]


def test_an_answer_with_old_readings_is_named() -> None:
    found = problems(report("2026-12-31T11:50:00Z", "2026-12-30T11:00:00Z"), SOURCES, NOW)
    assert found == ["elexon answers, but its newest reading is from 2026-12-30T11:00:00Z"]


def test_a_stopped_collector_is_named_first() -> None:
    found = problems(report("2026-12-31T01:00:00Z", None, "2026-12-31T01:00:00Z"), SOURCES, NOW)
    assert found[0].startswith("the collector itself")


def test_a_source_that_was_never_collected_is_named_unless_it_is_private() -> None:
    empty = {"generated_at": "2026-12-31T11:50:00Z", "sources": {}}
    assert problems(empty, SOURCES, NOW) == ["elexon has never been collected"]
