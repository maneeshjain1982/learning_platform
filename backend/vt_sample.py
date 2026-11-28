"""A small sample test set (text only, no audio) and demo model outputs, so the dashboard can be tried before
real data is loaded. The outputs come from an imaginary "demo model": they are made up and labelled as such.
"""

from __future__ import annotations

import json

from .vt_metrics import normalise, slot_list

SAMPLE_NAME = "Sample: Hindi assistant commands (demo)"
SAMPLE_DESC = ("32 made-up commands across dialects, ages, environments and devices, to try the dashboard. "
               "No audio. Use 'Fill with demo outputs' on a new run. Too small for real decisions.")

# key, reference, intent, slots, metadata, demo ASR output, demo NLU intent (None = correct)
_M = lambda dialect, age, gender, area, env, device, style="command", l1="hindi", tags=(), spk="": {  # noqa: E731
    "dialect": dialect, "age": age, "gender": gender, "area": area, "environment": env, "device": device,
    "style": style, "l1": l1, "tags": list(tags), "speaker": spk}

ROWS = [
    ("s01", "कल सुबह सात बजे का अलार्म लगा दो", "alarm_set", {"date": "कल", "time": "सुबह सात बजे"},
     _M("standard", "18-30", "female", "metro", "quiet", "flagship", tags=["date-time", "numbers"], spk="p01"),
     "कल सुबह 7 बजे का अलार्म लगा दो", None),
    ("s02", "सुबह साढ़े छह बजे जगा देना", "alarm_set", {"time": "सुबह साढ़े छह बजे"},
     _M("bhojpuri", "46-60", "male", "rural", "home-tv-fan", "low-end-android", tags=["date-time", "numbers"], spk="p02"),
     "सुबह साढ़े छै बजे जगा देना", None),
    ("s03", "सारे अलार्म हटा दो", "alarm_remove", {},
     _M("haryanvi", "31-45", "male", "tier-2/3", "street-traffic", "low-end-android", spk="p03"),
     "सारे अलार्म हटा दो", None),
    ("s04", "मम्मी को कॉल करो", "call", {"contact": "मम्मी"},
     _M("standard", "13-17", "female", "metro", "home-tv-fan", "earphones", tags=["contact-name"], spk="p04"),
     "मम्मी को कॉल करो", None),
    ("s05", "रमेश भैया को फोन लगाओ", "call", {"contact": "रमेश भैया"},
     _M("awadhi", "60+", "male", "rural", "quiet", "low-end-android", tags=["contact-name"], spk="p05"),
     "रमेश भाई को फोन लगाओ", None),
    ("s06", "सुरेश को मैसेज भेजो कि मैं देर से आऊंगा", "send_message", {"contact": "सुरेश", "message": "मैं देर से आऊंगा"},
     _M("standard", "31-45", "male", "metro", "car", "bluetooth", tags=["contact-name"], spk="p06"),
     "सुरेश को मैसेज भेजो कि मैं देर से आऊंगा", None),
    ("s07", "प्रिया को व्हाट्सएप पे लिखो घर पहुँच गई", "send_message", {"contact": "प्रिया", "app": "व्हाट्सएप", "message": "घर पहुँच गई"},
     _M("standard", "18-30", "female", "metro", "train-bus", "earphones", tags=["contact-name", "app-name"], spk="p07"),
     "प्रिया को whatsapp पे लिखो घर पहुंच गयी", None),
    ("s08", "अरिजीत सिंह के गाने चलाओ", "play_music", {"artist": "अरिजीत सिंह"},
     _M("bambaiya", "18-30", "male", "metro", "crowd-loudspeaker", "flagship", tags=["media-title"], spk="p08"),
     "अरिजीत सिंग के गाने चलाओ", None),
    ("s09", "कोई भजन लगा दो", "play_music", {"genre": "भजन"},
     _M("braj", "60+", "female", "tier-2/3", "home-tv-fan", "far-field", spk="p09"),
     "कोई भजन लगा दो", None),
    ("s10", "play some old hindi songs", "play_music", {"genre": "old hindi songs"},
     _M("standard", "31-45", "female", "metro", "quiet", "flagship", l1="punjabi", spk="p10"),
     "play some old hindi songs", None),
    ("s11", "आज दिल्ली का मौसम कैसा है", "weather_query", {"date": "आज", "place": "दिल्ली"},
     _M("standard", "46-60", "male", "metro", "quiet", "flagship", tags=["place"], spk="p11"),
     "आज दिल्ली का मौसम कैसा है", None),
    ("s12", "कल पटना में बारिश होगी का", "weather_query", {"date": "कल", "place": "पटना"},
     _M("magahi", "31-45", "male", "tier-2/3", "market", "low-end-android", tags=["place"], spk="p12"),
     "कल पटना में बारिश होगी क्या", None),
    ("s13", "आवाज़ थोड़ी तेज़ करो", "volume_up", {},
     _M("standard", "60+", "female", "metro", "home-tv-fan", "far-field", spk="p13"),
     "आवाज थोड़ी तेज करो", None),
    ("s14", "वॉल्यूम कम कर दो ना", "volume_down", {},
     _M("kolkata", "18-30", "female", "metro", "home-tv-fan", "flagship", l1="bengali", spk="p14"),
     "वॉल्यूम कम कर दो ना", "volume_up"),
    ("s15", "टॉर्च जला दो", "torch_on", {},
     _M("bundeli", "13-17", "male", "rural", "quiet", "low-end-android", spk="p15"),
     "टॉर्च चला दो", None),
    ("s16", "वाईफाई बंद कर", "wifi_off", {},
     _M("haryanvi", "18-30", "male", "tier-2/3", "street-traffic", "low-end-android", spk="p16"),
     "वाईफाई बंद कर", None),
    ("s17", "ब्लूटूथ ऑन करो", "bluetooth_on", {},
     _M("dakhini", "31-45", "male", "metro", "car", "car", l1="telugu", spk="p17"),
     "ब्लू टूथ ऑन करो", None),
    ("s18", "यूट्यूब खोलो", "open_app", {"app": "यूट्यूब"},
     _M("standard", "6-12", "male", "metro", "home-tv-fan", "flagship", tags=["app-name"], spk="p18"),
     "यूट्यूब खोलो", None),
    ("s19", "फोनपे खोल दो", "open_app", {"app": "फोनपे"},
     _M("rajasthani", "46-60", "male", "rural", "market", "low-end-android", tags=["app-name"], spk="p19"),
     "फोन पे खोल दो", None),
    ("s20", "नज़दीकी पेट्रोल पंप का रास्ता बताओ", "navigation", {"place": "पेट्रोल पंप"},
     _M("standard", "31-45", "male", "tier-2/3", "car", "car", tags=["place"], spk="p20"),
     "नजदीकी पेट्रोल पंप का रास्ता बताओ", None),
    ("s21", "लखनऊ स्टेशन कैसे जाएं", "navigation", {"place": "लखनऊ स्टेशन"},
     _M("awadhi", "18-30", "female", "tier-2/3", "train-bus", "earphones", tags=["place"], spk="p21"),
     "लखनऊ स्टेशन कैसे जायें", None),
    ("s22", "शाम पांच बजे दवाई की याद दिलाना", "reminder_set", {"time": "शाम पांच बजे", "label": "दवाई"},
     _M("standard", "60+", "female", "tier-2/3", "quiet", "low-end-android", tags=["date-time", "numbers"], spk="p22"),
     "शाम पांच बजे दवाई की याद दिलाना", None),
    ("s23", "परसों दस बजे मीटिंग का रिमाइंडर लगाओ", "reminder_set", {"date": "परसों", "time": "दस बजे", "label": "मीटिंग"},
     _M("standard", "31-45", "male", "metro", "quiet", "flagship", l1="marathi", tags=["date-time", "numbers"], spk="p23"),
     "परसो दस बजे मीटिंग का रिमाइंडर लगाओ", None),
    ("s24", "आज का क्रिकेट स्कोर क्या है", "sports_query", {"sport": "क्रिकेट", "date": "आज"},
     _M("chhattisgarhi", "18-30", "male", "rural", "crowd-loudspeaker", "low-end-android", spk="p24"),
     "आज का क्रिकेट स्कोर", None),
    ("s25", "दीवाली कब है इस बार", "calendar_query", {"event": "दीवाली"},
     _M("malvi", "46-60", "female", "tier-2/3", "home-tv-fan", "far-field", spk="p25"),
     "दिवाली कब है इस बार", None),
    ("s26", "पांच सौ रुपये मोनू को भेज दो", "payment_send", {"amount": "पांच सौ रुपये", "contact": "मोनू"},
     _M("bhojpuri", "31-45", "male", "rural", "market", "low-end-android", tags=["currency", "numbers", "contact-name"], spk="p26"),
     "पांच सौ रुपए मोनू को भेज दो", None),
    ("s27", "ज़रा बैटरी कितनी बची है बताना", "battery_query", {},
     _M("standard", "46-60", "male", "metro", "quiet", "flagship", l1="tamil", spk="p27"),
     "जरा बैटरी कितनी बची है बताना", None),
    ("s28", "म्हारे वास्ते एक चुटकुला सुणाओ", "joke", {},
     _M("rajasthani", "60+", "male", "rural", "quiet", "low-end-android", spk="p28"),
     "म्हारे वास्ते एक चुटकुला सुनाओ", "oos"),
    ("s29", "तुम्हारा नाम क्या है", "oos", {},
     _M("standard", "6-12", "female", "metro", "home-tv-fan", "flagship", spk="p29"),
     "तुम्हारा नाम क्या है", None),
    ("s30", "मेरे लिए बिरयानी बना दो", "oos", {},
     _M("dakhini", "18-30", "female", "metro", "quiet", "flagship", l1="telugu", spk="p30"),
     "मेरे लिए बिरयानी बना दो", "play_music"),
    ("s31", "", "oos", {},
     _M("standard", "", "", "metro", "street-traffic", "low-end-android", style="", tags=["noise-only"], spk=""),
     "हां", None),
    ("s32", "नौ बजे वाला अलार्म बंद कर दो", "alarm_remove", {"time": "नौ बजे"},
     _M("kolkata", "31-45", "male", "metro", "home-tv-fan", "bluetooth", l1="bengali", tags=["date-time", "numbers"], spk="p31"),
     "नौ बजे वाला अलार्म", None),
]

_LATENCY = [620, 880, 540, 470, 1210, 760, 930, 1040, 690, 510, 580, 1330, 720, 640, 590, 610, 980, 450, 1120, 860,
            900, 700, 650, 1500, 820, 1270, 560, 1180, 480, 530, 400, 950]


def items() -> list[dict]:
    out = []
    for key, text, intent, slots, meta, *_ in ROWS:
        out.append({"id": key, "text": text, "intent": intent, "slots": slots, **{k: v for k, v in meta.items() if v not in ("", [])}})
    return out


def demo_outputs(mode: str) -> str:
    """JSONL outputs of the imaginary demo model for one mode."""
    lines = []
    for i, (key, text, intent, slots, _meta, hyp, wrong_intent) in enumerate(ROWS):
        if mode == "asr":
            rec = {"id": key, "text": hyp}
        elif mode == "nlu":
            rec = {"id": key, "intent": wrong_intent or intent, "slots": slots, "confidence": 0.62 if wrong_intent else 0.93}
        else:
            # The demo NLU sees the ASR output, so slot values the ASR got wrong are lost.
            nh = normalise(hyp)
            kept = [s for s in slot_list(slots) if normalise(s["value"]) and normalise(s["value"]) in nh]
            e2e_intent = wrong_intent or intent
            if key == "s32":  # the command was cut off, so "remove" never reached NLU
                e2e_intent = "alarm_query"
            rec = {"id": key, "text": hyp, "intent": e2e_intent, "slots": kept, "latency_ms": _LATENCY[i]}
        lines.append(json.dumps(rec, ensure_ascii=False))
    return "\n".join(lines)
