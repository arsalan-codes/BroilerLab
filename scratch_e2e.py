
    import sys
    sys.path.insert(0, "C:/Users/Arsalan/Desktop/BroilerLab-main/backend")
    from fastapi.testclient import TestClient
    import main as app_main
    from models import SessionLocal, Visit

    with TestClient(app_main.app) as c:
        assert c.post("/api/auth/register", json={
            "email": "devtable@test.local", "password": "Secret123!_x",
            "username": "devtable"}).status_code in (200, 201)
        tok = c.post("/api/auth/login", json={
            "email": "devtable@test.local", "password": "Secret123!_x"}).json()["access_token"]
        h = {"Authorization": "Bearer " + tok}
        cyc = c.post("/api/cycles", headers=h, json={
            "cycle_code": "TBL", "label": "table", "strain": "ross308",
            "bird_count": 10}).json()
        cid = cyc["id"]
        rows = [
          {"timestamp": "2026-09-03T08:00:00", "bird_id": "B7", "sensor_id": "S1",
            "age_day": 18, "weight_g": 642, "feed_bin_kg": 16.70, "temp_c": 23.9},
          {"timestamp": "2026-09-03T08:00:11", "bird_id": "B7", "sensor_id": "S1",
            "age_day": 18, "weight_g": 641, "feed_bin_kg": 16.66, "temp_c": 23.9},
          {"timestamp": "2026-09-03T08:00:21", "bird_id": "B7", "sensor_id": "S1",
            "age_day": 18, "feed_bin_kg": 16.62, "feed_delta_g": 4.0, "temp_c": 23.9},
        ]
        logs = [c.post(f"/api/cycles/{cid}/ingest", headers=h, json=r).json() for r in rows]
        assert logs[2]["is_visit_end"] is True, logs[2]  # closing row ends, no ghost visit
        assert logs[1]["elapsed_s"] == 11.0, logs[1]
        assert logs[1]["visit_feed_g"] == 40.0, logs[1]  # 0.04kg bin drop -> g
        assert logs[1]["unit"] == 1 and logs[1]["bin_weight_g"] == 16660.0, logs[1]
        regs = c.get(f"/api/cycles/{cid}/registrations", headers=h).json()
        mine = [r for r in regs if r["bird_id"] == "B7" and r["feed_intake_g"] > 0][0]
        assert mine["feed_intake_g"] == 44.0, mine      # 40 bin + 4 closing delta
        assert mine["elapsed_s"] >= 20, mine
        assert mine["sensor_id"] == "S1" and mine["initial_weight_g"] == 642
        assert mine["unit"] == 1, mine  # single-unit HTTP devices are lane 1
        assert mine["bin_weight_g"] == 16620.0, mine  # hopper: LATEST log wins (16.62), not frozen at start
        # id-76 shape: visit opens while hopper reads 0, refill to 345.44g
        # arrives mid-visit — the open row must track it live.
        b8 = [
          {"timestamp": "2026-09-03T09:00:00", "bird_id": "B8", "sensor_id": "S1",
            "age_day": 18, "weight_g": 220.19, "feed_bin_kg": 0.0, "temp_c": 23.9},
          {"timestamp": "2026-09-03T09:00:40", "bird_id": "B8", "sensor_id": "S1",
            "age_day": 18, "weight_g": 220.19, "feed_bin_kg": 0.34544, "temp_c": 23.9},
        ]
        [c.post(f"/api/cycles/{cid}/ingest", headers=h, json=r).json() for r in b8]
        regs2 = c.get(f"/api/cycles/{cid}/registrations", headers=h).json()
        open8 = [r for r in regs2 if r["bird_id"] == "B8"][0]
        assert open8["visit_end"] is None, open8
        assert open8["bin_weight_g"] == 345.44, open8
        assert open8["initial_weight_g"] == 220.19, open8
        # live device endpoints must never serve stale caches
        for _p in ("/api/uktech/status", "/api/uktech/sessions?cycle_id=" + str(cid)):
            _rh = c.get(_p, headers=h).headers.get("cache-control", "")
            assert "no-store" in _rh, _p
        # ownership isolation still holds on the new shape
        assert c.get(f"/api/cycles/{cid}/registrations").status_code == 401
    print("DEVICE-TABLE E2E OK")
