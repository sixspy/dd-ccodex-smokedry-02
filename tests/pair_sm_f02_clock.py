"""smokedry-02 · 并发双请求按启动干制计时。

两个用法：

1) 独立脚本，对着一台已经跑起来的服务同时按下启动（真正的两路 HTTP 请求）：

       python tests/pair_sm_f02_clock.py --base-url http://127.0.0.1:14111 \
           --token <会话牌> --run R-2401

2) 被测试导入，直接开两个 SQLite 连接、在同一个屏障后同时调用
   ``start_dry_clock``，用同一把库级互斥牌验证「只落一笔起点」：

       from tests.pair_sm_f02_clock import race_in_process
       race_in_process("/tmp/kiln.sqlite", "R-2401")

两条路都要得出同一个结论：两笔启动同时按下，房次册里只能有一笔计时起点。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import threading

CLOCK_PATH = "/api/smoke/gates/probe-drift/start-dry-clock"


def _open(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")
    return conn


def race_in_process(db_path: str, run_code: str, *, operators=("计时员甲", "计时员乙")):
    """两个线程同时按启动，返回两边的回包。"""
    from backend.smokehouse.gates.probe_drift import start_dry_clock

    barrier = threading.Barrier(len(operators))
    results: list[dict | None] = [None] * len(operators)

    def press(ix: int) -> None:
        conn = _open(db_path)
        try:
            barrier.wait(timeout=5)
            results[ix] = start_dry_clock(conn, run_code, operator=operators[ix])
        finally:
            conn.close()

    threads = [threading.Thread(target=press, args=(ix,), daemon=True) for ix in range(len(operators))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    if any(thread.is_alive() for thread in threads):
        raise TimeoutError("并发按启动没有在限定时间内收口")
    return results


def fire_pair_http(base_url: str, token: str, run_code: str, *, timeout: float = 10.0):
    """两路真正的并发 HTTP 请求，同时按下启动。"""
    import httpx

    url = base_url.rstrip("/") + CLOCK_PATH
    headers = {"Authorization": f"Bearer {token}"}
    barrier = threading.Barrier(2)
    results: list[dict | None] = [None, None]

    def press(ix: int) -> None:
        with httpx.Client(base_url="", timeout=timeout) as client:
            barrier.wait(timeout=5)
            response = client.post(url, json={"run_code": run_code}, headers=headers)
            results[ix] = {"http_status": response.status_code, "body": response.json()}

    threads = [threading.Thread(target=press, args=(ix,), daemon=True) for ix in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=timeout + 5)
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="smokedry-02 双请求按启动")
    parser.add_argument("--run", required=True, help="房次号，例如 R-2401")
    parser.add_argument("--db", default=None, help="直接开库并发（不经过 HTTP）")
    parser.add_argument("--base-url", default=None, help="服务地址，例如 http://127.0.0.1:14111")
    parser.add_argument("--token", default=None, help="HTTP 模式下的会话牌")
    args = parser.parse_args(argv)

    if args.base_url:
        if not args.token:
            parser.error("HTTP 模式需要 --token")
        results = fire_pair_http(args.base_url, args.token, args.run)
    else:
        import os

        db_path = args.db or os.environ.get("SMOKE_DB")
        if not db_path:
            parser.error("给 --db，或设置 SMOKE_DB")
        results = race_in_process(db_path, args.run)

    print(json.dumps(results, ensure_ascii=False, indent=2))
    bodies = [item["body"] if "body" in item else item for item in results if item]
    started = [body for body in bodies if body.get("status") == "started"]
    wrote = [body for body in bodies if body.get("wrote")]
    ok = len(started) == 1 and len(wrote) == 1
    print(("锁定：只落一笔起点" if ok else "失守：起点笔数不对"), file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
