"""Voice Testing (admin only): test sets, ASR / NLU / end-to-end runs scored from uploaded model outputs,
breakdowns by dialect and demographic group, a release check, comparison of two runs, and the Learn guide.

Model outputs are uploaded as JSONL/CSV text; nothing is sent to any outside service.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .. import config, vt_guide, vt_metrics as M, vt_sample, vt_sim
from ..db import get_db
from ..models import User, VTItem, VTResult, VTRun, VTTestSet
from .common import get_or_404, uid

router = APIRouter(prefix="/api/vt", tags=["voice-testing"])

Mode = Literal["asr", "nlu", "e2e"]
Layer = Literal["golden", "group", "challenge", "regression", "blind"]
AUDIO_DIR = config.DATA_DIR / "voice_tests" / "audio"
AUDIO_TYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".flac": "audio/flac", ".ogg": "audio/ogg",
               ".opus": "audio/ogg", ".m4a": "audio/mp4", ".webm": "audio/webm"}
MAX_AUDIO = 50 * 1024 * 1024
MAX_TEXT = 25 * 1024 * 1024
META_FIELDS = ["speaker", "dialect", "l1", "state", "district", "age", "gender", "area", "environment", "device", "style"]

DEFAULT_THRESHOLDS = {
    "asr": {"max_wer": 0.15, "max_gap": 0.05},
    "nlu": {"min_exact": 0.85, "min_intent": 0.90, "max_gap": 0.05},
    "e2e": {"min_success": 0.80, "max_p95_ms": 1500, "max_gap": 0.05},
}


# ---------------------------------------------------------------- parsing uploads

def parse_records(text: str) -> list[dict]:
    """JSONL, a JSON array, or CSV with a header row."""
    if len(text) > MAX_TEXT:
        raise HTTPException(413, "File is larger than 25 MB. Split it into parts.")
    body = text.lstrip("﻿").strip()
    if not body:
        return []
    if body[0] == "[":
        try:
            data = json.loads(body)
        except json.JSONDecodeError as e:
            raise HTTPException(422, f"JSON array could not be read: {e.msg} (line {e.lineno})")
        return [r for r in data if isinstance(r, dict)]
    if body[0] == "{":
        out = []
        for n, line in enumerate(body.splitlines(), 1):
            if line.strip():
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError as e:
                    raise HTTPException(422, f"Line {n} is not valid JSON: {e.msg}")
                if isinstance(rec, dict):
                    out.append(rec)
        return out
    rows = list(csv.DictReader(io.StringIO(body)))
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items() if k} for r in rows]


def _first(rec: dict, *names, default=""):
    for n in names:
        if rec.get(n) not in (None, ""):
            return rec[n]
    return default


def _tags(v) -> list[str]:
    if isinstance(v, list):
        return [str(t).strip() for t in v if str(t).strip()]
    if isinstance(v, str):
        return [t.strip() for t in v.replace("|", ";").replace(",", ";").split(";") if t.strip()]
    return []


def _bool(v) -> bool:
    return v is True or str(v).strip().lower() in ("1", "true", "yes", "y")


def _slots_in(v):
    if isinstance(v, str) and v.strip().startswith(("{", "[")):
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
    return M.slot_list(v)


def item_from_record(rec: dict, n: int) -> dict:
    text = str(_first(rec, "text", "transcript", "reference", "sentence", "utterance"))
    meta = {f: str(rec[f]).strip() for f in META_FIELDS if rec.get(f) not in (None, "")}
    meta["tags"] = _tags(rec.get("tags"))
    meta["synthetic"] = _bool(rec.get("synthetic"))
    meta["codemix"] = M.codemix_bucket(text)
    return {"key": str(_first(rec, "id", "key", "utt_id", "audio_id", default=f"item-{n:05d}")).strip()[:200],
            "audio": Path(str(_first(rec, "audio", "audio_filepath", "audio_file", "path", "file"))).name[:300],
            "text": text, "intent": str(_first(rec, "intent", "label")).strip()[:120],
            "slots": _slots_in(rec.get("slots")), "meta": meta}


# ---------------------------------------------------------------- serializers

def _set_brief(db: Session, s: VTTestSet) -> dict:
    counts = db.execute(select(func.count(VTItem.id), func.sum(case((VTItem.audio_file != "", 1), else_=0)),
                               func.sum(case((VTItem.intent != "", 1), else_=0))).where(VTItem.set_id == s.id)).one()
    runs = db.scalar(select(func.count(VTRun.id)).where(VTRun.set_id == s.id)) or 0
    return {"id": s.id, "name": s.name, "version": s.version, "family": s.family, "layer": s.layer,
            "language": s.language, "description": s.description, "source": s.source, "licence": s.licence,
            "is_sample": s.is_sample, "items": counts[0] or 0, "with_audio": int(counts[1] or 0),
            "with_intent": int(counts[2] or 0), "runs": runs, "locked": runs > 0,
            "label": f"{s.name} · v{s.version}", "created_at": s.created_at.isoformat()}


def _item_out(i: VTItem) -> dict:
    return {"id": i.id, "key": i.key, "audio": i.audio, "has_audio": bool(i.audio_file), "text": i.text,
            "intent": i.intent, "slots": i.slots, "meta": i.meta}


def thresholds(db: Session) -> dict:
    u = db.get(User, uid())
    saved = (u.settings or {}).get("vt_thresholds", {}) if u else {}
    return {m: {**d, **(saved.get(m) or {})} for m, d in DEFAULT_THRESHOLDS.items()}


def check(run: VTRun, layer: str | None, th: dict) -> dict:
    """The release check: each threshold for the run's mode, plus zero failures on a regression set."""
    s, t = run.summary or {}, th.get(run.mode, {})
    m = s.get("metrics", {})
    gap = (s.get("worst") or {}).get("gap")
    rows: list[dict] = []

    def add(label, value, limit, ok_if_le):
        if value is None or limit is None:
            return
        rows.append({"label": label, "value": value, "limit": limit, "ok": value <= limit if ok_if_le else value >= limit})

    if run.mode == "asr":
        add("WER", m.get("wer"), t.get("max_wer"), True)
    elif run.mode == "nlu":
        add("Exact match", m.get("exact_match"), t.get("min_exact"), False)
        add("Intent accuracy", m.get("intent_acc"), t.get("min_intent"), False)
    else:
        add("Task success", m.get("task_success"), t.get("min_success"), False)
        add("Latency p95 (ms)", m.get("latency_p95"), t.get("max_p95_ms"), True)
    add("Worst-group gap", gap, t.get("max_gap"), True)
    if layer == "regression":
        add("Regression failures", s.get("failed", 0), 0, True)
    return {"passed": all(r["ok"] for r in rows) if rows else None, "rows": rows}


def _run_brief(db: Session, r: VTRun, th: dict | None = None) -> dict:
    s = r.summary or {}
    ts = db.get(VTTestSet, r.set_id) if r.set_id else None
    layer = ts.layer if ts else None
    return {"id": r.id, "mode": r.mode, "model_name": r.model_name, "model_version": r.model_version,
            "variant": r.variant, "notes": r.notes, "set_id": r.set_id, "set_label": r.set_label,
            "normaliser": r.normaliser, "attribution_run_id": r.attribution_run_id,
            "created_at": r.created_at.isoformat(), "n": s.get("n", 0), "failed": s.get("failed", 0),
            "missing": s.get("missing", 0), "primary": s.get("primary"), "worst": s.get("worst"),
            "check": check(r, layer, th or thresholds(db))}


# ---------------------------------------------------------------- scoring a run

def _out_fields(rec: dict) -> dict:
    out = {"text": str(_first(rec, "text", "transcript", "hyp", "hypothesis", "prediction")),
           "intent": str(_first(rec, "intent", "pred_intent", "label")).strip(),
           "slots": _slots_in(_first(rec, "slots", "pred_slots", default=None)),
           "confidence": M._num(_first(rec, "confidence", "score", default=None)),
           "latency_ms": M._num(_first(rec, "latency_ms", "latency", default=None))}
    if rec.get("success") not in (None, ""):
        out["success"] = _bool(rec["success"])
    return out


def score_run(db: Session, run: VTRun, ts: VTTestSet, records: list[dict]) -> None:
    by_key = {}
    for rec in records:
        k = str(_first(rec, "id", "key", "utt_id", "audio_id")).strip()
        if k:
            by_key[k] = _out_fields(rec)
    items = list(ts.items)
    keys = {i.key for i in items}
    ref_nlu: dict[str, dict] = {}
    if run.attribution_run_id:
        ar = get_or_404(db, VTRun, run.attribution_run_id)
        if ar.mode != "nlu":
            raise HTTPException(422, "The run used to find failure causes must be an NLU-only run.")
        ref_nlu = {x.key: x.score for x in ar.results}

    missing = skipped = 0
    scored: list[tuple[dict, dict]] = []
    asr_scores, nlu_scores, e2e_rows = [], [], []
    for it in items:
        if run.mode != "asr" and not it.intent:
            skipped += 1
            continue
        out = by_key.get(it.key)
        if out is None:
            missing += 1
            out = {"text": "", "intent": "", "slots": [], "confidence": None, "latency_ms": None, "missing": True}
        entities = [s["value"] for s in it.slots]
        sc: dict = {}
        bucket = ""
        if run.mode == "asr":
            sc = M.score_asr(it.text, out["text"], entities)
            passed = sc["exact"]
            asr_scores.append(sc)
        elif run.mode == "nlu":
            sc = M.score_nlu(it.intent, it.slots, out["intent"], out["slots"], out["confidence"])
            passed = sc["exact"]
            nlu_scores.append(sc)
        else:
            nlu = M.score_nlu(it.intent, it.slots, out["intent"], out["slots"], out["confidence"])
            asr = M.score_asr(it.text, out["text"], entities) if (out["text"] or it.text) else None
            passed = out["success"] if "success" in out else nlu["exact"]
            asr_ok = asr is None or asr["exact"]
            if passed:
                bucket = "harmless_asr" if not asr_ok else ""
            elif it.key in ref_nlu:
                bucket = "asr" if ref_nlu[it.key].get("exact") else ("nlu" if asr_ok else "both")
            else:
                bucket = "nlu" if asr_ok else "asr_likely"
            sc = {"nlu": nlu, "asr": asr, "success": passed, "latency": out["latency_ms"]}
            e2e_rows.append({**sc, "bucket": bucket})
        db.add(VTResult(run=run, item_id=it.id, key=it.key, output=out, score=sc, passed=bool(passed), bucket=bucket))
        scored.append((it.meta, sc))

    if run.mode == "asr":
        metrics = M.asr_summary(asr_scores)
        lat = [o["latency_ms"] for o in by_key.values() if o.get("latency_ms") is not None]
        metrics["latency_p50"], metrics["latency_p95"] = M.percentile(lat, 0.5), M.percentile(lat, 0.95)
    elif run.mode == "nlu":
        metrics = M.nlu_summary(nlu_scores)
    else:
        metrics = M.e2e_summary(e2e_rows)
    rows = [sc for _, sc in scored]
    value, ci = M.primary(run.mode, rows) if rows else (None, None)
    br = M.breakdown(run.mode, scored, value)
    run.summary = {
        "n": len(rows), "missing": missing, "unknown": len(set(by_key) - keys), "skipped": skipped,
        "failed": sum(1 for _, sc in scored if not (sc.get("exact") if run.mode != "e2e" else sc["success"])),
        "metrics": metrics,
        "primary": {"label": M.PRIMARY_LABEL[run.mode], "value": value, "ci": ci,
                    "lower_is_better": M.LOWER_IS_BETTER[run.mode]},
        "groups": br["fields"], "worst": br["worst"],
    }


# ---------------------------------------------------------------- guide, thresholds, sample

@router.get("/guide")
def guide():
    return vt_guide.guide()


class ThresholdsIn(BaseModel):
    asr: dict[str, float] = {}
    nlu: dict[str, float] = {}
    e2e: dict[str, float] = {}


@router.get("/thresholds")
def get_thresholds(db: Session = Depends(get_db)):
    return thresholds(db)


@router.put("/thresholds")
def put_thresholds(body: ThresholdsIn, db: Session = Depends(get_db)):
    u = db.get(User, uid())
    clean = {m: {k: float(v) for k, v in getattr(body, m).items() if k in DEFAULT_THRESHOLDS[m]}
             for m in DEFAULT_THRESHOLDS}
    u.settings = {**(u.settings or {}), "vt_thresholds": clean}
    db.commit()
    return thresholds(db)


@router.post("/sample")
def create_sample(db: Session = Depends(get_db)):
    existing = db.scalar(select(VTTestSet).where(VTTestSet.user_id == uid(), VTTestSet.is_sample.is_(True)))
    if existing:
        return _set_brief(db, existing)
    s = VTTestSet(user_id=uid(), name=vt_sample.SAMPLE_NAME, description=vt_sample.SAMPLE_DESC, layer="challenge",
                  family=uuid.uuid4().hex[:12], source="Made up for the demo", licence="—", is_sample=True)
    for n, rec in enumerate(vt_sample.items()):
        s.items.append(VTItem(idx=n, **item_from_record(rec, n)))
    db.add(s)
    db.commit()
    return _set_brief(db, s)


# ---------------------------------------------------------------- test sets

class SetIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    layer: Layer = "golden"
    description: str = ""
    source: str = ""
    licence: str = ""
    data: str = ""  # JSONL / JSON array / CSV manifest


class SetPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    layer: Layer | None = None
    description: str | None = None
    source: str | None = None
    licence: str | None = None


class DataIn(BaseModel):
    data: str


def _add_items(s: VTTestSet, data: str) -> int:
    recs = parse_records(data)
    if not recs:
        raise HTTPException(422, "No rows found. Use JSONL, a JSON array or CSV with a header row.")
    have = {i.key: i for i in s.items}
    added = 0
    for n, rec in enumerate(recs, start=len(s.items)):
        it = item_from_record(rec, n)
        if it["key"] in have:
            old = have[it["key"]]
            for k, v in it.items():
                if k != "audio" or v:
                    setattr(old, k, v)
            continue
        s.items.append(VTItem(idx=len(s.items), **it))
        have[it["key"]] = s.items[-1]
        added += 1
    return added


def _locked(db: Session, s: VTTestSet) -> None:
    if db.scalar(select(func.count(VTRun.id)).where(VTRun.set_id == s.id)):
        raise HTTPException(409, "This version already has runs, so its items can't change. Make a new version.")


@router.get("/sets")
def list_sets(db: Session = Depends(get_db)):
    sets = db.scalars(select(VTTestSet).where(VTTestSet.user_id == uid()).order_by(VTTestSet.created_at.desc()))
    return [_set_brief(db, s) for s in sets]


@router.post("/sets")
def create_set(body: SetIn, db: Session = Depends(get_db)):
    s = VTTestSet(user_id=uid(), name=body.name.strip(), layer=body.layer, description=body.description,
                  source=body.source, licence=body.licence, family=uuid.uuid4().hex[:12])
    db.add(s)
    if body.data.strip():
        _add_items(s, body.data)
    db.commit()
    return _set_brief(db, s)


def _coverage(items: list[VTItem]) -> dict:
    cov: dict[str, Counter] = defaultdict(Counter)
    for i in items:
        for f in M.GROUP_FIELDS:
            for v in M.group_values(i.meta, f):
                cov[f][v] += 1
        if i.meta.get("speaker"):
            cov["_speakers"][i.meta["speaker"]] += 1
    expected = {m["field"]: m["values"] for m in vt_guide.METADATA}
    return {
        "fields": {f: [{"value": v, "n": n} for v, n in c.most_common()] for f, c in cov.items() if f != "_speakers"},
        "missing": {f: [v for v in vals if v not in cov.get(f, {})] for f, vals in expected.items() if vals},
        "speakers": len(cov.get("_speakers", {})),
        "low_data": M.LOW_DATA,
    }


def _ordered(field: str, values: set[str]) -> list[str]:
    """The guide's order for known values (age bands in order), then the rest A-Z, "(not set)" last."""
    known = next((m["values"] for m in vt_guide.METADATA if m["field"] == field), [])
    rank = {v: i for i, v in enumerate(known)}
    return sorted(values, key=lambda v: (v == "(not set)", rank.get(v, len(rank)), v))


@router.get("/sets/{set_id}")
def get_set(set_id: int, rows: str = "dialect", cols: str = "age", db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    items = list(s.items)
    grid: dict[tuple[str, str], int] = Counter()
    for i in items:
        for r in M.group_values(i.meta, rows) or ["(not set)"]:
            for c in M.group_values(i.meta, cols) or ["(not set)"]:
                grid[(r, c)] += 1
    rv = _ordered(rows, {r for r, _ in grid})
    cv = _ordered(cols, {c for _, c in grid})
    versions = db.scalars(select(VTTestSet).where(VTTestSet.user_id == uid(), VTTestSet.family == s.family)
                          .order_by(VTTestSet.version))
    return {**_set_brief(db, s), "coverage": _coverage(items),
            "grid": {"rows": rows, "cols": cols, "row_values": rv, "col_values": cv,
                     "cells": [[grid.get((r, c), 0) for c in cv] for r in rv]},
            "versions": [{"id": v.id, "version": v.version} for v in versions]}


@router.get("/sets/{set_id}/items")
def set_items(set_id: int, offset: int = 0, limit: int = 50, q: str = "", db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    stmt = select(VTItem).where(VTItem.set_id == s.id)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(VTItem.key.like(like) | VTItem.text.like(like) | VTItem.intent.like(like))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(VTItem.idx).offset(max(0, offset)).limit(min(max(1, limit), 200)))
    return {"total": total, "items": [_item_out(i) for i in rows]}


@router.patch("/sets/{set_id}")
def update_set(set_id: int, body: SetPatch, db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(s, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return _set_brief(db, s)


@router.post("/sets/{set_id}/items")
def add_items(set_id: int, body: DataIn, db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    _locked(db, s)
    added = _add_items(s, body.data)
    db.commit()
    return {**_set_brief(db, s), "added": added}


@router.delete("/items/{item_id}")
def delete_item(item_id: int, db: Session = Depends(get_db)):
    it = db.get(VTItem, item_id)
    if it is None or it.test_set.user_id != uid():
        raise HTTPException(404, "Item not found")
    _locked(db, it.test_set)
    db.delete(it)
    db.commit()
    _gc_audio(db)
    return {"ok": True}


@router.post("/sets/{set_id}/version")
def new_version(set_id: int, db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    top = db.scalar(select(func.max(VTTestSet.version)).where(VTTestSet.user_id == uid(), VTTestSet.family == s.family))
    c = VTTestSet(user_id=uid(), name=s.name, version=(top or s.version) + 1, family=s.family, layer=s.layer,
                  language=s.language, description=s.description, source=s.source, licence=s.licence,
                  is_sample=s.is_sample)
    for i in s.items:
        c.items.append(VTItem(idx=i.idx, key=i.key, audio=i.audio, audio_file=i.audio_file, text=i.text,
                              intent=i.intent, slots=list(i.slots), meta=dict(i.meta)))
    db.add(c)
    db.commit()
    return _set_brief(db, c)


@router.delete("/sets/{set_id}")
def delete_set(set_id: int, db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    db.delete(s)
    db.commit()
    _gc_audio(db)
    return {"ok": True}


# ---------------------------------------------------------------- audio

class AudioIn(BaseModel):
    filename: str
    content_b64: str


class FolderIn(BaseModel):
    path: str


def _store_audio(data: bytes, name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext not in AUDIO_TYPES:
        raise HTTPException(422, f"{name}: use one of {', '.join(AUDIO_TYPES)}")
    if len(data) > MAX_AUDIO:
        raise HTTPException(413, f"{name} is larger than 50 MB")
    fname = hashlib.sha1(data).hexdigest() + ext
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    target = AUDIO_DIR / fname
    if not target.exists():
        target.write_bytes(data)
    return fname


def _match(s: VTTestSet, name: str) -> list[VTItem]:
    stem = Path(name).stem
    return [i for i in s.items if i.audio == name or i.key == stem]


@router.post("/sets/{set_id}/audio")
def upload_audio(set_id: int, body: AudioIn, db: Session = Depends(get_db)):
    s = get_or_404(db, VTTestSet, set_id)
    name = Path(body.filename).name
    hits = _match(s, name)
    if not hits:
        return {"filename": name, "matched": 0}
    try:
        data = base64.b64decode(body.content_b64, validate=True)
    except ValueError:
        raise HTTPException(422, "The file could not be read")
    fname = _store_audio(data, name)
    for i in hits:
        i.audio_file = fname
        i.audio = i.audio or name
    db.commit()
    return {"filename": name, "matched": len(hits)}


@router.post("/sets/{set_id}/audio-folder")
def import_folder(set_id: int, body: FolderIn, db: Session = Depends(get_db)):
    """Copy audio from a folder on this computer: each item's `audio` file name (or id) is looked up in it."""
    s = get_or_404(db, VTTestSet, set_id)
    root = Path(body.path.strip().strip('"'))
    if not root.is_dir():
        raise HTTPException(422, "That folder doesn't exist on this computer.")
    index: dict[str, Path] = {}
    for n, p in enumerate(root.rglob("*")):
        if n > 200_000:
            break
        if p.suffix.lower() in AUDIO_TYPES and p.is_file():
            index.setdefault(p.name, p)
            index.setdefault(p.stem, p)
    matched = 0
    for i in s.items:
        p = index.get(i.audio) or index.get(i.key)
        if p is None:
            continue
        i.audio_file = _store_audio(p.read_bytes(), p.name)
        i.audio = i.audio or p.name
        matched += 1
    db.commit()
    return {"matched": matched, "items": len(s.items), "found_files": len({str(p) for p in index.values()})}


@router.get("/audio/{item_id}")
def audio(item_id: int, db: Session = Depends(get_db)):
    it = db.get(VTItem, item_id)
    if it is None or it.test_set.user_id != uid() or not it.audio_file:
        raise HTTPException(404, "No audio")
    path = AUDIO_DIR / it.audio_file
    if not path.is_file():
        raise HTTPException(404, "Audio file is missing")
    return FileResponse(path, media_type=AUDIO_TYPES.get(path.suffix, "application/octet-stream"))


def _gc_audio(db: Session) -> None:
    if not AUDIO_DIR.is_dir():
        return
    used = set(db.scalars(select(VTItem.audio_file).where(VTItem.audio_file != "")))
    for p in AUDIO_DIR.iterdir():
        if p.is_file() and p.name not in used:
            p.unlink(missing_ok=True)


# ---------------------------------------------------------------- runs

class RunIn(BaseModel):
    set_id: int
    mode: Mode
    model_name: str = Field(min_length=1, max_length=160)
    model_version: str = ""
    variant: str = ""
    notes: str = ""
    outputs: str
    attribution_run_id: int | None = None


@router.get("/sets/{set_id}/template")
def template(set_id: int, mode: Mode, demo: bool = False, db: Session = Depends(get_db)):
    """A starter outputs file for the set: one line per item with its id (or the demo model's outputs)."""
    s = get_or_404(db, VTTestSet, set_id)
    if demo:
        if not s.is_sample:
            raise HTTPException(422, "Demo outputs exist only for the sample set.")
        return {"text": vt_sample.demo_outputs(mode)}
    blank = {"asr": {"text": ""}, "nlu": {"intent": "", "slots": {}}, "e2e": {"text": "", "intent": "", "slots": {}, "latency_ms": None}}[mode]
    return {"text": "\n".join(json.dumps({"id": i.key, **blank}, ensure_ascii=False) for i in s.items)}


@router.post("/runs")
def create_run(body: RunIn, db: Session = Depends(get_db)):
    ts = get_or_404(db, VTTestSet, body.set_id)
    recs = parse_records(body.outputs)
    if not recs:
        raise HTTPException(422, "No outputs found. Use JSONL, a JSON array or CSV with an id column.")
    if body.mode != "asr" and not any(i.intent for i in ts.items):
        raise HTTPException(422, "This set has no gold intents, so only ASR runs can use it.")
    run = VTRun(user_id=uid(), set_id=ts.id, set_label=f"{ts.name} · v{ts.version}", mode=body.mode,
                model_name=body.model_name.strip(), model_version=body.model_version.strip(),
                variant=body.variant.strip(), notes=body.notes, normaliser=M.NORMALISER_VERSION,
                attribution_run_id=body.attribution_run_id)
    db.add(run)
    score_run(db, run, ts, recs)
    if not run.summary["n"]:
        db.rollback()
        raise HTTPException(422, "Nothing could be scored: no item in the set matches this mode.")
    if run.summary["missing"] == run.summary["n"]:
        db.rollback()
        raise HTTPException(422, "None of the output ids match the set's item ids.")
    db.commit()
    return _run_brief(db, run)


@router.get("/runs")
def list_runs(mode: Mode | None = None, set_id: int | None = None, db: Session = Depends(get_db)):
    stmt = select(VTRun).where(VTRun.user_id == uid())
    if mode:
        stmt = stmt.where(VTRun.mode == mode)
    if set_id:
        stmt = stmt.where(VTRun.set_id == set_id)
    th = thresholds(db)
    return [_run_brief(db, r, th) for r in db.scalars(stmt.order_by(VTRun.created_at.desc(), VTRun.id.desc()))]


@router.get("/runs/{run_id}")
def get_run(run_id: int, db: Session = Depends(get_db)):
    r = get_or_404(db, VTRun, run_id)
    s = r.summary or {}
    return {**_run_brief(db, r), "metrics": s.get("metrics", {}), "groups": s.get("groups", {}),
            "unknown": s.get("unknown", 0), "skipped": s.get("skipped", 0), "low_data": M.LOW_DATA}


@router.get("/runs/{run_id}/results")
def run_results(run_id: int, status: Literal["all", "failed", "passed"] = "failed", field: str = "", value: str = "",
                bucket: str = "", q: str = "", offset: int = 0, limit: int = 30, db: Session = Depends(get_db)):
    r = get_or_404(db, VTRun, run_id)
    items = {i.id: i for i in db.scalars(select(VTItem).where(VTItem.id.in_(
        select(VTResult.item_id).where(VTResult.run_id == r.id))))}
    out = []
    for res in db.scalars(select(VTResult).where(VTResult.run_id == r.id).order_by(VTResult.id)):
        if status == "failed" and res.passed or status == "passed" and not res.passed:
            continue
        if bucket and res.bucket != bucket:
            continue
        it = items.get(res.item_id)
        meta = it.meta if it else {}
        if field and value not in M.group_values(meta, field):
            continue
        if q and q not in res.key and (not it or q not in it.text) and q not in json.dumps(res.output, ensure_ascii=False):
            continue
        out.append({"key": res.key, "passed": res.passed, "bucket": res.bucket, "output": res.output,
                    "score": res.score, "item": _item_out(it) if it else None})
    return {"total": len(out), "results": out[max(0, offset):max(0, offset) + min(max(1, limit), 200)]}


@router.delete("/runs/{run_id}")
def delete_run(run_id: int, db: Session = Depends(get_db)):
    r = get_or_404(db, VTRun, run_id)
    db.delete(r)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- compare and dashboard

def _item_score(mode: str, res: VTResult) -> dict:
    return res.score if mode != "e2e" else {"success": res.passed}


@router.get("/compare")
def compare(a: int, b: int, db: Session = Depends(get_db)):
    ra, rb = get_or_404(db, VTRun, a), get_or_404(db, VTRun, b)
    if ra.mode != rb.mode:
        raise HTTPException(422, "Both runs must be the same mode (ASR, NLU or E2E).")
    mode = ra.mode
    A = {x.key: x for x in ra.results}
    B = {x.key: x for x in rb.results}
    common = [k for k in A if k in B]
    sa = [_item_score(mode, A[k]) for k in common]
    sb = [_item_score(mode, B[k]) for k in common]
    test = M.paired(mode, sa, sb)
    if test["diff"] is not None and M.LOWER_IS_BETTER[mode]:
        better = "b" if test["diff"] < 0 else "a" if test["diff"] > 0 else None
    else:
        better = "b" if (test["diff"] or 0) > 0 else "a" if (test["diff"] or 0) < 0 else None
    metas = {i.key: i.meta for i in db.scalars(select(VTItem).where(VTItem.id.in_([A[k].item_id for k in common if A[k].item_id])))}
    groups: dict[str, dict[str, tuple[list, list]]] = defaultdict(lambda: defaultdict(lambda: ([], [])))
    for k, xa, xb in zip(common, sa, sb):
        for f in M.GROUP_FIELDS:
            for v in M.group_values(metas.get(k, {}), f):
                groups[f][v][0].append(xa)
                groups[f][v][1].append(xb)
    gout = {}
    for f, vals in groups.items():
        rows = []
        for v, (ga, gb) in vals.items():
            va, vb = M.primary(mode, ga)[0], M.primary(mode, gb)[0]
            rows.append({"value": v, "n": len(ga), "a": va, "b": vb,
                         "delta": None if va is None or vb is None else vb - va, "low_data": len(ga) < M.LOW_DATA})
        rows.sort(key=lambda r: -abs(r["delta"] or 0))
        gout[f] = rows
    flips = lambda want_a, want_b: [  # noqa: E731
        {"key": k, "text": (A[k].output or {}).get("text", ""), "a": A[k].output, "b": B[k].output}
        for k in common if A[k].passed == want_a and B[k].passed == want_b][:50]
    return {"mode": mode, "a": _run_brief(db, ra), "b": _run_brief(db, rb), "common": len(common),
            "same_set": ra.set_id == rb.set_id, "test": test, "better": better if test["significant"] else None,
            "metrics_a": (ra.summary or {}).get("metrics", {}), "metrics_b": (rb.summary or {}).get("metrics", {}),
            "groups": gout, "fixed": flips(False, True), "broke": flips(True, False)}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    th = thresholds(db)
    runs = list(db.scalars(select(VTRun).where(VTRun.user_id == uid()).order_by(VTRun.created_at, VTRun.id)))
    sets = list(db.scalars(select(VTTestSet).where(VTTestSet.user_id == uid())))
    modes = {}
    for mode in ("asr", "nlu", "e2e"):
        mr = [r for r in runs if r.mode == mode]
        latest = mr[-1] if mr else None
        fails = []
        if latest:
            for res in db.scalars(select(VTResult).where(VTResult.run_id == latest.id, VTResult.passed.is_(False))
                                  .limit(5)):
                it = db.get(VTItem, res.item_id) if res.item_id else None
                fails.append({"key": res.key, "ref": it.text if it else "", "intent": it.intent if it else "",
                              "output": res.output, "bucket": res.bucket})
        modes[mode] = {
            "latest": _run_brief(db, latest, th) if latest else None,
            "runs": len(mr),
            "trend": [{"id": r.id, "at": r.created_at.isoformat(), "model": r.model_name, "version": r.model_version,
                       "set": r.set_label, "value": ((r.summary or {}).get("primary") or {}).get("value")} for r in mr[-20:]],
            "failures": fails,
            "buckets": ((latest.summary or {}).get("metrics", {}).get("buckets") if latest and mode == "e2e" else None),
        }
    n_items = db.scalar(select(func.count(VTItem.id)).where(VTItem.set_id.in_([s.id for s in sets]))) if sets else 0
    return {"sets": len(sets), "items": n_items or 0, "runs": len(runs), "has_sample": any(s.is_sample for s in sets),
            "modes": modes, "thresholds": th}


# ---------------------------------------------------------------- end-to-end simulation (learning)

class Conditions(BaseModel):
    environment: str = ""
    device: str = ""
    dialect: str = ""
    l1: str = ""
    age: str = ""
    style: str = ""


class SimIn(BaseModel):
    text: str = Field(max_length=500)
    intent: str = ""
    slots: list[dict] | dict | str = []
    conditions: Conditions = Conditions()
    seed: int = Field(default=1, ge=0, le=10**9)


class SweepIn(BaseModel):
    field: Literal["environment", "device", "dialect", "age", "style"] = "environment"
    seed: int = Field(default=1, ge=0, le=10**9)


class SimRunsIn(BaseModel):
    seed: int = Field(default=1, ge=0, le=10**9)
    overrides: Conditions = Conditions()


SIM_FIELDS = ("environment", "device", "dialect", "l1", "age", "style")


@router.get("/simulate/options")
def sim_options():
    meta = {m["field"]: m["values"] for m in vt_guide.METADATA}
    return {"fields": {f: meta.get(f, []) for f in SIM_FIELDS},
            "factors": {"environment": vt_sim.ENV, "device": vt_sim.DEVICE, "age": vt_sim.AGE, "style": vt_sim.STYLE},
            "examples": [{"key": r["id"], "text": r["text"], "intent": r["intent"], "slots": M.slot_list(r["slots"]),
                          "conditions": vt_sim.item_conditions(r, {})} for r in vt_sample.items() if r["text"]]}


@router.post("/simulate")
def simulate(body: SimIn):
    return vt_sim.simulate(body.text.strip(), body.intent.strip(), body.slots,
                           {k: v for k, v in body.conditions.model_dump().items() if v}, body.seed)


def _batch(overrides: dict, seed: int) -> list[tuple[dict, dict]]:
    rows = []
    for rec in vt_sample.items():
        c = vt_sim.item_conditions(rec, overrides)
        rows.append((rec, vt_sim.simulate(rec["text"], rec["intent"], rec["slots"], {k: v for k, v in c.items() if v}, seed)))
    return rows


@router.post("/simulate/sweep")
def sweep(body: SweepIn):
    """The whole sample set, once per value of one condition (everything else from each item's own metadata)."""
    values = next(m["values"] for m in vt_guide.METADATA if m["field"] == body.field)
    out = []
    for v in values:
        res = _batch({body.field: v}, body.seed)
        asr = [r["asr"]["score"] for _, r in res]
        n = len(res)
        buckets = Counter(r["bucket"] for _, r in res if r["bucket"])
        out.append({"value": v, "n": n,
                    "wer": M.ratio(sum(a["err"] for a in asr), sum(a["ref_n"] for a in asr)),
                    "raw_wer": M.ratio(sum(a["raw_err"] for a in asr), sum(a["raw_n"] for a in asr)),
                    "intent_acc": M.ratio(sum(1 for _, r in res if r["nlu_hyp"]["score"]["intent_ok"]), n),
                    "task_success": M.ratio(sum(1 for _, r in res if r["success"]), n),
                    "latency_p95": M.percentile([r["latency"]["total"] for _, r in res], 0.95),
                    "buckets": dict(buckets)})
    return {"field": body.field, "rows": out}


@router.post("/simulate/runs")
def simulate_runs(body: SimRunsIn, db: Session = Depends(get_db)):
    """Turn a simulation of the sample set into real ASR, NLU and E2E runs, so the dashboard shows them."""
    ts = db.get(VTTestSet, create_sample(db)["id"])
    ov = {k: v for k, v in body.overrides.model_dump().items() if v}
    res = _batch(ov, body.seed)
    label = "simulated" + (" · " + ", ".join(f"{k}={v}" for k, v in ov.items()) if ov else "")
    dump = lambda recs: "\n".join(json.dumps(x, ensure_ascii=False) for x in recs)  # noqa: E731
    ids = {}
    specs = [
        ("nlu", "clean", [{"id": rec["id"], "intent": r["nlu_gold"]["intent"], "slots": r["nlu_gold"]["slots"],
                           "confidence": r["nlu_gold"]["confidence"]} for rec, r in res]),
        ("asr", "", [{"id": rec["id"], "text": r["asr"]["text"], "latency_ms": r["latency"]["asr"]} for rec, r in res]),
        ("e2e", "", [{"id": rec["id"], "text": r["asr"]["text"], "intent": r["nlu_hyp"]["intent"], "slots": r["nlu_hyp"]["slots"],
                      "latency_ms": r["latency"]["total"]} for rec, r in res]),
    ]
    for mode, variant, recs in specs:
        run = VTRun(user_id=uid(), set_id=ts.id, set_label=f"{ts.name} · v{ts.version}", mode=mode,
                    model_name="simulation", model_version=f"seed {body.seed}", variant=variant,
                    notes=f"Toy ASR + keyword NLU from the simulation ({label}). Not a real model.",
                    normaliser=M.NORMALISER_VERSION, attribution_run_id=ids.get("nlu") if mode == "e2e" else None)
        db.add(run)
        score_run(db, run, ts, parse_records(dump(recs)))
        db.flush()
        ids[mode] = run.id
    db.commit()
    return ids
