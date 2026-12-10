import { useState } from "react";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { Card, PageTitle, usePoll } from "../components/ui";

export default function Audit() {
  const [filter, setFilter] = useState("all");
  const { data: entries } = usePoll(() => api.audit(200), 3000);
  const { data: chain } = usePoll(api.auditVerify, 3000);
  const shown = (entries || []).filter((e) => filter === "all" || e.outcome === filter);
  return (
    <div>
      <PageTitle title="Audit log" sub="Every entry is hash-chained to the previous one; editing, deleting or reordering any row breaks the chain." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <span className={clsx("rounded px-3 py-1 text-sm font-bold", chain?.valid ? "bg-ok/20 text-ok" : "bg-bad/20 text-bad")}>
          {chain ? (chain.valid ? `Chain valid · ${chain.entries} entries` : `Chain broken at seq ${chain.first_bad_seq}`) : "Checking…"}
        </span>
        {["all", "ok", "blocked"].map((f) => (
          <button key={f} onClick={() => setFilter(f)} className={clsx("rounded px-2 py-1 text-xs", filter === f ? "bg-accent/20 text-accent" : "text-muted")}>{f}</button>
        ))}
      </div>
      <Card>
        <table className="w-full text-xs">
          <thead className="text-left text-muted"><tr><th>Seq</th><th>Time (UTC)</th><th>Actor</th><th>Action</th><th>Outcome</th><th>Detail</th><th>Hash</th></tr></thead>
          <tbody>
            {shown.map((e) => (
              <tr key={e.seq} className={clsx("border-t border-line align-top", e.outcome === "blocked" && "bg-bad/10")}>
                <td className="py-1 font-mono">{e.seq}</td>
                <td className="font-mono">{e.ts.slice(11, 19)}</td>
                <td>{e.actor}</td>
                <td>{e.action}</td>
                <td className={e.outcome === "blocked" ? "font-bold text-bad" : "text-ok"}>{e.outcome}{e.detail?.code ? ` · ${e.detail.code}` : ""}</td>
                <td className="max-w-md truncate font-mono text-muted" title={JSON.stringify(e.detail)}>{JSON.stringify(e.detail)}</td>
                <td className="font-mono text-muted">{e.hash.slice(0, 10)}…</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
