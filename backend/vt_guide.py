"""Learn section of Voice Testing: how to test Hindi ASR and NLU for India's dialects and demographics.

Static content (public knowledge only). Dataset links are the same ones the Voice AI domain uses; MTOP and
Hinglish-TOP were checked on 2026-11-28.
"""

from __future__ import annotations

ARXIV = "https://arxiv.org/abs/"

MODES = [
    {"id": "asr", "title": "ASR only",
     "input": "Audio + reference transcript + speaker/recording metadata",
     "output": "Transcript (optionally confidence and latency)",
     "metrics": [
         ["WER", "Word error rate: (substitutions + deletions + insertions) / reference words, after the Hindi normaliser"],
         ["Raw WER", "The same without the Hindi folds. A big gap means spelling conventions, not the model, cause errors"],
         ["CER", "Character error rate, letters counted with their vowel signs. Less sensitive to word-boundary choices"],
         ["Entity WER", "Errors only on words inside slot values: names, numbers, times, apps. These decide the command"],
         ["Hindi / English WER", "Errors on Devanagari words vs English words (code-mix)"],
         ["False words on silence", "Words output for noise-only clips (reference left empty)"],
         ["Cut-offs", "The transcript stops early: the last reference words are all missing (endpointing)"],
     ]},
    {"id": "nlu", "title": "NLU only",
     "input": "Text (typed, gold transcript, romanised or ASR output) + gold intent and slots",
     "output": "Intent, slots, optional confidence",
     "metrics": [
         ["Intent accuracy", "Share of items with the right intent, with a 95% interval"],
         ["Intent macro-F1", "Averages F1 over intents, so rare intents count as much as common ones"],
         ["Slot F1", "Span-level: slot name and normalised value must both match (a `norm` value such as 07:30 is compared when given)"],
         ["Exact match", "Intent and every slot right. The headline NLU number"],
         ["Out-of-scope", "False accept (an out-of-scope request handled as in scope) and false reject (the reverse)"],
         ["ECE", "Calibration: whether a confidence of 0.9 is right about 90% of the time"],
     ]},
    {"id": "e2e", "title": "End to end",
     "input": "Audio + gold intent and slots",
     "output": "Transcript + intent + slots (+ latency, + success if the device reports it)",
     "metrics": [
         ["Task success", "Right intent and all slots (or the success flag the system reports)"],
         ["SemER", "Semantic error rate: intent and slot errors / (1 + gold slots), per item"],
         ["Latency p50 / p95", "End of speech to result, in ms"],
         ["Failure cause", "ASR caused, NLU caused, or both, using an NLU run on the gold transcripts of the same set"],
         ["Harmless ASR errors", "Transcript wrong but the task still succeeded. Shows why WER alone misleads"],
     ]},
]

METADATA = [
    {"field": "dialect", "label": "Dialect / variety",
     "values": ["standard", "haryanvi", "braj", "awadhi", "bhojpuri", "bundeli", "magahi", "maithili-influenced",
                "rajasthani", "chhattisgarhi", "malvi", "pahari", "dakhini", "bambaiya", "kolkata"],
     "why": "Each variety changes pronunciation, words and verb forms"},
    {"field": "l1", "label": "First language",
     "values": ["hindi", "bengali", "marathi", "gujarati", "punjabi", "odia", "assamese", "tamil", "telugu",
                "kannada", "malayalam", "north-east"],
     "why": "Hindi spoken as a second language has its own accent and grammar patterns"},
    {"field": "state", "label": "State / district", "values": [], "why": "Self-reported; gives a finer regional view"},
    {"field": "age", "label": "Age band", "values": ["6-12", "13-17", "18-30", "31-45", "46-60", "60+"],
     "why": "Children's and older voices are the most often under-tested"},
    {"field": "gender", "label": "Gender", "values": ["female", "male", "other"], "why": "Collected data usually leans male"},
    {"field": "area", "label": "Area", "values": ["metro", "tier-2/3", "rural"], "why": "Vocabulary, code-mix and devices differ"},
    {"field": "environment", "label": "Environment",
     "values": ["quiet", "home-tv-fan", "street-traffic", "market", "train-bus", "car", "crowd-loudspeaker"],
     "why": "Indian background noise is specific: horns, pressure cookers, fans, loudspeakers"},
    {"field": "device", "label": "Device",
     "values": ["low-end-android", "flagship", "earphones", "bluetooth", "car", "far-field", "phone-8khz"],
     "why": "Microphones, codecs and distance change the signal"},
    {"field": "style", "label": "Speaking style",
     "values": ["command", "conversational", "read", "fast", "hesitant", "whisper", "loud"],
     "why": "Read speech is easier than real commands with fillers and restarts"},
    {"field": "codemix", "label": "Code-mix", "values": ["none", "under 30%", "30% or more"],
     "why": "Computed from the reference: the share of English words"},
    {"field": "tags", "label": "Tags",
     "values": ["numbers", "date-time", "contact-name", "app-name", "place", "media-title", "currency", "negation",
                "multi-intent", "noise-only"],
     "why": "Hard cases you want a separate score for"},
]

LAYERS = [
    {"name": "Golden", "purpose": "The main fixed score, balanced across the grid", "size": "ASR about 20-30 h, 500+ speakers; NLU 50+ per intent"},
    {"name": "Group", "purpose": "One set per dialect or demographic group, so each gets its own score", "size": "30+ speakers or about 1 h per group"},
    {"name": "Challenge", "purpose": "Numbers, names, code-mix, noise, far field, children, elderly", "size": "200-1,000 items each"},
    {"name": "Regression", "purpose": "Every bug found becomes a test. Any failure fails the release check", "size": "Grows over time"},
    {"name": "Blind", "purpose": "Held back, used rarely (once per release) so nobody tunes to it", "size": "About 10% of golden"},
]

RULES = [
    "No speaker, sentence or session that appears in training data.",
    "A set version is never edited once it has runs. Make a new version instead.",
    "Show the number of items (and speakers) next to every group score; under 30 items is marked low data.",
    "Synthetic (TTS) audio only in challenge sets, always tagged synthetic, never in the golden score.",
    "LLM-written NLU variants need a native speaker's approval before they enter a set.",
    "One normaliser, versioned, for every model compared.",
]

DIALECTS = [
    {"name": "Standard Hindi (Khari Boli base)", "region": "Delhi, western UP", "markers": "The reference variety for most training data"},
    {"name": "Haryanvi", "region": "Haryana, outer Delhi", "markers": "\"सै\" for \"है\"; strong retroflex sounds"},
    {"name": "Braj", "region": "Mathura, Agra", "markers": "-ओ endings: \"मेरो\", \"गयो\""},
    {"name": "Awadhi", "region": "Lucknow, Ayodhya, central UP", "markers": "Future in -ब: \"जाब\"; different pronouns"},
    {"name": "Bhojpuri", "region": "Eastern UP, western Bihar", "markers": "\"बा\" for \"है\", \"जाइब\" (will go), \"का हाल बा\""},
    {"name": "Bundeli", "region": "Jhansi, Sagar (Bundelkhand)", "markers": "\"हओ\" for yes; local vocabulary"},
    {"name": "Magahi / Maithili-influenced", "region": "Central and north Bihar", "markers": "Bihari verb endings and honorific forms"},
    {"name": "Rajasthani (Marwari, Mewari)", "region": "Rajasthan", "markers": "\"म्हारो\" (my), \"थे\" (you), \"कोनी\" (not)"},
    {"name": "Chhattisgarhi", "region": "Chhattisgarh", "markers": "\"का करत हस\" (what are you doing)"},
    {"name": "Malvi", "region": "Indore, Ujjain", "markers": "Local verb forms and vocabulary"},
    {"name": "Pahari-influenced (Garhwali, Kumaoni)", "region": "Uttarakhand, Himachal", "markers": "Sound changes and local words"},
    {"name": "Dakhini", "region": "Hyderabad, Deccan", "markers": "\"नक्को\" (no), \"हौ\" (yes); Urdu-leaning words"},
    {"name": "Bambaiya", "region": "Mumbai", "markers": "\"अपुन\", heavy Marathi and English mixing"},
    {"name": "Kolkata Hindi", "region": "Kolkata, West Bengal", "markers": "Bengali vowel colouring; \"हम\" for \"मैं\""},
    {"name": "Hindi as a second language", "region": "South India, North-East, Punjab, Gujarat, Maharashtra",
     "markers": "Gender and number agreement varies; accent follows the first language"},
]

DATASETS = [
    {"name": "IndicVoices (Hindi)", "use": "ASR: dialect and demographic groups", "url": "https://huggingface.co/datasets/ai4bharat/IndicVoices",
     "paper": ARXIV + "2403.01926", "licence": "CC-BY-4.0 (gated)", "why": "Spontaneous speech from many districts with speaker metadata"},
    {"name": "Lahaja", "use": "ASR: dialect groups", "url": "https://huggingface.co/datasets/ai4bharat/Lahaja",
     "paper": ARXIV + "2408.11440", "licence": "MIT (gated)", "why": "12.5 h multi-accent Hindi test set, 132 speakers, mostly non-native"},
    {"name": "Kathbath", "use": "ASR: clean vs noisy", "url": "https://huggingface.co/datasets/ai4bharat/Kathbath",
     "paper": ARXIV + "2208.11761", "licence": "CC-BY-4.0 (gated)", "why": "Read speech with clean and noisy test splits"},
    {"name": "Project Vaani", "use": "ASR: district-level variety", "url": "https://huggingface.co/datasets/ARTPARK-IISc/Vaani",
     "paper": "", "licence": "CC-BY-4.0 (gated)", "why": "Speech collected district by district across India"},
    {"name": "Gram Vaani ASR challenge", "use": "ASR: rural telephone speech", "url": "https://sites.google.com/view/gramvaaniasrchallenge",
     "paper": "", "licence": "See site", "why": "8 kHz phone speech from rural callers"},
    {"name": "MUCS 2021 (Hindi-English)", "use": "ASR: code-mix", "url": "https://navana-tech.github.io/MUCS2021/",
     "paper": ARXIV + "2104.00235", "licence": "See site", "why": "Hindi-English code-switched challenge data"},
    {"name": "FLEURS (hi_in)", "use": "ASR: comparison with papers", "url": "https://huggingface.co/datasets/google/fleurs",
     "paper": ARXIV + "2205.12446", "licence": "CC-BY-4.0", "why": "Widely reported; check for training-data overlap"},
    {"name": "Mozilla Common Voice (Hindi)", "use": "ASR: comparison", "url": "https://commonvoice.mozilla.org/en/datasets",
     "paper": ARXIV + "1912.06670", "licence": "CC0", "why": "Read speech from volunteers; skewed demographics"},
    {"name": "Vistaar benchmark", "use": "ASR: one place to run many Indic sets", "url": "https://github.com/AI4Bharat/vistaar",
     "paper": ARXIV + "2305.15386", "licence": "MIT (code)", "why": "Scripts and test sets used in Indic ASR papers"},
    {"name": "MASSIVE (hi-IN)", "use": "NLU: intents and slots", "url": "https://huggingface.co/datasets/AmazonScience/massive",
     "paper": ARXIV + "2204.08582", "licence": "CC-BY-4.0", "why": "60 assistant intents; translated, so less natural phrasing"},
    {"name": "MTOP (Hindi)", "use": "NLU: nested intents and slots", "url": ARXIV + "2008.09335",
     "paper": ARXIV + "2008.09335", "licence": "See paper", "why": "Task-oriented requests in Hindi across 11 domains"},
    {"name": "Hinglish-TOP", "use": "NLU: code-mix", "url": "https://github.com/google-research-datasets/Hinglish-TOP-Dataset",
     "paper": ARXIV + "2211.07514", "licence": "See repo", "why": "About 10k human-written Hinglish requests with parses"},
    {"name": "Naamapadam", "use": "NLU: named entities", "url": "https://huggingface.co/datasets/ai4bharat/naamapadam",
     "paper": ARXIV + "2212.10168", "licence": "CC0-1.0", "why": "Hindi names, places and organisations"},
    {"name": "MUSAN noise", "use": "Challenge sets: added noise", "url": "https://www.openslr.org/17/",
     "paper": "", "licence": "CC-BY-4.0", "why": "Noise, music and babble to mix into clean audio"},
]

GAPS = [
    "No public Hindi spoken NLU set (audio + intent + slots) was found. E2E sets must be recorded, or built by labelling intents on a sample of the ASR sets.",
    "Little or no public speech for Bundeli, Bagheli, Malvi and many Pahari varieties.",
    "Few public sets have children or speakers over 60 in useful numbers.",
]

BUILDING = [
    {"title": "Recording plan", "how": "A script per intent, read and also spoken freely, by each speaker group in the metadata grid. Consent recorded per speaker."},
    {"title": "LLM-written NLU variants", "how": "Dialect, Hinglish and polite/informal rewrites of each test sentence. Marked synthetic until a native speaker approves them."},
    {"title": "Label a sample of ASR audio", "how": "Add intent and slots to commands found in IndicVoices or Vaani to get real E2E items."},
    {"title": "Noise and device challenge sets", "how": "Mix MUSAN noise or room impulses into clean commands; re-record through low-end phones and Bluetooth."},
    {"title": "Regression set from bugs", "how": "Every failure someone reports becomes an item, with the tag that explains it."},
]

NORMALISER = {
    "version": "hi-norm-v1",
    "steps": [
        ["Unicode", "NFC, remove zero-width joiners, lower case, remove punctuation including । and ॥"],
        ["Digits", "Devanagari digits to 0-9: ४ = 4"],
        ["Nukta", "Removed: ज़ = ज, फ़ = फ"],
        ["Chandrabindu", "Becomes anusvara: हँ = हं"],
        ["Final यी / ये", "Become ई / ए: गयी = गई, लिये = लिए (the word ये itself is kept)"],
        ["Number words", "Single words 0-100 become digits: सात = 7, पौने and compound numbers are not changed"],
        ["English loanwords", "About 70 common words in Devanagari become Latin: मोबाइल = mobile, अलार्म = alarm"],
    ],
    "limits": "Compound numbers (दो सौ पचास vs 250), fractions (साढ़े सात) and romanised Hindi are not folded yet. Use slot `norm` values for times and numbers in NLU sets.",
}

CHALLENGES = [
    {"group": "Data and coverage", "items": [
        {"title": "Dialects shade into each other", "detail": "There is no hard border between Awadhi and standard Hindi.",
         "fix": "Use self-reported dialect plus district; report both."},
        {"title": "Low-resource varieties", "detail": "Little or no public speech for many varieties.",
         "fix": "Plan targeted recording; mark these groups low data until filled."},
        {"title": "Hard-to-reach speakers", "detail": "Rural women, older people and children are under-recorded.",
         "fix": "Set quotas per cell before collection; track them in the coverage grid."},
        {"title": "Test data seen in training", "detail": "Large models trained on web data may have seen FLEURS or Common Voice.",
         "fix": "Keep a private recorded golden set; treat public-set scores as indicative."},
        {"title": "Speaker overlap", "detail": "The same voice in training and test inflates scores.",
         "fix": "Split by speaker, not by utterance; record speaker ids."},
        {"title": "Licences", "detail": "Some sets are non-commercial (CC BY-NC).",
         "fix": "Store the licence with every set; use NC data for research only."},
        {"title": "Synthetic data hides problems", "detail": "TTS and translated sentences are cleaner than real speech.",
         "fix": "Tag synthetic items; keep them out of the golden score."},
    ]},
    {"group": "Hindi text and scoring", "items": [
        {"title": "Spelling variants", "detail": "गई/गयी, लिए/लिये, nukta, chandrabindu, Unicode forms count as errors.",
         "fix": "Report WER after a versioned normaliser, and raw WER next to it."},
        {"title": "Word boundaries", "detail": "\"कर दो\" vs \"करदो\", \"के लिए\" vs \"केलिए\".",
         "fix": "Report CER next to WER."},
        {"title": "Numbers", "detail": "४ / 4 / चार; साढ़े तीन, पौने चार, सवा, डेढ़, ढाई; lakh and crore.",
         "fix": "Normalise digits; give slot `norm` values; tag number items for their own score."},
        {"title": "English words in two scripts", "detail": "\"mobile\" vs \"मोबाइल\".",
         "fix": "Agree which script the reference uses; fold common loanwords."},
        {"title": "Transcribers disagree", "detail": "Especially on dialects they don't speak.",
         "fix": "Double-transcribe a sample and measure agreement before trusting references."},
    ]},
    {"group": "Language understanding", "items": [
        {"title": "Code-mixing", "detail": "\"kal subah 7 baje ka alarm set kar do\", in Roman, Devanagari or both.",
         "fix": "Run each NLU set as clean, romanised and ASR-output variants."},
        {"title": "Dialect grammar and words", "detail": "\"जाइब\", \"सै\", \"म्हारो\"; regional words for the same thing.",
         "fix": "Group sets per dialect with native-speaker review."},
        {"title": "Sanskrit vs Urdu origin words", "detail": "\"कृपया\" vs \"मेहरबानी\", \"समय\" vs \"वक़्त\".",
         "fix": "Cover both registers in every intent."},
        {"title": "Politeness and fillers", "detail": "\"ज़रा\", \"ना\", \"प्लीज़\", \"भैया\", आप/तुम/तू carry no intent.",
         "fix": "Add filler variants to the challenge set."},
        {"title": "Indian entities", "detail": "Regional names, apps, places, films, festivals.",
         "fix": "Tag entity items; watch entity WER and slot F1."},
        {"title": "More than one valid reading", "detail": "Some requests fit two intents.",
         "fix": "Write a labelling guide; review disputed items."},
        {"title": "Slot boundaries", "detail": "Is \"कल सुबह\" one slot or two?",
         "fix": "One annotation guide for every annotator."},
    ]},
    {"group": "Sound and devices", "items": [
        {"title": "Indian background noise", "detail": "Horns, pressure-cooker whistles, loudspeakers, fans, coolers, TVs, trains.",
         "fix": "Tag environment on every item; noise challenge sets."},
        {"title": "Distance and hardware", "detail": "Far field, echo, low-end microphones, Bluetooth, 8 kHz phone audio, clipping.",
         "fix": "Tag device; record through real devices, not only simulated."},
        {"title": "Overlapping speakers", "detail": "Family members talking at the same time.",
         "fix": "Separate challenge set; don't mix into golden."},
    ]},
    {"group": "Measurement and process", "items": [
        {"title": "The average hides the worst group", "detail": "A good overall score can hide a group that fails.",
         "fix": "Report the worst group and its gap with every run."},
        {"title": "Small groups, wide intervals", "detail": "20 items can't separate 8% from 12% WER.",
         "fix": "Plan sample sizes; groups under 30 items show low data."},
        {"title": "WER doesn't equal task success", "detail": "One wrong digit fails the command; ten wrong fillers do not.",
         "fix": "Use entity WER and E2E task success, not WER alone."},
        {"title": "Who caused the failure", "detail": "Without attribution the wrong team gets the bug.",
         "fix": "Run NLU on gold transcripts of the E2E set and link the run."},
        {"title": "Tuning to the test set", "detail": "Repeated use turns a test set into a training signal.",
         "fix": "Keep a blind set; refresh sets with new versions."},
        {"title": "Reproducibility", "detail": "Scores change with model, set or normaliser version.",
         "fix": "Every run stores all three."},
        {"title": "What metrics miss", "detail": "Was the reply appropriate, the follow-up handled, the wake word right?",
         "fix": "Add a small human evaluation each release."},
    ]},
    {"group": "Privacy and ethics", "items": [
        {"title": "Voice is personal data", "detail": "India's DPDP Act 2023 applies to recordings.",
         "fix": "Consent, stated purpose, deletion on request."},
        {"title": "Children", "detail": "Children's data needs a parent's consent.",
         "fix": "Separate consent flow; restrict access."},
        {"title": "Real user logs", "detail": "Logs contain names, numbers and addresses.",
         "fix": "Use only with approval; remove personal details from transcripts."},
        {"title": "Fair reporting", "detail": "Dropping poorly scoring groups hides harm.",
         "fix": "Report every group, including weak ones."},
    ]},
]

CHECKLISTS = [
    {"title": "Before collecting data", "items": [
        "Metadata grid and quotas per cell agreed", "Consent form and purpose written", "Transcription and slot guide written",
        "Speakers kept apart from training data", "Licence of every public set recorded"]},
    {"title": "Before trusting a score", "items": [
        "Normaliser version is the same for both models", "Group sizes shown; low-data groups not used for decisions",
        "Confidence interval doesn't cross the threshold", "Raw vs normalised WER gap checked", "No synthetic items in the golden score"]},
    {"title": "Before a release", "items": [
        "Golden set passes the thresholds", "Worst-group gap within the limit", "Regression set has no failures",
        "E2E failure causes reviewed", "Blind set run once", "Small human evaluation done"]},
]

FORMATS = {
    "set_jsonl": '{"id": "hi-0001", "audio": "hi-0001.wav", "text": "कल सुबह सात बजे का अलार्म लगा दो", "intent": "alarm_set", '
                 '"slots": {"date": "कल", "time": "सुबह सात बजे"}, "speaker": "spk01", "dialect": "bhojpuri", "l1": "hindi", '
                 '"state": "Bihar", "age": "31-45", "gender": "female", "area": "rural", "environment": "home-tv-fan", '
                 '"device": "low-end-android", "style": "command", "tags": ["date-time", "numbers"], "synthetic": false}',
    "set_csv": "id,audio,text,intent,slots,speaker,dialect,age,gender,area,environment,device,style,tags\n"
               "hi-0001,hi-0001.wav,कल सुबह सात बजे का अलार्म लगा दो,alarm_set,date=कल; time=सुबह सात बजे,spk01,bhojpuri,31-45,female,rural,home-tv-fan,low-end-android,command,date-time;numbers",
    "asr": '{"id": "hi-0001", "text": "कल सुबह 7 बजे का अलार्म लगा दो", "latency_ms": 420}',
    "nlu": '{"id": "hi-0001", "intent": "alarm_set", "slots": {"date": "कल", "time": "सुबह सात बजे"}, "confidence": 0.93}',
    "e2e": '{"id": "hi-0001", "text": "कल सुबह 7 बजे का अलार्म लगा दो", "intent": "alarm_set", "slots": {"date": "कल", "time": "सुबह 7 बजे"}, "latency_ms": 910}',
}


def guide() -> dict:
    return {"modes": MODES, "metadata": METADATA, "layers": LAYERS, "rules": RULES, "dialects": DIALECTS,
            "datasets": DATASETS, "gaps": GAPS, "building": BUILDING, "normaliser": NORMALISER,
            "challenges": CHALLENGES, "checklists": CHECKLISTS, "formats": FORMATS}
