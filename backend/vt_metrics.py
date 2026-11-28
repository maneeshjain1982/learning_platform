"""Scoring for Voice Testing: the Hindi text normaliser, ASR / NLU / end-to-end metrics, breakdowns by group,
confidence intervals and paired comparison. Pure Python, no network, deterministic (fixed random seed).
"""

from __future__ import annotations

import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from typing import Iterable

NORMALISER_VERSION = "hi-norm-v1"

# ---------------------------------------------------------------- Hindi text normaliser

_PUNCT = re.compile(r"[।॥.,!?;:\"'“”‘’()\[\]{}<>/\\|_*#~`^+=…-]+")
_SPACES = re.compile(r"\s+")
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_ZW = dict.fromkeys(map(ord, "‌‍﻿"), None)
_NUKTA = "़"

# Single-word Hindi numbers 0-100. Both sides of a comparison are normalised the same way, so "सात" and "7" match.
_NUM_WORDS = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस "
    "इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस "
    "सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास "
    "इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ "
    "अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी "
    "बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे "
    "सत्तानवे अट्ठानवे निन्यानवे सौ"
).split()
_NUM_VARIANTS = {"छः": 6, "छे": 6, "पांच": 5, "पन्द्रह": 15, "चवालिस": 44}

# Common English words written in Devanagari -> Latin, so "मोबाइल" and "mobile" count as the same word.
_LOANWORDS = {
    "मोबाइल": "mobile", "फ़ोन": "phone", "फोन": "phone", "अलार्म": "alarm", "टाइमर": "timer", "रिमाइंडर": "reminder",
    "मैसेज": "message", "मेसेज": "message", "कॉल": "call", "काल": "call", "सेट": "set", "वॉल्यूम": "volume",
    "वोल्यूम": "volume", "ब्लूटूथ": "bluetooth", "वाईफाई": "wifi", "वाइफाई": "wifi", "कैमरा": "camera", "ऐप": "app",
    "एप": "app", "म्यूज़िक": "music", "म्यूजिक": "music", "प्लीज़": "please", "प्लीज": "please", "ऑन": "on", "ऑफ": "off",
    "ऑफ़": "off", "नंबर": "number", "टाइम": "time", "ओके": "ok", "हेलो": "hello", "हैलो": "hello", "बैटरी": "battery",
    "स्क्रीन": "screen", "ब्राइटनेस": "brightness", "नोटिफिकेशन": "notification", "मोड": "mode", "टॉर्च": "torch",
    "फ्लैशलाइट": "flashlight", "लोकेशन": "location", "वीडियो": "video", "फोटो": "photo", "फ़ोटो": "photo",
    "मैप": "map", "यूट्यूब": "youtube", "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp", "सेटिंग": "setting",
    "सेटिंग्स": "settings", "डेटा": "data", "इंटरनेट": "internet", "गूगल": "google", "रिंगटोन": "ringtone",
    "साइलेंट": "silent", "वाइब्रेट": "vibrate", "प्ले": "play", "पॉज़": "pause", "स्टॉप": "stop", "नेक्स्ट": "next",
}


def _fold(word: str) -> str:
    """Spelling folds: no nukta, chandrabindu -> anusvara, final यी/ये -> ई/ए (गयी = गई, लिये = लिए)."""
    word = word.replace(_NUKTA, "").replace("ँ", "ं")
    if len(word) > 2 and word.endswith("यी"):
        word = word[:-2] + "ई"
    elif len(word) > 2 and word.endswith("ये"):
        word = word[:-2] + "ए"
    return word


def _nfc(text: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", text or "").translate(_ZW))


_NUM_MAP: dict[str, str] = {}
_LOAN_MAP: dict[str, str] = {}


def _maps():
    if not _NUM_MAP:
        for n, w in enumerate(_NUM_WORDS):
            _NUM_MAP[_fold(_nfc(w))] = str(n)
        for w, n in _NUM_VARIANTS.items():
            _NUM_MAP[_fold(_nfc(w))] = str(n)
        for w, e in _LOANWORDS.items():
            _LOAN_MAP[_fold(_nfc(w))] = e
    return _NUM_MAP, _LOAN_MAP


def normalise(text: str, *, full: bool = True) -> str:
    """`full=False` is the "raw" scoring text: Unicode NFC, no punctuation, lower case, single spaces.
    `full=True` adds the Hindi folds: digits, spelling variants, number words and English loanwords."""
    t = _nfc(text).lower()
    t = _PUNCT.sub(" ", t)
    t = _SPACES.sub(" ", t).strip()
    if not full or not t:
        return t
    nums, loans = _maps()
    out = []
    for w in t.translate(_DEV_DIGITS).split():
        w = _fold(w)
        out.append(nums.get(w) or loans.get(w) or w)
    return " ".join(out)


def words(text: str, *, full: bool = True) -> list[str]:
    return normalise(text, full=full).split()


def chars(text: str) -> list[str]:
    """Characters for CER: each letter keeps its vowel signs and virama (ि, ा, ्), so कि is one unit, not two."""
    out: list[str] = []
    for ch in normalise(text).replace(" ", ""):
        if out and unicodedata.category(ch).startswith("M"):
            out[-1] += ch
        else:
            out.append(ch)
    return out


def is_latin(word: str) -> bool:
    return bool(word) and all(c.isascii() for c in word) and any(c.isalpha() for c in word)


# ---------------------------------------------------------------- alignment

def align(ref: list[str], hyp: list[str]) -> list[tuple[str, str | None, str | None]]:
    """Levenshtein alignment. Returns ops: ("ok"|"sub"|"del"|"ins", ref_word, hyp_word)."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri, row, prev = ref[i - 1], d[i], d[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prev[j - 1] + (ri != hyp[j - 1]), prev[j] + 1, row[j - 1] + 1)
    ops = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append(("ok" if ref[i - 1] == hyp[j - 1] else "sub", ref[i - 1], hyp[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and d[i][j] == d[i - 1][j] + 1:
            ops.append(("del", ref[i - 1], None))
            i -= 1
        else:
            ops.append(("ins", None, hyp[j - 1]))
            j -= 1
    ops.reverse()
    return ops


def edit_counts(ops) -> dict[str, int]:
    c = Counter(o[0] for o in ops)
    return {"sub": c["sub"], "del": c["del"], "ins": c["ins"], "ok": c["ok"]}


# ---------------------------------------------------------------- per-item scoring

def slot_list(slots) -> list[dict]:
    """Slots as [{name, value, norm?}] from a dict {name: value}, a list of dicts, or "name=value; name=value"."""
    if not slots:
        return []
    if isinstance(slots, str):
        slots = [dict(zip(("name", "value"), (p.split("=", 1) + [""])[:2])) for p in re.split(r"[;\n]", slots) if "=" in p]
    if isinstance(slots, dict):
        slots = [{"name": k, "value": v} for k, v in slots.items()]
    out = []
    for s in slots:
        if isinstance(s, dict) and str(s.get("name", "")).strip():
            d = {"name": str(s["name"]).strip(), "value": str(s.get("value", "")).strip()}
            if s.get("norm"):
                d["norm"] = str(s["norm"]).strip()
            out.append(d)
    return out


def _slot_key(s: dict) -> tuple[str, str]:
    return (s["name"].lower(), s.get("norm") or normalise(s["value"]))


def slot_match(gold: list[dict], pred: list[dict]) -> tuple[int, int, int]:
    """(true positives, gold count, predicted count). A slot matches on name + normalised value (or `norm`)."""
    g = Counter(_slot_key(s) for s in gold)
    p = Counter(_slot_key(s) for s in pred)
    # A canonical `norm` on only one side: also try plain values.
    tp = sum((g & p).values())
    if tp < min(len(gold), len(pred)):
        g2 = Counter((s["name"].lower(), normalise(s["value"])) for s in gold)
        p2 = Counter((s["name"].lower(), normalise(s["value"])) for s in pred)
        tp = max(tp, sum((g2 & p2).values()))
    return tp, len(gold), len(pred)


OOS = {"oos", "out_of_scope", "out-of-scope", "none", "unsupported"}


def is_oos(intent: str | None) -> bool:
    return (intent or "").strip().lower() in OOS


def score_asr(ref_text: str, hyp_text: str, entity_values: Iterable[str] = ()) -> dict:
    raw_ref, raw_hyp = words(ref_text, full=False), words(hyp_text, full=False)
    ref, hyp = words(ref_text), words(hyp_text)
    ops = align(ref, hyp)
    c = edit_counts(ops)
    raw_c = edit_counts(align(raw_ref, raw_hyp))
    rc, hc = chars(ref_text), chars(hyp_text)
    cc = edit_counts(align(rc, hc))
    ent = set()
    for v in entity_values:
        ent.update(words(v))
    ent_n = ent_err = hi_n = hi_err = en_n = en_err = 0
    for op, r, _h in ops:
        if r is None:
            continue
        wrong = op != "ok"
        if r in ent:
            ent_n += 1
            ent_err += wrong
        if is_latin(r):
            en_n += 1
            en_err += wrong
        else:
            hi_n += 1
            hi_err += wrong
    # Possible early cut-off: the transcript ends but the last reference words were all deleted.
    tail = 0
    for op, _r, _h in reversed(ops):
        if op != "del":
            break
        tail += 1
    return {
        "ref_n": len(ref), "err": c["sub"] + c["del"] + c["ins"], **c,
        "raw_n": len(raw_ref), "raw_err": raw_c["sub"] + raw_c["del"] + raw_c["ins"],
        "char_n": len(rc), "char_err": cc["sub"] + cc["del"] + cc["ins"],
        "ent_n": ent_n, "ent_err": ent_err, "hi_n": hi_n, "hi_err": hi_err, "en_n": en_n, "en_err": en_err,
        "hyp_n": len(hyp), "cut_off": tail > 0 and len(ref) > 0 and tail < len(ref),
        "exact": c["sub"] + c["del"] + c["ins"] == 0,
        "ops": [[o, r, h] for o, r, h in ops],
    }


def score_nlu(gold_intent: str, gold_slots, pred_intent: str | None, pred_slots, confidence=None) -> dict:
    g, p = slot_list(gold_slots), slot_list(pred_slots)
    tp, gn, pn = slot_match(g, p)
    intent_ok = (pred_intent or "").strip().lower() == (gold_intent or "").strip().lower()
    return {"intent_ok": intent_ok, "slot_tp": tp, "slot_gold": gn, "slot_pred": pn,
            "exact": intent_ok and tp == gn == pn,
            "gold_intent": gold_intent, "pred_intent": pred_intent or "",
            "gold_oos": is_oos(gold_intent), "pred_oos": is_oos(pred_intent),
            "confidence": _num(confidence)}


def _num(v):
    try:
        return None if v is None or v == "" else float(v)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- aggregation

def ratio(num: float, den: float) -> float | None:
    return None if not den else num / den


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def boot_ratio(pairs: list[tuple[float, float]], iters: int = 200, seed: int = 7) -> tuple[float, float] | None:
    """95% bootstrap interval for sum(num)/sum(den) over items (e.g. WER = errors / reference words)."""
    if len(pairs) < 2:
        return None
    rng = random.Random(seed)
    n = len(pairs)
    stats = []
    for _ in range(iters):
        s = rng.choices(pairs, k=n)
        den = sum(b for _, b in s)
        if den:
            stats.append(sum(a for a, _ in s) / den)
    if not stats:
        return None
    stats.sort()
    return (stats[int(0.025 * (len(stats) - 1))], stats[int(0.975 * (len(stats) - 1))])


def percentile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    v = sorted(vals)
    k = (len(v) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def asr_summary(scores: list[dict]) -> dict:
    s = lambda k: sum(x[k] for x in scores)  # noqa: E731
    silent = [x for x in scores if x["ref_n"] == 0]
    return {
        "n": len(scores),
        "wer": ratio(s("err"), s("ref_n")),
        "wer_ci": boot_ratio([(x["err"], x["ref_n"]) for x in scores]),
        "raw_wer": ratio(s("raw_err"), s("raw_n")),
        "cer": ratio(s("char_err"), s("char_n")),
        "entity_wer": ratio(s("ent_err"), s("ent_n")),
        "hindi_wer": ratio(s("hi_err"), s("hi_n")),
        "english_wer": ratio(s("en_err"), s("en_n")),
        "sub": s("sub"), "del": s("del"), "ins": s("ins"), "ref_words": s("ref_n"),
        "sentence_acc": ratio(sum(x["exact"] for x in scores if x["ref_n"]), len(scores) - len(silent)),
        "silence_items": len(silent),
        "silence_false_words": ratio(sum(x["hyp_n"] for x in silent), len(silent)),
        "cut_off": sum(x["cut_off"] for x in scores),
    }


def nlu_summary(scores: list[dict]) -> dict:
    n = len(scores)
    k_int = sum(x["intent_ok"] for x in scores)
    k_ex = sum(x["exact"] for x in scores)
    tp, gn, pn = (sum(x[k] for x in scores) for k in ("slot_tp", "slot_gold", "slot_pred"))
    prec, rec = ratio(tp, pn), ratio(tp, gn)
    f1 = None if prec is None or rec is None else (0.0 if prec + rec == 0 else 2 * prec * rec / (prec + rec))
    # Macro F1 over gold intents.
    per = defaultdict(lambda: [0, 0, 0])  # tp, gold, pred
    for x in scores:
        g, p = x["gold_intent"].lower(), x["pred_intent"].lower()
        per[g][1] += 1
        per[p][2] += 1
        if g == p:
            per[g][0] += 1
    f1s = []
    for intent, (t, g, p) in per.items():
        if g:
            pr, rc = (t / p if p else 0.0), t / g
            f1s.append(0.0 if pr + rc == 0 else 2 * pr * rc / (pr + rc))
    conf = Counter((x["gold_intent"], x["pred_intent"] or "(none)") for x in scores if not x["intent_ok"])
    oos_gold = [x for x in scores if x["gold_oos"]]
    ins_gold = [x for x in scores if not x["gold_oos"]]
    out = {
        "n": n, "intent_acc": ratio(k_int, n), "intent_acc_ci": wilson(k_int, n),
        "intent_macro_f1": sum(f1s) / len(f1s) if f1s else None,
        "slot_precision": prec, "slot_recall": rec, "slot_f1": f1,
        "exact_match": ratio(k_ex, n), "exact_match_ci": wilson(k_ex, n),
        "oos_items": len(oos_gold),
        "oos_false_accept": ratio(sum(not x["pred_oos"] for x in oos_gold), len(oos_gold)),
        "oos_false_reject": ratio(sum(x["pred_oos"] for x in ins_gold), len(ins_gold)),
        "top_confusions": [{"gold": g, "pred": p, "count": c} for (g, p), c in conf.most_common(10)],
        "ece": ece([(x["confidence"], x["intent_ok"]) for x in scores if x["confidence"] is not None]),
    }
    intents = sorted({x["gold_intent"] for x in scores})
    if len(intents) <= 20:
        cells = Counter((x["gold_intent"], x["pred_intent"] or "(none)") for x in scores)
        preds = sorted({p for _, p in cells}, key=lambda p: (p not in intents, p))
        out["confusion"] = {"gold": intents, "pred": preds,
                            "cells": [[cells.get((g, p), 0) for p in preds] for g in intents]}
    return out


def ece(pairs: list[tuple[float, bool]], bins: int = 10) -> float | None:
    """Expected calibration error of the intent confidence (0 = perfectly calibrated)."""
    if len(pairs) < 10:
        return None
    total, err = len(pairs), 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        inb = [(c, ok) for c, ok in pairs if lo <= min(max(c, 0.0), 1.0) < hi or (b == bins - 1 and c >= 1.0)]
        if inb:
            err += len(inb) / total * abs(sum(c for c, _ in inb) / len(inb) - sum(ok for _, ok in inb) / len(inb))
    return err


def e2e_summary(rows: list[dict]) -> dict:
    """rows: {"asr": score_asr | None, "nlu": score_nlu, "success": bool, "latency": ms | None, "bucket": str | None}"""
    n = len(rows)
    k = sum(r["success"] for r in rows)
    sem_err = sum((not r["nlu"]["intent_ok"]) + (r["nlu"]["slot_gold"] - r["nlu"]["slot_tp"])
                  + (r["nlu"]["slot_pred"] - r["nlu"]["slot_tp"]) for r in rows)
    sem_den = sum(1 + r["nlu"]["slot_gold"] for r in rows)
    lat = [r["latency"] for r in rows if r["latency"] is not None]
    asr = [r["asr"] for r in rows if r["asr"]]
    buckets = Counter(r["bucket"] for r in rows if r["bucket"])
    return {
        "n": n, "task_success": ratio(k, n), "task_success_ci": wilson(k, n),
        "semer": ratio(sem_err, sem_den),
        "intent_acc": ratio(sum(r["nlu"]["intent_ok"] for r in rows), n),
        "wer": ratio(sum(a["err"] for a in asr), sum(a["ref_n"] for a in asr)) if asr else None,
        "latency_p50": percentile(lat, 0.5), "latency_p95": percentile(lat, 0.95), "latency_items": len(lat),
        "cut_off": sum(1 for a in asr if a["cut_off"]),
        "buckets": dict(buckets),
    }


# ---------------------------------------------------------------- groups

GROUP_FIELDS = ["dialect", "l1", "state", "age", "gender", "area", "environment", "device", "style", "codemix",
                "synthetic", "tags"]
LOW_DATA = 30


def codemix_bucket(text: str) -> str:
    w = words(text)
    if not w:
        return ""
    share = sum(is_latin(x) for x in w) / len(w)
    return "none" if share == 0 else ("under 30%" if share < 0.3 else "30% or more")


def group_values(meta: dict, field: str) -> list[str]:
    v = meta.get(field)
    if field == "tags":
        return [str(t) for t in (v or []) if str(t).strip()]
    if field == "synthetic":
        return ["synthetic" if v else "real"]
    return [str(v)] if v not in (None, "") else []


def primary(mode: str, rows: list) -> tuple[float | None, tuple | None]:
    """The headline metric per mode: ASR WER (lower is better), NLU exact match, E2E task success."""
    if mode == "asr":
        return (ratio(sum(r["err"] for r in rows), sum(r["ref_n"] for r in rows)),
                boot_ratio([(r["err"], r["ref_n"]) for r in rows]))
    if mode == "nlu":
        k = sum(r["exact"] for r in rows)
        return ratio(k, len(rows)), wilson(k, len(rows))
    k = sum(r["success"] for r in rows)
    return ratio(k, len(rows)), wilson(k, len(rows))


LOWER_IS_BETTER = {"asr": True, "nlu": False, "e2e": False}
PRIMARY_LABEL = {"asr": "WER", "nlu": "Exact match", "e2e": "Task success"}


def breakdown(mode: str, items: list[tuple[dict, dict]], overall: float | None) -> dict:
    """items: (metadata, per-item score). Returns {field: [{value, n, speakers, score, ci, delta, low_data}]}
    plus the worst group (ignoring groups with too little data)."""
    by: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    spk: dict[tuple[str, str], set] = defaultdict(set)
    for meta, sc in items:
        for f in GROUP_FIELDS:
            for v in group_values(meta, f):
                by[f][v].append(sc)
                if meta.get("speaker"):
                    spk[(f, v)].add(meta["speaker"])
    out, worst = {}, None
    lower = LOWER_IS_BETTER[mode]
    for f in GROUP_FIELDS:
        if not by.get(f):
            continue
        rows = []
        for v, scs in by[f].items():
            val, ci = primary(mode, scs)
            delta = None if val is None or overall is None else val - overall
            low = len(scs) < LOW_DATA
            rows.append({"value": v, "n": len(scs), "speakers": len(spk[(f, v)]) or None, "score": val, "ci": ci,
                         "delta": delta, "low_data": low})
            if not low and delta is not None and len(scs) < len(items):  # a group that is the whole set isn't a group
                bad = delta if lower else -delta
                if bad > 0 and (worst is None or bad > worst["gap"]):
                    worst = {"field": f, "value": v, "score": val, "gap": bad, "n": len(scs)}
        rows.sort(key=lambda r: (r["score"] is None, -(r["score"] or 0) if lower else (r["score"] or 0)))
        out[f] = rows
    return {"fields": out, "worst": worst}


# ---------------------------------------------------------------- paired comparison

def paired(mode: str, a: list, b: list, iters: int = 500, seed: int = 11) -> dict:
    """Model A vs B on the same items. Returns the difference (B - A) on the headline metric, a 95% interval
    and a two-sided bootstrap p-value."""
    n = len(a)
    if mode == "asr":
        f = lambda idx: (ratio(sum(b[i]["err"] for i in idx), sum(b[i]["ref_n"] for i in idx)) or 0) - \
            (ratio(sum(a[i]["err"] for i in idx), sum(a[i]["ref_n"] for i in idx)) or 0)  # noqa: E731
    else:
        key = "exact" if mode == "nlu" else "success"
        f = lambda idx: (sum(b[i][key] for i in idx) - sum(a[i][key] for i in idx)) / len(idx)  # noqa: E731
    if not n:
        return {"n": 0, "diff": None, "ci": None, "p": None, "significant": False}
    full = list(range(n))
    diff = f(full)
    rng = random.Random(seed)
    stats = sorted(f(rng.choices(full, k=n)) for _ in range(iters))
    lo, hi = stats[int(0.025 * (iters - 1))], stats[int(0.975 * (iters - 1))]
    if diff > 0:
        flips = sum(1 for s in stats if s <= 0)
    else:
        flips = sum(1 for s in stats if s >= 0)
    p = min(1.0, 2 * flips / iters) if diff != 0 else 1.0
    return {"n": n, "diff": diff, "ci": (lo, hi), "p": p, "significant": not (lo <= 0 <= hi)}
