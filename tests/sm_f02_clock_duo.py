"""smokedry-02 · 争用红：互斥牌上两笔启动同时按。

两名计时员在同一房次同一时刻按启动，只许一笔起点落进房次册。
这里直接开两条真实 SQLite 连接、在屏障后同时调用 start_dry_clock，
不走 HTTP，好让两笔真的撞在一起。并发双请求脚本见 pair_sm_f02_clock.py。
"""

from tests.pair_sm_f02_clock import race_in_process


def _clock_of(run_code: str):
    from backend.smokehouse.db import connect

    conn = connect()
    try:
        row = conn.execute(
            "SELECT dry_clock_started_at FROM kiln_runs WHERE run_code = ?", (run_code,)
        ).fetchone()
        return None if row is None else row["dry_clock_started_at"]
    finally:
        conn.close()


def test_two_presses_land_one_clock(authed, tmp_path):
    client, headers = authed
    db_file = tmp_path / "kiln.sqlite"
    assert db_file.exists()

    results = race_in_process(str(db_file), "R-2401")
    statuses = sorted(item["status"] for item in results)

    assert statuses == ["already-started", "started"], statuses
    assert sum(1 for item in results if item["wrote"]) == 1

    clock = _clock_of("R-2401")
    assert clock is not None
    started = next(item for item in results if item["status"] == "started")
    assert clock == started["preview"]["clock_started_at"]

    from backend.smokehouse.db import connect

    conn = connect()
    try:
        count = conn.execute(
            "SELECT COUNT(*) FROM kiln_runs WHERE dry_clock_started_at IS NOT NULL"
        ).fetchone()[0]
    finally:
        conn.close()
    assert count == 1
