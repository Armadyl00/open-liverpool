"""Independent synthetic edge cases for scheduled pickups; no raw downloads."""

import csv
import io
import zipfile
from types import SimpleNamespace

import numpy as np
import pytest
from bus_access import DATES, WEEK, active_days, clock, nearest, summary, times


def calendar(sid, day_names, start="20270101", end="20270110"):
    return {"service_id": sid, **{day: str(int(day in day_names)) for day in WEEK}, "start_date": start, "end_date": end}


def test_calendar_exceptions():
    cal = [calendar("weekday", WEEK[:5]), calendar("weekend", WEEK[-2:])]
    ex = [
        {"service_id": "weekday", "date": "20270105", "exception_type": "2"},
        {"service_id": "weekday", "date": "20270110", "exception_type": "1"},
        {"service_id": "special", "date": "20270109", "exception_type": "1"},
    ]
    result = active_days(cal, ex, DATES)
    assert result["weekday"][0] == (2,)
    assert result["weekday"][1] == (0, 1)
    assert result["weekend"][0] == (1, 2)
    assert result["special"][0] == (1,)
    assert result["special"][1] == (2,)
    with pytest.raises(ValueError):
        active_days(cal, [*ex, ex[0]], DATES)


@pytest.mark.parametrize("time,expected", [("07:00:00", 25200), ("19:00:00", 68400), ("25:10:07", 90607)])
def test_gtfs_clock(time, expected):
    assert clock(time) == expected


def test_exact_400m_boundary():
    points = np.array([[0, 0], [-1, 0], [1, 0]], dtype=np.int64)
    candidates = {"A": {"xy": [25, 0]}, "B": {"xy": [400, 0]}, "C": {"xy": [500, 0]}}
    counts = {
        "A": [[12, 8, 0, 0, 0], [0, 0, 0, 0, 0]],
        "B": [[60, 48, 0, 0, 0], [12, 10, 0, 0, 0]],
        "C": [[90, 70, 0, 0, 0], [60, 49, 0, 0, 0]],
    }
    ids, out, dist = nearest(points, candidates, counts, 2)
    assert ids == ["A", "B", "C"]
    assert out[0, 0].tolist() == [0, 25, 400, 48] and out[1, 0].tolist() == [0, 26, 401, 8]
    assert out[2, 0].tolist() == [0, 24, 399, 48] and out[0, 1].tolist() == [1, 400, 500, 10]
    assert summary(out, dist, [0, 1, 2]) == {"postcodes": 3, "days": [[25, 3, 2], [400, 2, 0]]}


def test_gtfs_terminal_repeat_no_pickup_coach_and_unsorted():
    memory = io.BytesIO()

    def add(z, name, rows):
        data = io.StringIO()
        writer = csv.DictWriter(data, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        z.writestr(name + ".txt", data.getvalue())

    with zipfile.ZipFile(memory, "w") as z:
        add(
            z,
            "feed_info",
            [
                {
                    "feed_publisher_name": "Bus Open Data Service (BODS)",
                    "feed_start_date": "20270101",
                    "feed_end_date": "20270110",
                    "feed_version": "test",
                }
            ],
        )
        add(z, "agency", [{"agency_id": "a", "agency_name": "Example operator", "agency_timezone": "Europe/London"}])
        add(
            z,
            "routes",
            [
                {"route_id": rid, "agency_id": "a", "route_type": kind, "route_short_name": "1", "route_long_name": ""}
                for rid, kind in [("local", "3"), ("coach", "200")]
            ],
        )
        add(z, "stops", [{"stop_id": sid, "location_type": "0", "stop_lon": "-2.98", "stop_lat": "53.4"} for sid in "ABC"])
        add(z, "calendar", [calendar("weekday", WEEK[:5]), calendar("sunday", ["sunday"])])
        add(z, "calendar_dates", [{"service_id": "sunday", "date": "20270109", "exception_type": "1"}])
        add(
            z,
            "trips",
            [
                {"trip_id": tid, "service_id": sid, "route_id": rid, "trip_headsign": "Example"}
                for tid, sid, rid in [("day", "weekday", "local"), ("night", "weekday", "local"), ("coach", "sunday", "coach")]
            ],
        )
        trips = {
            "day": [
                ("A", "07:00:00", "0", "0"),
                ("A", "07:10:00", "2", "0"),
                ("B", "07:10:00", "1", "1"),
                ("C", "07:20:00", "3", "0"),
            ],
            "night": [("A", "25:00:00", "0", "0"), ("B", "25:01:00", "1", "0"), ("C", "25:02:00", "2", "1")],
            "coach": [("A", "08:00:00", "0", "0"), ("C", "08:30:00", "1", "1")],
        }
        add(
            z,
            "stop_times",
            [
                {"trip_id": tid, "departure_time": stamp, "stop_id": sid, "stop_sequence": seq, "pickup_type": pickup}
                for tid, group in trips.items()
                for sid, stamp, seq, pickup in group
            ],
        )
    # Scheduling semantics are independent of map projection. Use a fixed synthetic
    # coordinate; the actual pinned source geometry is independently recounted.
    x, y = 330000, 390000
    convert = SimpleNamespace(transform=lambda lon, lat: (x, y))
    candidates = {sid: {"xy": [round(x), round(y)]} for sid in "ABC"}
    bounds = (np.array([x - 10, y - 10]), np.array([x + 10, y + 10]))
    with zipfile.ZipFile(memory) as z:
        counts, routes, _, audit = times(z, candidates, {}, bounds, convert, DATES)
    assert counts["A"] == [[3, 2, 2, 0, 0], [1, 0, 0, 0, 0], [0, 0, 0, 0, 0]]
    assert counts["B"] == [[1, 0, 0, 0, 0], [1, 0, 0, 0, 0], [0, 0, 0, 0, 0]]
    assert "C" not in counts
    assert routes["A"][0] == {("local", "Example")}
    assert audit["afterMidnightPickups"] == 4 and audit["discrepancies"]["terminal"] == {"C": 1}
    assert audit["unorderedTrips"] == 1
