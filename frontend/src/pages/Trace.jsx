import { useState } from "react";
import * as api from "../api/endpoints";
import { BlockedCard, Button, Card, ConfidenceBar, ErrorText, JsonDrawer, PageTitle, VerdictBadge, useAction } from "../components/ui";

const KINDS = ["single", "mixed2", "mixed3", "setter", "fabricated"];

function TraceView({ r, truth }) {
  const [showMatches, setShowMatches] = useState(false);
  if (!r) return null;
  if (r.blocked) return <BlockedCard result={r} />;
  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center gap-4">
          <VerdictBadge verdict={r.verdict} />
          <ConfidenceBar value={r.confidence} />
          <span className="text-sm text-muted">
            {r.n_matched} of {r.n_items} items matched · decoy estimate {Math.round(r.decoy_estimate * 100)}%
          </span>
        </div>
        <div className="mt-4 rounded-lg border border-warn/50 bg-warn/10 p-3 text-sm">{r.uncertainty_note}</div>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Ranked hypotheses">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr><th>Papers</th><th>Centres</th><th>Confidence</th><th>Explained</th></tr>
            </thead>
            <tbody>
              {r.hypotheses.map((h, i) => (
                <tr key={i} className="border-t border-line">
                  <td className="py-1 font-mono">{h.papers.length ? h.papers.join(" + ") : "setter memory"}</td>
                  <td className="font-mono">{h.centres.join(", ") || "—"}</td>
                  <td className="font-mono">{(h.confidence * 100).toFixed(1)}%</td>
                  <td>{h.explained}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {r.setter_suspects.length > 0 && (
            <p className="mt-3 text-xs text-muted">Setters: {r.setter_suspects.map((s) => `${s.setter_id} ${Math.round(s.share * 100)}%`).join(" · ")}</p>
          )}
        </Card>
        <Card title="Evidence">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {r.evidence.map((e, i) => <li key={i}>{e}</li>)}
          </ul>
          {r.seat_hint && (
            <div className="mt-3 rounded-lg border border-bad/50 bg-bad/10 p-3 text-sm">
              Seat hint: centre {r.seat_hint.centre_id}, seat <b>{r.seat_hint.seat_no}</b> (Kendall tau {r.seat_hint.kendall_tau})
            </div>
          )}
        </Card>
      </div>
      {truth && (
        <Card title="Truth was">
          <p className="text-sm">
            {truth.kind}: papers {truth.papers.join(", ") || "—"} · centres {truth.centres.join(", ") || "—"}
            {truth.setter && ` · setter ${truth.setter}`} · {truth.n} items · edits {Math.round(truth.edit * 100)}% · decoys {Math.round(truth.decoy * 100)}%
          </p>
        </Card>
      )}
      <Card title="Matched questions" actions={<button className="text-xs text-accent" onClick={() => setShowMatches(!showMatches)}>{showMatches ? "hide" : "show"}</button>}>
        {showMatches && (
          <table className="w-full text-xs">
            <thead className="text-left text-muted"><tr><th>Leak #</th><th>Question</th><th>Score</th><th>Method</th><th>Numbers</th><th>Numeric centres</th></tr></thead>
            <tbody>
              {r.matches.map((m) => (
                <tr key={m.leak_index} className="border-t border-line font-mono">
                  <td>{m.leak_index + 1}</td><td>{m.question_id}</td><td>{m.score.toFixed(2)}</td><td>{m.method}</td>
                  <td>{m.numbers.join(", ")}</td><td>{m.numeric_centres.join(", ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      <JsonDrawer data={r} />
    </div>
  );
}

export default function Trace() {
  const [tab, setTab] = useState("text");
  const [text, setText] = useState("");
  const [truth, setTruth] = useState(null);
  const [shownTruth, setShownTruth] = useState(null);
  const [file, setFile] = useState(null);
  const trace = useAction();
  const sample = useAction();

  const loadSample = async (kind) => {
    const s = await sample.run(() => api.traceSample(kind, Math.floor(Math.random() * 100000)));
    if (s && !s.blocked) {
      setText(s.text);
      setTruth(s.truth);
      setShownTruth(null);
      trace.setResult(null);
    }
  };
  const runText = async () => {
    await trace.run(() => api.traceText(text));
    setShownTruth(truth);
  };
  const result = trace.result?.result ?? trace.result;

  return (
    <div>
      <PageTitle title="Leak tracer" sub="Paste or photograph a leaked paper. The tracer names the likely paper, centre, seat or setter - as evidence, never as proof." />
      <div className="mb-3 flex gap-2">
        {["text", "photo"].map((t) => (
          <Button key={t} tone={tab === t ? "accent" : "plain"} onClick={() => setTab(t)}>{t === "text" ? "Paste text" : "Upload photo"}</Button>
        ))}
      </div>
      {tab === "text" ? (
        <Card>
          <div className="mb-2 flex flex-wrap gap-2">
            <span className="text-sm text-muted">Demo samples:</span>
            {KINDS.map((k) => <Button key={k} tone="plain" busy={sample.busy} onClick={() => loadSample(k)}>{k}</Button>)}
          </div>
          <textarea className="h-56 w-full rounded-lg border border-line bg-bg p-3 font-mono text-xs" value={text} onChange={(e) => (setText(e.target.value), setTruth(null))} placeholder="1. Which statement about ... ?" />
          <div className="mt-2"><Button onClick={runText} busy={trace.busy} disabled={!text.trim()}>Trace leak</Button></div>
        </Card>
      ) : (
        <Card>
          <input type="file" accept="image/png,image/jpeg" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-sm" />
          {file && <img src={URL.createObjectURL(file)} alt="leak" className="mt-3 max-h-64 rounded border border-line" />}
          <div className="mt-2"><Button onClick={() => trace.run(() => api.traceImage(file))} busy={trace.busy} disabled={!file}>Trace photo (OCR can take a minute)</Button></div>
          {trace.result?.ocr_text && <JsonDrawer data={trace.result.ocr_text} label="OCR text" />}
        </Card>
      )}
      <ErrorText error={trace.error || sample.error} />
      <div className="mt-4"><TraceView r={result} truth={tab === "text" ? shownTruth : null} /></div>
    </div>
  );
}
