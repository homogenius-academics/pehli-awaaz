from app.parser import extract_plates, normalise, parse_utterance, readback


def test_alarm_hinglish():
    r = parse_utterance("Accident, Madhav Nagar chauraha. Truck aur scooter. Do ghayal, ek behosh.", "alarm")
    assert r["location_text"] == "Madhav Nagar chauraha"
    assert {v["type"] for v in r["vehicles"]} == {"Truck", "Two-wheeler"}
    assert r["injured"] == 2 and r["unconscious"] == 1
    assert r["severity"] == "Grievous injury"
    assert r["spot_type"] == "Four-arm junction"


def test_scene_plate_and_conditions():
    r = parse_utterance("Truck MP 07 HB 4521, laal rang, signal ke aage ruka. Scooter divider ke paas. "
                        "Road geela hai, light nahi hai.")
    assert r["plates"] == [{"plate": "MP 07 HB 4521", "vehicle_type": "Truck"}]
    assert r["road_surface"] == "Wet"
    assert r["light_condition"] == "Dark, no street light"
    assert r["traffic_control"] == "Traffic signal"
    assert r["median_present"] is True
    assert r["location_text"] is None  # "Road geela hai" is a condition, not a place


def test_devanagari_fatal():
    r = parse_utterance("हादसा, गांधी नगर चौराहा। ट्रक और बाइक की आमने-सामने टक्कर। दो घायल, एक की मौत।", "alarm")
    assert r["location_text"] == "गांधी नगर चौराहा"
    assert r["deaths"] == 1 and r["injured"] == 2
    assert r["severity"] == "Fatal"
    assert r["collision_type"] == "Head-on"


def test_spoken_plate_words():
    assert extract_plates("MP zero seven C D one two three four") == ["MP 07 CD 1234"]
    assert extract_plates("22 BH 1234 AA") == ["22 BH 1234 AA"]


def test_no_false_plates():
    assert extract_plates("BP 140 by 95") == []
    assert extract_plates("pick UP 2 log") == []


def test_hit_and_run_and_hospital():
    r = parse_utterance("Car peeche se takrai, driver bhaag gaya. Ghayal ko District Hospital bheja.")
    assert r["hit_and_run"] is True
    assert r["collision_type"] == "Rear-end"
    assert r["hospitals"] == ["District Hospital"]


def test_witness_is_allegation_only():
    r = parse_utterance("Truck laal batti tod ke aaya, scooter wale ko maara.", "witness")
    assert r["alleged_violations"] == ["Red light jumping"]
    assert r["location_text"] is None


def test_no_injury():
    r = parse_utterance("Koi ghayal nahi, sirf gaadi ko nuksaan.")
    assert r["injured"] == 0 and r["severity"] == "No injury"


def test_readback_spells_plate():
    r = parse_utterance("Truck MP 07 HB 4521")
    assert "M P 0 7 H B 4 5 2 1" in readback(r)
    assert readback(parse_utterance("")).startswith("मुझे")


def test_normalise_numbers():
    assert normalise("Do ghayal, ek behosh") == "2 ghayal, 1 behosh"
    assert normalise("दो घायल") == "2 घायल"


# --- Text as Wispr Flow delivers it: punctuated, capitalised, digits, English or Devanagari ---

def test_wispr_english_output():
    r = parse_utterance("There has been an accident at Madhav Nagar Chauraha. A truck and a scooter collided "
                        "head-on. Two people are injured, one person is unconscious.", "alarm")
    assert r["location_text"] == "Madhav Nagar Chauraha"
    assert r["injured"] == 2 and r["unconscious"] == 1
    assert r["collision_type"] == "Head-on"


def test_wispr_formatted_plate_and_conditions():
    r = parse_utterance("Truck MP-07-HB-4521 stopped beyond the signal. The road is wet and there are no street lights.")
    assert r["plates"][0]["plate"] == "MP 07 HB 4521"
    assert r["road_surface"] == "Wet" and r["light_condition"] == "Dark, no street light"


def test_wispr_hinglish_digits():
    r = parse_utterance("Accident, Madhav Nagar chauraha. Truck aur scooter, 2 ghayal, 1 behosh.", "alarm")
    assert r["injured"] == 2 and r["unconscious"] == 1


def test_killed_and_colour_words():
    r = parse_utterance("Two people were killed. A dark red car hit the scooter from behind.")
    assert r["deaths"] == 2 and r["severity"] == "Fatal"
    assert r["collision_type"] == "Rear-end"
    assert r["light_condition"] is None  # "dark red" is a colour, not the light


def test_interpret_reply():
    from app.parser import interpret_reply
    assert interpret_reply("Haan.")["answer"] == "yes"
    assert interpret_reply("हाँ, सही है।")["answer"] == "yes"
    assert interpret_reply("Nahi.") == {"answer": "no", "details": ""}
    assert interpret_reply("Nahi, number MP 07 HB 4512 hai.")["details"] == "number MP 07 HB 4512 hai"
    assert interpret_reply("Not correct, the road was dry.")["details"] == "the road was dry"
    assert interpret_reply("Truck MP 07")["answer"] is None


def test_corrections_only_mentioned_fields():
    from app.parser import corrections_from_text
    assert corrections_from_text("number MP 07 HB 4512 hai") == {"plates": [{"plate": "MP 07 HB 4512", "vehicle_type": None}]}
    assert corrections_from_text("the road was dry") == {"road_surface": "Dry"}
