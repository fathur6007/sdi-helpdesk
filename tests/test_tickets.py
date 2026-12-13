"""Tes bisnis wajib: transaksi sukses, input tidak valid, satu aturan bisnis."""

VALID = {"title": "Proyektor ruang 204 rusak", "location": "Gedung A Lt.2",
         "category": "listrik", "reporter": "Fathur"}


def test_transaksi_sukses_buat_dan_baca_tiket(client):
    r = client.post("/api/tickets", json=VALID)
    assert r.status_code == 201
    ticket = r.get_json()["ticket"]
    assert ticket["status"] == "baru"
    r2 = client.get(f"/api/tickets/{ticket['id']}")
    assert r2.status_code == 200
    assert r2.get_json()["ticket"]["title"] == VALID["title"]
    assert r.headers["X-Request-ID"]


def test_input_tidak_valid_ditolak_400(client):
    r = client.post("/api/tickets", json={"title": "x", "location": "", "category": "pesawat", "reporter": ""})
    assert r.status_code == 400
    assert "Judul" in r.get_json()["error"]
    # tidak ada tiket tambahan selain 4 seed
    assert client.get("/api/summary").get_json()["summary"]["total"] == 4


def test_aturan_bisnis_status_hanya_maju(client):
    tid = client.post("/api/tickets", json=VALID).get_json()["ticket"]["id"]
    # baru -> selesai (melompat) ditolak
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "selesai"}).status_code == 409
    # baru -> dikerjakan -> selesai diterima
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "dikerjakan"}).status_code == 200
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "selesai"}).status_code == 200
    # selesai -> baru (mundur) ditolak
    assert client.patch(f"/api/tickets/{tid}/status", json={"status": "baru"}).status_code == 409


def test_ringkasan_menghitung_per_status(client):
    tid = client.post("/api/tickets", json=VALID).get_json()["ticket"]["id"]
    client.patch(f"/api/tickets/{tid}/status", json={"status": "dikerjakan"})
    s = client.get("/api/summary").get_json()["summary"]
    assert s["total"] == 5
    assert s["per_status"]["dikerjakan"] == 1
    assert s["per_status"]["baru"] == 4


def test_halaman_html_tersedia(client):
    for path in ["/tickets", "/tickets/new", "/summary", "/dashboard"]:
        assert client.get(path).status_code == 200
    r = client.post("/tickets/new", data=VALID)
    assert r.status_code == 302
