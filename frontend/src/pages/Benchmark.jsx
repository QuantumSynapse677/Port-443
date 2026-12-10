import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import * as api from "../api/endpoints";
import { Button, Card, EmptyState, ErrorText, PageTitle, StatTile, usePoll } from "../components/ui";

const pct = (v) => (v == null ? "—" : `${(v * 100).toFixed(1)}%`);
const tip = { contentStyle: { background: "#111821", border: "1px solid #1f2a37" } };

export default function Benchmark() {
  const [res, setRes] = useState(null);
  const [n, setN] = useState(1000);
  const [seed, setSeed] = useState(7);
  const [error, setError] = useState(null);
  const { data: status } = usePoll(api.benchmarkStatus, 2000);
  const load = () => api.benchmarkResults().then(setRes).catch(() => setRes(null));
  useEffect(() => { load(); }, []);
  useEffect(() => { if (status?.status === "done") load(); }, [status?.status]);
  const run = () => api.benchmarkRun(n, seed).catch((e) => setError(e.message));
  const m = res?.metrics;
  const running = status?.status === "running";

  return (
    <div>
      <PageTitle title="Benchmark" sub="The tracer on synthetic leaks that follow the problem statement's rules - above all, how often it would wrongly accuse an innocent centre." />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          n <input type="number" value={n} onChange={(e) => setN(Number(e.target.value))} className="w-24 rounded border border-line bg-bg px-2 py-1" />
          seed <input type="number" value={seed} onChange={(e) => setSeed(Number(e.target.value))} className="w-20 rounded border border-line bg-bg px-2 py-1" />
          <Button onClick={run} busy={running}>Run</Button>
          {running && (
            <div className="flex items-center gap-2 text-sm">
              <div className="h-2 w-48 overflow-hidden rounded bg-line"><div className="h-full bg-accent" style={{ width: `${(100 * status.done) / Math.max(1, status.total)}%` }} /></div>
              {status.done}/{status.total}
            </div>
          )}
          {status?.status === "failed" && <ErrorText error={status.error} />}
        </div>
        <ErrorText error={error} />
      </Card>
      {!m ? <EmptyState text="No results yet." /> : (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <StatTile label="Single top-1" value={pct(m.single_top1)} tone="ok" />
            <StatTile label="Single top-3" value={pct(m.single_top3)} />
            <StatTile label="Mixed recall" value={pct(m.mixed_recall)} />
            <StatTile label="Setter accuracy" value={pct(m.setter_accuracy)} />
            <StatTile label="Fabricated recall" value={pct(m.fabricated_recall)} />
            <StatTile label="False accusations" value={pct(m.false_accusation_rate)} sub={`${m.false_accusations} of ${res.n}`} tone={m.false_accusation_rate < 0.02 ? "ok" : "bad"} highlight />
          </div>
          <div className="grid gap-4 xl:grid-cols-2">
            <Card title="Accuracy by category">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={res.charts.by_category}><CartesianGrid stroke="#1f2a37" /><XAxis dataKey="category" stroke="#94a3b8" /><YAxis stroke="#94a3b8" domain={[0, 1]} /><Tooltip {...tip} /><Bar dataKey="accuracy" fill="#22d3ee" /></BarChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Accuracy against decoy fraction">
              <ResponsiveContainer width="100%" height={240}>
                <LineChart data={res.charts.by_decoy}><CartesianGrid stroke="#1f2a37" /><XAxis dataKey="bin" stroke="#94a3b8" /><YAxis stroke="#94a3b8" domain={[0, 1]} /><Tooltip {...tip} /><Line dataKey="accuracy" stroke="#22c55e" /></LineChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Calibration (accuracy per confidence bucket)">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={res.charts.calibration}><CartesianGrid stroke="#1f2a37" /><XAxis dataKey="bucket" stroke="#94a3b8" /><YAxis stroke="#94a3b8" domain={[0, 1]} /><Tooltip {...tip} /><Bar dataKey="accuracy" fill="#f59e0b" /></BarChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Verdicts by true category">
              <table className="w-full text-xs">
                <thead><tr><th />{res.charts.confusion.labels.predicted.map((p) => <th key={p} className="p-1 text-muted">{p.replace("_", " ")}</th>)}</tr></thead>
                <tbody>
                  {res.charts.confusion.matrix.map((row, i) => {
                    const total = row.reduce((a, b) => a + b, 0) || 1;
                    return (
                      <tr key={i}>
                        <td className="p-1 text-muted">{res.charts.confusion.labels.true[i]}</td>
                        {row.map((v, j) => <td key={j} className="p-1 text-center font-mono" style={{ background: `rgba(34,211,238,${v / total})` }}>{v}</td>)}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </Card>
          </div>
          <p className="mt-3 text-xs text-muted">seed {res.seed} · n {res.n} · commit {res.git_commit} · {res.created_at} · embeddings {String(res.embeddings)} · threshold {res.threshold} · trace time {m.timing.total} s</p>
        </>
      )}
    </div>
  );
}
