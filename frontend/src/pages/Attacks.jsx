import { useEffect, useState } from "react";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { Button, Card, EmptyState, ErrorText, PageTitle, Spinner } from "../components/ui";

const catColour = { insider: "bg-violet-500/20 text-violet-300", network: "bg-accent/20 text-accent", tamper: "bg-warn/20 text-warn", forgery: "bg-pink-500/20 text-pink-300", control: "bg-ok/20 text-ok" };

function Result({ r }) {
  if (!r) return null;
  if (r.running) return <div className="mt-3 flex items-center gap-2 text-sm text-muted"><Spinner small /> running in a sandbox…</div>;
  const control = r.attack_id === "legit_release";
  const ok = control ? !r.blocked : r.blocked;
  return (
    <div className={clsx("mt-3 rounded-lg border p-3 text-sm", ok ? (control ? "border-ok/50 bg-ok/10" : "border-bad/50 bg-bad/10") : "border-warn bg-warn/10")}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={clsx("rounded px-2 py-0.5 text-xs font-bold", control ? "bg-ok text-black" : r.blocked ? "bg-bad text-white" : "bg-warn text-black")}>
          {control ? (r.blocked ? "CONTROL FAILED" : "RELEASED NORMALLY") : r.blocked ? "BLOCKED" : "NOT BLOCKED"}
        </span>
        {r.code && <span className="font-mono font-bold text-bad">{r.code}</span>}
        <span className="ml-auto text-xs text-muted">audit #{r.audit_seq} · {Math.round(r.duration_ms)} ms</span>
      </div>
      <p className="mt-2">{r.reason}</p>
      <p className="mt-1 font-mono text-xs text-accent">{r.check}</p>
      {r.steps?.length > 0 && (
        <ol className="mt-2 list-decimal pl-5 text-xs text-muted">
          {r.steps.map((s, i) => <li key={i}>{s}</li>)}
        </ol>
      )}
    </div>
  );
}

export default function Attacks() {
  const [list, setList] = useState([]);
  const [pre, setPre] = useState(null);
  const [results, setResults] = useState({});
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState(null);
  const [allBusy, setAllBusy] = useState(false);

  useEffect(() => {
    api.attacks().then(setList).catch((e) => setError(e.message));
    api.attackPreconditions().then(setPre).catch(() => {});
  }, []);

  const runOne = async (id) => {
    setResults((r) => ({ ...r, [id]: { running: true } }));
    try {
      const out = await api.runAttack(id);
      setResults((r) => ({ ...r, [id]: out }));
      return out;
    } catch (e) {
      setResults((r) => ({ ...r, [id]: null }));
      setError(e.message);
      return null;
    }
  };

  const runAll = async () => {
    setAllBusy(true);
    setSummary(null);
    const started = performance.now();
    const queue = [...list];
    const done = [];
    const worker = async () => {
      while (queue.length) {
        const a = queue.shift();
        const out = await runOne(a.id);
        if (out) done.push(out);
      }
    };
    await Promise.all([worker(), worker(), worker(), worker()]);
    const attacks = done.filter((r) => r.attack_id !== "legit_release");
    const control = done.find((r) => r.attack_id === "legit_release");
    setSummary({ blocked: attacks.filter((r) => r.blocked).length, total: list.length - 1, controlOk: control && !control.blocked, seconds: ((performance.now() - started) / 1000).toFixed(1) });
    setAllBusy(false);
  };

  return (
    <div>
      <PageTitle title="Break Ghost Paper" sub="Try to steal or fake the exam. Every attack runs the real code against a sandbox copy, so the live demo is never damaged." />
      {pre && !pre.ready && <ErrorText error={`Not ready: ${pre.missing.join(", ")}. Run scripts/demo_setup first.`} />}
      <ErrorText error={error} />
      <div className="mb-4 flex items-center gap-3">
        <Button onClick={runAll} busy={allBusy} disabled={pre && !pre.ready}>Run all attacks</Button>
        {summary && (
          <div className={clsx("rounded-lg px-3 py-1.5 text-sm font-bold", summary.blocked === summary.total && summary.controlOk ? "bg-ok/20 text-ok" : "bg-bad/20 text-bad")}>
            {summary.blocked}/{summary.total} attacks blocked · control {summary.controlOk ? "passed" : "FAILED"} · {summary.seconds} s
          </div>
        )}
      </div>
      {list.length === 0 && !error && <EmptyState text="Loading attacks…" />}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {list.map((a) => (
          <Card key={a.id}>
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-semibold">{a.title}</h3>
              <span className={clsx("rounded px-2 py-0.5 text-xs", catColour[a.category])}>{a.category}</span>
            </div>
            <p className="mt-1 text-sm text-muted">{a.description}</p>
            <div className="mt-2 flex items-center justify-between">
              <span className="font-mono text-xs text-muted">expects {a.expected_code || "success"}</span>
              <Button onClick={() => runOne(a.id)} busy={results[a.id]?.running} disabled={pre && !pre.ready} tone={a.category === "control" ? "ok" : "bad"}>
                Run
              </Button>
            </div>
            <Result r={results[a.id]} />
          </Card>
        ))}
      </div>
    </div>
  );
}
