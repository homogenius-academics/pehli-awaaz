"""UI flow test with Streamlit's AppTest. Needs the backend running at BACKEND_URL.

Text is entered the way Wispr Flow delivers it: into the focused text box, then
the form's button is pressed. Replies and consent are dictated too.
"""

import os

import pytest
import requests
from streamlit.testing.v1 import AppTest

BACKEND = os.getenv("BACKEND_URL", "http://localhost:8000")
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def backend_up() -> bool:
    try:
        return requests.get(f"{BACKEND}/health", timeout=2).ok
    except requests.RequestException:
        return False


pytestmark = pytest.mark.skipif(not backend_up(), reason="backend not running")


def button(at, label_start):
    for b in at.button:
        if b.label.startswith(label_start):
            return b
    raise AssertionError(f"button {label_start!r} not found in {[b.label for b in at.button]}")


def reply_box(at):
    boxes = [t for t in at.text_input if (t.key or "").startswith("reply_")]
    assert boxes, "no read-back reply box on screen"
    return boxes[0]


def md(at, text):
    return any(text in m.value for m in at.markdown)


def test_constable_flow_with_wispr_dictation():
    os.chdir(HERE)
    at = AppTest.from_file("app.py", default_timeout=30).run()
    assert not at.exception
    assert md(at, "First at a crash")
    assert md(at, "Voice: Wispr Flow")

    button(at, "🚨 New accident").click().run()
    # Empty submit is caught, not sent
    button(at, "🚨 Raise alarm").click().run()
    assert any("Nothing dictated yet" in w.value for w in at.warning)

    at.text_area(key="alarm_text").input(
        "Accident, Madhav Nagar chauraha. Truck aur scooter, 2 ghayal, 1 behosh.").run()
    button(at, "🚨 Raise alarm").click().run()
    assert not at.exception, at.exception
    assert any("108 alerted" in s.value for s in at.success)
    assert md(at, "Read-back · entry #1")

    # Confirm the alarm by voice
    reply_box(at).input("Haan ji, sahi hai.").run()
    button(at, "🗣️ Send my answer").click().run()
    assert any("confirmed by voice" in s.value for s in at.success)

    # Scene note, then correct the plate by voice
    at.text_area(key="scene_text").input(
        "Truck MP-07-HB-4521 stopped beyond the signal. The road is wet and there are no street lights. "
        "Head-on collision. Weather is clear.").run()
    button(at, "➕ Log this note").click().run()
    assert md(at, "Read-back · entry #") and md(at, "MP 07 HB 4521")
    reply_box(at).input("Nahi, number MP 07 HB 4512 hai.").run()
    button(at, "🗣️ Send my answer").click().run()
    assert any("corrected by voice" in s.value for s in at.success)
    assert md(at, "MP 07 HB 4512") or md(at, "corrected: plates")

    # Witness: consent by voice, then statement
    at.radio(key="step").set_value("🧍 Witnesses").run()
    at.text_input(key="consent_0_text").input("Haan, theek hai.").run()
    button(at, "Check consent").click().run()
    assert any("Consent given by voice" in s.value for s in at.success)
    at.text_area(key="witness_text").input("Truck laal batti tod ke aaya aur scooter wale ko maara.").run()
    at.text_input(key="w_name_0").input("Raju").run()
    button(at, "💾 Save witness").click().run()
    assert not at.exception, at.exception
    assert md(at, "Witness leads (1)")

    # Handover through the dummy iRAD and eDAR APIs
    at.radio(key="step").set_value("📤 Handover").run()
    assert not at.exception, at.exception
    button(at, "📤 Push first report").click().run()
    assert md(at, "IRAD-")
    button(at, "⚖️ Send Form I").click().run()
    assert md(at, "eDAR Form I sent")
    button(at, "🔐 Verify").click().run()
    assert any("Intact" in s.value for s in at.success)
