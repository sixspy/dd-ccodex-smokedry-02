"""湿度探头漂移超阈时，不启动干制计时。

主链路「湿度探头漂移超阈禁启动干制计时」按甲路径收口：
漂移核验（库内校准 + 副探实测）和计时起点落库绑进同一笔 `BEGIN IMMEDIATE` 事务。
- 任一漂移超阈：整笔失败，房次册零新增，回 blocked。
- 同一房次已有起点：回 already-started，不再写第二笔。
- 都在阈内且没起过：同笔写入唯一一笔起点，回 started。

`BEGIN IMMEDIATE` 同时充当互斥牌：两路同时按启动时，后到的一笔会等前一笔收口，
再读到的已是起跑状态，落不进第二笔起点。
"""

from backend.smokehouse.calc import drift_over
from backend.smokehouse.clock import now_text
from backend.smokehouse.curves import live_humidity_drift
from backend.smokehouse.lookup import require_run
from backend.smokehouse.pending import pack
from backend.smokehouse.vocab import DRIFT_LIMIT

CUT_NO = 2
TITLE = "湿度探头漂移超阈禁启动干制计时"
PATH = "/api/smoke/gates/probe-drift/start-dry-clock"


def _begin_exclusive(conn) -> None:
    """拿到库级写互斥牌。已在外层事务里时不再重复开。"""
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")


def _settle(conn, *, commit: bool) -> None:
    if conn.in_transaction:
        conn.execute("COMMIT" if commit else "ROLLBACK")


def start_dry_clock(conn, run_code: str, *, operator: str) -> dict:
    _begin_exclusive(conn)
    try:
        run = require_run(conn, run_code)
        stored = run["probe_drift_pct"]
        live = live_humidity_drift(conn, run_code)
        over = drift_over(stored, DRIFT_LIMIT)
        live_over = drift_over(live, DRIFT_LIMIT)
        already = run.get("dry_clock_started_at")

        if already is not None:
            _settle(conn, commit=False)
            return pack(
                CUT_NO,
                TITLE,
                f"房次{run_code}干制计时已于{already}起跑，不再落第二笔起点",
                {
                    "operator": operator,
                    "room_code": run["room_code"],
                    "probe_drift_pct": stored,
                    "drift_limit": DRIFT_LIMIT,
                    "drift_over": over,
                    "live_humidity_drift": live,
                    "live_over": live_over,
                },
                {"run_code": run_code, "clock_started_at": already, "clock_started": True},
                status="already-started",
                path="jia",
                wrote=False,
                clock_started=True,
            )

        if over or live_over:
            _settle(conn, commit=False)
            if over and live_over:
                why = f"校准漂移{stored}和副探漂移{live}都超过{DRIFT_LIMIT}"
            elif over:
                why = f"校准漂移{stored}超过{DRIFT_LIMIT}"
            else:
                why = f"副探湿度差{live}超过{DRIFT_LIMIT}，副探还没回到阈值内"
            return pack(
                CUT_NO,
                TITLE,
                f"{run['room_name']}湿度探头漂移超阈（{why}），漂移核验和计时启动整笔失败，房次册零新增",
                {
                    "operator": operator,
                    "room_code": run["room_code"],
                    "probe_drift_pct": stored,
                    "drift_limit": DRIFT_LIMIT,
                    "drift_over": over,
                    "live_humidity_drift": live,
                    "live_over": live_over,
                },
                {"run_code": run_code, "clock_started_at": None, "clock_started": False},
                status="blocked",
                path="jia",
                wrote=False,
            )

        started_at = now_text()
        updated = conn.execute(
            "UPDATE kiln_runs SET dry_clock_started_at = ? "
            "WHERE run_code = ? AND dry_clock_started_at IS NULL",
            (started_at, run_code),
        ).rowcount
        if updated != 1:
            _settle(conn, commit=False)
            return pack(
                CUT_NO,
                TITLE,
                f"房次{run_code}的计时起点没写进房次册，整笔回退",
                {
                    "operator": operator,
                    "room_code": run["room_code"],
                    "probe_drift_pct": stored,
                    "drift_limit": DRIFT_LIMIT,
                    "drift_over": over,
                    "live_humidity_drift": live,
                    "live_over": live_over,
                },
                {"run_code": run_code, "clock_started_at": None, "clock_started": False},
                status="blocked",
                path="jia",
                wrote=False,
            )
        _settle(conn, commit=True)
        return pack(
            CUT_NO,
            TITLE,
            f"{run['room_name']}漂移在阈内，干制计时起点{started_at}已写进房次册",
            {
                "operator": operator,
                "room_code": run["room_code"],
                "probe_drift_pct": stored,
                "drift_limit": DRIFT_LIMIT,
                "drift_over": over,
                "live_humidity_drift": live,
                "live_over": live_over,
            },
            {"run_code": run_code, "clock_started_at": started_at, "clock_started": True},
            status="started",
            path="jia",
            wrote=True,
            clock_started=True,
        )
    except Exception:
        _settle(conn, commit=False)
        raise
