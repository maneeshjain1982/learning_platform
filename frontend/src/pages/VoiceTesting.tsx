import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Link, Outlet, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError, vt, type VTLayer, type VTMode, type VTResult, type VTRunBrief, type VTThresholds } from "../api";
import { useMe } from "../components/Auth";
import { Dialog } from "../components/EditItem";
import { Crumbs, Detail, SideHeading, SideLink, TwoPane } from "../components/Layout";
import { Field } from "../components/Sources";
import { ErrorBox, Icon, Thinking, ago } from "../components/ui";
import { CheckChip, GroupBars, HeatGrid, TrendLine, WordDiff, ciText, ms, pct, signed } from "../components/VTCharts";
import { LEARN_PARTS } from "./VTLearn";

export const MODE_LABEL: Record<VTMode, string> = { asr: "ASR only", nlu: "NLU only", e2e: "End to end" };
const MODES: VTMode[] = ["asr", "nlu", "e2e"];
const LAYERS: VTLayer[] = ["golden", "group", "challenge", "regression", "blind"];
const FIELD_LABEL: Record<string, string> = {
  dialect: "Dialect", l1: "First language", state: "State", age: "Age", gender: "Gender", area: "Area",
  environment: "Environment", device: "Device", style: "Style", codemix: "Code-mix", synthetic: "Real / synthetic", tags: "Tag",
};
const BUCKET_LABEL: Record<string, string> = {
  asr: "ASR caused", nlu: "NLU caused", both: "Both", asr_likely: "ASR (likely)", harmless_asr: "Harmless ASR error",
};

function readText(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(r.error);
    r.readAsText(file, "utf-8");
  });
}
function readB64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result).split(",")[1] ?? "");
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
}

// ---------------------------------------------------------------- layout

export function VTLayout() {
  const me = useMe();
  if (!me.is_admin) return (
    <main className="max-w-[640px] mx-auto w-full px-4 sm:px-8 py-16 flex flex-col gap-3 items-start">
      <h1 className="h-display text-2xl">Not available for this account</h1>
      <p className="text-body">Voice Testing is for the admin account.</p>
      <Link className="btn-outline" to="/">Go to Home</Link>
    </main>
  );
  const side = (
    <div className="pb-8">
      <SideHeading>Testing</SideHeading>
      <SideLink to="/vt" end icon={<Icon.grid size={16} />}>Dashboard</SideLink>
      <SideLink to="/vt/sets" icon={<Icon.db size={16} />}>Test sets</SideLink>
      <SideLink to="/vt/run/new" icon={<Icon.play size={16} />}>New run</SideLink>
      <SideLink to="/vt/runs" icon={<Icon.doc size={16} />}>Runs</SideLink>
      <SideLink to="/vt/compare" icon={<Icon.refresh size={16} />}>Compare</SideLink>
      <SideLink to="/vt/simulate" icon={<Icon.sparkle size={16} />}>End-to-end simulation</SideLink>
      <SideLink to="/vt/settings" icon={<Icon.check size={16} />}>Release check</SideLink>
      <SideHeading>Learn</SideHeading>
      {LEARN_PARTS.map((p) => (
        <SideLink key={p.id} to={`/vt/learn/${p.id}`} icon={<Icon.book size={16} />}>{p.label}</SideLink>
      ))}
    </div>
  );
  return <TwoPane sideLabel="Voice Testing menu" side={side}><ServerCheck><Outlet /></ServerCheck></TwoPane>;
}

/** run.bat used to leave an already-running (older) server in place; then every Voice Testing call is a 404. */
function ServerCheck({ children }: { children: ReactNode }) {
  const q = useQuery({ queryKey: ["vt-guide"], queryFn: vt.guide, staleTime: Infinity, retry: false });
  if (q.error instanceof ApiError && q.error.status === 404) return (
    <Detail>
      <h1 className="h-display text-2xl">The server needs a restart</h1>
      <p className="text-body">The Study Companion server that is running was started before Voice Testing was added, so it doesn't know these pages yet.</p>
      <ol className="list-decimal pl-5 text-body flex flex-col gap-1">
        <li>Close the black Study Companion window (or press Ctrl+C in it).</li>
        <li>Start <code>run.bat</code> again. It now restarts an old server by itself.</li>
        <li>Reload this page.</li>
      </ol>
    </Detail>
  );
  return <>{children}</>;
}

function Head({ crumbs, title, sub, actions }: { crumbs?: { label: string; to?: string }[]; title: string; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-col gap-2">
      {crumbs && <Crumbs items={[{ label: "Voice Testing", to: "/vt" }, ...crumbs]} />}
      <div className="flex flex-wrap items-start gap-3">
        <div className="flex-1 min-w-[240px]">
          <h1 className="h-display text-2xl sm:text-[28px]">{title}</h1>
          {sub && <p className="text-body mt-1">{sub}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  );
}

function Tile({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="card p-4 flex flex-col gap-0.5">
      <span className="text-xs font-semibold text-muted">{label}</span>
      <span className="text-xl font-semibold tabular-nums">{value}</span>
      {hint && <span className="text-xs text-muted">{hint}</span>}
    </div>
  );
}

function ModeTabs({ value, onChange, label = "Mode" }: { value: VTMode; onChange: (m: VTMode) => void; label?: string }) {
  return (
    <div role="radiogroup" aria-label={label} className="inline-flex p-1 rounded-xl bg-ground border border-line gap-1">
      {MODES.map((m) => (
        <button key={m} type="button" role="radio" aria-checked={value === m} onClick={() => onChange(m)}
          className={`px-3.5 min-h-[36px] rounded-lg text-sm font-semibold ${value === m ? "bg-white shadow-sm text-ink" : "text-muted hover:text-ink"}`}>
          {MODE_LABEL[m]}
        </button>
      ))}
    </div>
  );
}

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
const primaryText = (r: VTRunBrief | null | undefined) => (r?.primary ? pct(r.primary.value) : "—");

// ---------------------------------------------------------------- dashboard

export function VTDashboard() {
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["vt-dash"], queryFn: vt.dashboard });
  const sample = useMutation({
    mutationFn: vt.sample,
    onSuccess: (s) => { qc.invalidateQueries({ queryKey: ["vt-sets"] }); nav(`/vt/run/new?set=${s.id}&demo=1`); },
  });
  if (q.isLoading) return <Detail wide><Thinking label="Loading" /></Detail>;
  if (q.isError) return <Detail wide><ErrorBox error={q.error} onRetry={q.refetch} /></Detail>;
  const d = q.data!;
  return (
    <Detail wide>
      <Head title="Voice Testing" sub="Hindi ASR, NLU and end-to-end results, by dialect and demographic group."
        actions={<><Link to="/vt/run/new" className="btn-primary btn-sm"><Icon.play size={15} /> New run</Link>
          <Link to="/vt/sets" className="btn-outline btn-sm"><Icon.db size={15} /> Test sets</Link></>} />

      {d.runs === 0 && (
        <section className="card p-5 flex flex-wrap items-center gap-4 border-dashed">
          <span className="w-10 h-10 rounded-xl bg-accent-soft text-accent grid place-items-center"><Icon.mic size={20} /></span>
          <div className="flex-1 min-w-[240px]">
            <h2 className="font-semibold">No runs yet</h2>
            <p className="text-sm text-muted">Import a test set and upload your model's outputs, or try the dashboard with a small made-up sample set and demo outputs.</p>
          </div>
          <button type="button" className="btn-primary btn-sm" disabled={sample.isPending} onClick={() => sample.mutate()}>Try the sample</button>
          <Link to="/vt/sets?new=1" className="btn-outline btn-sm">Import a test set</Link>
          <Link to="/vt/simulate" className="btn-outline btn-sm">See the simulation</Link>
          <Link to="/vt/learn" className="btn-outline btn-sm">Read the guide</Link>
          {sample.isError && <ErrorBox error={sample.error} />}
        </section>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        {MODES.map((m) => {
          const md = d.modes[m];
          const r = md.latest;
          return (
            <section key={m} aria-labelledby={`dash-${m}`} className="card p-5 flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <h2 id={`dash-${m}`} className="font-semibold">{MODE_LABEL[m]}</h2>
                {r && <CheckChip passed={r.check.passed} />}
              </div>
              {!r ? (
                <p className="text-sm text-muted flex-1">No {MODE_LABEL[m]} run yet.</p>
              ) : (
                <>
                  <div>
                    <div className="flex items-baseline gap-2">
                      <span className="text-[34px] leading-none font-display font-semibold tabular-nums">{primaryText(r)}</span>
                      <span className="text-sm text-muted">{r.primary?.label}</span>
                    </div>
                    {r.primary?.ci && <p className="text-xs text-muted mt-1">95% interval {ciText(r.primary.ci)}</p>}
                  </div>
                  <p className="text-sm text-body">{r.model_name}{r.model_version && ` · ${r.model_version}`} on {r.set_label}</p>
                  <p className="text-sm">
                    {r.worst ? <>Worst group: <b>{FIELD_LABEL[r.worst.field] ?? r.worst.field} = {r.worst.value}</b> at {pct(r.worst.score)} ({signed(r.primary?.lower_is_better ? r.worst.gap : -r.worst.gap)})</>
                      : <span className="text-muted">No group has enough data for a worst-group score.</span>}
                  </p>
                  <TrendLine label={r.primary?.label ?? ""} lowerIsBetter={m === "asr"}
                    points={md.trend.map((t) => ({ value: t.value, label: `${t.model}${t.version ? ` · ${t.version}` : ""}`, sub: `${t.set} · ${ago(t.at)}` }))} />
                  {m === "e2e" && md.buckets && Object.keys(md.buckets).length > 0 && (
                    <div className="flex flex-col gap-1">
                      <span className="text-xs font-semibold text-muted">Failure causes</span>
                      {Object.entries(md.buckets).filter(([k]) => k !== "harmless_asr").map(([k, n]) => (
                        <span key={k} className="text-sm flex justify-between"><span>{BUCKET_LABEL[k] ?? k}</span><b className="tabular-nums">{n}</b></span>
                      ))}
                      {md.buckets.harmless_asr ? <span className="text-xs text-muted">{md.buckets.harmless_asr} passed despite ASR errors</span> : null}
                    </div>
                  )}
                  <Link to={`/vt/runs/${r.id}`} className="text-sm text-accent font-semibold mt-auto">Open report →</Link>
                </>
              )}
            </section>
          );
        })}
      </div>

      {MODES.some((m) => d.modes[m].failures.length) && (
        <section aria-labelledby="dash-fail" className="card p-5 flex flex-col gap-3">
          <h2 id="dash-fail" className="font-semibold">Newest failures</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-muted border-b border-line">
                <th className="py-2 pr-3">Mode</th><th className="py-2 pr-3">Item</th><th className="py-2 pr-3">Reference</th><th className="py-2">Output</th>
              </tr></thead>
              <tbody>
                {MODES.flatMap((m) => d.modes[m].failures.map((f) => (
                  <tr key={m + f.key} className="border-b border-line last:border-0 align-top">
                    <td className="py-2 pr-3 whitespace-nowrap">{MODE_LABEL[m]}</td>
                    <td className="py-2 pr-3 font-mono text-xs">{f.key}</td>
                    <td className="py-2 pr-3">{m !== "asr" && <span className="chip bg-ground text-body mr-1">{f.intent}</span>}{f.ref || <i className="text-muted">silence</i>}</td>
                    <td className="py-2">{m !== "asr" && <span className="chip bg-ground text-body mr-1">{f.output?.intent || "—"}</span>}{f.output?.text}
                      {f.bucket && <span className="chip bg-pp-bg text-pp-fg ml-1">{BUCKET_LABEL[f.bucket] ?? f.bucket}</span>}</td>
                  </tr>
                )))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <p className="text-xs text-muted">{d.sets} test sets · {d.items} items · {d.runs} runs. Outputs are uploaded files; nothing is sent to an outside service.</p>
    </Detail>
  );
}

// ---------------------------------------------------------------- test sets

export function VTSets() {
  const [sp, setSp] = useSearchParams();
  const q = useQuery({ queryKey: ["vt-sets"], queryFn: vt.sets });
  const creating = sp.get("new") === "1";
  return (
    <Detail wide>
      <Head crumbs={[{ label: "Test sets" }]} title="Test sets"
        sub="Versioned sets with audio, reference text, gold intent and slots, and speaker metadata."
        actions={<button type="button" className="btn-primary btn-sm" onClick={() => setSp({ new: "1" })}><Icon.plus size={15} /> New test set</button>} />
      {q.isLoading && <Thinking label="Loading" />}
      {q.isError && <ErrorBox error={q.error} onRetry={q.refetch} />}
      {q.data?.length === 0 && <p className="text-muted">No test sets yet.</p>}
      <div className="grid gap-3 md:grid-cols-2">
        {q.data?.map((s) => (
          <Link key={s.id} to={`/vt/sets/${s.id}`} className="card p-4 flex flex-col gap-2 hover:border-accent">
            <div className="flex items-start gap-2">
              <span className="font-semibold flex-1">{s.name} <span className="text-muted font-normal">· v{s.version}</span></span>
              <span className="chip bg-accent-soft text-accent-dark">{s.layer}</span>
              {s.locked && <span className="chip bg-ground text-muted">locked</span>}
            </div>
            {s.description && <p className="text-sm text-muted line-clamp-2">{s.description}</p>}
            <p className="text-xs text-muted">{s.items} items · {s.with_audio} with audio · {s.with_intent} with intent · {s.runs} runs{s.licence && ` · ${s.licence}`}</p>
          </Link>
        ))}
      </div>
      {creating && <NewSetDialog onClose={() => setSp({})} />}
    </Detail>
  );
}

function NewSetDialog({ onClose }: { onClose: () => void }) {
  const nav = useNavigate();
  const qc = useQueryClient();
  const guide = useQuery({ queryKey: ["vt-guide"], queryFn: vt.guide });
  const [f, setF] = useState({ name: "", layer: "golden" as VTLayer, description: "", source: "", licence: "", data: "" });
  const fileRef = useRef<HTMLInputElement>(null);
  const create = useMutation({
    mutationFn: () => vt.createSet(f),
    onSuccess: (s) => { qc.invalidateQueries({ queryKey: ["vt-sets"] }); nav(`/vt/sets/${s.id}`); },
  });
  return (
    <Dialog title="New test set" onClose={onClose}>
      <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); create.mutate(); }}>
        <Field id="ns-name" label="Name"><input id="ns-name" className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Hindi commands golden set" /></Field>
        <Field id="ns-layer" label="Layer" hint="Regression sets fail the release check on any failure.">
          <select id="ns-layer" className="input" value={f.layer} onChange={(e) => setF({ ...f, layer: e.target.value as VTLayer })}>
            {LAYERS.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </Field>
        <Field id="ns-desc" label="Description"><input id="ns-desc" className="input" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <div className="grid sm:grid-cols-2 gap-3">
          <Field id="ns-src" label="Source"><input id="ns-src" className="input" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} placeholder="Lahaja test split" /></Field>
          <Field id="ns-lic" label="Licence"><input id="ns-lic" className="input" value={f.licence} onChange={(e) => setF({ ...f, licence: e.target.value })} placeholder="CC-BY-4.0" /></Field>
        </div>
        <Field id="ns-data" label="Items (optional now)" hint="JSONL, a JSON array, or CSV with a header row. Audio is added on the next page.">
          <textarea id="ns-data" className="input min-h-[120px] font-mono text-xs" value={f.data} onChange={(e) => setF({ ...f, data: e.target.value })}
            placeholder={guide.data?.formats.set_jsonl} />
        </Field>
        <input ref={fileRef} type="file" accept=".jsonl,.json,.csv,.txt" className="hidden"
          onChange={async (e) => { const file = e.target.files?.[0]; if (file) setF({ ...f, data: await readText(file), name: f.name || file.name.replace(/\.[^.]+$/, "") }); e.target.value = ""; }} />
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-outline btn-sm" onClick={() => fileRef.current?.click()}>Load a file</button>
          <Link to="/vt/learn/formats" className="btn-outline btn-sm" onClick={onClose}>File formats</Link>
          <button type="submit" className="btn-primary btn-sm ml-auto" disabled={!f.name.trim() || create.isPending}>Create</button>
        </div>
        {create.isError && <ErrorBox error={create.error} />}
      </form>
    </Dialog>
  );
}

export function VTSetDetail() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const qc = useQueryClient();
  const [rows, setRows] = useState("dialect");
  const [cols, setCols] = useState("age");
  const q = useQuery({ queryKey: ["vt-set", id, rows, cols], queryFn: () => vt.set(id, rows, cols) });
  const [dialog, setDialog] = useState<"items" | "audio" | "edit" | null>(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["vt-set", id] }); qc.invalidateQueries({ queryKey: ["vt-items", id] }); qc.invalidateQueries({ queryKey: ["vt-sets"] }); };
  const version = useMutation({ mutationFn: () => vt.newVersion(id), onSuccess: (s) => { refresh(); nav(`/vt/sets/${s.id}`); } });
  const remove = useMutation({ mutationFn: () => vt.deleteSet(id), onSuccess: () => { qc.invalidateQueries({ queryKey: ["vt-sets"] }); nav("/vt/sets"); } });
  if (q.isLoading) return <Detail wide><Thinking label="Loading" /></Detail>;
  if (q.isError) return <Detail wide><ErrorBox error={q.error} onRetry={q.refetch} /></Detail>;
  const s = q.data!;
  const fields = Object.keys(FIELD_LABEL);
  return (
    <Detail wide>
      <Head crumbs={[{ label: "Test sets", to: "/vt/sets" }, { label: s.label }]} title={`${s.name} · v${s.version}`}
        sub={s.description}
        actions={<>
          <Link to={`/vt/run/new?set=${s.id}${s.is_sample ? "&demo=1" : ""}`} className="btn-primary btn-sm"><Icon.play size={15} /> New run</Link>
          {!s.locked && <button type="button" className="btn-outline btn-sm" onClick={() => setDialog("items")}><Icon.plus size={15} /> Add items</button>}
          <button type="button" className="btn-outline btn-sm" onClick={() => setDialog("audio")}><Icon.mic size={15} /> Add audio</button>
          <button type="button" className="btn-outline btn-sm" onClick={() => setDialog("edit")}><Icon.edit size={15} /> Edit</button>
          <button type="button" className="btn-outline btn-sm" disabled={version.isPending} onClick={() => version.mutate()}>New version</button>
          <button type="button" className="btn-outline btn-sm" onClick={() => { if (confirm(`Delete ${s.label}, its items and audio? Runs keep their scores.`)) remove.mutate(); }}><Icon.trash size={15} /> Delete</button>
        </>} />
      {(version.isError || remove.isError) && <ErrorBox error={version.error || remove.error} />}

      <div className="grid gap-3 grid-cols-2 md:grid-cols-5">
        <Tile label="Items" value={s.items} />
        <Tile label="Speakers" value={s.coverage.speakers || "—"} />
        <Tile label="With audio" value={s.with_audio} />
        <Tile label="With intent" value={s.with_intent} hint={s.with_intent ? "NLU and E2E runs possible" : "ASR runs only"} />
        <Tile label="Layer" value={s.layer} hint={s.locked ? "Locked: has runs" : "Editable"} />
      </div>
      <p className="text-xs text-muted">{[s.source && `Source: ${s.source}`, s.licence && `Licence: ${s.licence}`, s.versions.length > 1 && `Versions: ${s.versions.map((v) => `v${v.version}`).join(", ")}`].filter(Boolean).join(" · ")}</p>

      <section aria-labelledby="cov-h" className="card p-5 flex flex-col gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <h2 id="cov-h" className="font-semibold flex-1">Coverage</h2>
          <Field id="cov-r" label="Rows"><select id="cov-r" className="input py-1.5" value={rows} onChange={(e) => setRows(e.target.value)}>{fields.map((f) => <option key={f} value={f}>{FIELD_LABEL[f]}</option>)}</select></Field>
          <Field id="cov-c" label="Columns"><select id="cov-c" className="input py-1.5" value={cols} onChange={(e) => setCols(e.target.value)}>{fields.map((f) => <option key={f} value={f}>{FIELD_LABEL[f]}</option>)}</select></Field>
        </div>
        {s.items ? <HeatGrid rowLabel={FIELD_LABEL[rows]} colLabel={FIELD_LABEL[cols]} rows={s.grid.row_values} cols={s.grid.col_values} cells={s.grid.cells} lowAt={s.coverage.low_data} />
          : <p className="text-sm text-muted">Add items to see coverage.</p>}
        {Object.entries(s.coverage.missing).some(([, v]) => v.length) && (
          <div className="flex flex-col gap-1.5">
            <h3 className="text-sm font-semibold">Not covered yet</h3>
            {Object.entries(s.coverage.missing).filter(([, v]) => v.length).map(([f, vals]) => (
              <p key={f} className="text-sm"><span className="text-muted">{FIELD_LABEL[f] ?? f}:</span> {vals.join(", ")}</p>
            ))}
          </div>
        )}
      </section>

      <ItemsTable setId={s.id} locked={s.locked} onChange={refresh} />
      {dialog === "items" && <AddItemsDialog setId={s.id} onClose={() => setDialog(null)} onDone={refresh} />}
      {dialog === "audio" && <AudioDialog setId={s.id} onClose={() => setDialog(null)} onDone={refresh} />}
      {dialog === "edit" && <EditSetDialog set={s} onClose={() => setDialog(null)} onDone={refresh} />}
    </Detail>
  );
}

function ItemsTable({ setId, locked, onChange }: { setId: number; locked: boolean; onChange: () => void }) {
  const [offset, setOffset] = useState(0);
  const [search, setSearch] = useState("");
  const q = useQuery({ queryKey: ["vt-items", setId, offset, search], queryFn: () => vt.setItems(setId, offset, search) });
  const del = useMutation({ mutationFn: vt.deleteItem, onSuccess: onChange });
  const total = q.data?.total ?? 0;
  return (
    <section aria-labelledby="items-h" className="card p-5 flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <h2 id="items-h" className="font-semibold flex-1">Items <span className="text-muted font-normal">({total})</span></h2>
        <label htmlFor="it-q" className="sr-only">Search items</label>
        <input id="it-q" type="search" className="input max-w-[260px] py-1.5" placeholder="Search id, text or intent" value={search}
          onChange={(e) => { setSearch(e.target.value); setOffset(0); }} />
      </div>
      {q.isError && <ErrorBox error={q.error} />}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs text-muted border-b border-line">
            <th className="py-2 pr-3">Id</th><th className="py-2 pr-3">Reference</th><th className="py-2 pr-3">Intent · slots</th><th className="py-2 pr-3">Metadata</th><th className="py-2" />
          </tr></thead>
          <tbody>
            {q.data?.items.map((i) => (
              <tr key={i.id} className="border-b border-line last:border-0 align-top">
                <td className="py-2 pr-3 font-mono text-xs whitespace-nowrap">{i.key}</td>
                <td className="py-2 pr-3 min-w-[200px]">
                  {i.text || <i className="text-muted">silence</i>}
                  {i.has_audio && <audio controls preload="none" src={vt.audioUrl(i.id)} className="mt-1 h-8 w-full max-w-[260px]" />}
                  {!i.has_audio && i.audio && <span className="block text-xs text-muted">audio not added: {i.audio}</span>}
                </td>
                <td className="py-2 pr-3">{i.intent && <span className="chip bg-ground text-body">{i.intent}</span>}
                  {i.slots.map((sl) => <span key={sl.name + sl.value} className="block text-xs text-muted">{sl.name} = {sl.value}</span>)}</td>
                <td className="py-2 pr-3 text-xs text-muted">{Object.entries(i.meta).filter(([k, v]) => k !== "synthetic" && (Array.isArray(v) ? v.length : v)).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`).join(" · ")}{i.meta.synthetic ? " · synthetic" : ""}</td>
                <td className="py-2 text-right">{!locked && <button type="button" className="icon-btn" aria-label={`Delete ${i.key}`} onClick={() => del.mutate(i.id)}><Icon.trash size={15} /></button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {total > 50 && (
        <div className="flex items-center gap-2 text-sm">
          <button type="button" className="btn-outline btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</button>
          <span className="text-muted">{offset + 1}–{Math.min(total, offset + 50)} of {total}</span>
          <button type="button" className="btn-outline btn-sm" disabled={offset + 50 >= total} onClick={() => setOffset(offset + 50)}>Next</button>
        </div>
      )}
    </section>
  );
}

function AddItemsDialog({ setId, onClose, onDone }: { setId: number; onClose: () => void; onDone: () => void }) {
  const [data, setData] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const add = useMutation({ mutationFn: () => vt.addItems(setId, data), onSuccess: () => { onDone(); onClose(); } });
  return (
    <Dialog title="Add items" onClose={onClose}>
      <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <Field id="ai-d" label="Items" hint="JSONL, JSON array or CSV. An existing id is updated instead of added.">
          <textarea id="ai-d" className="input min-h-[180px] font-mono text-xs" value={data} onChange={(e) => setData(e.target.value)} />
        </Field>
        <input ref={fileRef} type="file" accept=".jsonl,.json,.csv,.txt" className="hidden"
          onChange={async (e) => { const f = e.target.files?.[0]; if (f) setData(await readText(f)); e.target.value = ""; }} />
        <div className="flex gap-2">
          <button type="button" className="btn-outline btn-sm" onClick={() => fileRef.current?.click()}>Load a file</button>
          <button type="submit" className="btn-primary btn-sm ml-auto" disabled={!data.trim() || add.isPending}>Add</button>
        </div>
        {add.isError && <ErrorBox error={add.error} />}
      </form>
    </Dialog>
  );
}

function AudioDialog({ setId, onClose, onDone }: { setId: number; onClose: () => void; onDone: () => void }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [folder, setFolder] = useState("");
  const [progress, setProgress] = useState<{ done: number; total: number; matched: number; skipped: string[] } | null>(null);
  const [err, setErr] = useState<unknown>(null);
  const fromFolder = useMutation({ mutationFn: () => vt.audioFolder(setId, folder), onSuccess: onDone });
  const upload = async (files: FileList) => {
    setErr(null);
    const st = { done: 0, total: files.length, matched: 0, skipped: [] as string[] };
    setProgress({ ...st });
    try {
      for (const f of Array.from(files)) {
        const r = await vt.uploadAudio(setId, f.name, await readB64(f));
        st.done += 1;
        if (r.matched) st.matched += 1; else st.skipped.push(f.name);
        setProgress({ ...st });
      }
    } catch (e) { setErr(e); }
    onDone();
  };
  return (
    <Dialog title="Add audio" onClose={onClose}>
      <p className="text-sm text-body">Files are matched to items by the <code>audio</code> file name in the manifest, or by item id (file name without extension).</p>
      <input ref={fileRef} type="file" multiple accept="audio/*,.wav,.flac,.mp3,.ogg,.opus,.m4a,.webm" className="hidden"
        onChange={(e) => { if (e.target.files?.length) upload(e.target.files); e.target.value = ""; }} />
      <button type="button" className="btn-primary btn-sm self-start" onClick={() => fileRef.current?.click()}>Choose audio files</button>
      {progress && (
        <p className="text-sm" role="status">{progress.done} of {progress.total} uploaded · {progress.matched} matched
          {progress.skipped.length > 0 && <span className="block text-xs text-muted">No matching item: {progress.skipped.slice(0, 8).join(", ")}{progress.skipped.length > 8 ? "…" : ""}</span>}</p>
      )}
      {err ? <ErrorBox error={err} /> : null}
      <form className="flex flex-col gap-2 border-t border-line pt-3" onSubmit={(e) => { e.preventDefault(); fromFolder.mutate(); }}>
        <Field id="au-f" label="Or copy from a folder on this computer" hint="For large sets. Sub-folders are searched too.">
          <input id="au-f" className="input" value={folder} onChange={(e) => setFolder(e.target.value)} placeholder="E:\data\lahaja\audio" />
        </Field>
        <button type="submit" className="btn-outline btn-sm self-start" disabled={!folder.trim() || fromFolder.isPending}>{fromFolder.isPending ? "Copying…" : "Copy audio"}</button>
        {fromFolder.data && <p className="text-sm" role="status">Matched {fromFolder.data.matched} of {fromFolder.data.items} items ({fromFolder.data.found_files} audio files found).</p>}
        {fromFolder.isError && <ErrorBox error={fromFolder.error} />}
      </form>
    </Dialog>
  );
}

function EditSetDialog({ set, onClose, onDone }: { set: { id: number; name: string; layer: VTLayer; description: string; source: string; licence: string }; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ name: set.name, layer: set.layer, description: set.description, source: set.source, licence: set.licence });
  const save = useMutation({ mutationFn: () => vt.updateSet(set.id, f), onSuccess: () => { onDone(); onClose(); } });
  return (
    <Dialog title="Edit test set" onClose={onClose}>
      <form className="flex flex-col gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field id="es-n" label="Name"><input id="es-n" className="input" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field id="es-l" label="Layer"><select id="es-l" className="input" value={f.layer} onChange={(e) => setF({ ...f, layer: e.target.value as VTLayer })}>{LAYERS.map((l) => <option key={l}>{l}</option>)}</select></Field>
        <Field id="es-d" label="Description"><input id="es-d" className="input" value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></Field>
        <Field id="es-s" label="Source"><input id="es-s" className="input" value={f.source} onChange={(e) => setF({ ...f, source: e.target.value })} /></Field>
        <Field id="es-c" label="Licence"><input id="es-c" className="input" value={f.licence} onChange={(e) => setF({ ...f, licence: e.target.value })} /></Field>
        <button type="submit" className="btn-primary btn-sm self-end" disabled={save.isPending}>Save</button>
        {save.isError && <ErrorBox error={save.error} />}
      </form>
    </Dialog>
  );
}

// ---------------------------------------------------------------- new run

export function VTNewRun() {
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const sets = useQuery({ queryKey: ["vt-sets"], queryFn: vt.sets });
  const [setId, setSetId] = useState<number>(Number(sp.get("set")) || 0);
  const [mode, setMode] = useState<VTMode>((sp.get("mode") as VTMode) || "asr");
  const [f, setF] = useState({ model_name: "", model_version: "", variant: "clean", notes: "", outputs: "" });
  const [attr, setAttr] = useState<number | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  useEffect(() => { if (!setId && sets.data?.length) setSetId(sets.data[0].id); }, [sets.data, setId]);
  const set = sets.data?.find((s) => s.id === setId);
  const nluRuns = useQuery({ queryKey: ["vt-runs", "nlu", setId], queryFn: () => vt.runs("nlu", setId), enabled: !!setId && mode === "e2e" });
  useEffect(() => { setAttr(nluRuns.data?.find((r) => r.variant === "clean")?.id ?? nluRuns.data?.[0]?.id ?? null); }, [nluRuns.data]);
  const fill = useMutation({
    mutationFn: (demo: boolean) => vt.template(setId, mode, demo),
    onSuccess: (d, demo) => setF((o) => ({ ...o, outputs: d.text, ...(demo ? { model_name: o.model_name || "demo-model", notes: o.notes || "Demo outputs (made up)" } : {}) })),
  });
  const run = useMutation({
    mutationFn: () => vt.createRun({ set_id: setId, mode, ...f, variant: mode === "nlu" ? f.variant : "", attribution_run_id: mode === "e2e" ? attr : null }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ["vt-dash"] }); qc.invalidateQueries({ queryKey: ["vt-runs"] }); qc.invalidateQueries({ queryKey: ["vt-sets"] }); nav(`/vt/runs/${r.id}`); },
  });
  const needsIntent = mode !== "asr" && set && !set.with_intent;
  return (
    <Detail>
      <Head crumbs={[{ label: "New run" }]} title="New run" sub="Upload one model's outputs for a test set. The scores, group breakdown and release check are worked out on this computer." />
      {sets.data?.length === 0 && <p className="text-muted">Create a <Link to="/vt/sets?new=1" className="text-accent font-semibold">test set</Link> first.</p>}
      <form className="card p-5 flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
        <ModeTabs value={mode} onChange={setMode} />
        <p className="text-sm text-muted -mt-2">{mode === "asr" ? "Outputs: id + transcript." : mode === "nlu" ? "Outputs: id + intent + slots (+ confidence)." : "Outputs: id + transcript + intent + slots (+ latency_ms, + success)."}</p>
        <Field id="nr-set" label="Test set">
          <select id="nr-set" className="input" value={setId} onChange={(e) => setSetId(Number(e.target.value))}>
            {sets.data?.map((s) => <option key={s.id} value={s.id}>{s.label} ({s.items} items)</option>)}
          </select>
        </Field>
        {needsIntent && <p className="text-sm text-yt-fg">This set has no gold intents, so only ASR runs can use it.</p>}
        <div className="grid sm:grid-cols-2 gap-3">
          <Field id="nr-m" label="Model name"><input id="nr-m" className="input" required value={f.model_name} onChange={(e) => setF({ ...f, model_name: e.target.value })} placeholder="hi-asr-conformer" /></Field>
          <Field id="nr-v" label="Version"><input id="nr-v" className="input" value={f.model_version} onChange={(e) => setF({ ...f, model_version: e.target.value })} placeholder="2026-11-28" /></Field>
        </div>
        {mode === "nlu" && (
          <Field id="nr-var" label="NLU input" hint="Run the same set three ways to see how much ASR errors and romanised text hurt NLU.">
            <select id="nr-var" className="input" value={f.variant} onChange={(e) => setF({ ...f, variant: e.target.value })}>
              <option value="clean">Clean text (gold transcripts)</option>
              <option value="romanised">Romanised Hinglish</option>
              <option value="asr-output">ASR output</option>
            </select>
          </Field>
        )}
        {mode === "e2e" && (
          <Field id="nr-attr" label="Find failure causes with" hint="An NLU-only run on the gold transcripts of this set. Without one, causes are estimated from the transcript.">
            <select id="nr-attr" className="input" value={attr ?? ""} onChange={(e) => setAttr(e.target.value ? Number(e.target.value) : null)}>
              <option value="">No NLU run (estimate)</option>
              {nluRuns.data?.map((r) => <option key={r.id} value={r.id}>{r.model_name}{r.model_version && ` · ${r.model_version}`} · {r.variant || "nlu"} · {pct(r.primary?.value)}</option>)}
            </select>
          </Field>
        )}
        <Field id="nr-out" label="Model outputs" hint="JSONL, JSON array or CSV with an id column. Items without an output count as failures.">
          <textarea id="nr-out" className="input min-h-[200px] font-mono text-xs" value={f.outputs} onChange={(e) => setF({ ...f, outputs: e.target.value })} required />
        </Field>
        <input ref={fileRef} type="file" accept=".jsonl,.json,.csv,.txt" className="hidden"
          onChange={async (e) => { const file = e.target.files?.[0]; if (file) setF({ ...f, outputs: await readText(file) }); e.target.value = ""; }} />
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-outline btn-sm" onClick={() => fileRef.current?.click()}>Load a file</button>
          <button type="button" className="btn-outline btn-sm" disabled={!setId || fill.isPending} onClick={() => fill.mutate(false)}>Fill a template with the ids</button>
          {set?.is_sample && <button type="button" className="btn-outline btn-sm" disabled={fill.isPending} onClick={() => fill.mutate(true)}>Fill with demo outputs</button>}
        </div>
        <Field id="nr-n" label="Notes"><input id="nr-n" className="input" value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} placeholder="beam 8, LM weight 0.3" /></Field>
        <button type="submit" className="btn-primary self-start" disabled={!setId || !f.model_name.trim() || !f.outputs.trim() || !!needsIntent || run.isPending}>
          {run.isPending ? "Scoring…" : "Score run"}
        </button>
        {(run.isError || fill.isError) && <ErrorBox error={run.error || fill.error} />}
      </form>
    </Detail>
  );
}

// ---------------------------------------------------------------- runs list

export function VTRuns() {
  const nav = useNavigate();
  const [mode, setMode] = useState<VTMode | "">("");
  const [pick, setPick] = useState<number[]>([]);
  const q = useQuery({ queryKey: ["vt-runs", mode || "all"], queryFn: () => vt.runs(mode || undefined) });
  const toggle = (id: number) => setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p.slice(-1), id]));
  const picked = q.data?.filter((r) => pick.includes(r.id)) ?? [];
  const canCompare = picked.length === 2 && picked[0].mode === picked[1].mode;
  return (
    <Detail wide>
      <Head crumbs={[{ label: "Runs" }]} title="Runs" sub="Tick two runs of the same mode to compare them."
        actions={<button type="button" className="btn-primary btn-sm" disabled={!canCompare}
          onClick={() => { const [b, a] = [...picked].sort((x, y) => y.id - x.id); nav(`/vt/compare?a=${a.id}&b=${b.id}`); }}>Compare selected</button>} />
      <div className="flex flex-wrap gap-2">
        {(["", ...MODES] as const).map((m) => (
          <button key={m || "all"} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}
            className={`pill min-h-[36px] text-sm ${mode === m ? "bg-accent-soft border-accent text-accent-dark" : "bg-white border-line2"}`}>{m ? MODE_LABEL[m] : "All"}</button>
        ))}
      </div>
      {q.isError && <ErrorBox error={q.error} onRetry={q.refetch} />}
      {q.data?.length === 0 && <p className="text-muted">No runs yet. <Link to="/vt/run/new" className="text-accent font-semibold">Start one</Link>.</p>}
      {!!q.data?.length && (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-xs text-muted border-b border-line">
              <th className="p-3"><span className="sr-only">Select</span></th><th className="p-3">When</th><th className="p-3">Mode</th><th className="p-3">Model</th>
              <th className="p-3">Test set</th><th className="p-3 text-right">Score</th><th className="p-3">Worst group</th><th className="p-3">Check</th>
            </tr></thead>
            <tbody>
              {q.data.map((r) => (
                <tr key={r.id} className="border-b border-line last:border-0">
                  <td className="p-3"><input type="checkbox" aria-label={`Select run ${r.id}`} checked={pick.includes(r.id)} onChange={() => toggle(r.id)} className="w-4 h-4" /></td>
                  <td className="p-3 whitespace-nowrap text-muted">{ago(r.created_at)}</td>
                  <td className="p-3 whitespace-nowrap">{MODE_LABEL[r.mode]}{r.variant && <span className="text-xs text-muted"> · {r.variant}</span>}</td>
                  <td className="p-3"><Link to={`/vt/runs/${r.id}`} className="font-semibold text-accent">{r.model_name}</Link>{r.model_version && <span className="text-muted"> · {r.model_version}</span>}</td>
                  <td className="p-3">{r.set_label}</td>
                  <td className="p-3 text-right tabular-nums font-semibold whitespace-nowrap">{primaryText(r)} <span className="text-xs text-muted font-normal">{r.primary?.label}</span></td>
                  <td className="p-3 text-xs">{r.worst ? `${FIELD_LABEL[r.worst.field] ?? r.worst.field} = ${r.worst.value} (${pct(r.worst.score)})` : "—"}</td>
                  <td className="p-3"><CheckChip passed={r.check.passed} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Detail>
  );
}

// ---------------------------------------------------------------- run report

function metricTiles(mode: VTMode, m: Record<string, any>) {
  if (mode === "asr") return [
    ["WER", pct(m.wer), m.wer_ci ? ciText(m.wer_ci) : "after Hindi normaliser"],
    ["Raw WER", pct(m.raw_wer), "without the Hindi folds"],
    ["CER", pct(m.cer), "letters with vowel signs"],
    ["Entity WER", pct(m.entity_wer), "words inside slot values"],
    ["Hindi / English WER", `${pct(m.hindi_wer)} / ${pct(m.english_wer)}`, "code-mix split"],
    ["Sentences right", pct(m.sentence_acc), `${m.sub} sub · ${m.del} del · ${m.ins} ins`],
    ["Cut-offs", m.cut_off, "transcript ends early"],
    ["False words on silence", m.silence_items ? (m.silence_false_words ?? 0).toFixed(1) : "—", `${m.silence_items} noise-only items`],
  ];
  if (mode === "nlu") return [
    ["Exact match", pct(m.exact_match), ciText(m.exact_match_ci)],
    ["Intent accuracy", pct(m.intent_acc), ciText(m.intent_acc_ci)],
    ["Intent macro-F1", pct(m.intent_macro_f1), "rare intents count equally"],
    ["Slot F1", pct(m.slot_f1), `P ${pct(m.slot_precision)} · R ${pct(m.slot_recall)}`],
    ["Out-of-scope false accept", pct(m.oos_false_accept), `${m.oos_items} out-of-scope items`],
    ["Out-of-scope false reject", pct(m.oos_false_reject), "in-scope sent to out-of-scope"],
    ["Calibration (ECE)", m.ece === null || m.ece === undefined ? "—" : m.ece.toFixed(3), "0 = confidence is honest"],
  ];
  return [
    ["Task success", pct(m.task_success), ciText(m.task_success_ci)],
    ["SemER", pct(m.semer), "intent + slot errors"],
    ["Intent accuracy", pct(m.intent_acc), "on the system's transcript"],
    ["WER", pct(m.wer), "of the system's transcript"],
    ["Latency p50 / p95", `${ms(m.latency_p50)} / ${ms(m.latency_p95)}`, `${m.latency_items} items with latency`],
    ["Cut-offs", m.cut_off, "transcript ends early"],
  ];
}

export function VTRunReport() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["vt-run", id], queryFn: () => vt.run(id) });
  const [field, setField] = useState("");
  const remove = useMutation({ mutationFn: () => vt.deleteRun(id), onSuccess: () => { qc.invalidateQueries({ queryKey: ["vt-runs"] }); qc.invalidateQueries({ queryKey: ["vt-dash"] }); nav("/vt/runs"); } });
  const r = q.data;
  const fields = useMemo(() => Object.keys(r?.groups ?? {}), [r]);
  useEffect(() => { if (r && !field) setField(r.worst?.field ?? fields[0] ?? ""); }, [r, field, fields]);
  if (q.isLoading) return <Detail wide><Thinking label="Loading" /></Detail>;
  if (q.isError || !r) return <Detail wide><ErrorBox error={q.error} onRetry={q.refetch} /></Detail>;
  const m = r.metrics;
  const lower = !!r.primary?.lower_is_better;
  return (
    <Detail wide>
      <Head crumbs={[{ label: "Runs", to: "/vt/runs" }, { label: `#${r.id}` }]}
        title={`${r.model_name}${r.model_version ? ` · ${r.model_version}` : ""}`}
        sub={<>{MODE_LABEL[r.mode]}{r.variant && ` (${r.variant} input)`} on {r.set_id ? <Link to={`/vt/sets/${r.set_id}`} className="text-accent">{r.set_label}</Link> : r.set_label} · {ago(r.created_at)} · {r.normaliser}</>}
        actions={<>
          <Link to={`/vt/compare?a=${r.id}`} className="btn-outline btn-sm">Compare with…</Link>
          <button type="button" className="btn-outline btn-sm" onClick={() => { if (confirm("Delete this run?")) remove.mutate(); }}><Icon.trash size={15} /> Delete</button>
        </>} />
      {r.notes && <p className="text-sm text-muted -mt-3">{r.notes}</p>}

      <section aria-labelledby="chk-h" className="card p-5 flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[200px]">
            <span className="text-xs font-semibold text-muted">{r.primary?.label}</span>
            <div className="flex items-baseline gap-3">
              <span className="text-[40px] leading-none font-display font-semibold tabular-nums">{primaryText(r)}</span>
              {r.primary?.ci && <span className="text-sm text-muted">95% interval {ciText(r.primary.ci)}</span>}
            </div>
            <p className="text-sm text-muted mt-1">{r.n} items scored · {r.failed} failed{r.missing ? ` · ${r.missing} had no output` : ""}</p>
          </div>
          <div className="flex flex-col gap-1.5 min-w-[260px]">
            <h2 id="chk-h" className="text-sm font-semibold flex items-center gap-2">Release check <CheckChip passed={r.check.passed} /></h2>
            {r.check.rows.map((c) => (
              <span key={c.label} className="text-sm flex items-center gap-2">
                {c.ok ? <Icon.check size={14} className="text-ok" /> : <Icon.close size={14} className="text-yt-fg" />}
                <span className="flex-1">{c.label}</span>
                <span className="tabular-nums">{c.label.includes("ms") || c.label.includes("failures") ? Math.round(c.value) : pct(c.value)}</span>
                <span className="text-xs text-muted tabular-nums">limit {c.label.includes("ms") || c.label.includes("failures") ? c.limit : pct(c.limit, 0)}</span>
              </span>
            ))}
            <Link to="/vt/settings" className="text-xs text-accent">Change limits</Link>
          </div>
        </div>
        {(r.missing > 0 || r.unknown > 0 || r.skipped > 0) && (
          <p className="text-sm bg-pp-bg text-pp-fg rounded-lg px-3 py-2">
            {[r.missing && `${r.missing} items had no output and count as failures`, r.unknown && `${r.unknown} output ids aren't in the set and were ignored`,
              r.skipped && `${r.skipped} items have no gold intent and were skipped`].filter(Boolean).join(". ")}.
          </p>
        )}
      </section>

      <div className="grid gap-3 grid-cols-2 md:grid-cols-4">
        {metricTiles(r.mode, m).map(([label, value, hint]) => <Tile key={label} label={label} value={value} hint={hint} />)}
      </div>

      {r.mode === "e2e" && m.buckets && (
        <section aria-labelledby="bk-h" className="card p-5 flex flex-col gap-2">
          <h2 id="bk-h" className="font-semibold">Why end-to-end items failed</h2>
          <p className="text-sm text-muted">{r.attribution_run_id ? <>Using NLU run <Link className="text-accent" to={`/vt/runs/${r.attribution_run_id}`}>#{r.attribution_run_id}</Link> on the gold transcripts: if NLU gets the gold text right, the failure is ASR caused.</> : "No NLU run was linked, so causes are estimated: a perfect transcript means NLU caused it."}</p>
          <div className="flex flex-wrap gap-2">
            {Object.entries(m.buckets as Record<string, number>).map(([k, n]) => (
              <a key={k} href="#results" className="chip bg-ground text-body text-sm px-3 py-1">{BUCKET_LABEL[k] ?? k}: <b>{n}</b></a>
            ))}
          </div>
        </section>
      )}

      {fields.length > 0 && (
        <section aria-labelledby="grp-h" className="card p-5 flex flex-col gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex-1">
              <h2 id="grp-h" className="font-semibold">By group</h2>
              <p className="text-sm text-muted">{r.worst ? <>Worst group: <b>{FIELD_LABEL[r.worst.field] ?? r.worst.field} = {r.worst.value}</b>, {pct(r.worst.score)} ({signed(lower ? r.worst.gap : -r.worst.gap)} vs overall, {r.worst.n} items).</> : "No group has 30+ items yet, so there is no worst-group score."}</p>
            </div>
            <Field id="grp-f" label="Group by">
              <select id="grp-f" className="input py-1.5" value={field} onChange={(e) => setField(e.target.value)}>
                {fields.map((f) => <option key={f} value={f}>{FIELD_LABEL[f] ?? f}</option>)}
              </select>
            </Field>
          </div>
          {r.groups[field] && <GroupBars rows={r.groups[field]} overall={r.primary?.value ?? null} lowerIsBetter={lower} fieldLabel={FIELD_LABEL[field] ?? field} />}
        </section>
      )}

      {r.mode === "nlu" && m.confusion && (
        <section aria-labelledby="cf-h" className="card p-5 flex flex-col gap-3">
          <h2 id="cf-h" className="font-semibold">Intent confusion</h2>
          <p className="text-sm text-muted">Rows: gold intent. Columns: predicted. The outlined diagonal is correct.</p>
          <HeatGrid rowLabel="Gold" colLabel="Predicted" rows={m.confusion.gold} cols={m.confusion.pred} cells={m.confusion.cells} diagonal />
        </section>
      )}
      {r.mode === "nlu" && !m.confusion && m.top_confusions?.length > 0 && (
        <section className="card p-5 flex flex-col gap-2">
          <h2 className="font-semibold">Most common intent mix-ups</h2>
          {m.top_confusions.map((c: any) => <p key={c.gold + c.pred} className="text-sm">{c.gold} → {c.pred}: <b>{c.count}</b></p>)}
        </section>
      )}

      <Results run={r} fields={fields} groups={r.groups} />
    </Detail>
  );
}

function Results({ run, fields, groups }: { run: VTRunBrief; fields: string[]; groups: Record<string, { value: string }[]> }) {
  const [status, setStatus] = useState("failed");
  const [field, setField] = useState("");
  const [value, setValue] = useState("");
  const [bucket, setBucket] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: ["vt-results", run.id, status, field, value, bucket, search, offset],
    queryFn: () => vt.results(run.id, { status, field, value, bucket, q: search, offset }),
  });
  const reset = () => setOffset(0);
  return (
    <section id="results" aria-labelledby="res-h" className="card p-5 flex flex-col gap-3">
      <h2 id="res-h" className="font-semibold">Items <span className="text-muted font-normal">({q.data?.total ?? "…"})</span></h2>
      {run.mode !== "nlu" && <p className="text-xs text-muted -mt-2">Outputs are shown as scored: after the Hindi normaliser, so numbers appear as digits and common English words in Latin script.</p>}
      <div className="flex flex-wrap gap-2 items-end">
        <Field id="rs-s" label="Show"><select id="rs-s" className="input py-1.5" value={status} onChange={(e) => { setStatus(e.target.value); reset(); }}>
          <option value="failed">Failed</option><option value="passed">Passed</option><option value="all">All</option></select></Field>
        <Field id="rs-f" label="Group"><select id="rs-f" className="input py-1.5" value={field} onChange={(e) => { setField(e.target.value); setValue(""); reset(); }}>
          <option value="">Any</option>{fields.map((f) => <option key={f} value={f}>{FIELD_LABEL[f] ?? f}</option>)}</select></Field>
        {field && <Field id="rs-v" label="Value"><select id="rs-v" className="input py-1.5" value={value} onChange={(e) => { setValue(e.target.value); reset(); }}>
          <option value="">Choose</option>{groups[field]?.map((g) => <option key={g.value} value={g.value}>{g.value}</option>)}</select></Field>}
        {run.mode === "e2e" && <Field id="rs-b" label="Cause"><select id="rs-b" className="input py-1.5" value={bucket} onChange={(e) => { setBucket(e.target.value); reset(); }}>
          <option value="">Any</option>{Object.entries(BUCKET_LABEL).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>}
        <Field id="rs-q" label="Search"><input id="rs-q" type="search" className="input py-1.5" value={search} onChange={(e) => { setSearch(e.target.value); reset(); }} /></Field>
      </div>
      {q.isError && <ErrorBox error={q.error} />}
      <ul className="flex flex-col divide-y divide-line">
        {q.data?.results.map((x) => <ResultRow key={x.key} mode={run.mode} x={x} />)}
      </ul>
      {q.data && q.data.total === 0 && <p className="text-sm text-muted">Nothing matches.</p>}
      {q.data && q.data.total > 30 && (
        <div className="flex items-center gap-2 text-sm">
          <button type="button" className="btn-outline btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 30))}>Previous</button>
          <span className="text-muted">{offset + 1}–{Math.min(q.data.total, offset + 30)} of {q.data.total}</span>
          <button type="button" className="btn-outline btn-sm" disabled={offset + 30 >= q.data.total} onClick={() => setOffset(offset + 30)}>Next</button>
        </div>
      )}
    </section>
  );
}

function Slots({ slots }: { slots?: { name: string; value: string }[] }) {
  if (!slots?.length) return <span className="text-muted">no slots</span>;
  return <>{slots.map((s) => <span key={s.name + s.value} className="mr-2">{s.name}=<b>{s.value}</b></span>)}</>;
}

function ResultRow({ mode, x }: { mode: VTMode; x: VTResult }) {
  const it = x.item;
  const asr = mode === "asr" ? x.score : mode === "e2e" ? x.score.asr : null;
  const nlu = mode === "nlu" ? x.score : mode === "e2e" ? x.score.nlu : null;
  return (
    <li className="py-3 flex flex-col gap-1.5 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {x.passed ? <span className="chip bg-ok-soft text-ok-dark"><Icon.check size={12} /> Pass</span> : <span className="chip bg-yt-bg text-yt-fg"><Icon.close size={12} /> Fail</span>}
        <span className="font-mono text-xs">{x.key}</span>
        {x.bucket && <span className="chip bg-pp-bg text-pp-fg">{BUCKET_LABEL[x.bucket] ?? x.bucket}</span>}
        {x.output.missing && <span className="chip bg-ground text-muted">no output</span>}
        {it && <span className="text-xs text-muted">{["dialect", "age", "gender", "environment", "device"].map((k) => it.meta[k]).filter(Boolean).join(" · ")}</span>}
      </div>
      {it?.has_audio && <audio controls preload="none" src={vt.audioUrl(it.id)} className="h-8 w-full max-w-[320px]" />}
      {mode !== "nlu" && (
        <div className="grid sm:grid-cols-[90px_1fr] gap-x-3 gap-y-1">
          <span className="text-xs text-muted">Reference</span><span>{it?.text || <i className="text-muted">silence</i>}</span>
          <span className="text-xs text-muted">Output</span>
          <span>{asr ? <WordDiff ops={asr.ops} /> : x.output.text}{asr && asr.err > 0 && <span className="text-xs text-muted ml-1">({plural(asr.err, "error")} / {plural(asr.ref_n, "word")})</span>}</span>
        </div>
      )}
      {mode === "nlu" && it && <p className="text-body">{it.text}</p>}
      {nlu && it && (
        <div className="grid sm:grid-cols-[90px_1fr] gap-x-3 gap-y-1">
          <span className="text-xs text-muted">Gold</span><span><span className="chip bg-ground text-body mr-2">{it.intent}</span><Slots slots={it.slots} /></span>
          <span className="text-xs text-muted">Predicted</span>
          <span><span className={`chip mr-2 ${nlu.intent_ok ? "bg-ground text-body" : "bg-yt-bg text-yt-fg"}`}>{x.output.intent || "—"}{!nlu.intent_ok && " ✕"}</span><Slots slots={x.output.slots} />
            {x.output.confidence != null && <span className="text-xs text-muted">conf {Number(x.output.confidence).toFixed(2)}</span>}
            {x.output.latency_ms != null && <span className="text-xs text-muted ml-2">{ms(x.output.latency_ms)}</span>}</span>
        </div>
      )}
    </li>
  );
}

// ---------------------------------------------------------------- compare

export function VTCompare() {
  const [sp, setSp] = useSearchParams();
  const a = Number(sp.get("a")) || 0;
  const b = Number(sp.get("b")) || 0;
  const runs = useQuery({ queryKey: ["vt-runs", "all"], queryFn: () => vt.runs() });
  const ra = runs.data?.find((r) => r.id === a);
  const q = useQuery({ queryKey: ["vt-compare", a, b], queryFn: () => vt.compare(a, b), enabled: !!a && !!b });
  const [field, setField] = useState("");
  const d = q.data;
  useEffect(() => { if (d && !field) setField(Object.keys(d.groups)[0] ?? ""); }, [d, field]);
  const options = (exclude: number, mode?: VTMode) => runs.data?.filter((r) => r.id !== exclude && (!mode || r.mode === mode)) ?? [];
  const label = (r: VTRunBrief) => `#${r.id} · ${MODE_LABEL[r.mode]} · ${r.model_name}${r.model_version ? ` ${r.model_version}` : ""} · ${r.set_label} · ${pct(r.primary?.value)}`;
  const lower = d?.mode === "asr";
  const metricRows = d ? metricTiles(d.mode, d.metrics_a).map(([l, va], i) => [l, va, metricTiles(d.mode, d.metrics_b)[i][1]]) : [];
  return (
    <Detail wide>
      <Head crumbs={[{ label: "Compare" }]} title="Compare two runs" sub="Item by item on the items both runs share, with a paired bootstrap test." />
      <div className="card p-5 grid md:grid-cols-2 gap-3">
        <Field id="cmp-a" label="A (baseline)">
          <select id="cmp-a" className="input" value={a || ""} onChange={(e) => setSp({ a: e.target.value, ...(b ? { b: String(b) } : {}) })}>
            <option value="">Choose a run</option>{options(b).map((r) => <option key={r.id} value={r.id}>{label(r)}</option>)}
          </select>
        </Field>
        <Field id="cmp-b" label="B (candidate)">
          <select id="cmp-b" className="input" value={b || ""} onChange={(e) => setSp({ ...(a ? { a: String(a) } : {}), b: e.target.value })}>
            <option value="">Choose a run</option>{options(a, ra?.mode).map((r) => <option key={r.id} value={r.id}>{label(r)}</option>)}
          </select>
        </Field>
      </div>
      {q.isLoading && a && b ? <Thinking label="Comparing" /> : null}
      {q.isError && <ErrorBox error={q.error} />}
      {d && (
        <>
          <section className="card p-5 flex flex-col gap-2">
            <h2 className="font-semibold">
              {d.better === "b" ? "B is better" : d.better === "a" ? "B is worse" : "No significant difference"}
            </h2>
            <p className="text-sm text-body">
              {d.a.primary?.label}: A {pct(d.a.primary?.value)} → B {pct(d.b.primary?.value)}. Difference on {d.common} shared items: <b>{signed(d.test.diff)}</b>
              {d.test.ci && <> (95% interval {signed(d.test.ci[0])} to {signed(d.test.ci[1])})</>}, p ≈ {d.test.p?.toFixed(3)}.
              {lower && " Lower WER is better."}
            </p>
            {!d.same_set && <p className="text-sm text-pp-fg">The runs use different test sets; only items with the same id are compared.</p>}
            <p className="text-sm">{plural(d.fixed.length, "item")} fixed · {plural(d.broke.length, "item")} broke</p>
          </section>
          <section className="card p-5 overflow-x-auto">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-muted border-b border-line"><th className="py-2 pr-3">Metric</th><th className="py-2 pr-3 text-right">A</th><th className="py-2 text-right">B</th></tr></thead>
              <tbody>{metricRows.map(([l, va, vb]) => (
                <tr key={String(l)} className="border-b border-line last:border-0"><td className="py-2 pr-3">{l}</td><td className="py-2 pr-3 text-right tabular-nums">{va}</td><td className="py-2 text-right tabular-nums font-semibold">{vb}</td></tr>
              ))}</tbody>
            </table>
          </section>
          {Object.keys(d.groups).length > 0 && (
            <section className="card p-5 flex flex-col gap-3">
              <div className="flex items-end gap-3">
                <h2 className="font-semibold flex-1">By group (biggest changes first)</h2>
                <Field id="cmp-g" label="Group by"><select id="cmp-g" className="input py-1.5" value={field} onChange={(e) => setField(e.target.value)}>
                  {Object.keys(d.groups).map((f) => <option key={f} value={f}>{FIELD_LABEL[f] ?? f}</option>)}</select></Field>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-xs text-muted border-b border-line"><th className="py-2 pr-3">{FIELD_LABEL[field] ?? field}</th><th className="py-2 pr-3 text-right">Items</th><th className="py-2 pr-3 text-right">A</th><th className="py-2 pr-3 text-right">B</th><th className="py-2 text-right">Change</th></tr></thead>
                  <tbody>{d.groups[field]?.map((g) => {
                    const worse = g.delta !== null && (lower ? g.delta > 0.005 : g.delta < -0.005);
                    return (
                      <tr key={g.value} className={`border-b border-line last:border-0 ${g.low_data ? "text-muted" : ""}`}>
                        <td className="py-2 pr-3">{g.value}{g.low_data && <span className="chip bg-ground text-muted ml-2">low data</span>}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{g.n}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{pct(g.a)}</td>
                        <td className="py-2 pr-3 text-right tabular-nums">{pct(g.b)}</td>
                        <td className="py-2 text-right tabular-nums">{signed(g.delta)} {worse && !g.low_data && <span className="text-yt-fg font-semibold">worse</span>}</td>
                      </tr>
                    );
                  })}</tbody>
                </table>
              </div>
            </section>
          )}
          <div className="grid md:grid-cols-2 gap-4">
            {([["Fixed in B", d.fixed], ["Broke in B", d.broke]] as const).map(([title, list]) => (
              <section key={title} className="card p-5 flex flex-col gap-2">
                <h2 className="font-semibold">{title} <span className="text-muted font-normal">({list.length})</span></h2>
                {list.length === 0 && <p className="text-sm text-muted">None.</p>}
                {list.map((x) => (
                  <p key={x.key} className="text-sm"><span className="font-mono text-xs mr-2">{x.key}</span>
                    A: {x.a?.intent ? <b>{x.a.intent}</b> : null} {x.a?.text} <span className="text-muted">→</span> B: {x.b?.intent ? <b>{x.b.intent}</b> : null} {x.b?.text}</p>
                ))}
              </section>
            ))}
          </div>
        </>
      )}
    </Detail>
  );
}

// ---------------------------------------------------------------- thresholds

const TH_FIELDS: Record<VTMode, [string, string, "pct" | "ms"][]> = {
  asr: [["max_wer", "Highest WER", "pct"], ["max_gap", "Largest worst-group gap", "pct"]],
  nlu: [["min_exact", "Lowest exact match", "pct"], ["min_intent", "Lowest intent accuracy", "pct"], ["max_gap", "Largest worst-group gap", "pct"]],
  e2e: [["min_success", "Lowest task success", "pct"], ["max_p95_ms", "Highest p95 latency (ms)", "ms"], ["max_gap", "Largest worst-group gap", "pct"]],
};

export function VTSettings() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["vt-th"], queryFn: vt.thresholds });
  const [th, setTh] = useState<VTThresholds | null>(null);
  useEffect(() => { if (q.data) setTh(q.data); }, [q.data]);
  const save = useMutation({ mutationFn: (b: VTThresholds) => vt.saveThresholds(b), onSuccess: (d) => { qc.setQueryData(["vt-th"], d); qc.invalidateQueries({ queryKey: ["vt-dash"] }); qc.invalidateQueries({ queryKey: ["vt-runs"] }); qc.invalidateQueries({ queryKey: ["vt-run"] }); } });
  if (!th) return <Detail><Thinking label="Loading" /></Detail>;
  return (
    <Detail>
      <Head crumbs={[{ label: "Release check" }]} title="Release check" sub="A run passes when it meets every limit for its mode. On a regression set, any failed item fails the check." />
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(th); }}>
        {MODES.map((m) => (
          <fieldset key={m} className="card p-5 grid sm:grid-cols-3 gap-3">
            <legend className="font-semibold px-1">{MODE_LABEL[m]}</legend>
            {TH_FIELDS[m].map(([k, label, kind]) => (
              <Field key={k} id={`th-${m}-${k}`} label={label} hint={kind === "pct" ? "percent" : "milliseconds"}>
                <input id={`th-${m}-${k}`} type="number" step="any" min={0} className="input"
                  value={kind === "pct" ? +(th[m][k] * 100).toFixed(2) : th[m][k]}
                  onChange={(e) => { const v = Number(e.target.value); setTh({ ...th, [m]: { ...th[m], [k]: kind === "pct" ? v / 100 : v } }); }} />
              </Field>
            ))}
          </fieldset>
        ))}
        <button type="submit" className="btn-primary self-start" disabled={save.isPending}>Save limits</button>
        {save.isSuccess && <p className="text-sm text-ok-dark" role="status">Saved. Every run's check uses the new limits.</p>}
        {save.isError && <ErrorBox error={save.error} />}
      </form>
    </Detail>
  );
}
