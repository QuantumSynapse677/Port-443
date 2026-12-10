import { useState } from "react";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { Button, Card, EmptyState, ErrorText, Outcome, PageTitle, useAction, usePoll } from "../components/ui";

export default function Centres() {
  const { data: centres } = usePoll(api.dashboardCentres, 3000);
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(null);
  const open = useAction();
  const man = useAction();
  const shown = (centres || []).filter((c) => c.name.toLowerCase().includes(q.toLowerCase()) || String(c.id) === q.trim());

  return (
    <div>
      <PageTitle title="Centres" sub="Each centre's simulated device answers a challenge, fetches its signed bundle and opens its own paper." />
      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <Card title="Centres">
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or id" className="mb-2 w-full rounded border border-line bg-bg px-2 py-1 text-sm" />
          <div className="max-h-[560px] overflow-y-auto">
            {shown.map((c) => (
              <button key={c.id} onClick={() => (setSel(c), open.setResult(null), man.setResult(null))} className={clsx("flex w-full justify-between rounded px-2 py-1 text-left text-sm", sel?.id === c.id ? "bg-accent/15 text-accent" : "hover:bg-line")}>
                <span>{c.name}</span>
                <span className={clsx("text-xs", c.status === "opened" ? "text-ok" : c.status === "released" ? "text-warn" : "text-muted")}>{c.status}{c.online ? "" : " · off"}</span>
              </button>
            ))}
          </div>
        </Card>
        <Card title={sel ? sel.name : "Centre"}>
          {!sel ? <EmptyState text="Pick a centre." /> : (
            <div className="space-y-4">
              <div className="flex gap-2">
                <Button onClick={() => open.run(() => api.releaseAndOpen(sel.id))} busy={open.busy}>Fetch and open (centre device)</Button>
                <Button tone="plain" onClick={() => man.run(() => api.manifest(sel.id))} busy={man.busy}>Check manifest</Button>
              </div>
              <ErrorText error={open.error || man.error} />
              {man.result && <Outcome result={man.result} okTitle="Manifest OK">The sealed paper carries a valid system signature.</Outcome>}
              {open.result && (
                <Outcome result={open.result} okTitle={`Opened ${open.result.paper_id} · ${open.result.n_questions} questions`}>
                  <div className="text-xs text-muted">opened at {open.result.opened_at}</div>
                  {open.result.paper && (
                    <ol className="mt-2 list-decimal space-y-1 pl-5">
                      {open.result.paper.questions.slice(0, 5).map((qq) => <li key={qq.qid}>{qq.text}</li>)}
                    </ol>
                  )}
                </Outcome>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
