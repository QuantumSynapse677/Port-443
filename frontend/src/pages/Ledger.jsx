import { useEffect, useState } from "react";
import * as api from "../api/endpoints";
import { Button, Card, ErrorText, HashText, Outcome, PageTitle, useAction } from "../components/ui";

export default function Ledger() {
  const [info, setInfo] = useState(null);
  const [centre, setCentre] = useState(1);
  const commit = useAction();
  const proof = useAction();
  const verify = useAction();
  const all = useAction();
  const load = () => api.ledger().then(setInfo).catch(() => setInfo(null));
  useEffect(() => { load(); }, []);
  const p = proof.result;

  return (
    <div>
      <PageTitle title="Assignment ledger" sub="Who got which paper is committed in a salted Merkle tree before the exam. The root is signed, and all 5 trustees hold their own copy." />
      <Card title="Root" className="mb-4">
        {info ? (
          <div className="space-y-1 text-sm">
            <div>root <HashText value={info.root_hex} n={16} /></div>
            <div>signature <HashText value={info.signature_b64} /></div>
            <div className="text-muted">committed {info.committed_at} · {info.leaves} leaves · ledger key <HashText value={info.ledger_pub_b64} n={6} /></div>
            <div className="text-xs text-muted">Every trustee keeps a copy of this root, so replacing it in the database is caught.</div>
          </div>
        ) : (
          <div className="text-sm text-muted">Not committed yet.</div>
        )}
        <div className="mt-3 flex gap-2">
          <Button onClick={() => commit.run(api.ledgerCommit).then(load)} busy={commit.busy}>Commit</Button>
          <Button tone="plain" onClick={() => all.run(api.ledgerVerifyAll)} busy={all.busy}>Verify all 500</Button>
        </div>
        <ErrorText error={commit.error?.startsWith("409") ? "Already committed - the ledger can be committed only once." : commit.error} />
        {all.result && <Outcome result={all.result.valid ? all.result : { blocked: true, code: "LEDGER_MISMATCH", reason: `Bad centres: ${all.result.bad.join(", ")}` }} okTitle={`All ${all.result.checked} leaves verify`}>Root, signature and trustee copies agree.</Outcome>}
      </Card>
      <Card title="Proof for one centre">
        <div className="flex items-center gap-3">
          <input type="number" min={1} max={500} value={centre} onChange={(e) => setCentre(Number(e.target.value))} className="w-24 rounded border border-line bg-bg px-2 py-1" />
          <Button onClick={() => (verify.setResult(null), proof.run(() => api.ledgerProof(centre)))} busy={proof.busy}>Get proof</Button>
          {p && !p.blocked && <Button tone="plain" onClick={() => verify.run(() => api.ledgerVerify(p))} busy={verify.busy}>Verify</Button>}
        </div>
        <ErrorText error={proof.error || verify.error} />
        {p && !p.blocked && (
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <div className="space-y-1 text-sm">
              <div>centre <b>{p.centre_id}</b> · paper <b>{p.paper_id}</b> · leaf #{p.leaf_index}</div>
              <div>salt <HashText value={p.salt_b64} /></div>
              {verify.result && <div className="mt-2"><Outcome result={verify.result} okTitle="Proof verifies">The leaf leads to the signed root that every trustee holds.</Outcome></div>}
            </div>
            <ol className="space-y-1 font-mono text-xs">
              <li className="text-accent">leaf (centre {p.centre_id}, {p.paper_id}, salt)</li>
              {p.proof.map((s, i) => (
                <li key={i} className="pl-3">{s.sibling_is_left ? "← left sibling " : "→ right sibling "}<HashText value={s.sibling_hex} n={8} /></li>
              ))}
              <li className="text-ok">root <HashText value={p.root_hex} n={8} /></li>
            </ol>
          </div>
        )}
      </Card>
    </div>
  );
}
