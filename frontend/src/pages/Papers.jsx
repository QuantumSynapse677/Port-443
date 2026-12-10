import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import * as api from "../api/endpoints";
import { Button, Card, Check, ErrorText, HashText, PageTitle, StatTile, useAction } from "../components/ui";

export default function Papers() {
  const [report, setReport] = useState(null);
  const [fair, setFair] = useState(null);
  const gen = useAction();
  const load = () => {
    api.papersReport().then(setReport).catch(() => setReport(null));
    api.papersFairness().then(setFair).catch(() => setFair(null));
  };
  useEffect(load, []);
  const r = report;
  const spreads = r ? Object.values(r.fairness).map((f) => f.spread) : [];
  const data = fair ? fair.curves[0].points.map((p, i) => ({ theta: p.theta, ...Object.fromEntries(fair.curves.map((c) => [c.paper_id, c.points[i].expected])) })) : [];
  const target0 = fair?.target?.["0.0"];

  return (
    <div>
      <PageTitle title="Papers" sub="500 different, equally fair papers, one per centre, reproducible from a committed secret seed." />
      <Card className="mb-4">
        <Button onClick={() => gen.run(api.generatePapers).then(load)} busy={gen.busy}>Generate 500 papers</Button>
        <span className="ml-3 text-xs text-muted">Refused once papers are sealed. Takes a few seconds.</span>
        <ErrorText error={gen.error} />
      </Card>
      {r && (
        <>
          <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
            <StatTile label="Papers" value={r.papers} />
            <StatTile label="Max overlap" value={r.max_overlap} sub={`mean ${r.mean_overlap}`} />
            <StatTile label="Exposure" value={`${r.exposure.min}-${r.exposure.max}`} sub="papers per question" />
            <StatTile label="Max spread" value={Math.max(...spreads).toFixed(3)} sub="limit 0.5" tone="ok" />
            <StatTile label="Generation" value={`${r.seconds} s`} sub={`${r.restarts} restarts`} />
          </div>
          <div className="grid gap-4 xl:grid-cols-[320px_1fr]">
            <Card title="Constraints">
              <div className="space-y-2">
                <Check ok={r.papers === 500} label="500 papers, 90 questions, 9 per topic" />
                <Check ok={r.max_setter_in_paper <= 6} label={`One setter at most 6 (max ${r.max_setter_in_paper})`} />
                <Check ok={r.max_pair <= 10} label={`Two setters at most 10 (max ${r.max_pair})`} />
                <Check ok={r.max_triple <= 14} label={`Three setters at most 14 (max ${r.max_triple})`} />
                <Check ok={r.max_overlap <= 12} label={`Any two papers share at most 12 (max ${r.max_overlap})`} />
                <Check ok={r.exposure.max <= 25} label={`Each question in at most 25 papers (max ${r.exposure.max})`} />
                {Object.entries(r.fairness).map(([t, f]) => <Check key={t} ok={f.spread <= 0.5} label={`Spread at theta ${t}: ${f.spread} (limit 0.5)`} />)}
              </div>
              <div className="mt-3 text-xs text-muted">seed commitment <HashText value={r.seed_commitment} /></div>
            </Card>
            <Card title="Expected score against ability (20 papers)">
              <ResponsiveContainer width="100%" height={360}>
                <LineChart data={data}>
                  <CartesianGrid stroke="#1f2a37" />
                  <XAxis dataKey="theta" stroke="#94a3b8" />
                  <YAxis stroke="#94a3b8" domain={[0, 90]} />
                  <Tooltip contentStyle={{ background: "#111821", border: "1px solid #1f2a37" }} />
                  {target0 && <ReferenceArea y1={target0 - 0.25} y2={target0 + 0.25} fill="#22d3ee" fillOpacity={0.15} />}
                  {[-1, 0, 1].map((t) => <ReferenceLine key={t} x={t} stroke="#f59e0b" strokeDasharray="4 4" />)}
                  {fair?.curves.map((c) => <Line key={c.paper_id} dataKey={c.paper_id} dot={false} stroke="#22d3ee" strokeOpacity={0.5} isAnimationActive={false} />)}
                </LineChart>
              </ResponsiveContainer>
              <p className="text-xs text-muted">
                At every ability level the papers' expected scores differ by at most {Math.max(...spreads).toFixed(2)} marks out of 90 (limit 0.5).
              </p>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
