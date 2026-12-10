import { useState } from "react";
import * as api from "../api/endpoints";
import { BlockedCard, Button, Card, Check, ErrorText, HashText, OkCard, PageTitle, useAction } from "../components/ui";

export default function Print() {
  const [centre, setCentre] = useState(1);
  const [seats, setSeats] = useState(30);
  const verify = useAction();
  const copies = useAction();
  const receipt = useAction();
  const recCheck = useAction();
  const v = verify.result;

  return (
    <div>
      <PageTitle title="Print station" sub="Before printing, prove the paper is the system's (manifest), the one committed to this centre (ledger) and exactly what the setters signed (eSign)." />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm">Centre</span>
          <input type="number" min={1} max={500} value={centre} onChange={(e) => setCentre(Number(e.target.value))} className="w-24 rounded border border-line bg-bg px-2 py-1" />
          <Button onClick={() => verify.run(() => api.printVerify(centre))} busy={verify.busy}>Verify before print</Button>
        </div>
        <ErrorText error={verify.error} />
        {v?.blocked && <div className="mt-3"><BlockedCard result={v} /></div>}
        {v && !v.blocked && (
          <div className="mt-4 flex flex-wrap gap-8 text-lg">
            <Check ok={v.manifest_ok} label="Manifest" />
            <Check ok={v.ledger_ok} label="Ledger" />
            <Check ok={v.esign_ok} label={`eSign ${v.questions_checked}/${v.questions_checked}`} />
            <span className="text-sm text-muted">paper {v.paper_id}</span>
          </div>
        )}
      </Card>
      <Card title="Copies" className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm">Seats</span>
          <input type="number" min={1} max={200} value={seats} onChange={(e) => setSeats(Number(e.target.value))} className="w-20 rounded border border-line bg-bg px-2 py-1" />
          <Button onClick={() => copies.run(() => api.makeCopies(centre, seats))} busy={copies.busy}>Print copies</Button>
          {copies.result?.copy_ids && (
            <Button tone="plain" onClick={() => receipt.run(() => api.signReceipt("printer-01", copies.result.copy_ids))} busy={receipt.busy}>Sign printer receipt</Button>
          )}
        </div>
        <ErrorText error={copies.error || receipt.error} />
        {copies.result?.blocked && <div className="mt-3"><BlockedCard result={copies.result} /></div>}
        {receipt.result && (
          <div className="mt-3">
            <OkCard title={`Receipt #${receipt.result.receipt_id} signed at ${receipt.result.printed_at}`}>
              signature <HashText value={receipt.result.signature_b64} /> · printer key <HashText value={receipt.result.printer_pub_b64} n={6} />
              <div className="mt-2 flex items-center gap-2">
                <Button tone="plain" onClick={() => recCheck.run(() => api.verifyReceipt(receipt.result.receipt_id))} busy={recCheck.busy}>Verify receipt</Button>
                {recCheck.result && <span className={recCheck.result.valid ? "text-ok" : "text-bad"}>{recCheck.result.valid ? "valid" : "INVALID"}</span>}
              </div>
            </OkCard>
          </div>
        )}
        {copies.result?.copy_ids && (
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-6">
            {copies.result.copy_ids.map((id) => (
              <a key={id} href={api.pdfUrl(id)} target="_blank" rel="noreferrer" className="rounded-lg border border-line bg-panel-2 p-2 text-center hover:border-accent">
                <img src={api.pageQrUrl(id, 1)} alt={`QR ${id}`} loading="lazy" className="mx-auto h-20 w-20 rounded bg-white p-0.5" />
                <div className="mt-1 font-mono text-xs">{id}</div>
                <div className="text-xs text-accent">PDF ↗</div>
              </a>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
