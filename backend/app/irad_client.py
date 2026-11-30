"""Client for the iRAD/eDAR integration.

In this prototype it talks to the DUMMY API in app/mock_irad.py. The calls
mirror the integration points described in the product doc: create the
first report (unique accident ID), attach media metadata, add witness
leads, look up a vehicle (Vahan), send Form I through eDAR, and raise the
108 / control-room alert. Swapping in NIC's real endpoints should only need
a new base URL, auth and field names.
"""

from __future__ import annotations

from typing import Any

import httpx

from .config import get_settings


class IradError(RuntimeError):
    pass


class IradClient:
    def __init__(self, client: httpx.Client | None = None, base_url: str | None = None):
        self._client = client or httpx.Client(base_url=base_url or get_settings().irad_base_url, timeout=15)

    def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            resp = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise IradError(f"iRAD service unreachable: {exc.__class__.__name__}") from exc
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail")
            except ValueError:
                detail = resp.text
            raise IradError(f"iRAD API error {resp.status_code}: {detail}")
        return resp.json()

    def health(self) -> bool:
        try:
            return self._call("GET", "/health").get("status") == "ok"
        except IradError:
            return False

    def emergency_alert(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._call("POST", "/api/v1/alerts/emergency", json=payload)

    def create_first_report(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._call("POST", "/api/v1/accidents", json=payload)

    def get_accident(self, accident_id: str) -> dict[str, Any]:
        return self._call("GET", f"/api/v1/accidents/{accident_id}")

    def attach_media(self, accident_id: str, items: list[dict[str, Any]]) -> dict[str, Any]:
        return self._call("POST", f"/api/v1/accidents/{accident_id}/media", json={"items": items})

    def add_witness_leads(self, accident_id: str, leads: list[dict[str, Any]]) -> dict[str, Any]:
        return self._call("POST", f"/api/v1/accidents/{accident_id}/witness-leads", json={"leads": leads})

    def approve(self, accident_id: str, approver: str) -> dict[str, Any]:
        return self._call("POST", f"/api/v1/accidents/{accident_id}/approve", json={"approved_by": approver})

    def vahan_lookup(self, plate: str) -> dict[str, Any]:
        return self._call("GET", f"/api/v1/vahan/{plate.replace(' ', '')}")

    def submit_form_i(self, accident_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._call("POST", f"/api/v1/edar/{accident_id}/form-i", json=payload)
