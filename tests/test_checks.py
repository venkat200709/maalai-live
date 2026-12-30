from datetime import UTC, datetime, timedelta

from collector.checks import check
from collector.config import load

SOURCES, GRIDS = load()
START = datetime(2026, 12, 1, tzinfo=UTC)
HALF = timedelta(minutes=30)


def flags(values: list[float], step: timedelta = HALF) -> list[str]:
    seen = START + step * len(values)
    rows = [(START + step * i, value, seen) for i, value in enumerate(values)]
    return [item.flag for item in check(GRIDS["gb"], rows, HALF)]


def test_steady_demand_passes() -> None:
    assert flags([30000, 31000, 32000]) == ["ok"] * 3


def test_single_spike_is_rejected() -> None:
    assert flags([30000, 48000, 31000]) == ["ok", "jumps away and back", "ok"]


def test_a_real_blackout_is_kept() -> None:
    assert flags([40000, 20000, 19000, 21000]) == ["ok"] * 4


def test_impossible_values_are_named() -> None:
    assert flags([30000, 0, 31000]) == ["ok", "outside the possible range", "ok"]


def test_the_future_is_rejected() -> None:
    late = [(START + timedelta(hours=1), 30000.0, START)]
    assert check(GRIDS["gb"], late, HALF)[0].flag == "from the future"


def test_far_neighbours_do_not_judge() -> None:
    assert flags([30000, 48000, 31000], timedelta(hours=6)) == ["ok"] * 3
