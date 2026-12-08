"""smokedry-02 · 甲路径红：漂移核验与计时启动同笔。

主链路「湿度探头漂移超阈禁启动干制计时」。
库内校准漂移和副探实测漂移都得在阈内，计时起点才和核验一起落进房次册；
超阈则整笔失败，房次册干制计时零新增。副探不回阈值，干制钟不许先跑。
"""

from backend.smokehouse.db import connect

CLOCK_PATH = "/api/smoke/gates/probe-drift/start-dry-clock"


def _clock_rows():
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT run_code, dry_clock_started_at FROM kiln_runs ORDER BY run_code"
        ).fetchall()
        return {row["run_code"]: row["dry_clock_started_at"] for row in rows}
    finally:
        conn.close()


def test_over_drift_keeps_clock_zero(authed):
    """R-2402：库内漂移 2.8、副探实测 3.6，均过 1.5 阈；甲路径整笔失败。"""
    client, headers = authed
    before = _clock_rows()
    assert before["R-2402"] is None

    response = client.post(CLOCK_PATH, json={"run_code": "R-2402"}, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "blocked"
    assert body["wrote"] is False
    assert body["path"] == "jia"
    seen = body["observation"]
    assert seen["probe_drift_pct"] == 2.8
    assert seen["drift_limit"] == 1.5
    assert seen["drift_over"] is True
    assert seen["live_humidity_drift"] == 3.6
    assert seen["live_over"] is True

    after = _clock_rows()
    assert after == before
    assert after["R-2402"] is None


def test_stored_within_but_side_probe_over_blocks(authed):
    """库内校准回阈内、副探还没回阈内，干制钟仍不许先跑。"""
    client, headers = authed

    conn = connect()
    try:
        conn.execute("UPDATE rooms SET probe_drift_pct = 0.4 WHERE code = 'XH-2'")
        conn.commit()
    finally:
        conn.close()

    body = client.post(CLOCK_PATH, json={"run_code": "R-2402"}, headers=headers).json()
    assert body["status"] == "blocked"
    assert body["wrote"] is False
    assert body["observation"]["drift_over"] is False
    assert body["observation"]["live_humidity_drift"] == 3.6
    assert body["observation"]["live_over"] is True
    assert _clock_rows()["R-2402"] is None


def test_within_drift_starts_exactly_one_clock(authed):
    """R-2401：库内漂移 0.4、没有副探读数；回到阈内，只落一笔起点。"""
    client, headers = authed
    before = _clock_rows()
    assert before["R-2401"] is None

    response = client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "started"
    assert body["wrote"] is True
    assert body["path"] == "jia"
    assert body["observation"]["drift_over"] is False
    assert body["observation"]["live_over"] is False
    assert body["preview"]["clock_started_at"] is not None

    after = _clock_rows()
    assert after["R-2401"] == body["preview"]["clock_started_at"]
    assert after["R-2402"] is None
    assert sum(1 for value in after.values() if value is not None) == 1


def test_second_press_does_not_add_another_clock(authed):
    """同一房次已经落过起点，再按一次不许再写。"""
    client, headers = authed
    first = client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers).json()
    assert first["status"] == "started"

    second = client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers).json()
    assert second["status"] == "already-started"
    assert second["wrote"] is False
    assert _clock_rows()["R-2401"] == first["preview"]["clock_started_at"]
