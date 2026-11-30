"""Thin HTTP client for the Pehli Awaaz backend."""

from __future__ import annotations

import os
from typing import Any

import requests

BACKEND_URL = (os.getenv("BACKEND_URL") or "http://localhost:8000").rstrip("/")
TIMEOUT = 30


class ApiError(RuntimeError):
    pass


def _handle(resp: requests.Response) -> Any:
    if resp.status_code >= 400:
        try:
            detail = resp.json().get("detail")
        except ValueError:
            detail = resp.text
        raise ApiError(str(detail))
    if "application/json" in resp.headers.get("content-type", ""):
        return resp.json()
    return resp.content


def _req(method: str, path: str, **kwargs: Any) -> Any:
    try:
        resp = requests.request(method, f"{BACKEND_URL}{path}", timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        raise ApiError(f"Backend not reachable at {BACKEND_URL} ({exc.__class__.__name__})") from exc
    return _handle(resp)


def _audio_file(name: str, data: bytes | None) -> dict[str, tuple[str, bytes, str]]:
    return {name: (f"{name}.wav", data, "audio/wav")} if data else {}


def config() -> dict[str, Any]:
    return _req("GET", "/api/config")


def interpret_reply(text: str) -> dict[str, Any]:
    return _req("POST", "/api/interpret-reply", json={"text": text})


def list_cases() -> list[dict[str, Any]]:
    return _req("GET", "/api/cases")


def create_case(alarm_text: str, lang: str, lat: float | None, lon: float | None, profile: dict[str, str],
                input_method: str, audio: bytes | None = None) -> dict[str, Any]:
    data = {"alarm_text": alarm_text, "lang": lang, "constable_name": profile["name"],
            "constable_id": profile["badge"], "police_station": profile["station"], "input_method": input_method}
    if lat is not None and lon is not None:
        data.update({"lat": lat, "lon": lon})
    return _req("POST", "/api/cases", data=data, files=_audio_file("audio", audio) or None)


def get_case(case_id: str) -> dict[str, Any]:
    return _req("GET", f"/api/cases/{case_id}")


def add_note(case_id: str, text: str, lang: str, input_method: str, audio: bytes | None = None) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/notes",
                data={"text": text, "lang": lang, "input_method": input_method},
                files=_audio_file("audio", audio) or None)


def reply(case_id: str, seq: int, text: str) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/reply", json={"seq": seq, "text": text})


def add_photo(case_id: str, image: bytes, caption: str) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/photos", data={"caption": caption},
                files={"image": ("photo.jpg", image, "image/jpeg")})


def confirm(case_id: str, seq: int, corrections: dict[str, Any] | None = None) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/confirm", json={"seq": seq, "corrections": corrections or {}})


def correct(case_id: str, fields: dict[str, Any], reason: str = "") -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/corrections", json={"fields": fields, "reason": reason})


def add_witness(case_id: str, *, consent: bool, consent_reply: str, statement: str, language: str, name: str,
                phone: str, input_method: str, audio: bytes | None = None) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/witnesses",
                data={"consent": str(consent).lower(), "consent_reply": consent_reply, "statement_text": statement,
                      "language": language, "name": name, "phone": phone, "input_method": input_method},
                files=_audio_file("audio", audio) or None)


def media(case_id: str, name: str) -> bytes:
    return _req("GET", f"/api/cases/{case_id}/media/{name}")


def irad_push(case_id: str) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/irad/push")


def irad_approve(case_id: str) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/irad/approve")


def edar_form_i(case_id: str) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/edar/form-i")


def form_i(case_id: str) -> list[dict[str, str]]:
    return _req("GET", f"/api/cases/{case_id}/form-i")


def vahan(plate: str) -> dict[str, Any]:
    return _req("GET", f"/api/vahan/{plate.replace(' ', '')}")


def verify(case_id: str) -> dict[str, Any]:
    return _req("GET", f"/api/cases/{case_id}/verify")


def handover(case_id: str, io_name: str, io_rank: str, note: str) -> dict[str, Any]:
    return _req("POST", f"/api/cases/{case_id}/handover", json={"io_name": io_name, "io_rank": io_rank, "note": note})


def handover_html(case_id: str) -> bytes:
    return _req("GET", f"/api/cases/{case_id}/handover.html")


def export_json(case_id: str) -> bytes:
    resp = requests.get(f"{BACKEND_URL}/api/cases/{case_id}/export.json", timeout=TIMEOUT)
    if resp.status_code >= 400:
        raise ApiError(resp.text)
    return resp.content
