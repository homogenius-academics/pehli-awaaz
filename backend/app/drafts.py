"""Build the IO's draft case file from the append-only scene log.

* merge the alarm and scene notes (applying confirmations and corrections)
* map them to iRAD first-report fields  (PROTOTYPE mapping; confirm with NIC)
* draft the First Accident Report, Form I (PROTOTYPE subset; IO completes it)
* render a printable handover page for the investigating officer
"""

from __future__ import annotations

import html
from datetime import datetime, timedelta
from typing import Any

from .config import get_settings
from .parser import FIELD_KEYS_LIST, FIELD_KEYS_SCALAR

FACT_KINDS = {"alarm", "scene"}
METHOD_LABELS = {"wispr_flow": "Wispr Flow dictation", "typed": "Typed", "demo_phrase": "Demo phrase"}

# (key, label, required for the iRAD first report in this prototype)
IRAD_FIELDS: list[tuple[str, str, bool]] = [
    ("accident_datetime", "Date and time of accident", True),
    ("latitude", "Latitude", True),
    ("longitude", "Longitude", True),
    ("location_text", "Place / landmark", True),
    ("police_station", "Police station", True),
    ("severity", "Accident severity", True),
    ("num_vehicles", "Number of vehicles", True),
    ("vehicle_types", "Vehicle types", True),
    ("injured", "Persons injured", True),
    ("deaths", "Persons killed", True),
    ("collision_type", "Collision type", True),
    ("spot_type", "Road feature at spot", True),
    ("light_condition", "Light condition", True),
    ("weather", "Weather", True),
    ("road_surface", "Road surface condition", True),
    ("traffic_control", "Traffic control at spot", False),
    ("median_present", "Divider / median present", False),
    ("registration_numbers", "Vehicle registration numbers", False),
    ("unconscious", "Persons unconscious at scene", False),
    ("hit_and_run", "Hit-and-run", False),
    ("alleged_violations", "Violations alleged (unverified)", False),
    ("hospitals", "Hospital(s) victims taken to", False),
    ("cctv_notes", "CCTV / evidence nearby", False),
    ("witness_count", "Independent witnesses recorded", False),
]
IRAD_LABELS = {k: label for k, label, _ in IRAD_FIELDS}


def _entry_corrections(entries: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """seq -> {'confirmed': bool, 'corrections': {...}, 'confirm_seq': int}"""
    out: dict[int, dict[str, Any]] = {}
    for e in entries:
        if e["kind"] == "confirm":
            target = e["meta"].get("target_seq")
            info = out.setdefault(target, {"confirmed": False, "corrections": {}, "confirm_seq": None})
            info["confirmed"] = True
            info["confirm_seq"] = e["seq"]
            info["corrections"].update(e["meta"].get("corrections") or {})
    return out


def effective_extracted(entry: dict[str, Any], corrections: dict[int, dict[str, Any]]) -> dict[str, Any]:
    data = dict(entry.get("extracted") or {})
    info = corrections.get(entry["seq"])
    if info:
        data.update(info["corrections"])
    return data


def build_draft(case: dict[str, Any], entries: list[dict[str, Any]]) -> dict[str, Any]:
    settings = get_settings()
    corrections = _entry_corrections(entries)
    fields: dict[str, dict[str, Any]] = {}

    def put(key: str, value: Any, entry: dict[str, Any] | None, status: str) -> None:
        fields[key] = {
            "value": value,
            "status": status,
            "source_seq": entry["seq"] if entry else None,
            "source_time": entry["created_at"] if entry else None,
        }

    lists: dict[str, list[Any]] = {k: [] for k in FIELD_KEYS_LIST}
    list_sources: dict[str, dict[str, Any]] = {}
    for e in entries:
        if e["kind"] not in FACT_KINDS:
            continue
        data = effective_extracted(e, corrections)
        status = "confirmed" if corrections.get(e["seq"], {}).get("confirmed") else "unconfirmed"
        for key in FIELD_KEYS_SCALAR:
            if data.get(key) not in (None, ""):
                put(key, data[key], e, status)
        for key in FIELD_KEYS_LIST:
            for item in data.get(key) or []:
                if key == "vehicles":
                    existing = next((v for v in lists["vehicles"] if v["type"] == item["type"]), None)
                    if existing:
                        existing["count"] = max(existing["count"], item["count"])
                        continue
                if key == "plates":
                    existing = next((p for p in lists["plates"] if p["plate"] == item["plate"]), None)
                    if existing:
                        existing["vehicle_type"] = existing["vehicle_type"] or item.get("vehicle_type")
                        continue
                if item not in lists[key]:
                    lists[key].append(dict(item) if isinstance(item, dict) else item)
                    prev = list_sources.get(key)
                    if not prev or status == "unconfirmed":
                        list_sources[key] = {"entry": e, "status": status}

    for key, values in lists.items():
        if values:
            src = list_sources.get(key, {})
            put(key, values, src.get("entry"), src.get("status", "unconfirmed"))

    # Case-level corrections (from the handover screen) win over everything.
    for e in entries:
        if e["kind"] == "correction":
            for key, value in (e["meta"].get("fields") or {}).items():
                put(key, value, e, "manual")

    created = datetime.fromisoformat(case["created_at"])
    put("accident_datetime", case["created_at"], None, "auto")
    if case.get("lat") is not None:
        put("latitude", round(case["lat"], 6), None, "auto")
    if case.get("lon") is not None:
        put("longitude", round(case["lon"], 6), None, "auto")
    if case.get("police_station") and "police_station" not in fields:
        put("police_station", case["police_station"], None, "auto")

    if "light_condition" not in fields:
        hour = created.hour
        guess = "Daylight" if 7 <= hour < 18 else ("Dawn/dusk" if hour in (5, 6, 18) else "Dark, street light on")
        put("light_condition", guess, None, "inferred")

    vehicles = (fields.get("vehicles") or {}).get("value") or []
    real_vehicles = [v for v in vehicles if v["type"] != "Pedestrian"]
    if real_vehicles:
        src = fields["vehicles"]
        fields["vehicle_types"] = {**src, "value": ", ".join(
            f"{v['type']} x{v['count']}" if v["count"] > 1 else v["type"] for v in real_vehicles)}
        fields["num_vehicles"] = {**src, "value": sum(v["count"] for v in real_vehicles)}
        if any(v["type"] == "Pedestrian" for v in vehicles) and "collision_type" not in fields:
            put("collision_type", "Hit pedestrian", src and {"seq": src["source_seq"],
                                                            "created_at": src["source_time"]}, "inferred")
    plates = (fields.get("plates") or {}).get("value") or []
    if plates:
        fields["registration_numbers"] = {**fields["plates"], "value": ", ".join(p["plate"] for p in plates)}
    if "deaths" not in fields and "injured" in fields:
        put("deaths", 0, None, "inferred")
    if "injured" in fields and "severity" not in fields:
        put("severity", "Simple injury" if fields["injured"]["value"] else "No injury", None, "inferred")

    witnesses = witness_leads(entries)
    put("witness_count", len(witnesses), None, "auto")

    required = [k for k, _, req in IRAD_FIELDS if req]
    filled = [k for k in required if fields.get(k, {}).get("value") not in (None, "", [])]
    missing = [k for k in required if k not in filled]

    deadline = created + timedelta(hours=settings.far_deadline_hours)
    return {
        "fields": fields,
        "witnesses": witnesses,
        "photos": [p for p in entries if p["kind"] == "photo"],
        "completeness": round(100 * len(filled) / len(required)),
        "missing_required": [{"key": k, "label": IRAD_LABELS[k]} for k in missing],
        "unconfirmed_notes": [e["seq"] for e in entries
                              if e["kind"] in FACT_KINDS and not corrections.get(e["seq"], {}).get("confirmed")],
        "far_deadline": deadline.isoformat(timespec="seconds"),
    }


def witness_leads(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    leads = []
    for e in entries:
        if e["kind"] != "witness":
            continue
        m = e["meta"]
        leads.append({
            "seq": e["seq"],
            "recorded_at": e["created_at"],
            "name": m.get("name") or "Not given",
            "phone": m.get("phone") or "",
            "language": m.get("language") or e.get("lang"),
            "consent": bool(m.get("consent")),
            "consent_reply": m.get("consent_reply"),
            "consent_audio_sha256": m.get("consent_audio_sha256"),
            "input_method": m.get("input_method"),
            "statement": e.get("transcript") or "",
            "translation": m.get("translation"),
            "alleged_violations": (e.get("extracted") or {}).get("alleged_violations") or [],
            "audio_sha256": e.get("media_sha256"),
            "entry_hash": e["entry_hash"],
        })
    return leads


def irad_rows(draft: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for key, label, required in IRAD_FIELDS:
        f = draft["fields"].get(key)
        value = f["value"] if f else None
        if isinstance(value, list):
            value = "; ".join(str(v) for v in value)
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        rows.append({
            "key": key, "label": label, "required": required,
            "value": value, "status": f["status"] if f else "missing",
            "source_seq": f["source_seq"] if f else None,
        })
    return rows


def irad_payload(case: dict[str, Any], draft: dict[str, Any]) -> dict[str, Any]:
    """Payload for the (dummy) iRAD 'create first report' API."""
    data = {row["key"]: row["value"] for row in irad_rows(draft)}
    return {
        "source_system": "pehli-awaaz",
        "capture_mode": "field_voice_capture",
        "draft": True,
        "external_ref": case["id"],
        "reporting_officer": {"name": case.get("constable_name"), "id": case.get("constable_id")},
        "first_report": data,
        "field_status": {k: v["status"] for k, v in draft["fields"].items()},
    }


def form_i_draft(case: dict[str, Any], draft: dict[str, Any]) -> list[dict[str, str]]:
    f = {k: (v["value"] if v else None) for k, v in draft["fields"].items()}

    def val(key: str, default: str = "To be filled by IO") -> str:
        v = f.get(key)
        if v in (None, "", []):
            return default
        if isinstance(v, bool):
            return "Yes" if v else "No"
        if isinstance(v, list):
            return "; ".join(str(x) for x in v)
        return str(v)

    narrative = " ".join(e for e in draft.get("_narrative", []) if e) or "See scene log."
    witnesses = "; ".join(f"{w['name']} ({w['phone'] or 'no phone'}, {w['language']})"
                          for w in draft["witnesses"]) or "None recorded at scene"
    return [
        {"item": "1. Police station / reporting officer",
         "value": f"{case.get('police_station') or 'To be filled'} / {case.get('constable_name')} ({case.get('constable_id')})"},
        {"item": "2. Date and time of accident", "value": val("accident_datetime")},
        {"item": "3. Place of accident", "value": f"{val('location_text')} (GPS {val('latitude')}, {val('longitude')})"},
        {"item": "4. Vehicles involved", "value": f"{val('vehicle_types')}; registration: {val('registration_numbers', 'not recorded')}"},
        {"item": "5. Persons injured / killed", "value": f"Injured {val('injured', 'unknown')}, killed {val('deaths', 'unknown')}, unconscious at scene {val('unconscious', '0')}"},
        {"item": "6. Hospital(s)", "value": val("hospitals", "Not recorded")},
        {"item": "7. Hit-and-run", "value": val("hit_and_run", "No information")},
        {"item": "8. Brief description (from scene log)", "value": narrative},
        {"item": "9. Witnesses (leads for the IO)", "value": witnesses},
        {"item": "10. FIR number / driver, owner and insurance details", "value": "To be filled by IO (Vahan/Sarathi import in iRAD)"},
        {"item": "11. iRAD accident ID", "value": (case.get("irad") or {}).get("accident_id") or "Not yet pushed"},
        {"item": "12. Intimation to Claims Tribunal due by", "value": draft["far_deadline"]},
    ]


def narrative(entries: list[dict[str, Any]]) -> list[str]:
    return [e["transcript"] for e in entries if e["kind"] in FACT_KINDS and e.get("transcript")]


# ---------------------------------------------------------------------------
# Printable handover page
# ---------------------------------------------------------------------------

def handover_html(case: dict[str, Any], entries: list[dict[str, Any]], draft: dict[str, Any],
                  chain: dict[str, Any]) -> str:
    esc = html.escape
    draft = {**draft, "_narrative": narrative(entries)}
    rows = "".join(
        f"<tr><td>{esc(r['label'])}{' *' if r['required'] else ''}</td><td>{esc(str(r['value'] if r['value'] is not None else '—'))}</td>"
        f"<td class='{esc(r['status'])}'>{esc(r['status'])}</td><td>{r['source_seq'] or ''}</td></tr>"
        for r in irad_rows(draft)
    )
    form_rows = "".join(f"<tr><td>{esc(i['item'])}</td><td>{esc(i['value'])}</td></tr>" for i in form_i_draft(case, draft))
    wit = "".join(
        f"<tr><td>{w['seq']}</td><td>{esc(w['name'])}<br><small>{esc(w['phone'])}</small></td><td>{esc(str(w['language']))}</td>"
        f"<td>{'Yes' if w['consent'] else 'No'}{'<br><small>said: ' + esc(w['consent_reply']) + '</small>' if w.get('consent_reply') else ''}</td><td>{esc(w['statement'])}"
        f"{'<br><em>' + esc(w['translation']) + '</em>' if w.get('translation') else ''}</td>"
        f"<td><code>{esc((w['audio_sha256'] or '')[:12])}</code></td></tr>"
        for w in draft["witnesses"]
    ) or "<tr><td colspan='6'>No witnesses recorded</td></tr>"
    log = "".join(
        f"<tr><td>{e['seq']}</td><td>{esc(e['created_at'][11:19])}</td><td>{esc(e['kind'])}</td>"
        f"<td>{esc(e.get('transcript') or (e['meta'].get('caption') or e['meta'].get('spoken_reply') or ''))}</td>"
        f"<td>{esc(METHOD_LABELS.get(e['meta'].get('input_method'), ''))}</td><td><code>{e['entry_hash'][:12]}</code></td></tr>"
        for e in entries
    )
    irad = case.get("irad") or {}
    edar = case.get("edar") or {}
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Pehli Awaaz handover {esc(case['id'])}</title>
<style>
body{{font-family:'Noto Sans','Noto Sans Devanagari',system-ui,sans-serif;margin:24px;color:#1b1b1b;font-size:14px}}
h1{{font-size:20px;margin:0}} h2{{font-size:16px;margin-top:28px;border-bottom:2px solid #c62828;padding-bottom:4px}}
table{{border-collapse:collapse;width:100%}} td,th{{border:1px solid #ccc;padding:6px;vertical-align:top;text-align:left}}
th{{background:#f4f4f4}} .confirmed{{color:#1b5e20}} .unconfirmed{{color:#e65100}} .manual{{color:#0d47a1}}
.missing{{color:#b71c1c}} .inferred,.auto{{color:#555}} .banner{{background:#fff3e0;border:1px solid #ffb74d;padding:8px;margin:12px 0}}
code{{font-size:12px}} @media print{{.noprint{{display:none}}}}
</style></head><body>
<h1>Pehli Awaaz — IO handover pack</h1>
<p><i>Haadse ke baad, har pal keemti</i></p>
<p>Case <b>{esc(case['id'])}</b> · opened {esc(case['created_at'])} · by {esc(str(case.get('constable_name')))} ({esc(str(case.get('constable_id')))}), {esc(str(case.get('police_station')))}</p>
<div class="banner"><b>DRAFT — prototype.</b> Every value below comes from speech at the scene and must be checked by the investigating officer.
Field list and Form I items are a prototype subset, to be confirmed with NIC and the notified forms. Integration calls in this build go to a DUMMY iRAD/eDAR API.</div>
<p>iRAD accident ID: <b>{esc(str(irad.get('accident_id') or 'not pushed'))}</b> ({esc(str(irad.get('status') or ''))}) ·
eDAR Form I: <b>{esc(str(edar.get('ack_no') or 'not sent'))}</b> · Form I due by <b>{esc(draft['far_deadline'])}</b> ·
iRAD first-report completeness <b>{draft['completeness']}%</b></p>
<p>Evidence chain: <b>{'intact' if chain.get('ok') else 'BROKEN at entry ' + str(chain.get('broken_at_seq'))}</b> ({chain.get('checked')} entries checked; head <code>{esc(str(chain.get('head_hash', ''))[:16])}</code>)</p>
<h2>Draft Form I — First Accident Report (subset)</h2><table>{form_rows}</table>
<h2>Draft iRAD first-report fields</h2>
<table><tr><th>Field (* required)</th><th>Value</th><th>Status</th><th>From entry</th></tr>{rows}</table>
<h2>Witness leads</h2><table><tr><th>#</th><th>Name / phone</th><th>Language</th><th>Consent</th><th>Statement</th><th>Audio hash</th></tr>{wit}</table>
<h2>Scene log (append-only, hash-chained)</h2>
<table><tr><th>#</th><th>Time</th><th>Kind</th><th>What was said</th><th>Captured via</th><th>Entry hash</th></tr>{log}</table>
<p class="noprint"><button onclick="window.print()">Print / save as PDF</button></p>
</body></html>"""
