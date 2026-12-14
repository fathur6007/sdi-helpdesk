"""Tes fitur v1.1.0: filter status."""


def test_filter_status_hanya_menampilkan_status_terpilih(client):
    tid = client.post("/api/tickets", json={"title": "Kran air bocor", "location": "Toilet A",
                                            "category": "air", "reporter": "Fathur"}).get_json()["ticket"]["id"]
    client.patch(f"/api/tickets/{tid}/status", json={"status": "dikerjakan"})
    rows = client.get("/api/tickets?status=dikerjakan").get_json()["tickets"]
    assert [t["id"] for t in rows] == [tid]
    assert all(t["status"] == "baru" for t in client.get("/api/tickets?status=baru").get_json()["tickets"])
    assert client.get("/tickets?status=dikerjakan").status_code == 200


def test_filter_status_tidak_valid_400(client):
    assert client.get("/api/tickets?status=hilang").status_code == 400
