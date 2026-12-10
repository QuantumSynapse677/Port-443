import { useEffect, useState } from "react";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { Button, ByteMeter, Card, EmptyState, ErrorText, HexFields, OkCard, Outcome, PageTitle, useAction, usePoll } from "../components/ui";

export default function Offline() {
  const { data: centres } = usePoll(api.dashboardCentres, 5000);
  const offline = (centres || []).filter((c) => !c.online);
  const [centre, setCentre] = useState(null);
  const [messages, setMessages] = useState([]);
  const [msg, setMsg] = useState(null);
  const [layout, setLayout] = useState(null);
  const dispatch = useAction();
  const open = useAction();

  const loadInbox = (c) => api.inbox(c).then(setMessages);
  useEffect(() => {
    if (centre) loadInbox(centre.id);
    setMsg(null);
  }, [centre]);
  useEffect(() => {
    setLayout(null);
    open.setResult(null);
    if (msg) api.describeSms(msg.id).then(setLayout);
  }, [msg]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div>
      <PageTitle title="Offline centres by SMS" sub="The same signed 158-byte bundle as online centres, through an untrusted carrier: tampering and replays are caught by the device." />
      <Card className="mb-4">
        <div className="flex flex-wrap items-center gap-3">
          <Button onClick={() => dispatch.run(api.dispatchSms).then(() => centre && loadInbox(centre.id))} busy={dispatch.busy}>Dispatch SMS to all offline centres</Button>
          <ErrorText error={dispatch.error} />
        </div>
        {dispatch.result && (
          <div className="mt-3">
            <Outcome result={dispatch.result} okTitle={`Sent ${dispatch.result.sent} messages`}>
              {dispatch.result.max_bytes} bytes each, {dispatch.result.segments_each} binary SMS segments - under the 200-byte limit.
            </Outcome>
          </div>
        )}
      </Card>
      <div className="grid gap-4 lg:grid-cols-[260px_300px_1fr]">
        <Card title={`Offline centres (${offline.length})`}>
          <div className="max-h-[520px] overflow-y-auto">
            {offline.map((c) => (
              <button key={c.id} onClick={() => setCentre(c)} className={clsx("block w-full rounded px-2 py-1 text-left text-sm", centre?.id === c.id ? "bg-accent/15 text-accent" : "hover:bg-line")}>
                {c.name} <span className="text-xs text-muted">· {c.status}</span>
              </button>
            ))}
          </div>
        </Card>
        <Card title="Inbox">
          {!centre ? <EmptyState text="Pick a centre." /> : messages.length === 0 ? <EmptyState text="No messages yet." /> : (
            <div className="space-y-2">
              {messages.map((m) => (
                <button key={m.id} onClick={() => setMsg(m)} className={clsx("block w-full rounded-2xl rounded-bl-sm border p-3 text-left text-xs", msg?.id === m.id ? "border-accent bg-accent/10" : "border-line bg-panel-2")}>
                  <div className="font-mono text-muted">#{m.id} · {m.received_at}</div>
                  <div className="truncate font-mono">{m.payload_b64}</div>
                  <div className="text-muted">{m.bytes} bytes</div>
                </button>
              ))}
            </div>
          )}
        </Card>
        <Card title="Message">
          {!msg ? <EmptyState text="Pick a message." /> : (
            <div className="space-y-4">
              {layout && <ByteMeter bytes={layout.bytes} limit={layout.limit} />}
              {layout && <HexFields fields={layout.fields} />}
              <div className="flex flex-wrap items-start gap-4">
                <div>
                  <div className="mb-1 text-xs text-muted">QR fallback</div>
                  <img src={api.smsQrUrl(msg.id)} alt="QR" className="h-40 w-40 rounded bg-white p-1" />
                </div>
                <div className="flex-1 space-y-2">
                  <Button onClick={() => open.run(() => api.openSms(centre.id, msg.id))} busy={open.busy}>Open from SMS</Button>
                  <ErrorText error={open.error} />
                  {open.result && (
                    <Outcome result={open.result} okTitle={`Opened ${open.result.paper_id}`}>
                      {open.result.n_questions} questions · opened at {open.result.opened_at}
                    </Outcome>
                  )}
                </div>
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
