import { useEffect, useState } from "react";
import * as api from "../api/endpoints";
import { BlockedCard, Button, Card, ErrorText, HashText, OkCard, PageTitle, StatTile, useAction } from "../components/ui";

const EMPTY = { topic: 0, text: "", options: ["", "", "", ""], answer_index: 0, difficulty_b: 0 };

export default function Setter() {
  const [setters, setSetters] = useState([]);
  const [stats, setStats] = useState(null);
  const [setterId, setSetterId] = useState("S01");
  const [q, setQ] = useState(EMPTY);
  const [hash, setHash] = useState(null);
  const [otp, setOtp] = useState(null);
  const [otpText, setOtpText] = useState("");
  const [signed, setSigned] = useState(null);
  const step = useAction();
  const [submitted, setSubmitted] = useState(null);
  const [extra, setExtra] = useState(null);

  useEffect(() => {
    api.bankSetters().then(setSetters).catch(() => {});
    api.bankStats().then(setStats).catch(() => {});
  }, []);
  const question = () => ({ ...q, setter_id: setterId, difficulty_b: Number(q.difficulty_b), topic: Number(q.topic) });
  const reset = () => (setHash(null), setOtp(null), setSigned(null), setSubmitted(null), setExtra(null));
  const setter = setters.find((s) => s.id === setterId);

  const doHash = () => step.run(async () => setHash((await api.esignHash(question())).doc_hash));
  const doOtp = () => step.run(async () => {
    const r = await api.esignOtp(setterId);
    setOtp(r);
    setOtpText(r.demo_otp || "");
  });
  const doSign = () => step.run(async () => setSigned(await api.esignSign(otp.txn_id, otpText, hash)));
  const doSubmit = () => step.run(async () => setSubmitted(await api.submitQuestion({ question: question(), signature_b64: signed.signature_b64, cert_id: signed.cert.cert_id, signed_at: signed.signed_at })));
  const tamper = () => step.run(async () => {
    const changed = { ...question(), text: q.text.replace(/\b(\w+)\b/, "$1 not") };
    setExtra(await api.submitQuestion({ question: changed, signature_b64: signed.signature_b64, cert_id: signed.cert.cert_id, signed_at: signed.signed_at }));
  });
  const wrongOtp = () => step.run(async () => {
    const r = await api.esignOtp(setterId);
    let last;
    for (let i = 0; i < 4; i++) last = await api.esignSign(r.txn_id, i < 3 ? "000000" : r.demo_otp, "ab".repeat(32));
    setExtra({ ...last, reason: `${last.reason} (after 3 wrong OTPs even the right one is refused)` });
  });

  return (
    <div>
      <PageTitle title="Setter eSign" sub="Every question carries its setter's eSign: OTP-confirmed identity, a short-lived certificate, and a signature over the exact text." />
      {stats && (
        <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-5">
          <StatTile label="Questions" value={stats.questions} />
          <StatTile label="Signed" value={stats.signed} tone="ok" />
          <StatTile label="Setters" value={stats.setters} />
          <StatTile label="Templates" value={stats.templates} />
          <StatTile label="Max stem similarity" value={stats.max_cosine} />
        </div>
      )}
      <div className="grid gap-4 xl:grid-cols-2">
        <Card title="Question">
          <div className="space-y-2 text-sm">
            <select value={setterId} onChange={(e) => (setSetterId(e.target.value), reset())} className="w-full rounded border border-line bg-bg px-2 py-1">
              {setters.map((s) => <option key={s.id} value={s.id}>{s.id} · {s.name} · topics {s.topics.join(", ")} · VID …{s.vid_hint}</option>)}
            </select>
            <div className="flex items-center gap-2">
              Topic <input type="number" min={0} max={9} value={q.topic} onChange={(e) => (setQ({ ...q, topic: e.target.value }), reset())} className="w-16 rounded border border-line bg-bg px-2 py-1" />
              Difficulty {Number(q.difficulty_b).toFixed(1)}
              <input type="range" min={-2.5} max={2.5} step={0.1} value={q.difficulty_b} onChange={(e) => (setQ({ ...q, difficulty_b: e.target.value }), reset())} />
            </div>
            <textarea value={q.text} onChange={(e) => (setQ({ ...q, text: e.target.value }), reset())} placeholder="Question text" className="h-20 w-full rounded border border-line bg-bg p-2" />
            {q.options.map((o, i) => (
              <div key={i} className="flex items-center gap-2">
                <input type="radio" checked={q.answer_index === i} onChange={() => (setQ({ ...q, answer_index: i }), reset())} />
                <input value={o} onChange={(e) => { const opts = [...q.options]; opts[i] = e.target.value; setQ({ ...q, options: opts }); reset(); }} placeholder={`Option ${"abcd"[i]}`} className="flex-1 rounded border border-line bg-bg px-2 py-1" />
              </div>
            ))}
            {setter && <div className="text-xs text-muted">{setter.name} has written {setter.questions} questions.</div>}
          </div>
        </Card>
        <Card title="Sign and submit">
          <div className="space-y-3 text-sm">
            <div className="flex items-center gap-2"><Button onClick={doHash} busy={step.busy} disabled={!q.text || q.options.some((o) => !o)}>1 · Compute document hash</Button>{hash && <HashText value={hash} />}</div>
            <div className="flex flex-wrap items-center gap-2">
              <Button onClick={doOtp} busy={step.busy} disabled={!hash}>2 · Request OTP</Button>
              {otp && <input value={otpText} onChange={(e) => setOtpText(e.target.value)} className="w-28 rounded border border-line bg-bg px-2 py-1 font-mono" />}
              {otp?.demo_otp && <span className="text-xs text-warn">Demo OTP shown because DEMO_MODE is on</span>}
            </div>
            <Button onClick={doSign} busy={step.busy} disabled={!otp}>3 · Sign with eSign</Button>
            {signed && (signed.blocked ? <BlockedCard result={signed} /> : (
              <OkCard title={`Certificate ${signed.cert.cert_id.slice(0, 12)}… issued by ${signed.cert.issuer}`}>
                valid {signed.cert.issued_at} → {signed.cert.expires_at}<br />signature <HashText value={signed.signature_b64} />
              </OkCard>
            ))}
            <Button onClick={doSubmit} busy={step.busy} disabled={!signed || signed.blocked}>4 · Submit</Button>
            {submitted && (submitted.blocked ? <BlockedCard result={submitted} /> : <OkCard title={`Accepted as ${submitted.question_id}`}>The bank stored the question with its eSign.</OkCard>)}
            <div className="flex flex-wrap gap-2 border-t border-line pt-3">
              <Button tone="bad" onClick={tamper} busy={step.busy} disabled={!signed || signed.blocked}>Tamper one word and resubmit</Button>
              <Button tone="bad" onClick={wrongOtp} busy={step.busy}>Wrong OTP three times</Button>
            </div>
            {extra && (extra.blocked ? <BlockedCard result={extra} /> : <OkCard title="Not blocked">{JSON.stringify(extra)}</OkCard>)}
            <ErrorText error={step.error} />
          </div>
        </Card>
      </div>
    </div>
  );
}
