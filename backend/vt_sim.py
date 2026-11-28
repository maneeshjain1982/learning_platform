"""End-to-end simulation for learning: a toy ASR that makes realistic Hindi errors depending on the speaker and
conditions, a toy keyword NLU, and the real scoring code. Deterministic for a given seed.

Nothing here is a real model. It exists to show how noise, device, accent and age turn into ASR errors, how the
normaliser changes WER, how ASR errors do (or don't) break the NLU, and how failures are attributed.
"""

from __future__ import annotations

import random

from . import vt_metrics as M

BASE = 0.02
ENV = {"quiet": 0.0, "home-tv-fan": 0.05, "car": 0.07, "street-traffic": 0.12, "market": 0.12, "train-bus": 0.14,
       "crowd-loudspeaker": 0.18}
DEVICE = {"flagship": 0.0, "earphones": 0.02, "low-end-android": 0.05, "car": 0.05, "bluetooth": 0.06,
          "far-field": 0.10, "phone-8khz": 0.12}
AGE = {"6-12": 0.06, "13-17": 0.02, "18-30": 0.0, "31-45": 0.0, "46-60": 0.01, "60+": 0.05}
STYLE = {"command": 0.0, "read": 0.0, "conversational": 0.02, "hesitant": 0.04, "fast": 0.05, "loud": 0.01,
         "whisper": 0.10}
DEVICE_MS = {"far-field": 150, "phone-8khz": 200, "bluetooth": 120, "car": 80, "low-end-android": 60}
NETWORK_MS = {"low-end-android": 250, "phone-8khz": 300}

# Sound-alike swaps an ASR commonly makes in Hindi (applied to the first match in a word).
SOUND_SWAPS = [
    ("ढ़", "ड", "retroflex flap heard as ड"), ("ड़", "र", "retroflex flap heard as र"),
    ("भ", "ब", "aspiration lost (भ→ब)"), ("घ", "ग", "aspiration lost (घ→ग)"), ("ध", "द", "aspiration lost (ध→द)"),
    ("ठ", "ट", "aspiration lost (ठ→ट)"), ("थ", "त", "aspiration lost (थ→त)"), ("ख", "क", "aspiration lost (ख→क)"),
    ("फ", "प", "aspiration lost (फ→प)"), ("छ", "च", "aspiration lost (छ→च)"), ("झ", "ज", "aspiration lost (झ→ज)"),
    ("ष", "स", "sibilants merged (ष→स)"), ("श", "स", "sibilants merged (श→स)"), ("ण", "न", "nasal merged (ण→न)"),
    ("ै", "े", "vowel length (ै→े)"), ("ी", "ि", "vowel length (ी→ि)"), ("ू", "ु", "vowel length (ू→ु)"),
    ("ं", "", "nasal dropped"), ("ा", "", "vowel dropped"),
]
WORD_SWAPS = {"सिंह": "सिंग", "भैया": "भाई", "बजे": "बज", "छह": "छै", "साढ़े": "साडे", "दीवाली": "दिवाली",
              "क्या": "का", "का": "क्या", "परसों": "परसो", "सुणाओ": "सुनाओ", "जलाओ": "चलाओ", "जला": "चला",
              "म्हारे": "मेरे", "बा": "है", "सै": "है"}
DEVANAGARI_NUM = {w: str(n) for n, w in enumerate(M._NUM_WORDS) if w != "दो"}  # दो is usually "give" in commands
LATIN = {w: e for w, e in M._LOANWORDS.items()}
FILLERS = ["अ", "हाँ", "मतलब", "उम्म"]


def factors(c: dict) -> dict[str, float]:
    f = {"base": BASE, "noise": ENV.get(c.get("environment", ""), 0.0), "device": DEVICE.get(c.get("device", ""), 0.0),
         "accent": 0.0 if c.get("dialect", "standard") in ("", "standard") else 0.05,
         "second language": 0.04 if c.get("l1", "hindi") not in ("", "hindi") else 0.0,
         "age": AGE.get(c.get("age", ""), 0.0), "speaking style": STYLE.get(c.get("style", ""), 0.0)}
    return {k: v for k, v in f.items() if v > 0}


def _pick_reason(rng: random.Random, f: dict[str, float]) -> str:
    keys = [k for k in f if k != "base"] or ["base"]
    return rng.choices(keys, weights=[f[k] for k in keys])[0]


def _sound_swap(word: str) -> tuple[str, str] | None:
    if word in WORD_SWAPS:
        return WORD_SWAPS[word], f"sound-alike word ({word}→{WORD_SWAPS[word]})"
    for a, b, why in SOUND_SWAPS:
        if a in word and len(word.replace(a, b, 1)) > 0:
            new = word.replace(a, b, 1)
            if new != word and new.strip():
                return new, why
    return None


def simulate_asr(text: str, c: dict, seed: int = 1) -> dict:
    """A transcript with errors whose rate depends on the conditions. Returns the transcript and what happened."""
    f = factors(c)
    p = min(0.6, sum(f.values()))
    rng = random.Random(f"{seed}|{text}|{sorted(c.items())}")
    words = (text or "").split()
    out, events = [], []
    if not words:  # a noise-only clip: noise can be "heard" as a word
        if rng.random() < min(0.9, f.get("noise", 0) * 4 + 0.1):
            w = rng.choice(FILLERS)
            out.append(w)
            events.append({"kind": "insertion", "ref": None, "hyp": w, "why": "noise heard as speech"})
        return {"text": " ".join(out), "events": events, "error_rate": p, "factors": f}

    # Endpointing: in noise the system may stop listening before the speaker finishes.
    cut = 0
    if len(words) > 3 and rng.random() < min(0.35, f.get("noise", 0) * 1.5 + f.get("device", 0) * 0.5):
        cut = rng.randint(1, min(3, len(words) - 2))
    keep = words[:len(words) - cut] if cut else words
    for i, w in enumerate(keep):
        bare = w.strip("।,.?!")
        # Harmless spelling choices: digits for number words, Latin for English loanwords.
        if bare in DEVANAGARI_NUM and rng.random() < 0.5:
            out.append(DEVANAGARI_NUM[bare])
            events.append({"kind": "style", "ref": bare, "hyp": DEVANAGARI_NUM[bare], "why": "wrote the number as digits (not an error after normalising)"})
            continue
        if bare in LATIN and rng.random() < 0.4:
            out.append(LATIN[bare])
            events.append({"kind": "style", "ref": bare, "hyp": LATIN[bare], "why": "wrote the English word in Latin script (not an error after normalising)"})
            continue
        if rng.random() < p:
            reason = _pick_reason(rng, f)
            if (len(bare) <= 2 and rng.random() < 0.6) or rng.random() < 0.2:
                events.append({"kind": "deletion", "ref": bare, "hyp": None, "why": f"{reason}: word not heard"})
                continue
            swap = _sound_swap(bare)
            if swap:
                out.append(swap[0])
                events.append({"kind": "substitution", "ref": bare, "hyp": swap[0], "why": f"{reason}: {swap[1]}"})
                continue
            events.append({"kind": "deletion", "ref": bare, "hyp": None, "why": f"{reason}: word not heard"})
            continue
        out.append(bare)
        if c.get("style") == "hesitant" and i == 0 and rng.random() < 0.7:
            out.insert(0, "अ")
            events.append({"kind": "insertion", "ref": None, "hyp": "अ", "why": "speaking style: filler kept in the transcript"})
    if rng.random() < p * 0.4:
        w = rng.choice(FILLERS)
        out.insert(rng.randint(0, len(out)), w)
        events.append({"kind": "insertion", "ref": None, "hyp": w, "why": f"{_pick_reason(rng, f)}: extra word"})
    if cut:
        events.append({"kind": "cut-off", "ref": " ".join(words[-cut:]), "hyp": None,
                       "why": f"endpointing: stopped listening early, last {cut} word{'s' if cut > 1 else ''} lost"})
    return {"text": " ".join(out), "events": events, "error_rate": p, "factors": f}


# ---------------------------------------------------------------- toy NLU

_RULES_RAW = [
    ("alarm_remove", [["अलार्म", "alarm"], ["हटा", "बंद", "delete", "off"]]),
    ("alarm_set", [["अलार्म", "alarm", "जगा"]]),
    ("reminder_set", [["याद", "रिमाइंडर", "reminder"]]),
    ("payment_send", [["रुपए", "रुपये", "पैसे"], ["भेज"]]),
    ("open_app", [["खोल"]]),
    ("send_message", [["मैसेज", "message", "लिखो"]]),
    ("call", [["कॉल", "call", "फोन", "phone"]]),
    ("play_music", [["गाने", "गाना", "भजन", "music", "songs", "song", "play"]]),
    ("weather_query", [["मौसम", "बारिश"]]),
    ("volume_down", [["आवाज", "volume"], ["कम", "धीम"]]),
    ("volume_up", [["आवाज", "volume"], ["तेज", "बढ़ा", "ज्यादा"]]),
    ("torch_on", [["टॉर्च", "torch"]]),
    ("wifi_off", [["वाईफाई", "wifi"], ["बंद", "off"]]),
    ("bluetooth_on", [["ब्लूटूथ", "bluetooth"]]),
    ("navigation", [["रास्ता", "जाएं", "जाए", "नक्शा", "map"]]),
    ("sports_query", [["स्कोर", "score", "क्रिकेट", "मैच"]]),
    ("calendar_query", [["कब"], ["है"]]),
    ("battery_query", [["बैटरी", "battery"]]),
    ("joke", [["चुटकुला"]]),
]
_RULES: list[tuple[str, list[list[str]]]] = []


def _rules():
    if not _RULES:
        for intent, groups in _RULES_RAW:
            _RULES.append((intent, [[M.normalise(k) for k in g] for g in groups]))
    return _RULES


def toy_nlu(text: str, gold_slots=()) -> dict:
    """Keyword rules over the normalised text (prefix match, so लगा matches लगाओ). Slots are 'found' when all words
    of the gold value appear in the text: a stand-in for a real slot tagger."""
    ws = M.words(text)
    hit = lambda k: any(w.startswith(k) for w in ws)  # noqa: E731
    intent, matched = "oos", []
    for name, groups in _rules():
        found = [next((k for k in g if hit(k)), None) for g in groups]
        if all(found):
            intent, matched = name, [k for k in found if k]
            break
    slots = []
    for s in M.slot_list(gold_slots):
        need = M.words(s["value"])
        if need and all(n in ws for n in need):
            slots.append({"name": s["name"], "value": s["value"]})
    conf = 0.5 if intent == "oos" else (0.92 if len(matched) > 1 or len(ws) <= 4 else 0.78)
    return {"intent": intent, "slots": slots, "confidence": conf, "keywords": matched}


# ---------------------------------------------------------------- one utterance, all stages

def simulate(text: str, intent: str, slots, conditions: dict, seed: int = 1) -> dict:
    gold_slots = M.slot_list(slots)
    asr = simulate_asr(text, conditions, seed)
    asr_score = M.score_asr(text, asr["text"], [s["value"] for s in gold_slots])
    nlu_gold = toy_nlu(text, gold_slots)
    nlu_hyp = toy_nlu(asr["text"], gold_slots)
    s_gold = M.score_nlu(intent, gold_slots, nlu_gold["intent"], nlu_gold["slots"]) if intent else None
    s_hyp = M.score_nlu(intent, gold_slots, nlu_hyp["intent"], nlu_hyp["slots"]) if intent else None
    rng = random.Random(f"lat|{seed}|{text}|{sorted(conditions.items())}")
    dev = conditions.get("device", "")
    asr_ms = (250 + 45 * len(text.split()) + DEVICE_MS.get(dev, 0)) * rng.uniform(0.85, 1.15)
    nlu_ms = 40 * rng.uniform(0.8, 1.2)
    net_ms = NETWORK_MS.get(dev, 150) * rng.uniform(0.8, 1.3)
    success = bool(s_hyp and s_hyp["exact"])
    asr_ok = asr_score["exact"]
    if not s_hyp:
        bucket = ""
    elif success:
        bucket = "harmless_asr" if not asr_ok else ""
    elif s_gold["exact"]:
        bucket = "asr"
    else:
        bucket = "nlu" if asr_ok else "both"
    return {
        "conditions": conditions, "seed": seed,
        "asr": {**asr, "score": {k: asr_score[k] for k in ("ref_n", "err", "sub", "del", "ins", "raw_err", "raw_n", "char_err", "char_n", "cut_off", "exact", "ops")},
                "raw_ref": M.normalise(text, full=False), "raw_hyp": M.normalise(asr["text"], full=False),
                "norm_ref": M.normalise(text), "norm_hyp": M.normalise(asr["text"])},
        "nlu_gold": {**nlu_gold, "score": s_gold}, "nlu_hyp": {**nlu_hyp, "score": s_hyp},
        "latency": {"asr": round(asr_ms), "nlu": round(nlu_ms), "network": round(net_ms), "total": round(asr_ms + nlu_ms + net_ms)},
        "success": success, "bucket": bucket,
    }


def item_conditions(meta: dict, overrides: dict) -> dict:
    keys = ("environment", "device", "dialect", "l1", "age", "style")
    c = {k: str(meta.get(k) or "") for k in keys}
    c.update({k: v for k, v in overrides.items() if k in keys and v})
    return c

