from datetime import datetime, timedelta, timezone

import ig_insights as ii

NOW = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)


def post(day, hhmm_utc, v):
    h, m = map(int, hhmm_utc.split(":"))
    ts = datetime(2026, 12, day, h, m + 3, tzinfo=timezone.utc)  # gepostet 3 Min. nach dem Start
    return {"id": f"{day}{hhmm_utc}", "timestamp": ts.isoformat(), "metrics": {"views": v}}


def test_slot_of_maps_berlin_time():
    p = post(1, "17:52", 10)  # Winter: 18:55 Uhr Berlin
    assert ii.slot_of(p, ["12:22", "17:52", "18:52"]) == "18:52"


def test_time_test_picks_best_slot_when_enough_data():
    # Dienstage-Freitage im Dezember: 12:22 Berlin = 11:22 UTC, 18:52 Berlin = 17:52 UTC
    posts = [post(d, "11:22", 20) for d in (1, 2, 3)] + [post(d, "17:52", 90) for d in (8, 9, 10)]
    times = {"kaufkraft": {"weekday": {"candidates": ["12:22", "18:52"]}}}
    lines = ii.evaluate_times(times, {"kaufkraft": {"posts": {p["id"]: p for p in posts}}}, NOW)
    assert times["kaufkraft"]["weekday"]["best"] == "18:52"
    assert any("18:52" in line for line in lines)


def test_time_test_waits_for_enough_posts():
    times = {"kaufkraft": {"weekday": {"candidates": ["12:22", "18:52"]}}}
    posts = [post(1, "11:22", 20)]
    ii.evaluate_times(times, {"kaufkraft": {"posts": {p["id"]: p for p in posts}}}, NOW)
    assert "best" not in times["kaufkraft"]["weekday"]


def test_retest_after_some_weeks():
    old = (NOW - timedelta(days=ii.RETEST_DAYS + 1)).isoformat()
    times = {"kaufkraft": {"weekday": {"candidates": ["12:22"], "best": "12:22", "decided": old}}}
    ii.evaluate_times(times, {}, NOW)
    assert "best" not in times["kaufkraft"]["weekday"]


def test_report_shows_week_trend_and_best_hours():
    posts = {str(i): post(20 + i, "17:52" if i % 2 else "11:22", 100 if i % 2 else 10) for i in range(6)}
    fol = [{"date": "2026-12-20", "count": 5}, {"date": "2026-12-30", "count": 9}]
    hist = {"posts": posts, "followers": fol}
    text = "\n".join(ii.account_report("@x", hist, NOW))
    assert "Aufrufe" in text and "9 Follower (+4)" in text and "18–19 Uhr" in text


def test_paging_follows_full_next_url():
    calls = []

    class R:
        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d

    def get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        if url.endswith("/me"):
            return R({"followers_count": 3})
        if url.endswith("/insights"):
            return R({"data": [{"name": "views", "values": [{"value": 5}]}]})
        if "page2" in url:
            return R({"data": [{"id": "2", "timestamp": "2026-12-20T10:00:00+0000"}]})
        return R({"data": [{"id": "1", "timestamp": "2026-12-21T10:00:00+0000"}],
                  "paging": {"next": "https://graph.instagram.com/v25.0/123/media?page2"}})

    class Http:
        pass

    Http.get = staticmethod(get)
    posts, followers = ii.collect("t", NOW - timedelta(days=30), Http)
    assert [p["id"] for p in posts] == ["1", "2"] and followers == 3
    assert "https://graph.instagram.com/v25.0/123/media?page2" in calls
