"""smokedry-02 · 乙路径红：计时没真正开始，风味册不许画出样。

口径单选已定为甲（漂移核验与计时起落同笔），所以风味册的出样资格只认
房次册里的那笔计时起点，不再另开影子愿望，两边不混用。

本文件只读风味册（flavor_qc.list_draws）和房次册（kiln_runs.dry_clock_started_at）。
红点：抽检页在计时未启动时把这房鱼画成可以出样。
"""

from backend.smokehouse.db import connect
from backend.smokehouse.flavor_qc import list_draws

CLOCK_PATH = "/api/smoke/gates/probe-drift/start-dry-clock"


def _clock_of(run_code: str):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT dry_clock_started_at FROM kiln_runs WHERE run_code = ?", (run_code,)
        ).fetchone()
        return row["dry_clock_started_at"]
    finally:
        conn.close()


def test_flavor_board_not_sampleable_before_clock(authed):
    """一次启动都没按，风味册不许把任何房次画成可以出样。"""
    client, headers = authed
    assert _clock_of("R-2402") is None

    flavor = list_draws(connect(), "R-2402")
    assert flavor["clock_started"] is False
    assert flavor["sampleable"] is False
    for draw in flavor["draws"]:
        assert draw["sampleable"] is False


def test_blocked_drift_keeps_flavor_closed(authed):
    """R-2402 漂移超阈，启动被整笔拒绝；风味册仍不许出样。"""
    client, headers = authed

    response = client.post(CLOCK_PATH, json={"run_code": "R-2402"}, headers=headers)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "blocked"
    assert _clock_of("R-2402") is None

    flavor = list_draws(connect(), "R-2402")
    assert flavor["clock_started"] is False
    assert flavor["sampleable"] is False
    assert all(draw["sampleable"] is False for draw in flavor["draws"])


def test_started_clock_opens_flavor_board(authed):
    """R-2401 漂移在阈内，计时真起跑后，风味册才许出样。"""
    client, headers = authed
    assert list_draws(connect(), "R-2401")["sampleable"] is False

    started = client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers).json()
    assert started["status"] == "started"
    assert _clock_of("R-2401") == started["preview"]["clock_started_at"]

    flavor = list_draws(connect(), "R-2401")
    assert flavor["clock_started"] is True
    assert flavor["sampleable"] is True
    for draw in flavor["draws"]:
        assert draw["sampleable"] is True
