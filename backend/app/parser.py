"""Turn what a constable or witness says into structured accident fields.

The words arrive as text dictated with Wispr Flow (the Flow Bubble on
Android), so they are already punctuated and cleaned up, and may be in
Hindi (Devanagari), Hinglish (romanised Hindi) or English, the way people
actually speak at a crash scene:

    "Accident, Madhav Nagar chauraha. Truck aur scooter. Do ghayal, ek behosh."
    "Truck MP 07 HB 4521, signal ke aage ruka. Road geela hai, light nahi hai."

It is deliberately rule-based: every value it returns can be traced to the
words that produced it, which matters for evidence. Each value is a DRAFT
until the constable confirms it at read-back and the IO signs off.
"""

from __future__ import annotations

import re
from typing import Any

# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Spoken number words -> digits (Hindi romanised, Devanagari, English).
NUMBER_WORDS: dict[str, str] = {
    "zero": "0", "shunya": "0", "शून्य": "0", "oh": "0",
    "ek": "1", "one": "1", "एक": "1",
    "do": "2", "two": "2", "दो": "2",
    "teen": "3", "three": "3", "तीन": "3",
    "char": "4", "chaar": "4", "four": "4", "चार": "4",
    "paanch": "5", "panch": "5", "five": "5", "पांच": "5", "पाँच": "5",
    "chhe": "6", "chhah": "6", "cheh": "6", "six": "6", "छह": "6", "छः": "6",
    "saat": "7", "seven": "7", "सात": "7",
    "aath": "8", "eight": "8", "आठ": "8",
    "nau": "9", "nine": "9", "नौ": "9",
    "das": "10", "ten": "10", "दस": "10",
}

_TOKEN_SPLIT = re.compile(r"(\s+|[,.;:!?।|()\"'“”‘’\-/])")


def normalise(text: str) -> str:
    """Lower-case, convert Devanagari digits and spoken number words to digits."""
    text = (text or "").translate(_DEVANAGARI_DIGITS)
    parts = _TOKEN_SPLIT.split(text)
    out = []
    for part in parts:
        key = part.lower()
        out.append(NUMBER_WORDS.get(key, part))
    norm = "".join(out).lower()
    norm = norm.replace("।", ".")
    return re.sub(r"[ \t]+", " ", norm).strip()


def _ascii_tokens(norm: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", norm))


def _has(norm: str, tokens: set[str], keyword: str) -> bool:
    """Match short romanised keywords as whole tokens, everything else as substrings."""
    if keyword.isascii() and " " not in keyword and "-" not in keyword:
        return keyword in tokens
    return keyword in norm


def _first_match(norm: str, tokens: set[str], table: list[tuple[str, list[str]]]) -> str | None:
    for value, keywords in table:
        if any(_has(norm, tokens, kw) for kw in keywords):
            return value
    return None


def split_clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.\n;।,]+", text or "") if c.strip()]


# ---------------------------------------------------------------------------
# Vocabulary
# ---------------------------------------------------------------------------

VEHICLE_TYPES: list[tuple[str, list[str]]] = [
    ("Truck", ["truck", "trucks", "lorry", "dumper", "tanker", "trailer", "ट्रक", "डंपर", "टैंकर"]),
    ("Bus", ["bus", "buses", "बस"]),
    ("Car", ["car", "cars", "jeep", "suv", "taxi", "कार", "जीप", "टैक्सी"]),
    ("Two-wheeler", ["scooter", "scooty", "bike", "motorcycle", "motorbike", "activa", "two-wheeler",
                     "स्कूटर", "स्कूटी", "बाइक", "मोटरसाइकिल"]),
    ("Auto-rickshaw", ["auto", "e-rickshaw", "erickshaw", "rickshaw", "tempo", "ऑटो", "रिक्शा", "टेम्पो"]),
    ("Tractor", ["tractor", "ट्रैक्टर"]),
    ("Pickup/LCV", ["pickup", "pick-up", "van", "mini-truck", "पिकअप", "वैन"]),
    ("Bicycle", ["cycle", "bicycle", "साइकिल"]),
    ("Pedestrian", ["paidal", "pedestrian", "rahgir", "पैदल", "राहगीर"]),
]

VEHICLE_HI = {
    "Truck": "ट्रक", "Bus": "बस", "Car": "कार", "Two-wheeler": "दोपहिया",
    "Auto-rickshaw": "ऑटो", "Tractor": "ट्रैक्टर", "Pickup/LCV": "पिकअप",
    "Bicycle": "साइकिल", "Pedestrian": "पैदल यात्री",
}

ROAD_SURFACE: list[tuple[str, list[str]]] = [
    ("Pothole", ["gaddha", "gadda", "gaddhe", "pothole", "potholes", "गड्ढा", "गड्ढे"]),
    ("Wet", ["geela", "gila", "geeli", "gili", "wet", "fisalan", "slippery", "गीला", "गीली", "फिसलन"]),
    ("Mud/loose material", ["keechad", "kichad", "mud", "bajri", "gravel", "कीचड़", "बजरी"]),
    ("Under construction", ["construction", "kaam chal raha", "निर्माण", "काम चल रहा"]),
    ("Dry", ["sukha", "sookha", "dry", "सूखा", "सूखी"]),
]

LIGHT: list[tuple[str, list[str]]] = [
    ("Dark, no street light", ["light nahi", "lights nahi", "light band", "andhera", "andhere",
                               "no light", "no street light", "no streetlight", "no street lights",
                               "street light band", "streetlight band", "street lights off", "pitch dark",
                               "अंधेरा", "अंधेरे", "बत्ती नहीं", "लाइट नहीं"]),
    ("Dark, street light on", ["raat", "night", "it was dark", "it is dark", "it's dark", "रात"]),
    ("Dawn/dusk", ["shaam", "subah", "dawn", "dusk", "शाम", "सुबह"]),
    ("Daylight", ["din", "dopahar", "daylight", "day time", "दिन", "दोपहर"]),
]

WEATHER: list[tuple[str, list[str]]] = [
    ("Rain", ["barish", "baarish", "rain", "raining", "बारिश"]),
    ("Fog/mist", ["kohra", "kohara", "dhund", "fog", "foggy", "mist", "कोहरा", "धुंध"]),
    ("Clear", ["saaf mausam", "clear", "dhoop", "धूप", "साफ मौसम"]),
]

SPOT_TYPE: list[tuple[str, list[str]]] = [
    ("T-junction", ["tiraha", "t point", "t-point", "t junction", "t-junction", "तिराहा"]),
    ("Roundabout", ["gol chakkar", "golchakkar", "roundabout", "rotary", "गोल चक्कर"]),
    ("Four-arm junction", ["chauraha", "chowraha", "crossing", "intersection", "chowk", "chauk", "junction",
                           "crossroads", "चौराहा", "चौक"]),
    ("Bridge/flyover", ["flyover", "pul", "puliya", "bridge", "फ्लाईओवर", "पुल", "पुलिया"]),
    ("Curve", ["mod", "modh", "curve", "turning", "मोड़", "मोड"]),
    ("Straight road", ["seedhi sadak", "straight road", "सीधी सड़क"]),
]

COLLISION_TYPE: list[tuple[str, list[str]]] = [
    ("Overturned", ["palat", "palti", "palat gaya", "overturn", "overturned", "ulat", "पलट", "पलटी"]),
    ("Hit pedestrian", ["paidal", "pedestrian", "rahgir", "पैदल", "राहगीर"]),
    ("Head-on", ["aamne saamne", "aamne-saamne", "amne samne", "head on", "head-on",
                 "आमने-सामने", "आमने सामने"]),
    ("Rear-end", ["peeche se", "piche se", "rear", "rear-ended", "from behind", "back se", "पीछे से"]),
    ("Side impact", ["side se", "bagal se", "side impact", "from the side", "t-boned", "बगल से"]),
    ("Hit fixed object", ["pole se", "khambe", "pedh se", "ped se", "tree", "deewar", "wall",
                          "divider se takra", "खंभे", "पेड़", "दीवार"]),
]

VIOLATIONS: list[tuple[str, list[str]]] = [
    ("Red light jumping", ["laal batti tod", "lal batti tod", "laal batti todi", "red light jump",
                           "jumped the red light", "jumped red light", "red light tod", "signal tod",
                           "signal jump", "लाल बत्ती तोड़", "लाल बत्ती तोड", "सिग्नल तोड़"]),
    ("Wrong-side driving", ["galat side", "wrong side", "ulti disha", "ulta aa", "उल्टी दिशा",
                            "गलत साइड", "रॉन्ग साइड"]),
    ("Over-speeding", ["tez raftar", "bahut tez", "tez speed", "tez chala", "tez aa", "speed mein",
                       "overspeed", "over speed", "speeding", "too fast", "very fast", "high speed",
                       "तेज़ रफ्तार", "तेज रफ्तार", "बहुत तेज", "तेज़ी से"]),
    ("Drunk driving", ["sharab", "nashe", "nashe mein", "drunk", "daaru", "शराब", "नशे", "दारू"]),
    ("No helmet", ["helmet nahi", "bina helmet", "without helmet", "no helmet", "बिना हेलमेट",
                   "हेलमेट नहीं"]),
    ("Using mobile phone", ["phone pe baat", "phone par baat", "mobile pe", "mobile par",
                            "on the phone", "फोन पर बात", "मोबाइल पर"]),
    ("Overloading", ["overload", "overloaded", "zyada sawari", "3 sawari", "triple riding",
                     "ओवरलोड", "3 सवारी", "ज्यादा सवारी"]),
]

VIOLATION_HI = {
    "Red light jumping": "लाल बत्ती तोड़ना", "Wrong-side driving": "गलत दिशा में चलाना",
    "Over-speeding": "तेज़ रफ्तार", "Drunk driving": "नशे में चलाना", "No helmet": "बिना हेलमेट",
    "Using mobile phone": "मोबाइल पर बात", "Overloading": "ओवरलोडिंग",
}

HIT_AND_RUN = ["bhaag gaya", "bhag gaya", "bhaag gayi", "bhag gayi", "bhaag nikla", "fled",
               "ran away", "farar", "nikal gaya", "भाग गया", "भाग गई", "फरार", "भाग निकला"]

SIGNAL_KWS = ["signal", "laal batti", "lal batti", "red light", "traffic light", "सिग्नल", "लाल बत्ती"]
DIVIDER_KWS = ["divider", "median", "डिवाइडर"]
CCTV_KWS = ["cctv", "camera", "कैमरा", "सीसीटीवी"]
SERIOUS_KWS = ["gambhir", "serious", "critical", "gambhir halat", "गंभीर"]
NO_INJURY_KWS = ["koi ghayal nahi", "koi ghayal nahin", "no one injured", "nobody injured", "no injury",
                 "कोई घायल नहीं"]
INJURY_WORDS = r"(?:ghayal|घायल|injured|zakhmi|zakhami|जख्मी|ज़ख्मी|hurt)"

LOCATION_STRONG = ["chauraha", "chowraha", "chowk", "chauk", "crossing", "marg", "nagar", "sector",
                   "bypass", "highway", "colony", "bazar", "bazaar", "market", "tiraha", "circle",
                   "square", "gate", "flyover", "puliya", "stand", "naka",
                   "चौराहा", "चौक", "मार्ग", "नगर", "तिराहा", "बाजार", "बाज़ार", "हाईवे", "कॉलोनी",
                   "बायपास", "गेट", "फ्लाईओवर"]
LOCATION_WEAK = ["road", "rd", "sadak", "nh", "sh", "रोड", "सड़क"]
LOCATION_PREFIXES = (r"^(?:(?:there(?:'s| is| has been) an? )?(?:road )?accident|haadsa|hadsa|durghatna|dughatna|"
                     r"हादसा|दुर्घटना|location|jagah|sthan|स्थान|जगह)\s*[:\-]?\s*"
                     r"(?:(?:at|near|on|in|opposite)\s+(?:the\s+)?)?")

VALID_STATE_CODES = {
    "AN", "AP", "AR", "AS", "BR", "CG", "CH", "DD", "DL", "DN", "GA", "GJ", "HP", "HR", "JH", "JK",
    "KA", "KL", "LA", "LD", "MH", "ML", "MN", "MP", "MZ", "NL", "OD", "OR", "PB", "PY", "RJ", "SK",
    "TN", "TR", "TS", "TG", "UK", "UA", "UP", "WB",
}

PLATE_RE = re.compile(
    r"\b([A-Z]{2})[\s\-]*((?:\d\s*){1,2})[\s\-]*((?:[A-Z]\s?){1,3})?[\s\-]*((?:\d\s*){1,4})(?![A-Z0-9])"
)
BH_PLATE_RE = re.compile(r"\b(\d\s*\d)\s*BH\s*((?:\d\s*){4})\s*([A-Z]{1,2})\b")

HOSPITAL_RE = re.compile(
    r"((?:[A-Za-zऀ-ॿ\.]+\s+){0,3})(hospital|aspatal|अस्पताल|trauma centre|trauma center|"
    r"medical college|ट्रॉमा सेंटर|मेडिकल कॉलेज)",
    re.IGNORECASE,
)
HOSPITAL_STOP = {
    "ko", "को", "me", "mein", "में", "se", "से", "the", "to", "ghayal", "घायल", "injured", "aur", "और",
    "and", "ne", "ने", "unko", "unhe", "उन्हें", "use", "उसे", "bheja", "भेजा", "gaya", "le", "ले",
    "liya", "ja", "pahuchaya", "पहुँचाया", "1", "2", "3", "ek", "do", "dono", "दोनों", "sent", "taken",
    "a", "an", "nearby", "paas", "पास", "ke", "के", "wale", "vale",
}


# ---------------------------------------------------------------------------
# Extractors
# ---------------------------------------------------------------------------

def _norm_plate_digits(raw: str) -> str:
    return re.sub(r"\s+", "", raw)


def extract_plates(text: str) -> list[str]:
    """Indian registration numbers, e.g. 'MP 07 HB 4521', spoken or typed."""
    norm = normalise(text).upper().replace("-", " ")
    found: list[str] = []
    for m in PLATE_RE.finditer(norm):
        state, district, series, number = m.group(1), m.group(2), m.group(3), m.group(4)
        if state not in VALID_STATE_CODES:
            continue
        district = _norm_plate_digits(district)
        number = _norm_plate_digits(number)
        series = re.sub(r"\s+", "", series) if series else ""
        if not series and len(number) != 4:
            continue  # avoids things like "BP 140"
        plate = " ".join(p for p in [state, district.zfill(2), series or "", number] if p)
        if plate not in found:
            found.append(plate)
    for m in BH_PLATE_RE.finditer(norm):
        plate = f"{_norm_plate_digits(m.group(1))} BH {_norm_plate_digits(m.group(2))} {m.group(3)}"
        if plate not in found:
            found.append(plate)
    return found


def extract_vehicles(norm: str, tokens: set[str]) -> list[dict[str, Any]]:
    vehicles: list[dict[str, Any]] = []
    for vtype, keywords in VEHICLE_TYPES:
        hits = [kw for kw in keywords if _has(norm, tokens, kw)]
        if not hits:
            continue
        count = 1
        for kw in hits:
            m = re.search(r"(\d+)\s+" + re.escape(kw), norm)
            if m:
                count = max(count, int(m.group(1)))
        vehicles.append({"type": vtype, "count": count})
    return vehicles


def _sum_counts(pattern: str, norm: str) -> int | None:
    values = [int(m.group(1)) for m in re.finditer(pattern, norm)]
    return max(values) if values else None


def extract_casualties(norm: str, tokens: set[str]) -> dict[str, Any]:
    # "2 injured", "2 log ghayal", "1 person is unconscious", "2 people were killed"
    people = (r"(?:\s*(?:log|लोग|vyakti|व्यक्ति|persons?|people|aadmi|आदमी))?"
              r"(?:\s*(?:is|are|was|were|got|have been|has been|hai|hain|है|हैं))?")
    injured = _sum_counts(r"(\d+)" + people + r"\s*" + INJURY_WORDS, norm)
    unconscious = _sum_counts(r"(\d+)" + people + r"\s*(?:behosh|बेहोश|unconscious)", norm)
    deaths = _sum_counts(
        r"(\d+)" + people + r"\s*(?:ki|की|ka|का)?\s*(?:maut|मौत|mrit|मृत|dead|death|deaths|died|killed|expired)",
        norm,
    )
    if deaths is None:
        m = re.search(r"(?:maut|मौत|dead|died|मृत)\s*(\d+)", norm)
        deaths = int(m.group(1)) if m else None

    injury_mentioned = bool(re.search(INJURY_WORDS, norm))
    no_injury = any(_has(norm, tokens, kw) for kw in NO_INJURY_KWS)
    if no_injury:
        injured = 0
    if injured is None and injury_mentioned and not no_injury:
        injured_note = "injured mentioned, count not given"
    else:
        injured_note = None

    serious = any(_has(norm, tokens, kw) for kw in SERIOUS_KWS)
    severity = None
    if deaths and deaths > 0:
        severity = "Fatal"
    elif (unconscious and unconscious > 0) or serious:
        severity = "Grievous injury"
    elif (injured and injured > 0) or injury_mentioned and not no_injury:
        severity = "Simple injury"
    elif no_injury:
        severity = "No injury"

    return {
        "injured": injured,
        "unconscious": unconscious,
        "deaths": deaths,
        "severity": severity,
        "injury_note": injured_note,
    }


def extract_hospitals(text: str) -> list[str]:
    names: list[str] = []
    for m in HOSPITAL_RE.finditer(text or ""):
        words = m.group(1).split()
        while words and words[0].lower().strip(".") in HOSPITAL_STOP:
            words.pop(0)
        suffix = m.group(2)
        name = " ".join(words + [suffix]).strip()
        name = name[:1].upper() + name[1:]
        if name and name not in names:
            names.append(name)
    return names


def extract_location(text: str, allow_weak: bool) -> str | None:
    vehicle_kws = [kw for _, kws in VEHICLE_TYPES for kw in kws]
    condition_kws = [kw for _, kws in (ROAD_SURFACE + LIGHT + WEATHER) for kw in kws]
    for clause in split_clauses(text):
        norm = normalise(clause)
        tokens = _ascii_tokens(norm)
        strong = any(_has(norm, tokens, kw) for kw in LOCATION_STRONG)
        weak = allow_weak and any(_has(norm, tokens, kw) for kw in LOCATION_WEAK)
        if not (strong or weak):
            continue
        if any(_has(norm, tokens, kw) for kw in vehicle_kws):
            continue
        if not strong and any(_has(norm, tokens, kw) for kw in condition_kws):
            continue
        if re.search(INJURY_WORDS, norm):
            continue
        cleaned = re.sub(LOCATION_PREFIXES, "", clause.strip(), flags=re.IGNORECASE).strip(" ,:-")
        if cleaned:
            return cleaned[:1].upper() + cleaned[1:]
    return None


def extract_cctv(text: str) -> list[str]:
    notes = []
    for clause in split_clauses(text):
        norm = normalise(clause)
        if any(kw in norm for kw in CCTV_KWS):
            notes.append(clause.strip())
    return notes


def link_plates_to_vehicles(text: str) -> dict[str, str]:
    """If a clause names exactly one vehicle type and one plate, link them."""
    links: dict[str, str] = {}
    for clause in split_clauses(text):
        norm = normalise(clause)
        tokens = _ascii_tokens(norm)
        plates = extract_plates(clause)
        types = [v["type"] for v in extract_vehicles(norm, tokens) if v["type"] != "Pedestrian"]
        if len(plates) == 1 and len(types) == 1:
            links[plates[0]] = types[0]
    return links


def parse_utterance(text: str, kind: str = "scene") -> dict[str, Any]:
    """Extract every field we can from one spoken note.

    kind: 'alarm' | 'scene' | 'witness'. Witness statements never set facts
    directly; their violations are recorded as allegations only.
    """
    text = text or ""
    norm = normalise(text)
    tokens = _ascii_tokens(norm)

    plates = extract_plates(text)
    links = link_plates_to_vehicles(text)
    casualties = extract_casualties(norm, tokens)
    signal = any(_has(norm, tokens, kw) for kw in SIGNAL_KWS)

    result: dict[str, Any] = {
        "location_text": extract_location(text, allow_weak=(kind == "alarm")) if kind != "witness" else None,
        "vehicles": extract_vehicles(norm, tokens),
        "plates": [{"plate": p, "vehicle_type": links.get(p)} for p in plates],
        **casualties,
        "road_surface": _first_match(norm, tokens, ROAD_SURFACE),
        "light_condition": _first_match(norm, tokens, LIGHT),
        "weather": _first_match(norm, tokens, WEATHER),
        "spot_type": _first_match(norm, tokens, SPOT_TYPE),
        "traffic_control": "Traffic signal" if signal else None,
        "median_present": True if any(_has(norm, tokens, kw) for kw in DIVIDER_KWS) else None,
        "collision_type": _first_match(norm, tokens, COLLISION_TYPE),
        "alleged_violations": [v for v, kws in VIOLATIONS if any(_has(norm, tokens, kw) for kw in kws)],
        "hit_and_run": True if any(_has(norm, tokens, kw) for kw in HIT_AND_RUN) else None,
        "hospitals": extract_hospitals(text),
        "cctv_notes": extract_cctv(text),
    }
    if kind == "witness":
        # A witness's account is a lead, not a fact: keep only what helps the IO.
        result["location_text"] = None
    return result


FIELD_KEYS_SCALAR = [
    "location_text", "injured", "unconscious", "deaths", "severity", "road_surface",
    "light_condition", "weather", "spot_type", "traffic_control", "median_present",
    "collision_type", "hit_and_run",
]
FIELD_KEYS_LIST = ["vehicles", "plates", "alleged_violations", "hospitals", "cctv_notes"]


def is_empty(extracted: dict[str, Any]) -> bool:
    return not any(extracted.get(k) not in (None, [], "") for k in FIELD_KEYS_SCALAR + FIELD_KEYS_LIST)


# ---------------------------------------------------------------------------
# Spoken replies ("haan" / "nahi, number MP 07 HB 4512 hai")
# ---------------------------------------------------------------------------

YES_WORDS = {"haan", "han", "haa", "ha", "hanji", "haanji", "ji", "yes", "yeah", "yep", "ok", "okay", "sahi",
             "correct", "right", "theek", "thik", "bilkul", "confirm", "confirmed",
             "हाँ", "हां", "हा", "जी", "सही", "ठीक", "बिल्कुल"}
NO_WORDS = {"nahi", "nahin", "nai", "na", "no", "nope", "galat", "wrong", "incorrect", "badlo", "change",
            "नहीं", "नही", "ना", "गलत"}
_FILLERS = {"hai", "he", "ji", "is", "it", "that", "sab", "sabkuch", "yeh", "ye", "bilkul", "है", "यह", "सब"}


def interpret_reply(text: str) -> dict[str, Any]:
    """Classify a dictated reply to a read-back.

    Returns {"answer": "yes" | "no" | None, "details": str}. 'details' is any
    correction spoken after "nahi", e.g. "Nahi, number MP 07 HB 4512 hai."
    """
    cleaned = re.sub(r"[^\w\sऀ-ॿ]", " ", (text or "").lower()).split()
    if not cleaned:
        return {"answer": None, "details": ""}
    first = cleaned[0]
    two = " ".join(cleaned[:2])
    if first in NO_WORDS or two in {"not correct", "sahi nahi", "sahi nahin", "सही नहीं"}:
        lead = NO_WORDS | {"not", "correct", "sahi", "सही", "hai", "है", "ji", "जी"}
        words = re.split(r"(\s+)", text.strip())
        while words and re.sub(r"[^\wऀ-ॿ]", "", words[0].lower()) in lead | {""}:
            words.pop(0)
        rest = "".join(words).strip(" ,.!।-")
        return {"answer": "no", "details": rest}
    if first in YES_WORDS:
        return {"answer": "yes", "details": ""}
    return {"answer": None, "details": text.strip()}


def corrections_from_text(text: str) -> dict[str, Any]:
    """Fields actually mentioned in a spoken correction (nothing else is touched)."""
    extracted = parse_utterance(text, "scene")
    out: dict[str, Any] = {}
    for key in FIELD_KEYS_SCALAR + FIELD_KEYS_LIST:
        value = extracted.get(key)
        if value not in (None, [], ""):
            out[key] = value
    if "location_text" not in out:
        loc = extract_location(text, allow_weak=True)
        if loc:
            out["location_text"] = loc
    out.pop("injury_note", None)
    if out.get("severity") and not any(k in out for k in ("injured", "unconscious", "deaths")) \
            and not any(w in normalise(text) for w in SERIOUS_KWS):
        out.pop("severity")  # don't let a vague mention of 'ghayal' overwrite severity
    return out


# ---------------------------------------------------------------------------
# Read-back (what the app says aloud for the constable to confirm)
# ---------------------------------------------------------------------------

LABELS_HI = {
    "Wet": "गीली", "Dry": "सूखी", "Pothole": "गड्ढे वाली", "Mud/loose material": "कीचड़ वाली",
    "Under construction": "निर्माणाधीन", "Daylight": "दिन का उजाला", "Dark, no street light": "अंधेरा, लाइट नहीं",
    "Dark, street light on": "रात, लाइट जल रही", "Dawn/dusk": "सुबह या शाम", "Rain": "बारिश",
    "Fog/mist": "कोहरा", "Clear": "साफ़", "T-junction": "तिराहा", "Roundabout": "गोल चक्कर",
    "Four-arm junction": "चौराहा", "Bridge/flyover": "पुल", "Curve": "मोड़", "Straight road": "सीधी सड़क",
    "Overturned": "वाहन पलटा", "Hit pedestrian": "पैदल को टक्कर", "Head-on": "आमने-सामने",
    "Rear-end": "पीछे से टक्कर", "Side impact": "बगल से टक्कर", "Hit fixed object": "खंभे या पेड़ से टक्कर",
    "Fatal": "मृत्यु वाली", "Grievous injury": "गंभीर चोट", "Simple injury": "साधारण चोट", "No injury": "कोई चोट नहीं",
}


def spell_plate(plate: str) -> str:
    return " ".join(ch for ch in plate if ch != " ")


def readback(extracted: dict[str, Any], lang: str = "hi") -> str:
    """Spoken confirmation. Hindi (Devanagari) for Hindi/Hinglish/Bhojpuri speakers, else English."""
    if lang not in ("hi", "hinglish", "bho"):
        return readback_en(extracted)
    parts: list[str] = []
    if extracted.get("location_text"):
        parts.append(f"स्थान {extracted['location_text']}")
    if extracted.get("vehicles"):
        names = [f"{v['count']} {VEHICLE_HI.get(v['type'], v['type'])}" if v["count"] > 1
                 else VEHICLE_HI.get(v["type"], v["type"]) for v in extracted["vehicles"]]
        parts.append("वाहन " + ", ".join(names))
    for p in extracted.get("plates", []):
        parts.append(f"गाड़ी नंबर {spell_plate(p['plate'])}")
    counts = []
    if extracted.get("injured") is not None:
        counts.append(f"घायल {extracted['injured']}")
    if extracted.get("unconscious"):
        counts.append(f"बेहोश {extracted['unconscious']}")
    if extracted.get("deaths"):
        counts.append(f"मृत {extracted['deaths']}")
    if counts:
        parts.append(", ".join(counts))
    for key, prefix in [("road_surface", "सड़क"), ("light_condition", "रोशनी"), ("weather", "मौसम"),
                        ("spot_type", "जगह"), ("collision_type", "टक्कर")]:
        if extracted.get(key):
            parts.append(f"{prefix} {LABELS_HI.get(extracted[key], extracted[key])}")
    if extracted.get("alleged_violations"):
        parts.append("आरोप " + ", ".join(VIOLATION_HI.get(v, v) for v in extracted["alleged_violations"]))
    if extracted.get("hit_and_run"):
        parts.append("वाहन भाग गया")
    if extracted.get("hospitals"):
        parts.append("अस्पताल " + ", ".join(extracted["hospitals"]))
    if not parts:
        return "मुझे कोई जानकारी समझ नहीं आई। कृपया दोबारा बोलें।"
    return "मैंने लिखा: " + "। ".join(parts) + "। क्या यह सही है?"


def readback_en(extracted: dict[str, Any]) -> str:
    parts: list[str] = []
    if extracted.get("location_text"):
        parts.append(f"Location {extracted['location_text']}")
    if extracted.get("vehicles"):
        parts.append("Vehicles " + ", ".join(
            f"{v['count']} {v['type']}" if v["count"] > 1 else v["type"] for v in extracted["vehicles"]))
    for p in extracted.get("plates", []):
        parts.append(f"Number {spell_plate(p['plate'])}")
    for key, label in [("injured", "Injured"), ("unconscious", "Unconscious"), ("deaths", "Dead")]:
        if extracted.get(key) is not None and (key == "injured" or extracted.get(key)):
            parts.append(f"{label} {extracted[key]}")
    for key in ["road_surface", "light_condition", "weather", "spot_type", "collision_type"]:
        if extracted.get(key):
            parts.append(f"{key.replace('_', ' ').capitalize()}: {extracted[key]}")
    if extracted.get("alleged_violations"):
        parts.append("Alleged " + ", ".join(extracted["alleged_violations"]))
    if extracted.get("hit_and_run"):
        parts.append("Vehicle fled")
    if extracted.get("hospitals"):
        parts.append("Hospital " + ", ".join(extracted["hospitals"]))
    if not parts:
        return "I could not pick up any details. Please say it again."
    return "I recorded: " + ". ".join(parts) + ". Is this correct?"
