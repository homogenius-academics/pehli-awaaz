"""Pehli Awaaz backend API (FastAPI).

Run:  uvicorn app.main:app --port 8000
Docs: http://localhost:8000/docs
"""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import get_settings
from .drafts import build_draft, form_i_draft, handover_html, irad_payload, irad_rows, narrative
from .irad_client import IradClient, IradError
from .parser import corrections_from_text, interpret_reply, is_empty, parse_utterance, readback
from .providers import LANGUAGES, translate
from .store import Store, now_iso

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pehli_awaaz")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not hasattr(app.state, "store"):
        app.state.store = Store()
    if not hasattr(app.state, "irad"):
        app.state.irad = IradClient()
    yield


app = FastAPI(title="Pehli Awaaz API", version=__version__, lifespan=lifespan,
              description="Voice-first accident scene capture for traffic constables (prototype).")


def store(request: Request) -> Store:
    return request.app.state.store


def irad(request: Request) -> IradClient:
    return request.app.state.irad


def _case_or_404(request: Request, case_id: str) -> dict[str, Any]:
    case = store(request).get_case(case_id)
    if not case:
        raise HTTPException(404, f"Case {case_id} not found")
    return case


async def _read_upload(upload: UploadFile | None) -> bytes | None:
    if upload is None:
        return None
    data = await upload.read()
    return data or None


def _ext(upload: UploadFile | None, default: str) -> str:
    if upload and upload.filename and "." in upload.filename:
        return upload.filename.rsplit(".", 1)[1].lower()[:5]
    return default


def _case_bundle(request: Request, case_id: str) -> dict[str, Any]:
    case = _case_or_404(request, case_id)
    entries = store(request).entries(case_id)
    draft = build_draft(case, entries)
    return {"case": case, "entries": entries, "draft": draft}


# ---------------------------------------------------------------------------
# System
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/config")
def config(request: Request) -> dict[str, Any]:
    s = get_settings()
    return {
        "version": __version__,
        "voice_input": "wispr_flow",
        "translate_active": s.translate_active,
        "state_code": s.state_code,
        "far_deadline_hours": s.far_deadline_hours,
        "languages": LANGUAGES,
        "irad_reachable": irad(request).health(),
        "irad_mode": "dummy",
    }


INPUT_METHODS = {"wispr_flow", "typed", "demo_phrase"}


def _input_method(value: str) -> str:
    return value if value in INPUT_METHODS else "wispr_flow"


class ParseRequest(BaseModel):
    text: str
    kind: str = "scene"
    lang: str = "hi"


@app.post("/api/parse")
def parse(req: ParseRequest) -> dict[str, Any]:
    extracted = parse_utterance(req.text, req.kind)
    return {"extracted": extracted, "readback": readback(extracted, req.lang), "empty": is_empty(extracted)}


class InterpretRequest(BaseModel):
    text: str


@app.post("/api/interpret-reply")
def interpret(req: InterpretRequest) -> dict[str, Any]:
    """Classify a dictated 'haan' / 'nahi' (used for witness consent)."""
    return interpret_reply(req.text)


# ---------------------------------------------------------------------------
# Cases
# ---------------------------------------------------------------------------

@app.get("/api/cases")
def list_cases(request: Request) -> list[dict[str, Any]]:
    out = []
    for case in store(request).list_cases():
        entries = store(request).entries(case["id"])
        draft = build_draft(case, entries)
        loc = draft["fields"].get("location_text", {}).get("value")
        out.append({**case, "location_text": loc, "completeness": draft["completeness"],
                    "witness_count": len(draft["witnesses"]), "far_deadline": draft["far_deadline"],
                    "notes": sum(1 for e in entries if e["kind"] in ("alarm", "scene"))})
    return out


@app.post("/api/cases")
async def create_case(
    request: Request,
    alarm_text: str = Form(""),
    lang: str = Form("hi"),
    lat: float | None = Form(None),
    lon: float | None = Form(None),
    constable_name: str = Form("Unknown officer"),
    constable_id: str = Form(""),
    police_station: str = Form(""),
    input_method: str = Form("wispr_flow"),
    audio: UploadFile | None = File(None),
) -> dict[str, Any]:
    audio_bytes = await _read_upload(audio)
    if not alarm_text.strip():
        raise HTTPException(400, "Dictate one sentence with Wispr Flow: where, which vehicles, how many hurt.")
    st = store(request)
    case = st.create_case(constable_name=constable_name, constable_id=constable_id,
                          police_station=police_station, lat=lat, lon=lon)
    extracted = parse_utterance(alarm_text, "alarm")
    entry = st.add_entry(case["id"], kind="alarm", transcript=alarm_text, lang=lang, extracted=extracted,
                         meta={"input_method": _input_method(input_method)},
                         media=audio_bytes, media_type="audio" if audio_bytes else None,
                         media_ext=_ext(audio, "wav"))
    alert_payload = {
        "case_ref": case["id"], "lat": lat, "lon": lon,
        "summary": alarm_text, "location_text": extracted.get("location_text"),
        "injured": extracted.get("injured"), "unconscious": extracted.get("unconscious"),
        "deaths": extracted.get("deaths"), "reported_by": constable_id or constable_name,
    }
    try:
        emergency = irad(request).emergency_alert(alert_payload)
    except IradError as exc:
        emergency = {"status": "failed", "error": str(exc)}
    case = st.update_case(case["id"], emergency=emergency)
    st.audit(case["id"], "emergency_alert", emergency)
    return {"case": case, "entry": entry, "readback": readback(extracted, lang),
            "readback_en": readback(extracted, "en"), "emergency": emergency}


@app.get("/api/cases/{case_id}")
def get_case(request: Request, case_id: str) -> dict[str, Any]:
    bundle = _case_bundle(request, case_id)
    bundle["irad_rows"] = irad_rows(bundle["draft"])
    return bundle


@app.post("/api/cases/{case_id}/notes")
async def add_note(
    request: Request,
    case_id: str,
    text: str = Form(""),
    lang: str = Form("hi"),
    input_method: str = Form("wispr_flow"),
    audio: UploadFile | None = File(None),
) -> dict[str, Any]:
    _case_or_404(request, case_id)
    audio_bytes = await _read_upload(audio)
    if not text.strip():
        raise HTTPException(400, "Nothing to log: dictate the note with Wispr Flow first.")
    extracted = parse_utterance(text, "scene")
    entry = store(request).add_entry(case_id, kind="scene", transcript=text, lang=lang, extracted=extracted,
                                     meta={"input_method": _input_method(input_method)},
                                     media=audio_bytes, media_type="audio" if audio_bytes else None,
                                     media_ext=_ext(audio, "wav"))
    return {"entry": entry, "readback": readback(extracted, lang), "readback_en": readback(extracted, "en"),
            "empty": is_empty(extracted)}


@app.post("/api/cases/{case_id}/photos")
async def add_photo(request: Request, case_id: str, image: UploadFile = File(...),
                    caption: str = Form("")) -> dict[str, Any]:
    _case_or_404(request, case_id)
    data = await _read_upload(image)
    if not data:
        raise HTTPException(400, "Empty image")
    entry = store(request).add_entry(case_id, kind="photo", transcript="", meta={"caption": caption},
                                     media=data, media_type="image", media_ext=_ext(image, "jpg"))
    return {"entry": entry}


class ConfirmRequest(BaseModel):
    seq: int
    corrections: dict[str, Any] = Field(default_factory=dict)
    by: str = "constable"


@app.post("/api/cases/{case_id}/confirm")
def confirm(request: Request, case_id: str, req: ConfirmRequest) -> dict[str, Any]:
    _case_or_404(request, case_id)
    target = store(request).get_entry(case_id, req.seq)
    if not target or target["kind"] not in ("alarm", "scene"):
        raise HTTPException(404, f"No alarm/scene note #{req.seq}")
    entry = store(request).add_entry(case_id, kind="confirm",
                                     meta={"target_seq": req.seq, "corrections": req.corrections, "by": req.by})
    return {"entry": entry}


class ReplyRequest(BaseModel):
    seq: int
    text: str
    by: str = "constable"


@app.post("/api/cases/{case_id}/reply")
def reply(request: Request, case_id: str, req: ReplyRequest) -> dict[str, Any]:
    """A dictated answer to a read-back: "Haan" confirms; "Nahi, number MP 07 HB 4512 hai"
    confirms with only the spoken correction applied; a bare "Nahi" asks for the correction."""
    _case_or_404(request, case_id)
    target = store(request).get_entry(case_id, req.seq)
    if not target or target["kind"] not in ("alarm", "scene"):
        raise HTTPException(404, f"No alarm/scene note #{req.seq}")
    meaning = interpret_reply(req.text)
    if meaning["answer"] == "yes":
        entry = store(request).add_entry(case_id, kind="confirm", meta={
            "target_seq": req.seq, "corrections": {}, "by": req.by, "spoken_reply": req.text})
        return {"action": "confirmed", "entry": entry, "corrections": {}}
    if meaning["answer"] == "no" and meaning["details"]:
        corrections = corrections_from_text(meaning["details"])
        if not corrections:
            return {"action": "not_understood", "details": meaning["details"],
                    "message": "Correction not understood. Say just the changed detail, e.g. 'number MP 07 HB 4512'."}
        old_plates = (target.get("extracted") or {}).get("plates") or []
        new_plates = corrections.get("plates") or []
        if len(old_plates) == 1 and len(new_plates) == 1 and not new_plates[0].get("vehicle_type"):
            new_plates[0]["vehicle_type"] = old_plates[0].get("vehicle_type")
        entry = store(request).add_entry(case_id, kind="confirm", meta={
            "target_seq": req.seq, "corrections": corrections, "by": req.by, "spoken_reply": req.text})
        merged = {**(target.get("extracted") or {}), **corrections}
        return {"action": "corrected", "entry": entry, "corrections": corrections,
                "readback": readback(merged), "readback_en": readback(merged, "en")}
    if meaning["answer"] == "no":
        return {"action": "needs_correction",
                "message": "Say what is wrong, e.g. 'Nahi, number MP 07 HB 4512 hai'."}
    return {"action": "not_understood", "message": "Say 'haan' to confirm, or 'nahi' followed by the correction."}


class CorrectionRequest(BaseModel):
    fields: dict[str, Any]
    by: str = "constable"
    reason: str = ""


@app.post("/api/cases/{case_id}/corrections")
def correct(request: Request, case_id: str, req: CorrectionRequest) -> dict[str, Any]:
    _case_or_404(request, case_id)
    if not req.fields:
        raise HTTPException(400, "No fields to correct")
    entry = store(request).add_entry(case_id, kind="correction",
                                     meta={"fields": req.fields, "by": req.by, "reason": req.reason})
    return {"entry": entry}


@app.post("/api/cases/{case_id}/witnesses")
async def add_witness(
    request: Request,
    case_id: str,
    consent: bool = Form(...),
    statement_text: str = Form(""),
    language: str = Form("hi"),
    name: str = Form(""),
    phone: str = Form(""),
    consent_reply: str = Form(""),
    input_method: str = Form("wispr_flow"),
    audio: UploadFile | None = File(None),
    consent_audio: UploadFile | None = File(None),
) -> dict[str, Any]:
    _case_or_404(request, case_id)
    if not consent:
        raise HTTPException(400, "Get the witness's spoken consent ('haan') before recording a statement.")
    audio_bytes = await _read_upload(audio)
    consent_bytes = await _read_upload(consent_audio)
    if not statement_text.strip():
        raise HTTPException(400, "Let the witness dictate their account with Wispr Flow first.")
    st = store(request)
    consent_sha = None
    if consent_bytes:
        _, consent_sha = st.save_media(case_id, consent_bytes, _ext(consent_audio, "wav"))
    translation = translate(statement_text, language, "hi")
    extracted = parse_utterance(statement_text, "witness")
    meta = {
        "name": name.strip(), "phone": phone.strip(), "language": language, "consent": True,
        "consent_reply": consent_reply.strip() or None, "consent_audio_sha256": consent_sha,
        "translation": translation.get("text"), "translation_note": translation.get("message"),
        "input_method": _input_method(input_method),
    }
    entry = st.add_entry(case_id, kind="witness", transcript=statement_text, lang=language,
                         extracted={"alleged_violations": extracted["alleged_violations"],
                                    "plates": extracted["plates"], "vehicles": extracted["vehicles"]},
                         meta=meta, media=audio_bytes, media_type="audio" if audio_bytes else None,
                         media_ext=_ext(audio, "wav"))
    return {"entry": entry, "translation": translation}


@app.get("/api/cases/{case_id}/media/{name}")
def media(request: Request, case_id: str, name: str) -> FileResponse:
    _case_or_404(request, case_id)
    path = store(request).media_path(case_id, name)
    if not path:
        raise HTTPException(404, "Media not found")
    return FileResponse(path)


@app.get("/api/cases/{case_id}/verify")
def verify(request: Request, case_id: str) -> dict[str, Any]:
    _case_or_404(request, case_id)
    return store(request).verify_chain(case_id)


@app.get("/api/cases/{case_id}/form-i")
def form_i(request: Request, case_id: str) -> list[dict[str, str]]:
    b = _case_bundle(request, case_id)
    return form_i_draft(b["case"], {**b["draft"], "_narrative": narrative(b["entries"])})


# ---------------------------------------------------------------------------
# iRAD / eDAR integration (dummy API in this prototype)
# ---------------------------------------------------------------------------

def _guard_irad(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except IradError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.post("/api/cases/{case_id}/irad/push")
def irad_push(request: Request, case_id: str) -> dict[str, Any]:
    b = _case_bundle(request, case_id)
    case, entries, draft = b["case"], b["entries"], b["draft"]
    client = irad(request)
    existing = (case.get("irad") or {}).get("accident_id")
    if existing:
        result = {"accident_id": existing, "status": case["irad"].get("status"), "note": "already pushed"}
    else:
        result = _guard_irad(client.create_first_report, irad_payload(case, draft))
    accident_id = result["accident_id"]
    media = [{"seq": e["seq"], "type": e["media_type"], "sha256": e["media_sha256"], "kind": e["kind"],
              "recorded_at": e["created_at"]} for e in entries if e.get("media_sha256")]
    media_ack = _guard_irad(client.attach_media, accident_id, media) if media else {"attached": 0}
    leads = [{k: w[k] for k in ("seq", "name", "phone", "language", "consent", "statement", "translation",
                                "alleged_violations", "audio_sha256", "recorded_at")} for w in draft["witnesses"]]
    leads_ack = _guard_irad(client.add_witness_leads, accident_id, leads) if leads else {"added": 0}
    irad_state = {**(case.get("irad") or {}), "accident_id": accident_id, "status": result.get("status"),
                  "pushed_at": (case.get("irad") or {}).get("pushed_at") or now_iso(),
                  "media_attached": media_ack.get("attached", 0), "witness_leads": leads_ack.get("added", 0),
                  "completeness_at_push": draft["completeness"]}
    store(request).update_case(case_id, irad=irad_state)
    store(request).audit(case_id, "irad_push", irad_state)
    return {"irad": irad_state, "response": result}


@app.post("/api/cases/{case_id}/irad/approve")
def irad_approve(request: Request, case_id: str, approver: str = "Station Admin (demo)") -> dict[str, Any]:
    case = _case_or_404(request, case_id)
    accident_id = (case.get("irad") or {}).get("accident_id")
    if not accident_id:
        raise HTTPException(400, "Push the first report to iRAD first.")
    result = _guard_irad(irad(request).approve, accident_id, approver)
    state = {**case["irad"], "status": result.get("status"), "approved_by": approver,
             "approved_at": result.get("approved_at")}
    store(request).update_case(case_id, irad=state)
    store(request).audit(case_id, "irad_approved", state)
    return {"irad": state}


@app.post("/api/cases/{case_id}/edar/form-i")
def edar_form_i(request: Request, case_id: str) -> dict[str, Any]:
    b = _case_bundle(request, case_id)
    case = b["case"]
    accident_id = (case.get("irad") or {}).get("accident_id")
    if not accident_id:
        raise HTTPException(400, "Push the first report to iRAD first; eDAR draws its data from iRAD.")
    form = form_i_draft(case, {**b["draft"], "_narrative": narrative(b["entries"])})
    result = _guard_irad(irad(request).submit_form_i, accident_id,
                         {"form_i": form, "submitted_by": case.get("constable_name"), "draft_from": "pehli-awaaz"})
    store(request).update_case(case_id, edar=result)
    store(request).audit(case_id, "edar_form_i", result)
    return {"edar": result}


@app.get("/api/vahan/{plate}")
def vahan(request: Request, plate: str) -> dict[str, Any]:
    return _guard_irad(irad(request).vahan_lookup, plate)


class HandoverRequest(BaseModel):
    io_name: str
    io_rank: str = ""
    note: str = ""


@app.post("/api/cases/{case_id}/handover")
def handover(request: Request, case_id: str, req: HandoverRequest) -> dict[str, Any]:
    _case_or_404(request, case_id)
    st = store(request)
    chain = st.verify_chain(case_id)
    state = {"io_name": req.io_name, "io_rank": req.io_rank, "note": req.note, "at": now_iso(),
             "chain_head": chain.get("head_hash"), "chain_ok": chain.get("ok")}
    st.add_entry(case_id, kind="handover", meta=state)
    case = st.update_case(case_id, handover=state, status="handed_over")
    st.audit(case_id, "handover", state)
    return {"case": case}


@app.get("/api/cases/{case_id}/handover.html", response_class=HTMLResponse)
def handover_page(request: Request, case_id: str) -> HTMLResponse:
    b = _case_bundle(request, case_id)
    chain = store(request).verify_chain(case_id)
    return HTMLResponse(handover_html(b["case"], b["entries"], b["draft"], chain))


@app.get("/api/cases/{case_id}/export.json")
def export_json(request: Request, case_id: str) -> JSONResponse:
    b = _case_bundle(request, case_id)
    b["irad_payload"] = irad_payload(b["case"], b["draft"])
    b["form_i_draft"] = form_i_draft(b["case"], {**b["draft"], "_narrative": narrative(b["entries"])})
    b["chain"] = store(request).verify_chain(case_id)
    b["audit"] = store(request).audit_log(case_id)
    body = json.dumps(b, ensure_ascii=False, indent=2, default=str)
    return JSONResponse(content=json.loads(body),
                        headers={"Content-Disposition": f'attachment; filename="{case_id}.json"'})
