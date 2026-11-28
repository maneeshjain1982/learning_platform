import base64
import json

from backend import vt_metrics as M


# ---------------------------------------------------------------- normaliser and metrics

def test_normaliser_folds_hindi_variants():
    assert M.normalise("गयी") == M.normalise("गई")
    assert M.normalise("लिये") == M.normalise("लिए")
    assert M.normalise("ज़रा") == M.normalise("जरा")
    assert M.normalise("पहुँच") == M.normalise("पहुंच")
    assert M.normalise("सात बजे।") == M.normalise("७ बजे") == "7 बजे"
    assert M.normalise("मोबाइल") == M.normalise("Mobile") == "mobile"
    assert M.normalise("ये") == "ये"  # the word itself is not folded
    assert M.normalise("गयी", full=False) != M.normalise("गई", full=False)


def test_wer_counts_and_alignment():
    s = M.score_asr("कल सुबह सात बजे का अलार्म लगा दो", "कल सुबह 7 बजे अलार्म लगा दो", ["सुबह सात बजे"])
    assert (s["sub"], s["del"], s["ins"]) == (0, 1, 0)  # "का" deleted, सात = 7
    assert s["ref_n"] == 8 and s["err"] == 1
    assert s["ent_n"] == 3 and s["ent_err"] == 0
    assert s["raw_err"] == 2  # without the folds "सात" vs "7" is an error too
    assert not s["exact"]
    cut = M.score_asr("नौ बजे वाला अलार्म बंद कर दो", "नौ बजे वाला अलार्म")
    assert cut["cut_off"] and cut["del"] == 3


def test_codemix_split_and_cer_units():
    s = M.score_asr("alarm सेट करो", "alarm सेट करो")
    assert s["en_n"] == 2 and s["hi_n"] == 1  # सेट -> set counts as English
    assert M.chars("कि") == ["कि"]
    assert M.codemix_bucket("play some songs") == "30% or more"
    assert M.codemix_bucket("गाना चलाओ") == "none"


def test_nlu_scores_and_summary():
    ok = M.score_nlu("alarm_set", {"time": "सात बजे"}, "alarm_set", [{"name": "time", "value": "7 बजे"}])
    assert ok["exact"] and ok["slot_tp"] == 1
    norm = M.score_nlu("alarm_set", [{"name": "time", "value": "साढ़े सात", "norm": "07:30"}],
                       "alarm_set", [{"name": "time", "value": "7:30", "norm": "07:30"}])
    assert norm["exact"]
    bad = M.score_nlu("oos", {}, "play_music", {})
    s = M.nlu_summary([ok, norm, bad])
    assert abs(s["intent_acc"] - 2 / 3) < 1e-9 and s["oos_false_accept"] == 1.0
    assert s["top_confusions"][0] == {"gold": "oos", "pred": "play_music", "count": 1}
    assert s["confusion"]["gold"] == ["alarm_set", "oos"]


def test_slot_formats():
    assert M.slot_list("date=कल; time=सात बजे") == [{"name": "date", "value": "कल"}, {"name": "time", "value": "सात बजे"}]
    assert M.slot_list({"app": "यूट्यूब"}) == [{"name": "app", "value": "यूट्यूब"}]


def test_breakdown_worst_group_and_paired():
    good = {"err": 0, "ref_n": 10}
    bad = {"err": 5, "ref_n": 10}
    items = [({"dialect": "standard"}, good)] * 40 + [({"dialect": "bhojpuri"}, bad)] * 40 + [({"dialect": "tiny"}, bad)] * 3
    overall = M.primary("asr", [s for _, s in items])[0]
    br = M.breakdown("asr", items, overall)
    assert br["worst"]["value"] == "bhojpuri"  # "tiny" has too little data
    tiny = next(r for r in br["fields"]["dialect"] if r["value"] == "tiny")
    assert tiny["low_data"]
    a = [{"exact": False}] * 50 + [{"exact": True}] * 50
    b = [{"exact": True}] * 100
    t = M.paired("nlu", a, b)
    assert t["diff"] == 0.5 and t["significant"] and t["p"] < 0.05


# ---------------------------------------------------------------- API

def _sample(client):
    s = client.post("/api/vt/sample").json()
    assert s["is_sample"] and s["items"] == 32
    return s


def _run(client, set_id, mode, outputs, **kw):
    r = client.post("/api/vt/runs", json={"set_id": set_id, "mode": mode, "model_name": "demo", "outputs": outputs, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_voice_testing_is_admin_only(client, user_client):
    assert user_client.get("/api/vt/sets").status_code == 403
    assert client.get("/api/vt/guide").json()["challenges"]


def test_sample_runs_all_three_modes(client):
    s = _sample(client)
    assert client.post("/api/vt/sample").json()["id"] == s["id"]  # only one sample per account
    demo = lambda m: client.get(f"/api/vt/sets/{s['id']}/template?mode={m}&demo=true").json()["text"]  # noqa: E731

    asr = _run(client, s["id"], "asr", demo("asr"))
    assert asr["primary"]["label"] == "WER" and 0 < asr["primary"]["value"] < 0.3
    nlu = _run(client, s["id"], "nlu", demo("nlu"), variant="clean")
    assert 0.8 < nlu["primary"]["value"] < 1
    e2e = _run(client, s["id"], "e2e", demo("e2e"), attribution_run_id=nlu["id"])
    rep = client.get(f"/api/vt/runs/{e2e['id']}").json()
    assert rep["metrics"]["latency_p95"] and set(rep["metrics"]["buckets"]) & {"asr", "nlu", "both"}
    assert "dialect" in rep["groups"] and all(g["low_data"] for g in rep["groups"]["dialect"])

    fails = client.get(f"/api/vt/runs/{asr['id']}/results?status=failed").json()
    assert fails["total"] == asr["failed"] and fails["results"][0]["score"]["ops"]
    only = client.get(f"/api/vt/runs/{asr['id']}/results?status=all&field=dialect&value=bhojpuri").json()
    assert only["total"] == 2

    # The set is locked once it has runs; a new version can change.
    assert client.post(f"/api/vt/sets/{s['id']}/items", json={"data": '{"id": "x1", "text": "हाँ"}'}).status_code == 409
    v2 = client.post(f"/api/vt/sets/{s['id']}/version").json()
    assert v2["version"] == 2 and v2["items"] == 32 and not v2["locked"]

    dash = client.get("/api/vt/dashboard").json()
    assert dash["modes"]["e2e"]["latest"]["id"] == e2e["id"] and dash["modes"]["asr"]["failures"]


def test_import_csv_compare_and_thresholds(client):
    csv_text = ("id,text,intent,slots,dialect,age,tags\n"
                "a1,टॉर्च जला दो,torch_on,,haryanvi,18-30,\n"
                "a2,कल सात बजे का अलार्म लगा दो,alarm_set,date=कल; time=सात बजे,bhojpuri,60+,numbers;date-time\n"
                "a3,मम्मी को कॉल करो,call,contact=मम्मी,standard,13-17,contact-name\n")
    s = client.post("/api/vt/sets", json={"name": "Mini", "layer": "regression", "data": csv_text}).json()
    assert s["items"] == 3 and s["with_intent"] == 3
    detail = client.get(f"/api/vt/sets/{s['id']}?rows=dialect&cols=age").json()
    assert detail["grid"]["row_values"] == ["standard", "haryanvi", "bhojpuri"]  # guide order
    assert detail["grid"]["col_values"] == ["13-17", "18-30", "60+"]
    assert "rural" in detail["coverage"]["missing"]["area"]

    a = "\n".join(json.dumps(r, ensure_ascii=False) for r in [
        {"id": "a1", "intent": "torch_off"}, {"id": "a2", "intent": "alarm_set", "slots": {"date": "कल"}},
        {"id": "a3", "intent": "call", "slots": {"contact": "मम्मी"}}])
    b = "\n".join(json.dumps(r, ensure_ascii=False) for r in [
        {"id": "a1", "intent": "torch_on"}, {"id": "a2", "intent": "alarm_set", "slots": {"date": "कल", "time": "7 बजे"}},
        {"id": "a3", "intent": "call", "slots": {"contact": "मम्मी"}}, {"id": "zz", "intent": "call"}])
    ra = _run(client, s["id"], "nlu", a)
    rb = _run(client, s["id"], "nlu", b, model_version="2")
    assert ra["check"]["passed"] is False  # regression set: any failure fails
    assert rb["check"]["passed"] is True and rb["failed"] == 0
    assert client.get(f"/api/vt/runs/{rb['id']}").json()["unknown"] == 1
    cmp = client.get(f"/api/vt/compare?a={ra['id']}&b={rb['id']}").json()
    assert cmp["common"] == 3 and len(cmp["fixed"]) == 2 and not cmp["broke"]

    th = client.put("/api/vt/thresholds", json={"nlu": {"min_exact": 1.0, "bogus": 3}}).json()
    assert th["nlu"]["min_exact"] == 1.0 and "bogus" not in th["nlu"]

    bad = client.post("/api/vt/runs", json={"set_id": s["id"], "mode": "nlu", "model_name": "x", "outputs": '{"id": "nope"}'})
    assert bad.status_code == 422


def test_audio_upload_and_playback(client):
    s = client.post("/api/vt/sets", json={"name": "Audio", "data": '{"id": "u1", "audio": "u1.wav", "text": "हाँ"}'}).json()
    wav = b"RIFF0000WAVEfmt fake"
    r = client.post(f"/api/vt/sets/{s['id']}/audio", json={"filename": "u1.wav", "content_b64": base64.b64encode(wav).decode()})
    assert r.json()["matched"] == 1
    item = client.get(f"/api/vt/sets/{s['id']}/items").json()["items"][0]
    assert item["has_audio"]
    got = client.get(f"/api/vt/audio/{item['id']}")
    assert got.status_code == 200 and got.content == wav
    assert client.post(f"/api/vt/sets/{s['id']}/audio", json={"filename": "x.exe", "content_b64": "AA=="}).json()["matched"] == 0
    client.delete(f"/api/vt/sets/{s['id']}")
    assert client.get(f"/api/vt/audio/{item['id']}").status_code == 404


# ---------------------------------------------------------------- simulation

def test_simulation_is_deterministic_and_conditions_matter():
    from backend import vt_sample, vt_sim
    items = vt_sample.items()
    assert all(vt_sim.toy_nlu(x["text"], x["slots"])["intent"] == x["intent"] for x in items)  # toy NLU knows the sample
    quiet = {"environment": "quiet", "device": "flagship", "dialect": "standard", "age": "31-45"}
    loud = {"environment": "crowd-loudspeaker", "device": "phone-8khz", "dialect": "bhojpuri", "age": "60+"}
    assert vt_sim.factors(loud)["noise"] > 0 and "noise" not in vt_sim.factors(quiet)
    a = vt_sim.simulate(items[0]["text"], items[0]["intent"], items[0]["slots"], loud, seed=5)
    assert a == vt_sim.simulate(items[0]["text"], items[0]["intent"], items[0]["slots"], loud, seed=5)
    err = lambda c: sum(vt_sim.simulate(x["text"], x["intent"], x["slots"], c, s)["asr"]["score"]["err"]  # noqa: E731
                        for x in items for s in range(3))
    assert err(loud) > 2 * err(quiet)
    assert "2" not in vt_sim.simulate("कर दो", "", [], quiet, 1)["asr"]["text"].split()  # दो (give) stays a word


def test_simulation_api_sweep_and_runs(client):
    opts = client.get("/api/vt/simulate/options").json()
    ex = opts["examples"][0]
    r = client.post("/api/vt/simulate", json={"text": ex["text"], "intent": ex["intent"], "slots": ex["slots"],
                                               "conditions": {"environment": "market"}, "seed": 2}).json()
    assert {"asr", "nlu_gold", "nlu_hyp", "latency", "success", "bucket"} <= set(r)
    assert r["latency"]["total"] == r["latency"]["asr"] + r["latency"]["nlu"] + r["latency"]["network"]
    sw = client.post("/api/vt/simulate/sweep", json={"field": "environment", "seed": 1}).json()
    rows = {x["value"]: x for x in sw["rows"]}
    assert rows["crowd-loudspeaker"]["wer"] > rows["quiet"]["wer"]
    ids = client.post("/api/vt/simulate/runs", json={"seed": 1, "overrides": {"environment": "market"}}).json()
    e2e = client.get(f"/api/vt/runs/{ids['e2e']}").json()
    assert e2e["attribution_run_id"] == ids["nlu"] and e2e["model_name"] == "simulation"
    assert client.get(f"/api/vt/runs/{ids['nlu']}").json()["primary"]["value"] == 1.0
