import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { vt, type VTGuide } from "../api";
import { Crumbs, Detail } from "../components/Layout";
import { ErrorBox, Icon, Thinking } from "../components/ui";

export const LEARN_PARTS = [
  { id: "overview", label: "Test modes", sub: "What ASR-only, NLU-only and end-to-end tests measure" },
  { id: "design", label: "Test-set design", sub: "Metadata, layers and rules for every set" },
  { id: "dialects", label: "Dialects and speakers", sub: "Hindi varieties and second-language speakers to cover" },
  { id: "datasets", label: "Public datasets", sub: "Where to start, the gaps, and how to build what's missing" },
  { id: "metrics", label: "Scoring Hindi", sub: "The Hindi normaliser and how results are reported" },
  { id: "challenges", label: "Testing challenges", sub: "What goes wrong and what to do about it" },
  { id: "checklists", label: "Checklists", sub: "Before collecting, before trusting a score, before a release" },
  { id: "formats", label: "File formats", sub: "Test-set manifests and model output files" },
] as const;

function Card({ title, children, id }: { title?: string; children: ReactNode; id?: string }) {
  return (
    <section aria-labelledby={id} className="card p-5 flex flex-col gap-3">
      {title && <h2 id={id} className="font-semibold">{title}</h2>}
      {children}
    </section>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-muted border-b border-line">{head.map((h) => <th key={h} className="py-2 pr-3 font-semibold">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i} className="border-b border-line last:border-0 align-top">{r.map((c, j) => <td key={j} className="py-2 pr-3">{c}</td>)}</tr>)}</tbody>
      </table>
    </div>
  );
}

function Part({ g, part }: { g: VTGuide; part: string }) {
  switch (part) {
    case "design": return (
      <>
        <Card title="What every test item records">
          <Table head={["Field", "Values", "Why"]} rows={g.metadata.map((m) => [
            <span className="font-semibold whitespace-nowrap">{m.label}<span className="block font-mono text-xs text-muted font-normal">{m.field}</span></span>,
            m.values.length ? m.values.join(", ") : <span className="text-muted">free text</span>, m.why])} />
        </Card>
        <Card title="Test-set layers">
          <Table head={["Layer", "Purpose", "Size guide"]} rows={g.layers.map((l) => [<b>{l.name}</b>, l.purpose, l.size])} />
        </Card>
        <Card title="Rules for every set">
          <ul className="list-disc pl-5 text-sm flex flex-col gap-1">{g.rules.map((r) => <li key={r}>{r}</li>)}</ul>
        </Card>
      </>
    );
    case "dialects": return (
      <>
        <Card>
          <p className="text-sm text-body">Markers are common examples to help label and review data, not a full description. Have a native speaker of each variety review its items.</p>
          <Table head={["Variety", "Where", "Common markers"]} rows={g.dialects.map((d) => [<b>{d.name}</b>, d.region, d.markers])} />
        </Card>
      </>
    );
    case "datasets": return (
      <>
        <Card title="Public data to start with">
          <Table head={["Dataset", "Use", "Why", "Licence"]} rows={g.datasets.map((d) => [
            <span className="flex flex-col"><a href={d.url} target="_blank" rel="noreferrer" className="font-semibold text-accent inline-flex items-center gap-1">{d.name} <Icon.external size={12} /></a>
              {d.paper && d.paper !== d.url && <a href={d.paper} target="_blank" rel="noreferrer" className="text-xs text-muted hover:text-accent">Paper</a>}</span>,
            d.use, d.why, <span className="whitespace-nowrap">{d.licence}</span>])} />
          <p className="text-xs text-muted">Check each licence before use in a product: gated sets need a sign-in on Hugging Face, and some allow research use only.</p>
        </Card>
        <Card title="Gaps">
          <ul className="list-disc pl-5 text-sm flex flex-col gap-1">{g.gaps.map((x) => <li key={x}>{x}</li>)}</ul>
        </Card>
        <Card title="Building the missing data">
          <Table head={["Method", "How"]} rows={g.building.map((b) => [<b className="whitespace-nowrap">{b.title}</b>, b.how])} />
        </Card>
      </>
    );
    case "metrics": return (
      <>
        <Card title={`Hindi normaliser (${g.normaliser.version})`}>
          <p className="text-sm text-body">Applied to the reference and the output before WER, CER and slot matching, so spelling conventions don't count as recognition errors. Raw WER skips it.</p>
          <Table head={["Step", "What it does"]} rows={g.normaliser.steps.map(([a, b]) => [<b className="whitespace-nowrap">{a}</b>, b])} />
          <p className="text-sm text-muted">{g.normaliser.limits}</p>
        </Card>
        <Card title="How results are reported">
          <ul className="list-disc pl-5 text-sm flex flex-col gap-1">
            <li>Overall score, the worst group and the gap between them. A model can't pass on its average alone.</li>
            <li>A 95% interval on every headline number: bootstrap for WER, Wilson for accuracy.</li>
            <li>Groups under 30 items are marked low data and left out of the worst-group check.</li>
            <li>Comparisons use a paired bootstrap on the items both runs share, so a small change is not reported as a win.</li>
            <li>The release check applies your limits per mode; any failure on a regression set fails it.</li>
          </ul>
        </Card>
      </>
    );
    case "challenges": return (
      <>
        {g.challenges.map((c) => (
          <Card key={c.group} title={c.group}>
            <Table head={["Challenge", "What happens", "What to do"]} rows={c.items.map((i) => [<b>{i.title}</b>, i.detail, i.fix])} />
          </Card>
        ))}
      </>
    );
    case "checklists": return (
      <div className="grid md:grid-cols-3 gap-4">
        {g.checklists.map((c) => (
          <Card key={c.title} title={c.title}>
            <ul className="flex flex-col gap-2 text-sm">{c.items.map((i) => <li key={i} className="flex gap-2"><Icon.check size={15} className="text-ok shrink-0 mt-0.5" />{i}</li>)}</ul>
          </Card>
        ))}
      </div>
    );
    case "formats": return (
      <>
        <Card title="Test set: JSONL (one item per line)">
          <pre className="text-xs bg-ground rounded-lg p-3 overflow-x-auto whitespace-pre-wrap">{g.formats.set_jsonl}</pre>
          <p className="text-sm text-muted">Only <code>id</code> and <code>text</code> are needed for ASR. Add <code>intent</code> and <code>slots</code> for NLU and end to end. Slots can also be a list of <code>{"{name, value, norm}"}</code>; <code>norm</code> is a canonical value such as 07:30. Leave <code>text</code> empty and tag <code>noise-only</code> for silence clips.</p>
        </Card>
        <Card title="Test set: CSV">
          <pre className="text-xs bg-ground rounded-lg p-3 overflow-x-auto">{g.formats.set_csv}</pre>
          <p className="text-sm text-muted">Slots as <code>name=value; name=value</code>, tags separated by <code>;</code>.</p>
        </Card>
        <Card title="Model outputs">
          {(["asr", "nlu", "e2e"] as const).map((m) => (
            <div key={m} className="flex flex-col gap-1">
              <h3 className="text-sm font-semibold">{m === "asr" ? "ASR only" : m === "nlu" ? "NLU only" : "End to end"}</h3>
              <pre className="text-xs bg-ground rounded-lg p-3 overflow-x-auto whitespace-pre-wrap">{g.formats[m]}</pre>
            </div>
          ))}
          <p className="text-sm text-muted">The <code>id</code> must match the test set. End to end can add <code>"success": true/false</code> when the device reports whether the action happened. CSV works too.</p>
        </Card>
      </>
    );
    default: return (
      <>
        <div className="grid md:grid-cols-3 gap-4">
          {g.modes.map((m) => (
            <Card key={m.id} title={m.title}>
              <p className="text-sm"><span className="text-muted">Input:</span> {m.input}</p>
              <p className="text-sm"><span className="text-muted">Model output:</span> {m.output}</p>
            </Card>
          ))}
        </div>
        {g.modes.map((m) => (
          <Card key={m.id} title={`${m.title}: metrics`}>
            <Table head={["Metric", "Meaning"]} rows={m.metrics.map(([a, b]) => [<b className="whitespace-nowrap">{a}</b>, b])} />
          </Card>
        ))}
        <Card>
          <p className="text-sm">Try it: the <Link to="/vt/simulate" className="text-accent font-semibold">end-to-end simulation</Link> follows one command through every stage, and the <Link to="/vt" className="text-accent font-semibold">dashboard</Link> has a sample set with demo outputs for all three modes.</p>
        </Card>
      </>
    );
  }
}

export default function VTLearn() {
  const part = useParams().part ?? "overview";
  const meta = LEARN_PARTS.find((p) => p.id === part) ?? LEARN_PARTS[0];
  const q = useQuery({ queryKey: ["vt-guide"], queryFn: vt.guide, staleTime: Infinity });
  const i = LEARN_PARTS.findIndex((p) => p.id === meta.id);
  const next = LEARN_PARTS[i + 1];
  return (
    <Detail wide>
      <header className="flex flex-col gap-2">
        <Crumbs items={[{ label: "Voice Testing", to: "/vt" }, { label: "Learn", to: "/vt/learn" }, { label: meta.label }]} />
        <h1 className="h-display text-2xl sm:text-[28px]">{meta.label}</h1>
        <p className="text-body">{meta.sub}</p>
      </header>
      {q.isLoading && <Thinking label="Loading" />}
      {q.isError && <ErrorBox error={q.error} onRetry={q.refetch} />}
      {q.data && <Part g={q.data} part={meta.id} />}
      {next && <Link to={`/vt/learn/${next.id}`} className="self-start btn-outline btn-sm mb-16">Next: {next.label} <Icon.chevron size={14} /></Link>}
    </Detail>
  );
}
