# Voice Testing: plan (draft for review)

**Date:** 2026-11-28 · **Status:** phases 1–3 and most of 4 built on 2026-11-29 (see "Build status" at the end)

**Scope:** A new **Voice Testing** section in Study Companion for the Hindi ASR and Hindi NLU work. It has two parts:

1. **Testing Dashboard**: run and compare three kinds of test: **ASR only**, **NLU only** and **end to end** (speech → ASR → NLU → result).
2. **Learn**: a guide to testing Hindi voice systems. It covers the dataset plan for India's dialects and demographics, the metrics, and every testing challenge listed in section 6 of this plan.

Public material only (the same rule as the Voice AI domain). Nothing from internal Samsung processes or data is built into the app. Your own model outputs and test data stay on this machine.

---

## 1. Where it sits in the app

| Item | Route | What it shows |
|---|---|---|
| Top menu **Voice Testing** | `/vt` | A new menu next to Domains, with the links below |
| Dashboard | `/vt` | Latest ASR, NLU and E2E scores, the gap between the overall score and the worst group, trend across runs, and the newest failed tests |
| Test sets | `/vt/sets` | Create or import test sets. A **coverage grid** (dialect × age × gender × environment) shows where data is missing |
| New run | `/vt/run/new` | Choose the mode (ASR / NLU / E2E), the test set and the model, then upload outputs or call an endpoint |
| Run report | `/vt/runs/:id` | Metrics, a breakdown by group, the worst groups, error examples with audio playback, and the intent confusion matrix |
| Compare | `/vt/compare` | Model A vs model B, or this week vs last week, on the same set, with confidence intervals and a pass/fail check |
| Learn | `/vt/learn` | The guide: dataset plan, metrics, challenges, checklists. Ask LLM and review Q&A work here as they do in domains |

The Voice AI domain gets a link card to this section, so the two stay connected.

## 2. The three test modes

### 2.1 ASR only
- **Input:** audio + reference transcript (+ metadata).
- **Model output:** a transcript (optionally n-best lists, confidence scores and timings).
- **Metrics:**
  - **WER** (word error rate) and **CER** (character error rate). The app reports both raw and *normalised* scores (see 6.2).
  - **Entity WER**: errors only on names, numbers, dates, app names and contacts. These words matter most for a command.
  - **Code-mix WER**: the error rate counted separately on Hindi and English words.
  - **Insertions on silence or noise** (the model "hears" words in noise-only clips).
  - **RTF** (real-time factor) and latency, if the model reports timings.

### 2.2 NLU only
- **Input:** text + gold intent + gold slots. The text can be a typed sentence or a gold transcript.
- **Model output:** intent, slots and confidence.
- **Metrics:**
  - **Intent accuracy** and macro-F1 (so rare intents count too).
  - **Slot F1**, span level, with values normalised: "साढ़े सात" = 07:30.
  - **Exact frame match**: intent and every slot correct.
  - **Out-of-scope detection**: how often the model wrongly accepts or rejects a request outside its scope.
  - **Calibration**: whether a confidence of 0.9 is right about 90% of the time.
- **Robustness runs:** the same NLU set fed three ways: (a) clean text, (b) Romanised Hinglish, (c) real ASR output. The drop from (a) to (c) shows how much ASR errors hurt NLU.

### 2.3 End to end (E2E)
- **Input:** audio + gold intent/slots (+ the expected action).
- **Metrics:**
  - **Task success rate**: the correct action was taken.
  - **SemER** (semantic error rate): errors counted on intent and slots, not on words.
  - **Latency**: from end of speech to result, reported as p50 and p95.
  - **Endpointing errors**: speech cut off too early, or the system waits too long.
- **Error attribution** (the most useful view). Each failure is put in one of these buckets:
  - *ASR caused*: NLU gets the gold transcript right but the ASR output wrong.
  - *NLU caused*: NLU gets the gold transcript wrong as well.
  - *Both*, or *ASR wrong but harmless*: a high WER and the task still succeeds. This shows why WER alone misleads.

## 3. Connecting your models

| Option | How | When to use |
|---|---|---|
| **Upload outputs** (recommended) | Run your model anywhere, then upload a JSONL/CSV file of `id → transcript` or `id → intent, slots` | Work models that must not leave the work environment. Nothing is sent anywhere |
| **HTTP endpoint** | Give the app a URL that follows a small JSON contract (audio in → text out; text in → intent/slots out) | A model served on your machine or local network |
| **Baseline (later)** | An open model (e.g. IndicConformer / Whisper) run locally as a reference point | Optional. Native binaries may be blocked by Smart App Control, so this is phase 4 |

Every run stores the model name, version, test-set version and date, so any result can be reproduced.

## 4. Test dataset plan

### 4.1 What every test item records (metadata)

| Field | Values (examples) |
|---|---|
| Dialect / variety | Standard (Khari Boli), Bhojpuri, Awadhi, Braj, Bundeli, Haryanvi, Rajasthani (Marwari, Mewari), Chhattisgarhi, Magahi, Maithili-influenced, Malvi, Garhwali/Kumaoni-influenced, Dakhini, Bambaiya, Kolkata Hindi |
| First language (L1) | Hindi, or Hindi spoken as a second language by Bengali, Marathi, Gujarati, Punjabi, Odia, Assamese, Tamil, Telugu, Kannada and Malayalam speakers, and by North-East speakers |
| Region | State and district (self-reported) |
| Age band | 6–12, 13–17, 18–30, 31–45, 46–60, 60+ |
| Gender | Female, male, other, not stated |
| Area | Metro, tier-2/3 city, rural |
| Environment | Quiet room, home with TV/fan/cooler, street/traffic, market, train/bus, car, crowd or loudspeaker |
| Device | Low-end Android, flagship phone, earphones, Bluetooth headset, car system, smart speaker (far field), 8 kHz phone line |
| Speaking style | Command, conversational, read aloud, fast, hesitant (fillers, restarts), whispered, loud |
| Code-mix | Share of English words (0%, under 30%, over 30%), and the script the reference uses |
| Tags | numbers, date/time, contact name, app name, place, song/film, currency (lakh/crore), negation, multi-intent |

### 4.2 Test-set layers

| Layer | Purpose | Size guide |
|---|---|---|
| **Golden set** | The main fixed score. Balanced across the grid in 4.1 | ASR: about 20–30 h, 500+ speakers. NLU: 50+ utterances per intent |
| **Group sets** | One per dialect or demographic group, so each group gets its own score | At least 30 speakers / about 1 h per group, enough for a usable confidence interval |
| **Challenge sets** | Hard cases: numbers and dates, names, code-mix, noise, far field, children, elderly | 200–1,000 items each |
| **Regression set** | Every bug found becomes a test, so it doesn't come back | Grows over time |
| **Blind set** | Held back and used rarely (e.g. once per release), so no one tunes to it | About 10% of the golden set |

Rules for every set:
- **No overlap with training data**: no speaker, sentence or recording session that was used in training.
- **Versioned**: v1, v2…, and a version is never edited in place.
- **Each group's size shown next to its score.**

### 4.3 Public data to start with (licences and links verified during the build)

| Dataset | Use | Why it helps |
|---|---|---|
| AI4Bharat **IndicVoices** (Hindi) | ASR, dialect and demographic groups | Spontaneous speech from many districts, with speaker metadata |
| AI4Bharat **Lahaja** | ASR, dialect groups | Hindi test set built for accent and dialect variety |
| AI4Bharat **Kathbath** | ASR, noise | Read speech, with clean and noisy test splits |
| **Project Vaani** (IISc / ARTPARK / Google) | ASR, district-level variety | Speech collected district by district across India |
| **Gram Vaani** Hindi ASR challenge | ASR, rural telephone speech | 8 kHz rural phone speech |
| **MUCS 2021** Hindi-English | ASR, code-mix | Code-switched speech |
| Google **FLEURS** (hi_in), Mozilla **Common Voice** Hindi | ASR, baseline comparison | Widely reported, so results can be compared with papers |
| Amazon **MASSIVE** (hi-IN) | NLU | 60 intents and slots for an assistant |
| Facebook **MTOP** (Hindi) | NLU, nested slots | Task-oriented requests in Hindi |
| **HinglishTOP** | NLU, code-mix | Hinglish task-oriented requests |

**Gap:** I know of no public Hindi *spoken* NLU set (audio + intent + slots). The build will check again. Until one turns up, E2E sets are built in one of two ways:
- (a) record people speaking NLU test sentences;
- (b) mark a sample of the ASR sets above with intents and slots.

### 4.4 Building the missing data
- **NLU sentences:** the LLM writes variants of each test sentence in dialect, Hinglish and polite or informal forms. They are marked "needs native review" and stay out of the golden set until a native speaker approves them.
- **Recording plan:** a script per intent, read and spoken freely by the speaker groups in 4.1. Consent is recorded per speaker.
- **Synthetic audio (TTS + noise):** allowed only in challenge sets and always labelled synthetic. It never counts in the golden score, because TTS doesn't reproduce real accents.

## 5. How results are reported

- **Overall score, worst-group score and the gap between them.** A model can't pass on its average alone.
- **95% confidence interval** on every number (bootstrap). Groups that are too small show "low data" instead of a score.
- **Paired significance test** when comparing two models, so a 0.3% change is not reported as a win.
- **Release check:** you set thresholds per mode, for example WER ≤ X, no group more than Y worse than overall, and no regression-set failures. Each run shows **Pass** or **Fail**.

## 6. Testing challenges (also the core of the Learn section)

### 6.1 Data and coverage
1. **Dialects shade into each other.** There is no hard border between Awadhi and standard Hindi. Labels come from what speakers report about themselves and from their district, so they are approximate.
2. **Low-resource varieties** have little or no public speech, for example Bundeli, Bagheli and Malvi.
3. **Hard-to-reach speakers.** Rural women, older people and children are hard to record, so collected data leans young, male and urban.
4. **Test data may already have been seen in training.** Large models were trained on web data, so public sets such as FLEURS and Common Voice may already be in their training data. Scores on them can look better than they are.
5. **Speaker overlap** between training and test data inflates scores.
6. **Licences.** Some sets are non-commercial (CC BY-NC), so they can be used for research but not for a product.
7. **Synthetic data hides problems.** TTS voices and translated sentences are cleaner than real speech.

### 6.2 Hindi text and scoring
1. **Spelling variants** count as errors although the speech is identical: गई/गयी, लिए/लिये, nukta (ज़/ज), chandrabindu vs anusvara (हँ/हं), and Unicode forms (NFC, ZWJ/ZWNJ).
2. **Word boundaries:** "कर दो" vs "करदो", and "के लिए" vs "केलिए". This is why CER is reported next to WER.
3. **Numbers:** ४ / 4 / चार; "साढ़े तीन", "पौने चार", "सवा", "डेढ़", "ढाई"; lakh/crore; mixed forms such as "3 बजे" and "three बजे".
4. **English words:** "mobile" vs "मोबाइल". The same word in two scripts must not count as an error. This needs a rule about which script the reference uses, plus a transliteration-aware scorer.
5. **Transcribers disagree** with each other, and with speakers of a dialect they don't know. Measure agreement on a sample before trusting the reference.
6. **One normaliser for every model**, versioned. Otherwise two models' scores can't be compared.

### 6.3 Language understanding
1. **Code-mixing:** "kal subah 7 baje ka alarm set kar do". Speech is often Hinglish, written in Roman script, Devanagari or both.
2. **Dialect grammar and words:** "जाइब" (Bhojpuri), "जांगा" (Haryanvi), "म्हारो" (Rajasthani). Regional words for the same thing.
3. **Sanskrit-origin vs Urdu-origin words:** "कृपया" vs "मेहरबानी", "समय" vs "वक़्त".
4. **Politeness and fillers** that carry no intent: "ज़रा", "ना", "प्लीज़", "भैया", "आप/तुम/तू".
5. **Indian entities:** regional contact names, apps, places, film and song titles, festivals.
6. **Requests with more than one valid reading.** The gold label needs a rule, or more than one accepted answer.
7. **Slot boundary rules:** is "कल सुबह" one slot or two? Annotators must follow one guide.

### 6.4 Sound and devices
- Indian background noise: traffic and horns, pressure-cooker whistles, temple and mosque loudspeakers, ceiling fans and coolers, TVs, and crowded trains.
- Far-field speech, echoey rooms, low-end microphones, Bluetooth and 8 kHz phone audio, clipping, and several people talking at once.

### 6.5 Measurement and process
1. **The average hides the worst group.** Always report the worst group as well.
2. **Small groups give wide confidence intervals.** Plan sample sizes before collecting.
3. **WER doesn't map to task success.** One wrong digit fails the command, while ten wrong filler words do no harm.
4. **E2E failures need attribution** to ASR or NLU, or the wrong team fixes them.
5. **Tuning to the test set** over time. Use the blind set and refresh sets periodically.
6. **Reproducibility:** pin the model version, the set version and the normaliser version.
7. **Human evaluation** is still needed for what metrics miss: was the response appropriate, and was the wake-word or follow-up handled well.

### 6.6 Privacy and ethics
- A voice is personal data under India's **DPDP Act 2023**. Collect consent, keep data only for a stated purpose, and delete it on request.
- Children's data needs a parent's consent.
- Don't use real user logs without approval. Remove phone numbers, names and addresses from transcripts.
- Report fairness by group openly. Don't drop groups because their scores are poor.

## 7. What gets stored

New tables in the same SQLite database, per account like the rest of the app:

| Table | Holds |
|---|---|
| `vt_test_sets` | Name, mode, version, description, licence, source |
| `vt_items` | Audio path, reference transcript, gold intent and slots (JSON), and the metadata from 4.1 |
| `vt_models` | Name, kind (ASR/NLU/E2E), connection (upload or endpoint), version |
| `vt_runs` | Model, set, mode, normaliser version, status, summary metrics, pass/fail |
| `vt_results` | One row per item: output, per-item errors, failure bucket, latency |

- **Audio** is stored as files under `data/voice_tests/audio/` and not in the database.
- **Import formats:** JSONL manifests (NeMo / Hugging Face style) and CSV.
- **Metrics** (WER/CER alignment, slot F1, bootstrap) are written in Python in the backend, with unit tests that check them against known answers.

## 8. Build phases

| Phase | Delivers |
|---|---|
| **1** | Voice Testing menu and Learn section (dataset plan, metrics, challenges). Test-set import, Hindi text normaliser, **NLU-only** runs and report |
| **2** | **ASR-only** runs: audio import, WER/CER/entity WER, group breakdown, error browser with audio playback, coverage grid |
| **3** | **E2E** runs: chained or uploaded outputs, failure attribution, latency, task success |
| **4** | Compare and release check, HTTP endpoint connector, LLM-written NLU variants with a review queue, optional local baseline model |

Each phase ships with tests and is pushed when you ask, as before.

## 9. Decisions needed before building

1. **Who sees Voice Testing:** admin only (like Career), or every account?
2. **How models connect:** upload outputs only (safest for work models), or HTTP endpoints as well?
3. **Intent list to start with:** a MASSIVE-style starter list (alarm, call, message, music, weather, settings, reminders…), or your own list?
4. **Public sets to import first:** suggested order: Lahaja, Kathbath and IndicVoices (Hindi) for ASR, and MASSIVE hi-IN for NLU.

## Build status (2026-11-29)

Decisions taken (the first option in each of section 9's questions): admin only; models connect by uploading their outputs; a starter list of assistant intents (in the sample set); suggested order for public sets.

| Item | Status |
|---|---|
| Voice Testing menu, Learn section (8 pages) | Done |
| Test sets: JSONL/CSV import, metadata, versions (locked once they have runs), coverage grid, missing values | Done |
| Audio: upload files or copy from a local folder, playback in item lists | Done |
| ASR-only, NLU-only and E2E runs from uploaded outputs; Hindi normaliser `hi-norm-v1` | Done |
| Group breakdown with 95% intervals, worst group, low-data marking | Done |
| E2E failure causes (with a linked NLU run on gold transcripts) | Done |
| Compare (paired bootstrap), release check with editable limits | Done |
| Sample set with demo outputs | Done |
| HTTP endpoint connector, LLM-written NLU variants with review queue, local baseline model | Not built yet |

Differences from the plan: no separate `vt_models` table (model name and version are stored on each run); the normaliser folds single-word numbers only, not compounds such as दो सौ पचास or fractions such as साढ़े सात.
