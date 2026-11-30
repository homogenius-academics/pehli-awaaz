"""End-to-end API test: backend + dummy iRAD wired together in-process."""

import importlib
import sqlite3

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app import config
    config.get_settings.cache_clear()
    import app.mock_irad as mock_irad
    importlib.reload(mock_irad)
    import app.main as main
    from app.irad_client import IradClient
    from app.store import Store

    main.app.state.store = Store(str(tmp_path))
    main.app.state.irad = IradClient(client=TestClient(mock_irad.app, base_url="http://mock-irad"))
    with TestClient(main.app) as c:
        yield c
    config.get_settings.cache_clear()


def test_full_flow(client):
    assert client.get("/health").json()["status"] == "ok"
    cfg = client.get("/api/config").json()
    assert cfg["voice_input"] == "wispr_flow" and cfg["irad_reachable"] is True

    r = client.post("/api/cases", data={
        "alarm_text": "Accident, Madhav Nagar chauraha. Truck aur scooter. Do ghayal, ek behosh.",
        "lat": 26.2183, "lon": 78.1828, "constable_name": "HC Brijesh", "constable_id": "GWL-1142",
        "police_station": "Madhav Nagar Traffic",
    }, files={"audio": ("alarm.wav", b"RIFF-fake-audio", "audio/wav")})
    assert r.status_code == 200, r.text
    body = r.json()
    case_id = body["case"]["id"]
    assert body["emergency"]["status"] == "dispatched"
    assert "स्थान Madhav Nagar chauraha" in body["readback"]

    note = client.post(f"/api/cases/{case_id}/notes", data={
        "text": "Truck MP 07 HB 4521 signal ke aage ruka. Road geela hai, light nahi hai. Aamne saamne takkar."
    }).json()
    seq = note["entry"]["seq"]
    client.post(f"/api/cases/{case_id}/confirm", json={"seq": 1})
    client.post(f"/api/cases/{case_id}/confirm", json={"seq": seq, "corrections": {"weather": "Clear"}})

    w = client.post(f"/api/cases/{case_id}/witnesses", data={
        "consent": "true", "name": "Raju", "phone": "98xxxxxx10", "language": "hi",
        "statement_text": "Truck laal batti tod ke aaya.",
    })
    assert w.status_code == 200, w.text
    no_consent = client.post(f"/api/cases/{case_id}/witnesses",
                             data={"consent": "false", "statement_text": "x"})
    assert no_consent.status_code == 400

    case = client.get(f"/api/cases/{case_id}").json()
    fields = case["draft"]["fields"]
    assert fields["registration_numbers"]["value"] == "MP 07 HB 4521"
    assert fields["weather"]["value"] == "Clear" and fields["weather"]["status"] == "confirmed"
    assert fields["deaths"]["value"] == 0
    assert case["draft"]["completeness"] == 100
    assert case["draft"]["witnesses"][0]["alleged_violations"] == ["Red light jumping"]

    push = client.post(f"/api/cases/{case_id}/irad/push").json()
    accident_id = push["irad"]["accident_id"]
    assert accident_id.startswith("IRAD-MP-")
    assert push["irad"]["media_attached"] == 1 and push["irad"]["witness_leads"] == 1
    again = client.post(f"/api/cases/{case_id}/irad/push").json()
    assert again["irad"]["accident_id"] == accident_id  # idempotent

    assert client.post(f"/api/cases/{case_id}/irad/approve").json()["irad"]["status"] == "APPROVED_BY_STATION"
    edar = client.post(f"/api/cases/{case_id}/edar/form-i").json()["edar"]
    assert edar["within_deadline"] is True and edar["ack_no"].startswith("EDAR-FI-")

    v = client.get("/api/vahan/MP07HB4521").json()
    assert v["registration_no"] == "MP07HB4521" and "DUMMY" in v["source"]

    assert client.get(f"/api/cases/{case_id}/verify").json()["ok"] is True
    client.post(f"/api/cases/{case_id}/handover", json={"io_name": "SI Meena"})
    page = client.get(f"/api/cases/{case_id}/handover.html").text
    assert accident_id in page and "Raju" in page
    exported = client.get(f"/api/cases/{case_id}/export.json").json()
    assert exported["chain"]["ok"] is True


def test_tamper_detection(client, tmp_path):
    case_id = client.post("/api/cases", data={"alarm_text": "Accident, Station road. Bus aur auto."}).json()["case"]["id"]
    client.post(f"/api/cases/{case_id}/notes", data={"text": "Bus UP 32 AB 1234"})
    assert client.get(f"/api/cases/{case_id}/verify").json()["ok"] is True
    con = sqlite3.connect(tmp_path / "pehli_awaaz.db")
    con.execute("UPDATE entries SET transcript='Bus UP 32 AB 9999' WHERE case_id=? AND seq=2", (case_id,))
    con.commit()
    result = client.get(f"/api/cases/{case_id}/verify").json()
    assert result["ok"] is False and result["broken_at_seq"] == 2


def test_validation(client):
    assert client.post("/api/cases", data={"alarm_text": "  "}).status_code == 400
    # audio alone is not enough: the words come from Wispr Flow dictation
    assert client.post("/api/cases", data={"alarm_text": ""},
                       files={"audio": ("a.wav", b"RIFF", "audio/wav")}).status_code == 400
    assert client.get("/api/cases/nope").status_code == 404
    assert client.get("/api/vahan/HELLO").status_code == 502


def test_spoken_replies(client):
    r = client.post("/api/cases", data={
        "alarm_text": "Accident, Madhav Nagar chauraha. Truck aur scooter. Do ghayal.", "input_method": "wispr_flow"})
    case_id = r.json()["case"]["id"]
    assert r.json()["entry"]["meta"]["input_method"] == "wispr_flow"
    note = client.post(f"/api/cases/{case_id}/notes", data={"text": "Truck MP 07 HB 4521. Road geela hai."}).json()
    seq = note["entry"]["seq"]

    assert client.post(f"/api/cases/{case_id}/reply", json={"seq": 1, "text": "Haan ji, sahi hai."}).json()["action"] == "confirmed"
    assert client.post(f"/api/cases/{case_id}/reply", json={"seq": seq, "text": "Nahi."}).json()["action"] == "needs_correction"
    assert client.post(f"/api/cases/{case_id}/reply", json={"seq": seq, "text": "Hmm"}).json()["action"] == "not_understood"
    fixed = client.post(f"/api/cases/{case_id}/reply",
                        json={"seq": seq, "text": "Nahi, number MP 07 HB 4512 hai."}).json()
    assert fixed["action"] == "corrected"
    assert fixed["corrections"] == {"plates": [{"plate": "MP 07 HB 4512", "vehicle_type": "Truck"}]}
    assert "4 5 1 2" in fixed["readback"]

    draft = client.get(f"/api/cases/{case_id}").json()["draft"]
    assert draft["fields"]["registration_numbers"]["value"] == "MP 07 HB 4512"
    assert draft["fields"]["road_surface"]["value"] == "Wet"  # untouched by the correction
    assert draft["unconfirmed_notes"] == []

    w = client.post(f"/api/cases/{case_id}/witnesses", data={
        "consent": "true", "consent_reply": "Haan, theek hai.", "language": "ta",
        "statement_text": "Lorry signal-ai meeri vandhadhu."}).json()
    assert w["entry"]["meta"]["consent_reply"] == "Haan, theek hai."
    assert "Haan, theek hai." in client.get(f"/api/cases/{case_id}/handover.html").text
