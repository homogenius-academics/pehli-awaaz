"""DUMMY iRAD / eDAR / Vahan / 108 API for the prototype.

Nothing here talks to a government system. It imitates the integration
points Pehli Awaaz needs so the full flow can be demonstrated:

  POST /api/v1/alerts/emergency              108 + control-room alert
  POST /api/v1/accidents                     create iRAD first report -> unique accident ID
  GET  /api/v1/accidents/{id}                read it back
  POST /api/v1/accidents/{id}/media          attach media metadata (hashes)
  POST /api/v1/accidents/{id}/witness-leads  attach witness leads
  POST /api/v1/accidents/{id}/approve        station admin approval
  GET  /api/v1/vahan/{plate}                 vehicle lookup (fake, deterministic)
  POST /api/v1/edar/{id}/form-i              send Form I via eDAR -> tribunal, insurer, SLSA

Run:  uvicorn app.mock_irad:app --port 8001
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import get_settings

app = FastAPI(title="DUMMY iRAD / eDAR API", version="0.1.0",
              description="Mock of the iRAD/eDAR, Vahan and 108 integration points. Not a government system.")

_lock = threading.Lock()
_state: dict[str, Any] = {"accidents": {}, "counter": 0, "alerts": 0, "edar": 0}


def _db_path() -> Path:
    path = Path(get_settings().data_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path / "mock_irad.json"


def _load() -> None:
    p = _db_path()
    if p.exists():
        try:
            _state.update(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            pass


def _save() -> None:
    _db_path().write_text(json.dumps(_state, ensure_ascii=False, indent=1), encoding="utf-8")


def _now() -> datetime:
    return datetime.now(get_settings().tz)


def _digest_int(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


_load()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "dummy"}


# ---------------------------------------------------------------- 108 alert
class EmergencyAlert(BaseModel):
    case_ref: str
    lat: float | None = None
    lon: float | None = None
    summary: str = ""
    location_text: str | None = None
    injured: int | None = None
    unconscious: int | None = None
    deaths: int | None = None
    reported_by: str = ""


@app.post("/api/v1/alerts/emergency")
def emergency(alert: EmergencyAlert) -> dict[str, Any]:
    with _lock:
        _state["alerts"] += 1
        n = _state["alerts"]
        _save()
    seed = _digest_int(f"{alert.case_ref}{alert.lat}{alert.lon}")
    return {
        "status": "dispatched",
        "ticket": f"EMR-{_now():%y%m%d}-{n:04d}",
        "ambulance": f"108 unit {['ALS', 'BLS'][seed % 2]}-{100 + seed % 80}",
        "eta_minutes": 6 + seed % 10,
        "control_room": "notified",
        "received_at": _now().isoformat(timespec="seconds"),
        "note": "DUMMY response — no real ambulance was dispatched.",
    }


# ------------------------------------------------------------ iRAD accidents
class FirstReport(BaseModel):
    source_system: str
    capture_mode: str = "field_voice_capture"
    draft: bool = True
    external_ref: str
    reporting_officer: dict[str, Any] = Field(default_factory=dict)
    first_report: dict[str, Any]
    field_status: dict[str, Any] = Field(default_factory=dict)


MANDATORY = ["accident_datetime", "latitude", "longitude", "severity", "vehicle_types"]


@app.post("/api/v1/accidents", status_code=201)
def create_accident(report: FirstReport) -> dict[str, Any]:
    missing = [k for k in MANDATORY if report.first_report.get(k) in (None, "", [])]
    if missing:
        raise HTTPException(422, f"Mandatory first-report fields missing: {', '.join(missing)}")
    with _lock:
        for acc in _state["accidents"].values():  # idempotent on the caller's reference
            if acc["external_ref"] == report.external_ref:
                return {"accident_id": acc["accident_id"], "status": acc["status"], "created_at": acc["created_at"],
                        "note": "existing record returned"}
        _state["counter"] += 1
        accident_id = f"IRAD-{get_settings().state_code}-{_now():%Y}-{_state['counter']:06d}"
        record = {
            "accident_id": accident_id,
            "status": "PENDING_STATION_APPROVAL",
            "created_at": _now().isoformat(timespec="seconds"),
            "external_ref": report.external_ref,
            "source_system": report.source_system,
            "capture_mode": report.capture_mode,
            "reporting_officer": report.reporting_officer,
            "first_report": report.first_report,
            "field_status": report.field_status,
            "media": [],
            "witness_leads": [],
            "edar": None,
        }
        _state["accidents"][accident_id] = record
        _save()
    return {"accident_id": accident_id, "status": record["status"], "created_at": record["created_at"]}


def _get(accident_id: str) -> dict[str, Any]:
    acc = _state["accidents"].get(accident_id)
    if not acc:
        raise HTTPException(404, f"Unknown accident ID {accident_id}")
    return acc


@app.get("/api/v1/accidents/{accident_id}")
def get_accident(accident_id: str) -> dict[str, Any]:
    return _get(accident_id)


@app.get("/api/v1/accidents")
def list_accidents() -> list[dict[str, Any]]:
    return [{k: a[k] for k in ("accident_id", "status", "created_at", "external_ref")}
            for a in _state["accidents"].values()]


class MediaBatch(BaseModel):
    items: list[dict[str, Any]]


@app.post("/api/v1/accidents/{accident_id}/media")
def attach_media(accident_id: str, batch: MediaBatch) -> dict[str, Any]:
    with _lock:
        acc = _get(accident_id)
        known = {m.get("sha256") for m in acc["media"]}
        new = [m for m in batch.items if m.get("sha256") not in known]
        acc["media"].extend(new)
        _save()
    return {"attached": len(new), "total": len(acc["media"])}


class LeadBatch(BaseModel):
    leads: list[dict[str, Any]]


@app.post("/api/v1/accidents/{accident_id}/witness-leads")
def witness_leads(accident_id: str, batch: LeadBatch) -> dict[str, Any]:
    with _lock:
        acc = _get(accident_id)
        known = {lead.get("seq") for lead in acc["witness_leads"]}
        new = [lead for lead in batch.leads if lead.get("seq") not in known]
        acc["witness_leads"].extend(new)
        _save()
    return {"added": len(new), "total": len(acc["witness_leads"])}


class Approval(BaseModel):
    approved_by: str


@app.post("/api/v1/accidents/{accident_id}/approve")
def approve(accident_id: str, body: Approval) -> dict[str, Any]:
    with _lock:
        acc = _get(accident_id)
        acc["status"] = "APPROVED_BY_STATION"
        acc["approved_by"] = body.approved_by
        acc["approved_at"] = _now().isoformat(timespec="seconds")
        _save()
    return {"accident_id": accident_id, "status": acc["status"], "approved_at": acc["approved_at"]}


# -------------------------------------------------------------------- Vahan
_OWNERS = ["Ramesh Transport Co.", "Sunita Devi", "Mohd. Irfan", "Shree Logistics", "Anil Kumar Sharma",
           "Priya Verma", "Gwalior Roadways", "Harpreet Singh", "Lakshmi Narayanan", "Vikas Yadav"]
_MAKES = {"Truck": ["Tata LPT 1613", "Ashok Leyland 1616", "Eicher Pro 3015"],
          "Two-wheeler": ["Honda Activa 6G", "Hero Splendor+", "TVS Jupiter"],
          "Car": ["Maruti Swift", "Hyundai i20", "Tata Nexon"],
          "Bus": ["Tata Starbus", "Ashok Leyland Viking"],
          "Auto-rickshaw": ["Bajaj RE", "Piaggio Ape"]}
_PLATE_OK = re.compile(r"^([A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,4}|\d{2}BH\d{4}[A-Z]{1,2})$")


@app.get("/api/v1/vahan/{plate}")
def vahan(plate: str) -> dict[str, Any]:
    reg = re.sub(r"[\s\-]", "", plate.upper())
    if not _PLATE_OK.match(reg):
        raise HTTPException(422, f"'{plate}' is not a valid registration number format")
    seed = _digest_int(reg)
    vclass = list(_MAKES)[seed % len(_MAKES)]
    ins_until = (_now() + timedelta(days=(seed % 700) - 200)).date()
    return {
        "registration_no": reg,
        "owner_name": _OWNERS[seed % len(_OWNERS)],
        "vehicle_class": vclass,
        "maker_model": _MAKES[vclass][seed % len(_MAKES[vclass])],
        "insurance_valid_upto": ins_until.isoformat(),
        "insurance_valid": ins_until >= _now().date(),
        "fitness_valid_upto": (_now() + timedelta(days=seed % 400)).date().isoformat(),
        "source": "DUMMY VAHAN — fake data for demo only",
    }


# --------------------------------------------------------------------- eDAR
class FormIRequest(BaseModel):
    form_i: list[dict[str, Any]]
    submitted_by: str | None = None
    draft_from: str = "pehli-awaaz"


@app.post("/api/v1/edar/{accident_id}/form-i")
def submit_form_i(accident_id: str, body: FormIRequest) -> dict[str, Any]:
    with _lock:
        acc = _get(accident_id)
        _state["edar"] += 1
        accident_time = datetime.fromisoformat(acc["first_report"].get("accident_datetime") or acc["created_at"])
        deadline = accident_time + timedelta(hours=get_settings().far_deadline_hours)
        now = _now()
        ack = {
            "ack_no": f"EDAR-FI-{now:%y%m%d}-{_state['edar']:05d}",
            "accident_id": accident_id,
            "form": "Form I (First Accident Report)",
            "submitted_at": now.isoformat(timespec="seconds"),
            "intimation_deadline": deadline.isoformat(timespec="seconds"),
            "within_deadline": now <= deadline,
            "forwarded_to": ["Claims Tribunal (MACT)", "Insurer", "State Legal Services Authority", "Victim(s)"],
            "station_approved": acc["status"] == "APPROVED_BY_STATION",
            "note": "DUMMY eDAR acknowledgement — nothing was sent to a real tribunal or insurer.",
        }
        acc["edar"] = ack
        _save()
    return ack
