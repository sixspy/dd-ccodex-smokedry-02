"""smokedry-02 · 五页分头回样核。

按「当日把计时落库的路说定之后不许换口」的甲口径，五页各自读回：
1) 回样条上的风味抽检：未起跑不许出样，起跑后放开。
2) 空杆格上的挂杆热力：空杆仍暗底，不受计时起跑影响。
3) 工号页登录：会话牌照旧。
4) 湿度读数上的房次曲线台：副探超阈的 R-2402 曲线仍读得到 3.6。
5) 烟密度侧读上的房次曲线台：R-2401 烟密度带与末点照旧。
"""

CLOCK_PATH = "/api/smoke/gates/probe-drift/start-dry-clock"


def test_01_flavor_strip(authed):
    client, headers = authed
    before = client.get("/api/smoke/kiln-runs/R-2402/flavor-draws", headers=headers).json()
    assert before["sampleable"] is False
    assert before["clock_started"] is False

    client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers)
    after = client.get("/api/smoke/kiln-runs/R-2401/flavor-draws", headers=headers).json()
    assert after["sampleable"] is True
    assert all(draw["sampleable"] is True for draw in after["draws"])

    still = client.get("/api/smoke/kiln-runs/R-2402/flavor-draws", headers=headers).json()
    assert still["sampleable"] is False


def test_02_empty_rod_heat(authed):
    client, headers = authed
    client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers)
    rods = client.get("/api/smoke/kiln-runs/R-2401/hang-rods", headers=headers).json()
    by_no = {cell["rod_no"]: cell for cell in rods["cells"]}
    assert by_no["R1C3"]["heat"] == 6.0
    assert by_no["R1C3"]["occupied"] is False
    assert by_no["R1C3"]["caption"] == "空杆"


def test_03_login_surface(authed):
    client, headers = authed
    assert client.get("/api/smoke/kiln-runs", headers=headers).status_code == 200
    assert client.get("/api/smoke/kiln-runs").status_code == 401


def test_04_humidity_curve_desk(authed):
    client, headers = authed
    curves = client.get("/api/smoke/kiln-runs/R-2402/curves", headers=headers).json()
    assert curves["live_humidity_drift"] == 3.6
    detail = client.get("/api/smoke/kiln-runs/R-2402", headers=headers).json()
    assert detail["clock_started"] is False
    assert detail["kiln_note"].count("干制计时未起跑") == 1

    blocked = client.post(CLOCK_PATH, json={"run_code": "R-2402"}, headers=headers).json()
    assert blocked["status"] == "blocked"
    detail = client.get("/api/smoke/kiln-runs/R-2402", headers=headers).json()
    assert detail["clock_started"] is False


def test_05_density_curve_desk(authed):
    client, headers = authed
    curves = client.get("/api/smoke/kiln-runs/R-2401/curves", headers=headers).json()
    assert curves["points"][-1]["density"] == 19
    assert curves["density_band"]["越带"] == 2

    started = client.post(CLOCK_PATH, json={"run_code": "R-2401"}, headers=headers).json()
    assert started["status"] == "started"
    again = client.get("/api/smoke/kiln-runs/R-2401/curves", headers=headers).json()
    assert again["points"][-1]["density"] == 19
    detail = client.get("/api/smoke/kiln-runs/R-2401", headers=headers).json()
    assert detail["clock_started"] is True
    assert "干制计时起于" in detail["kiln_note"]
