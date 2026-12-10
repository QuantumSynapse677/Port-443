import { useEffect, useRef, useState } from "react";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { Button, Card, ErrorText, PageTitle } from "../components/ui";

const COLOUR = { GENUINE: "bg-ok/20 text-ok border-ok", TAMPERED: "bg-bad/20 text-bad border-bad", UNKNOWN: "bg-warn/20 text-warn border-warn", DUPLICATE: "bg-bad/20 text-bad border-bad" };

export default function Scan() {
  const [seat, setSeat] = useState("");
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState(null);
  const [scanning, setScanning] = useState(false);
  const scanner = useRef(null);

  const check = async (code) => {
    try {
      const r = await api.scanVerify(code, seat ? Number(seat) : null);
      setResult(r);
      setHistory((h) => [{ ...r, at: new Date().toLocaleTimeString() }, ...h].slice(0, 20));
    } catch (e) {
      setError(e.message);
    }
  };

  const start = async () => {
    setError(null);
    const { Html5Qrcode } = await import("html5-qrcode");
    scanner.current = new Html5Qrcode("qr-reader");
    try {
      await scanner.current.start({ facingMode: "environment" }, { fps: 10, qrbox: 240 }, (text) => check(text));
      setScanning(true);
    } catch (e) {
      setError(`Camera not available: ${e}. Phones need the HTTPS ngrok link.`);
    }
  };
  const stop = async () => {
    await scanner.current?.stop().catch(() => {});
    setScanning(false);
  };
  useEffect(() => () => scanner.current?.stop().catch(() => {}), []);

  const fromFile = async (file) => {
    if (!file) return;
    const { Html5Qrcode } = await import("html5-qrcode");
    const reader = new Html5Qrcode("qr-file");
    try {
      check(await reader.scanFile(file, false));
    } catch {
      setError("No QR code found in that image.");
    }
  };

  return (
    <div>
      <PageTitle title="Invigilator scanner" sub="Every printed page carries a QR signed by the centre device. The camera needs HTTPS, so open the ngrok link on phones." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Scan">
          <div className="mb-3 flex flex-wrap items-center gap-3">
            {scanning ? <Button tone="bad" onClick={stop}>Stop camera</Button> : <Button onClick={start}>Start camera</Button>}
            <label className="text-sm">
              Scan from image <input type="file" accept="image/*" onChange={(e) => fromFile(e.target.files?.[0])} className="text-xs" />
            </label>
            <label className="text-sm">
              Scanned at seat <input value={seat} onChange={(e) => setSeat(e.target.value)} className="w-16 rounded border border-line bg-bg px-2 py-1" />
            </label>
          </div>
          <div id="qr-reader" className="overflow-hidden rounded-lg" />
          <div id="qr-file" className="hidden" />
          <ErrorText error={error} />
        </Card>
        <Card title="Result">
          {result ? (
            <div className={clsx("rounded-xl border-2 p-6 text-center", COLOUR[result.status])}>
              <div className="text-4xl font-black">{result.status}</div>
              <div className="mt-2 text-sm">{result.copy_id ? `copy ${result.copy_id} · centre ${result.centre_id} · seat ${result.seat_no} · page ${result.page}` : ""}</div>
              <div className="mt-1 text-sm">{result.reason}</div>
            </div>
          ) : (
            <div className="text-sm text-muted">Scan a page QR to verify it.</div>
          )}
          <div className="mt-4 space-y-1">
            {history.map((h, i) => (
              <div key={i} className="flex justify-between font-mono text-xs text-muted">
                <span>{h.at} · {h.copy_id || "?"} p{h.page ?? "?"}</span>
                <span className={COLOUR[h.status]?.split(" ")[1]}>{h.status}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
