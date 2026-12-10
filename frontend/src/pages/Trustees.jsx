import { useState } from "react";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { BlockedCard, Button, Card, ErrorText, HashText, OkCard, PageTitle, mmss, useAction, usePoll } from "../components/ui";

function Condition({ on, title, sub }) {
  return (
    <div className={clsx("flex-1 rounded-xl border p-4 text-center", on ? "border-ok bg-ok/15" : "border-line bg-panel-2")}>
      <div className={clsx("text-lg font-bold", on ? "text-ok" : "text-muted")}>{title}</div>
      <div className="text-xs text-muted">{sub}</div>
    </div>
  );
}

export default function Trustees() {
  const { data: status } = usePoll(api.releaseStatus, 1000);
  const { data: list } = usePoll(api.trustees, 2000);
  const [minutes, setMinutes] = useState(3);
  const prov = useAction();
  const [approvals, setApprovals] = useState({});

  const approve = async (j) => {
    setApprovals((a) => ({ ...a, [j]: { busy: true } }));
    try {
      setApprovals((a) => ({ ...a, [j]: { result: null } }));
      const r = await api.approve(j);
      setApprovals((a) => ({ ...a, [j]: { result: r } }));
    } catch (e) {
      setApprovals((a) => ({ ...a, [j]: { error: e.message } }));
    }
  };

  const people = status && status.approvals >= status.threshold;
  const time = status?.time_key_available;
  const big = !status ? "NO EXAM PROVISIONED" : !people ? `LOCKED · ${status.approvals}/3 approvals` : !time ? `WAITING FOR TIME · T in ${mmss(status.seconds_to_T)}` : "RELEASED";

  return (
    <div>
      <PageTitle title="Trustees and release" sub="A paper opens only when 3 of 5 trustees approve, the centre's own device is present and the time server has released its key for T." />
      <Card title="Provision (demo)" className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm">Seal all 500 papers for an exam</span>
          <input type="number" min={1} max={120} value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} className="w-20 rounded border border-line bg-bg px-2 py-1" />
          <span className="text-sm">minutes from now</span>
          <Button onClick={() => prov.run(() => api.provision(minutes))} busy={prov.busy}>Seal papers</Button>
          {prov.busy && <span className="text-xs text-muted">sealing 500 papers takes about 15 s…</span>}
        </div>
        <ErrorText error={prov.error} />
        {prov.result && !prov.result.blocked && (
          <OkCard title={`Sealed ${prov.result.sealed} papers in ${prov.result.seconds} s`}>
            T = {prov.result.T} · time-lock public key <HashText value={prov.result.pk_T_b64} />
          </OkCard>
        )}
      </Card>
      <div className={clsx("mb-4 rounded-xl p-6 text-center text-3xl font-black tracking-wide", !status ? "bg-panel text-muted" : people && time ? "bg-ok/20 text-ok" : people ? "bg-warn/20 text-warn" : "bg-bad/20 text-bad")}>
        {big}
      </div>
      <div className="mb-4 flex gap-3">
        <Condition on={people} title="PEOPLE" sub={`${status?.approvals ?? 0} of 5 trustees (3 needed)`} />
        <Condition on={status?.opened > 0} title="PLACE" sub="the centre's own device key" />
        <Condition on={time} title="TIME" sub={status ? `time server key for T ${time ? "released" : "locked"}` : "—"} />
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-5">
        {(list || []).map((t) => (
          <Card key={t.id}>
            <div className="text-xs text-muted">Trustee {t.id}</div>
            <div className="font-semibold">{t.name}</div>
            <div className="mt-1"><HashText value={t.pub_b64} n={6} /></div>
            <div className="mt-3 flex items-center gap-2">
              <Button onClick={() => approve(t.id)} busy={approvals[t.id]?.busy} tone={t.approved ? "ok" : "accent"}>{t.approved ? "Approved ✓" : "Approve"}</Button>
            </div>
            {approvals[t.id]?.result?.blocked && <div className="mt-2"><BlockedCard result={approvals[t.id].result} /></div>}
            {approvals[t.id]?.error && <ErrorText error={approvals[t.id].error} />}
          </Card>
        ))}
      </div>
    </div>
  );
}
