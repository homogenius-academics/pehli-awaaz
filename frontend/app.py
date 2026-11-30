"""Pehli Awaaz — mobile-responsive Streamlit app for the constable at a crash scene.

Voice input: Wispr Flow on the phone. Every voice step is a text box; when it is
focused, the Flow Bubble appears, and what the constable or witness says is typed
in as clean text (Hinglish, Hindi, English and 100+ more languages).

Screens: Home -> Raise alarm -> Case (Scene log · Witnesses · Handover)
Run:     streamlit run app.py --server.port 3000
"""

from __future__ import annotations

import os
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

import api_client as api
from ui import card, chip, countdown_text, inject_css, speak_button

try:  # optional: browser GPS (needs https or localhost)
    from streamlit_js_eval import get_geolocation
except Exception:  # pragma: no cover
    get_geolocation = None

TZ = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
DEFAULT_LAT = float(os.getenv("DEFAULT_LAT", "26.2183"))
DEFAULT_LON = float(os.getenv("DEFAULT_LON", "78.1828"))

st.set_page_config(page_title="Pehli Awaaz", page_icon="🚨", layout="centered",
                   initial_sidebar_state="collapsed")
inject_css()

LANG_OPTIONS = {
    "hinglish": ("Hinglish (roman Hindi)", "hi-IN"), "hi": ("Hindi / हिंदी", "hi-IN"), "en": ("English", "en-IN"), "bho": ("Bhojpuri / भोजपुरी", "hi-IN"),
    "mr": ("Marathi / मराठी", "mr-IN"), "bn": ("Bengali / বাংলা", "bn-IN"), "ta": ("Tamil / தமிழ்", "ta-IN"),
    "te": ("Telugu / తెలుగు", "te-IN"), "kn": ("Kannada / ಕನ್ನಡ", "kn-IN"), "gu": ("Gujarati / ગુજરાતી", "gu-IN"),
    "pa": ("Punjabi / ਪੰਜਾਬੀ", "pa-IN"), "ur": ("Urdu / اردو", "ur-IN"), "ml": ("Malayalam / മലയാളം", "ml-IN"),
    "or": ("Odia / ଓଡ଼ିଆ", "or-IN"),
}

CONSENT_SCRIPTS = {
    "hinglish": "Namaste, main traffic police se hoon. Aapne jo dekha, kya main use record kar sakta hoon? Yeh sirf jaanch adhikari ko diya jayega. Naam aur number dena aapki marzi hai. Theek hai to 'haan' boliye.",
    "hi": "नमस्ते, मैं ट्रैफिक पुलिस से हूँ। आपने जो देखा, क्या मैं उसे रिकॉर्ड कर सकता हूँ? यह सिर्फ जांच अधिकारी को दिया जाएगा। नाम और नंबर देना आपकी मर्ज़ी है। अगर ठीक है तो 'हाँ' बोलिए।",
    "bho": "प्रणाम, हम ट्रैफिक पुलिस से बानी। रउआ जवन देखनी, का हम ओकरा के रिकॉर्ड कर सकीले? ई खाली जांच अधिकारी के दिहल जाई। ठीक बा त 'हाँ' कहीं।",
    "en": "Hello, I am from the traffic police. May I record what you saw? It goes only to the investigating officer. Giving your name and number is your choice. If that's fine, please say 'yes'.",
    "mr": "नमस्कार, मी वाहतूक पोलीस आहे. तुम्ही जे पाहिलं ते मी रेकॉर्ड करू शकतो का? हे फक्त तपास अधिकाऱ्यांना दिलं जाईल. चालत असल्यास 'हो' म्हणा.",
    "bn": "নমস্কার, আমি ট্রাফিক পুলিশ থেকে। আপনি যা দেখেছেন তা কি রেকর্ড করতে পারি? এটা শুধু তদন্তকারী অফিসারকে দেওয়া হবে। রাজি থাকলে 'হ্যাঁ' বলুন।",
    "ta": "வணக்கம், நான் போக்குவரத்து காவல்துறையைச் சேர்ந்தவன். நீங்கள் பார்த்ததை பதிவு செய்யலாமா? இது விசாரணை அதிகாரிக்கு மட்டுமே கொடுக்கப்படும். சரி என்றால் 'ஆம்' என்று சொல்லுங்கள்.",
    "te": "నమస్కారం, నేను ట్రాఫిక్ పోలీస్ నుండి. మీరు చూసినది రికార్డ్ చేయవచ్చా? ఇది దర్యాప్తు అధికారికి మాత్రమే ఇవ్వబడుతుంది. సరే అయితే 'అవును' అని చెప్పండి.",
    "kn": "ನಮಸ್ಕಾರ, ನಾನು ಸಂಚಾರ ಪೊಲೀಸ್. ನೀವು ನೋಡಿದ್ದನ್ನು ರೆಕಾರ್ಡ್ ಮಾಡಬಹುದೇ? ಇದನ್ನು ತನಿಖಾ ಅಧಿಕಾರಿಗೆ ಮಾತ್ರ ನೀಡಲಾಗುತ್ತದೆ. ಸರಿ ಎಂದರೆ 'ಹೌದು' ಎನ್ನಿ.",
    "gu": "નમસ્તે, હું ટ્રાફિક પોલીસમાંથી છું. તમે જે જોયું તે રેકોર્ડ કરી શકું? આ ફક્ત તપાસ અધિકારીને અપાશે. ઠીક હોય તો 'હા' કહો.",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ, ਮੈਂ ਟ੍ਰੈਫਿਕ ਪੁਲਿਸ ਤੋਂ ਹਾਂ। ਕੀ ਮੈਂ ਤੁਹਾਡੀ ਗੱਲ ਰਿਕਾਰਡ ਕਰ ਸਕਦਾ ਹਾਂ? ਇਹ ਸਿਰਫ਼ ਜਾਂਚ ਅਧਿਕਾਰੀ ਨੂੰ ਦਿੱਤੀ ਜਾਵੇਗੀ। ਠੀਕ ਹੈ ਤਾਂ 'ਹਾਂ' ਕਹੋ।",
}

ALARM_SAMPLES = [
    "Accident, Madhav Nagar chauraha. Truck aur scooter. Do ghayal, ek behosh.",
    "हादसा, गांधी नगर चौराहा। ट्रक और बाइक की आमने-सामने टक्कर। दो घायल, एक की मौत।",
    "Accident at Station Road flyover. Car hit a pedestrian, one injured.",
]
SCENE_SAMPLES = [
    "Truck MP 07 HB 4521, laal rang, signal ke aage ruka. Scooter divider ke paas. Road geela hai, light nahi hai.",
    "Scooter MP zero seven C D one two three four. Aamne saamne takkar. Ghayal ko JA Hospital bheja.",
    "Saamne chai ki dukaan pe CCTV camera hai. Mausam saaf.",
]
WITNESS_SAMPLES = [
    "Truck laal batti tod ke aaya aur scooter wale ko maara. Truck bahut tez tha.",
    "Main auto chala raha tha, truck wala galat side se aaya. Mera number driver ko de dijiye.",
]

FIELD_CHOICES = {
    "road_surface": ["Dry", "Wet", "Pothole", "Mud/loose material", "Under construction"],
    "light_condition": ["Daylight", "Dawn/dusk", "Dark, street light on", "Dark, no street light"],
    "weather": ["Clear", "Rain", "Fog/mist"],
    "spot_type": ["Four-arm junction", "T-junction", "Roundabout", "Bridge/flyover", "Curve", "Straight road"],
    "collision_type": ["Head-on", "Rear-end", "Side impact", "Hit pedestrian", "Overturned", "Hit fixed object"],
    "severity": ["Fatal", "Grievous injury", "Simple injury", "No injury"],
}
VEHICLE_TYPES = ["Truck", "Bus", "Car", "Two-wheeler", "Auto-rickshaw", "Tractor", "Pickup/LCV", "Bicycle",
                 "Pedestrian"]
STATUS_TONE = {"confirmed": "green", "manual": "blue", "unconfirmed": "amber", "auto": "", "inferred": "",
               "missing": "red"}


# ---------------------------------------------------------------------------
# State helpers
# ---------------------------------------------------------------------------

def init_state() -> None:
    ss = st.session_state
    ss.setdefault("screen", "home")
    ss.setdefault("case_id", None)
    ss.setdefault("step", "🎙️ Scene")
    ss.setdefault("profile", {"name": os.getenv("DEMO_OFFICER_NAME", "HC Brijesh Kumar"),
                              "badge": os.getenv("DEMO_OFFICER_ID", "GWL-T-1142"),
                              "station": os.getenv("DEMO_POLICE_STATION", "Madhav Nagar Traffic PS")})
    ss.setdefault("lang", "hinglish")
    ss.setdefault("voice_n", {})
    ss.setdefault("flash", [])
    ss.setdefault("last_note", {})
    ss.setdefault("vahan", {})


def flash(message: str, kind: str = "success") -> None:
    st.session_state.flash.append((kind, message))


def show_flash() -> None:
    for kind, message in st.session_state.flash:
        getattr(st, kind if kind in ("success", "info", "warning", "error") else "info")(message)
    st.session_state.flash = []


def go(screen: str, case_id: str | None = None, step: str | None = None) -> None:
    st.session_state.screen = screen
    if case_id is not None:
        st.session_state.case_id = case_id
    if step:
        st.session_state.step = step


def _fill(key: str, value: str) -> None:
    st.session_state[key] = value


WISPR_STEPS = ("Tap the text box → tap the **Wispr Flow bubble** → speak → tap the bubble again to stop. "
               "Check the words, then press the red button.")


def wispr_hint(extra: str = "") -> None:
    card(f"🎙️ <b>Speak with Wispr Flow</b><br><span class='ss-muted'>{WISPR_STEPS.replace('**', '')}"
         f"{' ' + extra if extra else ''}</span>", "info")


def reset_dictation(key: str) -> None:
    """Clear a dictation box on the next run (widgets can't be changed after they render)."""
    st.session_state[f"{key}_reset"] = True


def prepare_dictation(key: str) -> str:
    """Call before the form that holds the box. Returns the session-state key of the text."""
    ss = st.session_state
    tkey = f"{key}_text"
    if ss.pop(f"{key}_reset", False):
        ss[tkey] = ""
        ss.voice_n[key] = ss.voice_n.get(key, 0) + 1
    ss.setdefault(tkey, "")
    return tkey


def demo_phrases(key: str, samples: list[str]) -> None:
    """For demos without a microphone: fill the box with a typical dictation."""
    with st.expander("No mic? Tap a demo phrase"):
        for i, sample in enumerate(samples):
            st.button(sample, key=f"{key}_sample_{i}", on_click=_fill, args=(f"{key}_text", sample),
                      use_container_width=True)


def dictation_box(key: str, label: str, placeholder: str, height: int = 120) -> None:
    """A plain text area: Wispr Flow's bubble appears when it is focused and types into it.

    It sits inside a st.form, so the text is sent when the form's button is pressed,
    even if Wispr Flow just typed it and the box never lost focus.
    """
    st.text_area(label, key=f"{key}_text", height=height, placeholder=placeholder)


def optional_audio(key: str) -> bytes | None:
    """Optional raw clip kept as evidence (not needed for Wispr Flow)."""
    n = st.session_state.voice_n.get(key, 0)
    with st.expander("🎧 Optional: also keep an audio clip as evidence"):
        st.caption("Not needed for Wispr Flow. The browser allows recording only on https:// or localhost "
                   "(on the emulator, use adb reverse — see README).")
        clip = st.audio_input("Record clip", key=f"{key}_audio_{n}", label_visibility="collapsed")
    return clip.getvalue() if clip is not None else None


def input_method(text: str, samples: list[str]) -> str:
    return "demo_phrase" if text.strip() in [s.strip() for s in samples] else "wispr_flow"


def now() -> datetime:
    return datetime.now(TZ)


def fmt_time(iso: str | None) -> str:
    if not iso:
        return "—"
    return datetime.fromisoformat(iso).astimezone(TZ).strftime("%d %b, %H:%M")


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def extracted_chips(ex: dict) -> str:
    chips = []
    if ex.get("location_text"):
        chips.append(chip("📍 " + ex["location_text"], "blue"))
    for v in ex.get("vehicles") or []:
        chips.append(chip(("🚚 " if v["type"] == "Truck" else "🚗 ") + (f"{v['count']}× " if v["count"] > 1 else "")
                          + v["type"]))
    for p in ex.get("plates") or []:
        chips.append(chip("🔢 " + p["plate"] + (f" ({p['vehicle_type']})" if p.get("vehicle_type") else ""), "blue"))
    if ex.get("injured") is not None:
        chips.append(chip(f"🩹 Injured {ex['injured']}", "red"))
    if ex.get("unconscious"):
        chips.append(chip(f"⚠️ Unconscious {ex['unconscious']}", "red"))
    if ex.get("deaths"):
        chips.append(chip(f"✝ Dead {ex['deaths']}", "red"))
    if ex.get("severity"):
        chips.append(chip("Severity: " + ex["severity"], "red"))
    for key, icon in [("road_surface", "🛣️"), ("light_condition", "💡"), ("weather", "🌦️"), ("spot_type", "✳️"),
                      ("traffic_control", "🚦"), ("collision_type", "💥")]:
        if ex.get(key):
            chips.append(chip(f"{icon} {ex[key]}"))
    if ex.get("median_present"):
        chips.append(chip("Divider present"))
    for v in ex.get("alleged_violations") or []:
        chips.append(chip("Alleged: " + v, "amber"))
    if ex.get("hit_and_run"):
        chips.append(chip("🏃 Hit-and-run", "red"))
    for h in ex.get("hospitals") or []:
        chips.append(chip("🏥 " + h, "green"))
    for c in ex.get("cctv_notes") or []:
        chips.append(chip("📹 " + c))
    return "".join(chips) or '<span class="ss-muted">Nothing recognised yet — say it again or correct below.</span>'


def top_bar(case: dict | None = None, draft: dict | None = None) -> None:
    p = st.session_state.profile
    if case:
        text, tone = countdown_text(draft["far_deadline"], now())
        irad = (case.get("irad") or {}).get("accident_id")
        chips = chip(text, tone) + (chip(irad, "green") if irad else chip("Not in iRAD yet"))
        st.markdown(f'<div class="ss-top case"><b>🚨 {case["id"]}</b><br><small>{p["name"]} · {p["badge"]}</small>'
                    f'<div>{chips}</div></div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="ss-top"><div><b>🚨 Pehli Awaaz</b><br><small>Haadse ke baad, har pal keemti · prototype</small>'
                    f'</div><div style="text-align:right"><small>{p["name"]}<br>{p["badge"]}</small></div></div>',
                    unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Screens
# ---------------------------------------------------------------------------

def screen_home() -> None:
    top_bar()
    show_flash()
    try:
        cfg = api.config()
        st.markdown(chip("Backend ✓", "green")
                    + chip("iRAD (dummy) ✓" if cfg["irad_reachable"] else "iRAD (dummy) ✗",
                           "green" if cfg["irad_reachable"] else "red")
                    + chip("🎙️ Voice: Wispr Flow", "blue"), unsafe_allow_html=True)
    except api.ApiError as exc:
        st.error(f"Backend not reachable. Start it with docker compose. ({exc})")

    st.markdown("### First at a crash?")
    st.caption("Raise the alarm in one sentence. Then talk while you work — the app builds the IO's case file.")
    if st.button("🚨 New accident", type="primary", use_container_width=True):
        go("alarm")
        st.rerun()

    with st.expander("🎙️ How to speak into this app (Wispr Flow)"):
        st.markdown(
            "1. Install **Wispr Flow** from Google Play (Android 13+), sign in and allow *microphone*, "
            "*display over other apps* and *accessibility*.\n"
            "2. In Wispr Flow → Languages, choose **Hinglish** (roman Hindi + English) or **Hindi**. "
            "For witnesses who speak another language, choose **Auto-detect** or their language.\n"
            "3. In this app, **tap any text box**. The keyboard opens and the **Flow bubble** appears.\n"
            "4. **Tap the bubble, speak, tap again to stop.** Wispr types clean text into the box.\n"
            "5. Press the red button under the box. The app reads back what it understood — "
            "answer by voice the same way: *“Haan”* or *“Nahi, number MP 07 HB 4512 hai”*."
        )

    with st.expander("👮 Duty officer"):
        p = st.session_state.profile
        p["name"] = st.text_input("Name", p["name"])
        p["badge"] = st.text_input("Badge / ID", p["badge"])
        p["station"] = st.text_input("Police station", p["station"])
        st.session_state.lang = st.selectbox(
            "I dictate in", list(LANG_OPTIONS), format_func=lambda c: LANG_OPTIONS[c][0],
            index=list(LANG_OPTIONS).index(st.session_state.lang),
            help="Match this to the language selected in Wispr Flow. Read-back is in Hindi for Hindi/Hinglish.")

    st.markdown("### Recent cases")
    try:
        cases = api.list_cases()
    except api.ApiError:
        cases = []
    if not cases:
        st.caption("No cases yet. Tap **New accident** to start a demo.")
    for c in cases[:12]:
        status = "Handed over" if c["status"] == "handed_over" else "Open"
        irad = (c.get("irad") or {}).get("accident_id")
        due, tone = countdown_text(c["far_deadline"], now())
        card(f"<b>{c['location_text'] or 'Location not captured'}</b><br>"
             f"<span class='ss-muted'>{c['id']} · {fmt_time(c['created_at'])}</span><br>"
             + chip(status, "green" if status == "Handed over" else "amber")
             + chip(f"{c['completeness']}% complete") + chip(f"{c['witness_count']} witness(es)")
             + (chip(irad, "green") if irad else chip("Not in iRAD")) + (chip(due, tone) if status == "Open" else ""))
        if st.button("Open", key=f"open_{c['id']}", use_container_width=True):
            go("case", c["id"], "🎙️ Scene")
            st.rerun()


def location_picker() -> None:
    """Latitude/longitude kept in session state (keys alarm_lat / alarm_lon)."""
    ss = st.session_state
    ss.setdefault("alarm_lat", DEFAULT_LAT)
    ss.setdefault("alarm_lon", DEFAULT_LON)
    with st.expander("📍 Location", expanded=False):
        use_gps = get_geolocation is not None and st.toggle(
            "Use phone GPS", value=False,
            help="Works on https:// or localhost. On the emulator, open the app via adb reverse and set a "
                 "location in Extended controls → Location.")
        if use_gps:
            loc = get_geolocation()
            if loc and loc.get("coords"):
                ss["alarm_lat"], ss["alarm_lon"] = loc["coords"]["latitude"], loc["coords"]["longitude"]
                st.success(f"GPS fix: {ss['alarm_lat']:.5f}, {ss['alarm_lon']:.5f}")
            else:
                st.caption("Waiting for the browser's location permission…")
        st.number_input("Latitude", format="%.6f", key="alarm_lat")
        st.number_input("Longitude", format="%.6f", key="alarm_lon")


def _raise_alarm() -> None:
    """Form callback: runs before the next script run, so the app goes straight to the case screen."""
    ss = st.session_state
    text = ss.get("alarm_text", "")
    if not text.strip():
        ss["alarm_problem"] = ("warning", "Nothing dictated yet. Tap the box, tap the Wispr Flow bubble and speak.")
        return
    clip = ss.get(f"alarm_audio_{ss.voice_n.get('alarm', 0)}")
    try:
        res = api.create_case(text, ss.lang, ss.get("alarm_lat"), ss.get("alarm_lon"), ss.profile,
                              input_method(text, ALARM_SAMPLES), clip.getvalue() if clip is not None else None)
    except api.ApiError as exc:
        ss["alarm_problem"] = ("error", str(exc))
        return
    case_id = res["case"]["id"]
    em = res["emergency"]
    if em.get("status") == "dispatched":
        flash(f"108 alerted (dummy): ticket {em['ticket']}, {em['ambulance']}, ETA ~{em['eta_minutes']} min. "
              "Control room notified.", "success")
    else:
        flash(f"Case opened, but the alert failed: {em.get('error')}. Call 108 directly.", "error")
    ss.last_note[case_id] = {"seq": res["entry"]["seq"], "readback": res["readback"],
                             "extracted": res["entry"]["extracted"]}
    reset_dictation("alarm")
    go("case", case_id, "🎙️ Scene")


def screen_alarm() -> None:
    top_bar()
    show_flash()
    if st.button("← Back"):
        go("home")
        st.rerun()
    st.markdown('<div class="ss-step">Step 1 of 4</div>', unsafe_allow_html=True)
    st.markdown("## Raise the alarm")
    st.caption("One sentence: **where**, **which vehicles**, **how many hurt**. "
               "The location goes to 108 and the control room.")
    wispr_hint()
    prepare_dictation("alarm")
    demo_phrases("alarm", ALARM_SAMPLES)
    location_picker()
    with st.form("alarm_form", border=False):
        dictation_box("alarm", "🎙️ Kahan? Kaun si gaadiyan? Kitne ghayal?",
                      "e.g. Accident, Madhav Nagar chauraha. Truck aur scooter. Do ghayal, ek behosh.")
        optional_audio("alarm")
        st.form_submit_button("🚨 Raise alarm & open case", type="primary", use_container_width=True,
                              on_click=_raise_alarm)
    problem = st.session_state.pop("alarm_problem", None)
    if problem:
        getattr(st, problem[0])(problem[1])


def readback_panel(case_id: str, entries_by_seq: dict[int, dict], confirmed: set[int]) -> None:
    note = st.session_state.last_note.get(case_id)
    if not note:
        return
    seq = note["seq"]
    if seq in confirmed:
        return
    lang_tts = LANG_OPTIONS.get(st.session_state.lang, ("", "hi-IN"))[1]
    card(f"<b>Read-back · entry #{seq}</b><br>{extracted_chips(note['extracted'])}"
         f"<p style='margin:.6rem 0 0 0'>{note['readback']}</p>", "info")
    speak_button(note["readback"], lang_tts)

    rkey = prepare_dictation(f"reply_{seq}")
    with st.form(f"reply_form_{seq}", border=False):
        st.text_input("🎙️ Answer by voice: “Haan” — or “Nahi, …” with the right detail", key=rkey,
                      placeholder="Haan  ·  Nahi, number MP 07 HB 4512 hai")
        sent = st.form_submit_button("🗣️ Send my answer", type="primary", use_container_width=True)
    if sent:
        answer = st.session_state[rkey]
        if not answer.strip():
            st.warning("Dictate “Haan” or “Nahi, …” into the box first.")
        else:
            try:
                res = api.reply(case_id, seq, answer)
            except api.ApiError as exc:
                st.error(str(exc))
                return
            action = res["action"]
            if action == "confirmed":
                flash(f"Entry #{seq} confirmed by voice (“{answer.strip()}”).")
                reset_dictation(f"reply_{seq}")
                st.rerun()
            elif action == "corrected":
                changed = ", ".join(res["corrections"])
                flash(f"Entry #{seq} corrected by voice ({changed}) and confirmed. {res['readback']}")
                reset_dictation(f"reply_{seq}")
                st.rerun()
            elif action == "needs_correction":
                st.info(res["message"])
                st.session_state[f"fixing_{seq}"] = True
            else:
                st.warning(res["message"])

    c1, c2 = st.columns(2)
    if c1.button("✅ Haan (tap)", key=f"ok_{seq}", use_container_width=True):
        api.confirm(case_id, seq)
        flash(f"Entry #{seq} confirmed.")
        st.rerun()
    if c2.button("✏️ Fix by hand", key=f"fix_{seq}", use_container_width=True):
        st.session_state[f"fixing_{seq}"] = True
    if st.session_state.get(f"fixing_{seq}"):
        correction_form(case_id, seq, note["extracted"])


def correction_form(case_id: str, seq: int, ex: dict) -> None:
    with st.form(f"correct_{seq}"):
        st.markdown(f"**Correct note #{seq}** — only changed fields are saved")
        loc = st.text_input("Place / landmark", ex.get("location_text") or "")
        plates = st.text_input("Registration numbers (comma separated)",
                               ", ".join(p["plate"] for p in ex.get("plates") or []))
        vtypes = st.multiselect("Vehicles", VEHICLE_TYPES, [v["type"] for v in ex.get("vehicles") or []])
        c1, c2, c3 = st.columns(3)
        injured = c1.number_input("Injured", 0, 99, int(ex.get("injured") or 0))
        unconscious = c2.number_input("Unconscious", 0, 99, int(ex.get("unconscious") or 0))
        deaths = c3.number_input("Dead", 0, 99, int(ex.get("deaths") or 0))
        picks = {}
        for key, options in FIELD_CHOICES.items():
            current = ex.get(key)
            opts = ["—"] + options
            picks[key] = st.selectbox(key.replace("_", " ").capitalize(), opts,
                                      index=opts.index(current) if current in opts else 0)
        if st.form_submit_button("💾 Save correction & confirm", type="primary"):
            corrections = {}
            if loc != (ex.get("location_text") or ""):
                corrections["location_text"] = loc or None
            new_plates = [p.strip().upper() for p in plates.split(",") if p.strip()]
            if new_plates != [p["plate"] for p in ex.get("plates") or []]:
                corrections["plates"] = [{"plate": p, "vehicle_type": None} for p in new_plates]
            if vtypes != [v["type"] for v in ex.get("vehicles") or []]:
                corrections["vehicles"] = [{"type": t, "count": 1} for t in vtypes]
            for key, value in [("injured", injured), ("unconscious", unconscious), ("deaths", deaths)]:
                if value != int(ex.get(key) or 0):
                    corrections[key] = value
            for key, value in picks.items():
                value = None if value == "—" else value
                if value != ex.get(key):
                    corrections[key] = value
            api.confirm(case_id, seq, corrections)
            st.session_state[f"fixing_{seq}"] = False
            flash(f"Note #{seq} corrected and confirmed ({len(corrections)} change(s)).")
            st.rerun()


def tab_scene(case: dict, entries: list[dict], draft: dict) -> None:
    case_id = case["id"]
    confirmed = {e["meta"].get("target_seq") for e in entries if e["kind"] == "confirm"}
    entries_by_seq = {e["seq"]: e for e in entries}
    em = case.get("emergency") or {}
    if em.get("ticket"):
        st.markdown(chip(f"108: {em['ticket']}", "green") + chip(em.get("ambulance", ""))
                    + chip(f"ETA ~{em.get('eta_minutes')} min"), unsafe_allow_html=True)

    readback_panel(case_id, entries_by_seq, confirmed)

    st.markdown("#### Talk while you work")
    st.caption("Plates, where vehicles stopped, road and light, CCTV nearby, where the injured were taken. "
               "One note at a time — each is read back for your “haan”.")
    tkey = prepare_dictation("scene")
    demo_phrases("scene", SCENE_SAMPLES)
    with st.form("scene_form", border=False):
        dictation_box("scene", "🎙️ Scene note (tap, then use the Wispr Flow bubble)",
                      "e.g. Truck MP 07 HB 4521 signal ke aage ruka. Road geela hai.")
        audio = optional_audio("scene")
        logged = st.form_submit_button("➕ Log this note", type="primary", use_container_width=True)
    if logged:
        text = st.session_state[tkey]
        if not text.strip():
            st.warning("Nothing dictated yet. Tap the box, tap the Wispr Flow bubble and speak.")
        else:
            try:
                res = api.add_note(case_id, text, st.session_state.lang, input_method(text, SCENE_SAMPLES), audio)
            except api.ApiError as exc:
                st.error(str(exc))
                return
            st.session_state.last_note[case_id] = {"seq": res["entry"]["seq"], "readback": res["readback"],
                                                   "extracted": res["entry"]["extracted"]}
            reset_dictation("scene")
            st.rerun()

    with st.expander("📷 Add a photo (optional)"):
        photo = st.camera_input("Photo of the scene", key=f"cam_{st.session_state.voice_n.get('photo', 0)}")
        caption = st.text_input("Caption (dictate it)", key="photo_caption",
                                placeholder="e.g. Truck position, front damage")
        if photo is not None and st.button("Save photo", use_container_width=True):
            api.add_photo(case_id, photo.getvalue(), caption)
            st.session_state.voice_n["photo"] = st.session_state.voice_n.get("photo", 0) + 1
            flash("Photo saved with its hash.")
            st.rerun()

    st.markdown("#### Scene log")
    st.caption("Append-only. Each entry is time-stamped and hash-chained; corrections are new entries.")
    corrections_by_seq = {e["meta"].get("target_seq"): e for e in entries if e["kind"] == "confirm"}
    for e in reversed(entries):
        if e["kind"] not in ("alarm", "scene", "photo"):
            continue
        if e["kind"] == "photo":
            status = chip("📷 photo")
        elif e["seq"] in confirmed:
            conf = corrections_by_seq.get(e["seq"]) or {}
            said = (conf.get("meta") or {}).get("spoken_reply")
            fixed = (conf.get("meta") or {}).get("corrections")
            status = chip("✓ confirmed" + (f" · said “{said}”" if said else ""), "green") + \
                (chip("corrected: " + ", ".join(fixed), "blue") if fixed else "")
        else:
            status = chip("⏳ unconfirmed", "amber")
        method = (e.get("meta") or {}).get("input_method")
        via = {"wispr_flow": "🎙️ Wispr Flow", "demo_phrase": "demo phrase", "typed": "typed"}.get(method, "")
        body = (f"<b>#{e['seq']} · {e['kind'].title()}</b> <span class='ss-muted'>{fmt_time(e['created_at'])}"
                f"{' · ' + via if via else ''}</span> {status}<br>")
        if e["kind"] == "photo":
            body += f"<span class='ss-muted'>{e['meta'].get('caption') or 'No caption'}</span>"
        else:
            body += f"“{e['transcript']}”<br>{extracted_chips(e['extracted'])}"
        body += f"<br><span class='ss-muted'>hash {e['entry_hash'][:12]}…" + \
                (f" · media {e['media_sha256'][:10]}…" if e.get("media_sha256") else "") + "</span>"
        card(body)
        if e.get("media_file") and st.toggle("Play / view evidence", key=f"media_{e['seq']}"):
            data = api.media(case_id, e["media_file"])
            if e["media_type"] == "image":
                st.image(data)
            else:
                st.audio(data)
        if e["kind"] != "photo" and e["seq"] not in confirmed:
            if st.button(f"Confirm #{e['seq']} as read", key=f"conf_{e['seq']}", use_container_width=True):
                api.confirm(case_id, e["seq"])
                st.rerun()


def tab_witnesses(case: dict, entries: list[dict], draft: dict) -> None:
    case_id = case["id"]
    ss = st.session_state
    st.markdown("#### Kya kisi ne dekha?")
    st.caption("Witnesses talk for 30 seconds but won't wait. Hand them the phone: they speak into Wispr Flow "
               "in their own language.")
    lang = st.selectbox("Witness speaks", list(LANG_OPTIONS), format_func=lambda c: LANG_OPTIONS[c][0],
                        key="witness_lang",
                        help="In Wispr Flow, switch the language to this one, or to Auto-detect.")
    n = ss.voice_n.get("witness_round", 0)
    consent_key = f"consent_ok_{n}"
    ss.setdefault(consent_key, False)

    # 1 · Consent, given by voice
    script = CONSENT_SCRIPTS.get(lang, CONSENT_SCRIPTS["en"])
    card(f"<b>1 · Ask for consent</b><br>{script}", "info")
    speak_button(script, LANG_OPTIONS[lang][1], label="🔊 Play consent request")
    ckey = prepare_dictation(f"consent_{n}")
    with st.form(f"consent_form_{n}", border=False):
        st.text_input("🎙️ Witness's reply (they say “haan” into Wispr Flow)", key=ckey,
                      placeholder="Haan  ·  हाँ  ·  Yes")
        check = st.form_submit_button("Check consent", use_container_width=True)
    if check:
        reply = ss[ckey]
        try:
            meaning = api.interpret_reply(reply) if reply.strip() else {"answer": None}
        except api.ApiError as exc:
            meaning = {"answer": None}
            st.error(str(exc))
        if meaning["answer"] == "yes":
            ss[consent_key] = True
            ss[f"consent_reply_{n}"] = reply.strip()
        elif meaning["answer"] == "no":
            ss[consent_key] = False
            st.error("The witness said no. Do not record them; you may note their presence for the IO.")
        else:
            st.warning("Reply not understood. Ask again, or tick the box below if they clearly agreed.")
    st.checkbox("Witness agreed to be recorded", key=consent_key)
    if ss.get(f"consent_reply_{n}") and ss[consent_key]:
        st.success(f"Consent given by voice: “{ss[f'consent_reply_{n}']}”")

    # 2 · Their account
    st.markdown("**2 · Their account** — name and phone are optional, and can be dictated too")
    tkey = prepare_dictation("witness")
    demo_phrases("witness", WITNESS_SAMPLES)
    with st.form(f"witness_form_{n}", border=False):
        dictation_box("witness", "🎙️ What did they see? (their words, their language)",
                      "Witness taps here, taps the Wispr Flow bubble and speaks.", height=140)
        c1, c2 = st.columns(2)
        name = c1.text_input("Name (optional)", key=f"w_name_{n}")
        phone = c2.text_input("Phone (optional)", key=f"w_phone_{n}")
        audio = optional_audio("witness")
        save = st.form_submit_button("💾 Save witness", type="primary", use_container_width=True)
    if save:
        text = ss[tkey]
        if not ss[consent_key]:
            st.warning("Get consent first — no statement is recorded without it.")
        elif not text.strip():
            st.warning("The witness hasn't dictated anything yet.")
        else:
            try:
                res = api.add_witness(case_id, consent=True, consent_reply=ss.get(f"consent_reply_{n}", ""),
                                      statement=text, language=lang, name=name, phone=phone,
                                      input_method=input_method(text, WITNESS_SAMPLES), audio=audio)
            except api.ApiError as exc:
                st.error(str(exc))
                return
            note = res["translation"].get("message")
            flash("Witness saved." + (f" {note}" if note else ""))
            reset_dictation("witness")
            ss.voice_n["witness_round"] = n + 1
            st.rerun()

    st.markdown(f"#### Witness leads ({len(draft['witnesses'])})")
    for w in reversed(draft["witnesses"]):
        tr = f"<br><em>Hindi: {w['translation']}</em>" if w.get("translation") else ""
        consent = chip("✓ consent" + (f": “{w['consent_reply']}”" if w.get("consent_reply") else ""), "green")
        card(f"<b>{w['name']}</b> <span class='ss-muted'>{w['phone'] or 'no phone'} · "
             f"{LANG_OPTIONS.get(w['language'], (w['language'],))[0]} · {fmt_time(w['recorded_at'])}</span><br>"
             f"“{w['statement']}”{tr}<br>"
             + consent + "".join(chip("Alleged: " + v, "amber") for v in w["alleged_violations"])
             + (chip(f"audio {w['audio_sha256'][:8]}…") if w.get("audio_sha256") else ""))


def tab_handover(case: dict, entries: list[dict], draft: dict, rows: list[dict]) -> None:
    case_id = case["id"]
    irad = case.get("irad") or {}
    edar = case.get("edar") or {}
    stats = [("iRAD fields", f"{draft['completeness']}%"), ("Witnesses", len(draft["witnesses"])),
             ("Unconfirmed", len(draft["unconfirmed_notes"]))]
    st.markdown('<div style="display:flex;gap:8px">' + "".join(
        f'<div class="ss-card" style="flex:1;text-align:center;margin:4px 0"><div class="ss-big">{v}</div>'
        f'<div class="ss-muted">{k}</div></div>' for k, v in stats) + "</div>", unsafe_allow_html=True)
    st.progress(draft["completeness"] / 100)
    if draft["missing_required"]:
        st.warning("Missing required: " + ", ".join(m["label"] for m in draft["missing_required"]))
        with st.form("fix_missing"):
            options = {m["label"]: m["key"] for m in draft["missing_required"]}
            label = st.selectbox("Fill a missing field", list(options))
            key = options[label]
            if key in FIELD_CHOICES:
                value = st.selectbox("Value", FIELD_CHOICES[key])
            elif key in ("injured", "deaths", "num_vehicles"):
                value = st.number_input("Value", 0, 99, 0)
            else:
                value = st.text_input("Value")
            if st.form_submit_button("Save field"):
                api.correct(case_id, {key: value}, reason="filled at handover")
                st.rerun()
    if draft["unconfirmed_notes"]:
        st.info(f"Notes not yet confirmed at read-back: {', '.join('#' + str(s) for s in draft['unconfirmed_notes'])}. "
                "They are included but marked unconfirmed.")

    st.markdown("#### Draft iRAD first report")
    st.dataframe(
        [{"Field": r["label"] + (" *" if r["required"] else ""),
          "Value": "—" if r["value"] in (None, "") else str(r["value"]),
          "Status": r["status"], "From": f"#{r['source_seq']}" if r["source_seq"] else ""} for r in rows],
        hide_index=True, use_container_width=True,
        column_config={"Value": st.column_config.TextColumn(width="medium")},
    )
    st.caption("Fields marked * are required in this prototype. Status: confirmed = read back and accepted; "
               "unconfirmed; manual = corrected by hand; inferred / auto = filled by the app.")

    plates = (draft["fields"].get("plates") or {}).get("value") or []
    if plates:
        with st.expander(f"🔎 Vehicle lookup — dummy Vahan ({len(plates)})"):
            for p in plates:
                plate = p["plate"]
                if st.button(f"Look up {plate}", key=f"vahan_{plate}", use_container_width=True):
                    try:
                        st.session_state.vahan[plate] = api.vahan(plate)
                    except api.ApiError as exc:
                        st.session_state.vahan[plate] = {"error": str(exc)}
                v = st.session_state.vahan.get(plate)
                if v and "error" not in v:
                    card(f"<b>{plate}</b> · {v['maker_model']} ({v['vehicle_class']})<br>Owner: {v['owner_name']}<br>"
                         + chip("Insurance valid" if v["insurance_valid"] else "Insurance EXPIRED",
                                "green" if v["insurance_valid"] else "red")
                         + chip(f"until {v['insurance_valid_upto']}") + f"<br><span class='ss-muted'>{v['source']}</span>")
                elif v:
                    st.error(v["error"])

    st.markdown("#### Send to iRAD and eDAR (dummy APIs)")
    if irad.get("accident_id"):
        card(f"<b>iRAD accident ID</b><br><span class='ss-big'>{irad['accident_id']}</span><br>"
             + chip(irad.get("status", ""), "green" if irad.get("status") == "APPROVED_BY_STATION" else "amber")
             + chip(f"{irad.get('media_attached', 0)} media") + chip(f"{irad.get('witness_leads', 0)} witness leads")
             + chip(f"pushed {fmt_time(irad.get('pushed_at'))}"), "ok")
    if st.button("📤 Push first report to iRAD" if not irad.get("accident_id") else "🔁 Re-sync media & witnesses",
                 type="primary" if not irad.get("accident_id") else "secondary", use_container_width=True):
        try:
            res = api.irad_push(case_id)
            flash(f"iRAD accident ID {res['irad']['accident_id']} ({res['irad']['status']}).")
        except api.ApiError as exc:
            flash(str(exc), "error")
        st.rerun()
    if irad.get("accident_id") and irad.get("status") != "APPROVED_BY_STATION":
        if st.button("🏢 Simulate station-admin approval", use_container_width=True):
            api.irad_approve(case_id)
            st.rerun()
    if irad.get("accident_id"):
        if edar.get("ack_no"):
            card(f"<b>eDAR Form I sent</b> · {edar['ack_no']}<br>"
                 + chip("within 48h" if edar.get("within_deadline") else "LATE", "green" if edar.get("within_deadline") else "red")
                 + "".join(chip(x) for x in edar.get("forwarded_to", []))
                 + f"<br><span class='ss-muted'>{edar.get('note', '')}</span>", "ok")
        elif st.button("⚖️ Send Form I via eDAR", use_container_width=True):
            try:
                res = api.edar_form_i(case_id)
                flash(f"eDAR acknowledgement {res['edar']['ack_no']}.")
            except api.ApiError as exc:
                flash(str(exc), "error")
            st.rerun()

    with st.expander("📄 Draft Form I (First Accident Report)"):
        try:
            for item in api.form_i(case_id):
                st.markdown(f"**{item['item']}**  \n{item['value']}")
        except api.ApiError as exc:
            st.error(str(exc))

    st.markdown("#### Hand over to the IO")
    ho = case.get("handover") or {}
    if ho.get("io_name"):
        card(f"Handed over to <b>{ho['io_name']}</b> {ho.get('io_rank', '')} at {fmt_time(ho.get('at'))}<br>"
             + chip("evidence chain intact" if ho.get("chain_ok") else "chain broken",
                    "green" if ho.get("chain_ok") else "red"), "ok")
    else:
        with st.form("handover"):
            c1, c2 = st.columns(2)
            io_name = c1.text_input("IO name", placeholder="SI Meena Sharma")
            io_rank = c2.text_input("Rank / ID", placeholder="SI, PS Madhav Nagar")
            note = st.text_input("Note for the IO (optional)")
            if st.form_submit_button("🤝 Hand over", type="primary") and io_name.strip():
                api.handover(case_id, io_name, io_rank, note)
                flash("Handed over. The IO checks and signs the drafts.")
                st.rerun()

    c1, c2 = st.columns(2)
    if c1.button("🔐 Verify evidence chain", use_container_width=True):
        v = api.verify(case_id)
        if v["ok"]:
            st.success(f"Intact · {v['checked']} entries · head {v['head_hash'][:12]}…")
        else:
            st.error(f"Broken at entry #{v['broken_at_seq']}: {v['reason']}")
    try:
        c2.download_button("⬇️ Handover pack (HTML)", api.handover_html(case_id), file_name=f"{case_id}-handover.html",
                           mime="text/html", use_container_width=True)
        st.download_button("⬇️ Full export (JSON)", api.export_json(case_id), file_name=f"{case_id}.json",
                           mime="application/json", use_container_width=True)
    except api.ApiError as exc:
        st.error(str(exc))


def screen_case() -> None:
    case_id = st.session_state.case_id
    try:
        bundle = api.get_case(case_id)
    except api.ApiError as exc:
        top_bar()
        st.error(str(exc))
        if st.button("← Home"):
            go("home")
            st.rerun()
        return
    case, entries, draft, rows = bundle["case"], bundle["entries"], bundle["draft"], bundle["irad_rows"]
    top_bar(case, draft)
    show_flash()
    loc = (draft["fields"].get("location_text") or {}).get("value") or "Location not captured yet"
    st.markdown(f"**📍 {loc}**  \n<span class='ss-muted'>Opened {fmt_time(case['created_at'])}</span>",
                unsafe_allow_html=True)
    steps = ["🎙️ Scene", "🧍 Witnesses", "📤 Handover"]
    step = st.radio("Step", steps, horizontal=True, key="step", label_visibility="collapsed")
    if step == steps[0]:
        tab_scene(case, entries, draft)
    elif step == steps[1]:
        tab_witnesses(case, entries, draft)
    else:
        tab_handover(case, entries, draft, rows)
    st.divider()
    if st.button("🏠 Back to all cases", use_container_width=True):
        go("home")
        st.rerun()


def main() -> None:
    init_state()
    screen = st.session_state.screen
    if screen == "alarm":
        screen_alarm()
    elif screen == "case" and st.session_state.case_id:
        screen_case()
    else:
        screen_home()


main()
