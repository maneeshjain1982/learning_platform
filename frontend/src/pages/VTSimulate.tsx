import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { vtSim, type VTConditions, type VTSim, type VTSlot } from "../api";
import { Crumbs, Detail } from "../components/Layout";
import { Field } from "../components/Sources";
import { ErrorBox, Icon, Thinking } from "../components/ui";
import { WordDiff, ms, pct } from "../components/VTCharts";

const COND_LABEL: Record<string, string> = { environment: "Environment", device: "Device", dialect: "Dialect", l1: "First language", age: "Age", style: "Speaking style" };
const FACTOR_LABEL: Record<string, string> = { base: "Base error rate", noise: "Background noise", device: "Device / microphone", accent: "Dialect accent",
  "second language": "Hindi as a second language", age: "Age of speaker", "speaking style": "Speaking style" };
const KIND: Record<string, { label: string; cls: string }> = {
  substitution: { label: "Wrong word", cls: "bg-pp-bg text-pp-fg" }, deletion: { label: "Missed word", cls: "bg-yt-bg text-yt-fg" },
  insertion: { label: "Extra word", cls: "bg-cs-bg text-cs-fg" }, "cut-off": { label: "Cut off", cls: "bg-yt-bg text-yt-fg" },
  style: { label: "Spelling only", cls: "bg-ground text-muted" },
};
const CAUSE: Record<string, string> = {
  asr: "NLU understood the correct text but not the ASR transcript, so the ASR caused this failure.",
  nlu: "The transcript was right, but NLU still got it wrong, so NLU caused this failure.",
  both: "NLU gets this wrong even on the correct text, and the transcript had errors too: both need work.",
  harmless_asr: "The ASR made mistakes, yet the task succeeded. This is why WER alone doesn't predict task success.",
  "": "Everything was right: transcript, intent and slots.",
};

const slotsToText = (s: VTSlot[]) => s.map((x) => `${x.name}=${x.value}`).join("; ");
const textToSlots = (t: string): VTSlot[] => t.split(";").map((p) => p.split("=")).filter((p) => p.length >= 2 && p[0].trim())
  .map(([n, ...v]) => ({ name: n.trim(), value: v.join("=").trim() }));

function Stage({ n, title, ok, children, aside }: { n: number; title: string; ok?: boolean | null; children: ReactNode; aside?: ReactNode }) {
  return (
    <section aria-labelledby={`st-${n}`} className="card p-5 flex flex-col gap-3">
      <div className="flex items-center gap-3">
        <span className="w-7 h-7 rounded-full bg-accent text-white text-sm font-semibold grid place-items-center shrink-0">{n}</span>
        <h2 id={`st-${n}`} className="font-semibold flex-1">{title}</h2>
        {ok === true && <span className="chip bg-ok-soft text-ok-dark"><Icon.check size={12} /> Right</span>}
        {ok === false && <span className="chip bg-yt-bg text-yt-fg"><Icon.close size={12} /> Errors</span>}
        {aside}
      </div>
      {children}
    </section>
  );
}

function Flow({ d }: { d: VTSim }) {
  const asrOk = d.asr.score.exact;
  const nluOk = d.nlu_hyp.score ? d.nlu_hyp.score.exact : null;
  const steps: { label: string; sub: string; ok: boolean | null }[] = [
    { label: "Speech", sub: d.conditions.environment || "—", ok: null },
    { label: "ASR", sub: `${d.asr.score.err} error${d.asr.score.err === 1 ? "" : "s"}`, ok: asrOk },
    { label: "Normaliser", sub: `raw ${d.asr.score.raw_err} → ${d.asr.score.err}`, ok: null },
    { label: "NLU", sub: d.nlu_hyp.intent, ok: nluOk },
    { label: "Action", sub: d.success ? "done" : "failed", ok: d.nlu_hyp.score ? d.success : null },
  ];
  return (
    <ol className="flex flex-wrap items-stretch gap-2" aria-label="Pipeline">
      {steps.map((s, i) => (
        <li key={s.label} className="flex items-center gap-2">
          <div className={`rounded-xl border px-3 py-2 min-w-[110px] ${s.ok === false ? "border-yt-fg/40 bg-yt-bg" : s.ok ? "border-ok/40 bg-ok-soft" : "border-line bg-white"}`}>
            <div className="text-sm font-semibold flex items-center gap-1">
              {s.ok === true && <Icon.check size={13} className="text-ok" />}{s.ok === false && <Icon.close size={13} className="text-yt-fg" />}{s.label}
            </div>
            <div className="text-xs text-muted truncate max-w-[140px]">{s.sub}</div>
          </div>
          {i < steps.length - 1 && <Icon.chevron size={16} className="text-muted" aria-hidden />}
        </li>
      ))}
    </ol>
  );
}

function NLUColumn({ title, d, gold }: { title: string; d: VTSim["nlu_hyp"]; gold: { intent: string; slots: VTSlot[] } }) {
  const found = new Set(d.slots.map((s) => s.name + "=" + s.value));
  return (
    <div className="flex flex-col gap-1.5 text-sm">
      <h3 className="font-semibold">{title}</h3>
      <p>Intent: <span className={`chip ${d.intent === gold.intent ? "bg-ok-soft text-ok-dark" : "bg-yt-bg text-yt-fg"}`}>{d.intent}{d.intent === gold.intent ? " ✓" : " ✕"}</span>
        <span className="text-xs text-muted ml-2">confidence {d.confidence.toFixed(2)}</span></p>
      <p className="text-xs text-muted">Matched keywords: {d.keywords.length ? d.keywords.join(", ") : "none"}</p>
      {gold.slots.map((s) => {
        const ok = found.has(s.name + "=" + s.value);
        return <p key={s.name}>{ok ? <Icon.check size={13} className="inline text-ok" /> : <Icon.close size={13} className="inline text-yt-fg" />} {s.name} = {s.value} {!ok && <span className="text-xs text-muted">(not found in the text)</span>}</p>;
      })}
      {!gold.slots.length && <p className="text-xs text-muted">No slots in this command.</p>}
    </div>
  );
}

export default function VTSimulate() {
  const opts = useQuery({ queryKey: ["vt-sim-opts"], queryFn: vtSim.options, staleTime: Infinity });
  const [ex, setEx] = useState("");
  const [text, setText] = useState("");
  const [intent, setIntent] = useState("");
  const [slotText, setSlotText] = useState("");
  const [cond, setCond] = useState<VTConditions>({});
  const [seed, setSeed] = useState(1);
  const [applied, setApplied] = useState<{ text: string; intent: string; slots: VTSlot[] } | null>(null);
  const load = (key: string) => {
    const e = opts.data?.examples.find((x) => x.key === key);
    if (!e) return;
    setEx(key); setText(e.text); setIntent(e.intent); setSlotText(slotsToText(e.slots)); setCond(e.conditions);
    setApplied({ text: e.text, intent: e.intent, slots: e.slots });
  };
  useEffect(() => { if (opts.data && !ex) load(opts.data.examples[0].key); }, [opts.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const sim = useQuery({
    queryKey: ["vt-sim", applied, cond, seed],
    queryFn: () => vtSim.run({ ...applied!, conditions: cond, seed }),
    enabled: !!applied, placeholderData: keepPreviousData,
  });
  const apply = () => setApplied({ text, intent, slots: textToSlots(slotText) });
  const d = sim.data;
  const fields = opts.data?.fields ?? {};

  return (
    <Detail wide>
      <header className="flex flex-col gap-2">
        <Crumbs items={[{ label: "Voice Testing", to: "/vt" }, { label: "End-to-end simulation" }]} />
        <h1 className="h-display text-2xl sm:text-[28px]">End-to-end simulation</h1>
        <p className="text-body max-w-[820px]">Follow one spoken command through ASR, the Hindi normaliser, NLU and scoring. Change the speaker and the conditions and watch where it breaks.
          The ASR and NLU here are simple stand-ins that behave like real ones, not real models.</p>
      </header>
      {opts.isError && <ErrorBox error={opts.error} onRetry={opts.refetch} />}

      <section aria-labelledby="sim-in" className="card p-5 flex flex-col gap-4">
        <h2 id="sim-in" className="font-semibold">The command and the speaker</h2>
        <Field id="sim-ex" label="Start from an example">
          <select id="sim-ex" className="input" value={ex} onChange={(e) => load(e.target.value)}>
            {opts.data?.examples.map((e) => <option key={e.key} value={e.key}>{e.text} · {e.intent}</option>)}
          </select>
        </Field>
        <form className="grid md:grid-cols-[2fr_1fr_1.5fr_auto] gap-3 items-end" onSubmit={(e) => { e.preventDefault(); apply(); }}>
          <Field id="sim-t" label="What the speaker said (reference)"><input id="sim-t" className="input" value={text} onChange={(e) => setText(e.target.value)} /></Field>
          <Field id="sim-i" label="Correct intent"><input id="sim-i" className="input" value={intent} onChange={(e) => setIntent(e.target.value)} /></Field>
          <Field id="sim-s" label="Correct slots"><input id="sim-s" className="input" value={slotText} onChange={(e) => setSlotText(e.target.value)} placeholder="time=सात बजे; date=कल" /></Field>
          <button type="submit" className="btn-primary btn-sm">Run</button>
        </form>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {Object.keys(COND_LABEL).map((k) => (
            <Field key={k} id={`sim-${k}`} label={COND_LABEL[k]}>
              <select id={`sim-${k}`} className="input py-1.5" value={(cond as Record<string, string>)[k] ?? ""} onChange={(e) => setCond({ ...cond, [k]: e.target.value })}>
                <option value="">not set</option>
                {fields[k]?.map((v) => <option key={v} value={v}>{v}</option>)}
              </select>
            </Field>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <button type="button" className="btn-outline btn-sm" onClick={() => setSeed(seed + 1)}><Icon.refresh size={15} /> Say it again</button>
          <span className="text-muted">Attempt {seed}. Each attempt draws new random errors at the same error rate.</span>
        </div>
      </section>

      {sim.isError && <ErrorBox error={sim.error} />}
      {!d && sim.isLoading && <Thinking label="Simulating" />}
      {d && (
        <div className={`flex flex-col gap-4 ${sim.isFetching ? "opacity-70" : ""}`}>
          <Flow d={d} />

          <Stage n={1} title="Speaker and conditions → chance of an error per word">
            <div className="flex flex-col gap-1.5 max-w-[620px]">
              {Object.entries(d.asr.factors).map(([k, v]) => (
                <div key={k} className="grid grid-cols-[190px_1fr_52px] items-center gap-3 text-sm">
                  <span>{FACTOR_LABEL[k] ?? k}</span>
                  <div className="h-2 bg-ground rounded-r-[4px]"><div className="h-2 bg-accent rounded-r-[4px]" style={{ width: `${Math.min(100, (v / 0.6) * 100)}%` }} /></div>
                  <span className="tabular-nums text-right">+{pct(v, 0)}</span>
                </div>
              ))}
              <div className="grid grid-cols-[190px_1fr_52px] items-center gap-3 text-sm font-semibold border-t border-line pt-1.5">
                <span>Each word is misheard with</span><span /><span className="tabular-nums text-right">{pct(d.asr.error_rate, 0)}</span>
              </div>
            </div>
            <p className="text-xs text-muted">Noise also makes the system stop listening too early (cut-off). Real systems differ; these numbers only show the direction and rough size of each effect.</p>
          </Stage>

          <Stage n={2} title="ASR: speech → text" ok={d.asr.score.exact} aside={<span className="text-xs text-muted">{ms(d.latency.asr)}</span>}>
            <div className="grid sm:grid-cols-[110px_1fr] gap-x-3 gap-y-1 text-[15px]">
              <span className="text-xs text-muted pt-1">Said</span><span>{applied?.text || <i className="text-muted">silence</i>}</span>
              <span className="text-xs text-muted pt-1">Transcript</span><span className="font-semibold">{d.asr.text || <i className="text-muted">nothing</i>}</span>
            </div>
            {d.asr.events.length > 0 ? (
              <ul className="flex flex-col gap-1 text-sm">
                {d.asr.events.map((e, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-2">
                    <span className={`chip ${KIND[e.kind].cls}`}>{KIND[e.kind].label}</span>
                    <span>{e.ref && <s className={e.kind === "style" ? "" : "text-yt-fg"}>{e.ref}</s>}{e.ref && e.hyp && " → "}{e.hyp && <b>{e.hyp}</b>}</span>
                    <span className="text-muted">{e.why}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-muted">The ASR heard every word right this time. Try "Say it again" or a noisier setting.</p>}
          </Stage>

          <Stage n={3} title="Normaliser and WER" ok={d.asr.score.exact}>
            <div className="grid md:grid-cols-2 gap-4 text-sm">
              <div className="flex flex-col gap-1">
                <h3 className="font-semibold">Before normalising (raw)</h3>
                <p><span className="text-xs text-muted">Ref</span> {d.asr.raw_ref}</p>
                <p><span className="text-xs text-muted">ASR</span> {d.asr.raw_hyp}</p>
                <p>Raw WER: <b>{pct(d.asr.score.raw_n ? d.asr.score.raw_err / d.asr.score.raw_n : null)}</b> ({d.asr.score.raw_err} of {d.asr.score.raw_n} words)</p>
              </div>
              <div className="flex flex-col gap-1">
                <h3 className="font-semibold">After the Hindi normaliser</h3>
                <p><span className="text-xs text-muted">Ref</span> {d.asr.norm_ref}</p>
                <p><span className="text-xs text-muted">ASR</span> {d.asr.norm_hyp}</p>
                <p>WER: <b>{pct(d.asr.score.ref_n ? d.asr.score.err / d.asr.score.ref_n : null)}</b> ({d.asr.score.sub} wrong · {d.asr.score.del} missed · {d.asr.score.ins} extra)</p>
              </div>
            </div>
            <p className="text-[15px]"><WordDiff ops={d.asr.score.ops} /></p>
            {d.asr.score.raw_err > d.asr.score.err && (
              <p className="text-sm text-muted">{d.asr.score.raw_err - d.asr.score.err} of the raw errors were only spelling (digits, Latin script, spelling variants), so the normaliser doesn't count them.</p>
            )}
          </Stage>

          <Stage n={4} title="NLU: text → intent and slots" ok={d.nlu_hyp.score ? d.nlu_hyp.score.exact : null} aside={<span className="text-xs text-muted">{ms(d.latency.nlu)}</span>}>
            {applied?.intent ? (
              <div className="grid md:grid-cols-2 gap-5">
                <NLUColumn title="On the ASR transcript (what really happens)" d={d.nlu_hyp} gold={{ intent: applied.intent, slots: applied.slots }} />
                <NLUColumn title="On the correct text (for finding the cause)" d={d.nlu_gold} gold={{ intent: applied.intent, slots: applied.slots }} />
              </div>
            ) : <p className="text-sm text-muted">Add the correct intent to score NLU.</p>}
            <p className="text-xs text-muted">The stand-in NLU matches keywords on the normalised text and finds a slot when all of its words are in the text, which is why a missed or misheard word loses the slot.</p>
          </Stage>

          <Stage n={5} title="Result and cause" ok={d.nlu_hyp.score ? d.success : null}>
            <div className="grid md:grid-cols-[1fr_1fr] gap-5 text-sm">
              <div className="flex flex-col gap-1.5">
                <p className="text-lg font-semibold">{!d.nlu_hyp.score ? "No intent to check" : d.success ? "Task done" : "Task failed"}</p>
                <p>{CAUSE[d.bucket] ?? ""}</p>
              </div>
              <div className="flex flex-col gap-1">
                <h3 className="font-semibold">Latency</h3>
                {(["asr", "nlu", "network"] as const).map((k) => (
                  <div key={k} className="grid grid-cols-[80px_1fr_70px] items-center gap-2">
                    <span className="uppercase text-xs text-muted">{k}</span>
                    <div className="h-2 bg-ground rounded-r-[4px]"><div className="h-2 bg-accent rounded-r-[4px]" style={{ width: `${(d.latency[k] / d.latency.total) * 100}%` }} /></div>
                    <span className="tabular-nums text-right">{ms(d.latency[k])}</span>
                  </div>
                ))}
                <p className="font-semibold">Total {ms(d.latency.total)}</p>
              </div>
            </div>
          </Stage>
        </div>
      )}

      <Sweep cond={cond} />
    </Detail>
  );
}

function Sweep({ cond }: { cond: VTConditions }) {
  const qc = useQueryClient();
  const [field, setField] = useState("environment");
  const [seed, setSeed] = useState(1);
  const q = useQuery({ queryKey: ["vt-sweep", field, seed], queryFn: () => vtSim.sweep(field, seed), placeholderData: keepPreviousData });
  const [override, setOverride] = useState(false);
  const runs = useMutation({
    mutationFn: () => vtSim.toRuns(seed, override ? cond : {}),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["vt-dash"] }); qc.invalidateQueries({ queryKey: ["vt-runs"] }); qc.invalidateQueries({ queryKey: ["vt-sets"] }); },
  });
  const rows = q.data?.rows ?? [];
  const bar = (v: number | null, max = 1) => (
    <div className="flex items-center gap-2">
      <div className="h-2 flex-1 min-w-[60px] bg-ground rounded-r-[4px]"><div className="h-2 bg-accent rounded-r-[4px]" style={{ width: `${Math.min(100, ((v ?? 0) / max) * 100)}%` }} /></div>
      <span className="tabular-nums w-12 text-right">{pct(v)}</span>
    </div>
  );
  const maxWer = Math.max(0.05, ...rows.map((r) => r.wer ?? 0));
  return (
    <section aria-labelledby="sw-h" className="card p-5 flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[260px]">
          <h2 id="sw-h" className="font-semibold">The whole sample set under each condition</h2>
          <p className="text-sm text-muted">All 32 sample commands, once per value. Everything else stays as each command's own speaker.</p>
        </div>
        <Field id="sw-f" label="Change">
          <select id="sw-f" className="input py-1.5" value={field} onChange={(e) => setField(e.target.value)}>
            {["environment", "device", "dialect", "age", "style"].map((f) => <option key={f} value={f}>{COND_LABEL[f]}</option>)}
          </select>
        </Field>
        <button type="button" className="btn-outline btn-sm" onClick={() => setSeed(seed + 1)}><Icon.refresh size={15} /> New draw</button>
      </div>
      {q.isError && <ErrorBox error={q.error} />}
      <div className={`overflow-x-auto ${q.isFetching ? "opacity-70" : ""}`}>
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-muted border-b border-line">
            <th className="py-2 pr-3">{COND_LABEL[field]}</th><th className="py-2 pr-3 min-w-[150px]">WER</th><th className="py-2 pr-3 text-right">Raw WER</th>
            <th className="py-2 pr-3 text-right">Intent right</th><th className="py-2 pr-3 min-w-[150px]">Task success</th><th className="py-2 pr-3 text-right">p95 latency</th><th className="py-2">Failures caused by</th>
          </tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.value} className="border-b border-line last:border-0">
              <td className="py-2 pr-3 font-medium">{r.value}</td>
              <td className="py-2 pr-3">{bar(r.wer, maxWer)}</td>
              <td className="py-2 pr-3 text-right tabular-nums text-muted">{pct(r.raw_wer)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{pct(r.intent_acc)}</td>
              <td className="py-2 pr-3">{bar(r.task_success)}</td>
              <td className="py-2 pr-3 text-right tabular-nums">{ms(r.latency_p95)}</td>
              <td className="py-2 text-xs">ASR {r.buckets.asr ?? 0} · NLU {r.buckets.nlu ?? 0} · both {r.buckets.both ?? 0}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <p className="text-xs text-muted">With 32 commands per row the numbers jump between draws: the same small-sample problem real group scores have.</p>
      <div className="border-t border-line pt-3 flex flex-wrap items-center gap-3">
        <button type="button" className="btn-primary btn-sm" disabled={runs.isPending} onClick={() => runs.mutate()}>Send to the dashboard</button>
        <label className="text-sm flex items-center gap-2"><input type="checkbox" className="w-4 h-4" checked={override} onChange={(e) => setOverride(e.target.checked)} />
          use the conditions chosen above for every command</label>
        <span className="text-sm text-muted">Creates NLU, ASR and end-to-end runs on the sample set, so the dashboard, reports and compare can be explored with them.</span>
        {runs.data && <span className="text-sm">Created: <Link className="text-accent font-semibold" to={`/vt/runs/${runs.data.e2e}`}>end-to-end report</Link> · <Link className="text-accent" to={`/vt/runs/${runs.data.asr}`}>ASR</Link> · <Link className="text-accent" to={`/vt/runs/${runs.data.nlu}`}>NLU</Link> · <Link className="text-accent" to="/vt">dashboard</Link></span>}
        {runs.isError && <ErrorBox error={runs.error} />}
      </div>
    </section>
  );
}
