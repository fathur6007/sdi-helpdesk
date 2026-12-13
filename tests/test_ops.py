"""Tes endpoint operasional dan observability."""


def test_health_ready_version(client):
    assert client.get("/health").get_json()["status"] == "ok"
    assert client.get("/ready").get_json()["status"] == "ready"
    v = client.get("/version").get_json()
    assert v["version"] == "test" and v["commit"] == "testsha"


def test_metrik_memisahkan_4xx_dan_5xx(client):
    for _ in range(3):
        client.get("/api/tickets")
    client.post("/api/tickets", json={})  # 400
    m = client.get("/api/metrics").get_json()
    assert m["success_2xx_3xx"] == 3
    assert m["client_errors_4xx"] == 1
    assert m["valid_requests"] == 3
    assert m["success_rate"] == 1.0
    assert m["alert_state"] == "INSUFFICIENT_DATA"


def test_fault_injection_memberi_503_dan_alert(faulty_client):
    for _ in range(25):
        assert faulty_client.get("/api/tickets").status_code == 503
    assert faulty_client.get("/health").status_code == 200  # proses tetap hidup
    m = faulty_client.get("/api/metrics").get_json()
    assert m["alert_state"] == "ALERT"


def test_fault_tidak_bisa_aktif_di_production(tmp_path):
    from app import create_app
    app = create_app({"APP_ENV": "production", "DATABASE_PATH": str(tmp_path / "p.db"),
                      "FAULT_MODE": "business_503"})
    assert app.test_client().get("/api/tickets").status_code == 200
