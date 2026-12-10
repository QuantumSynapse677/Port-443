import { Component, useCallback, useEffect, useRef, useState } from "react";
import clsx from "clsx";

// ---------- hooks ----------
export function usePoll(fn, ms, deps = []) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(() => {
    let alive = true;
    const tick = () =>
      saved.current()
        .then((d) => alive && (setData(d), setError(null)))
        .catch((e) => alive && setError(e.message));
    tick();
    const id = setInterval(tick, ms);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [ms, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error };
}

export function useAction() {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const run = useCallback(async (fn) => {
    setBusy(true);
    setError(null);
    try {
      const r = await fn();
      setResult(r);
      return r;
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setBusy(false);
    }
  }, []);
  return { busy, result, error, run, setResult };
}

// ---------- building blocks ----------
export function Card({ title, actions, children, className }) {
  return (
    <section className={clsx("rounded-xl border border-line bg-panel p-4", className)}>
      {(title || actions) && (
        <div className="mb-3 flex items-center justify-between gap-2">
          {title && <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">{title}</h2>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

const tones = { ok: "text-ok", bad: "text-bad", warn: "text-warn", accent: "text-accent", default: "text-text" };

export function StatTile({ label, value, sub, tone = "default", highlight }) {
  return (
    <div className={clsx("rounded-xl border bg-panel p-4", highlight ? "border-accent" : "border-line")}>
      <div className="text-xs uppercase tracking-wide text-muted">{label}</div>
      <div className={clsx("mt-1 text-2xl font-bold tabular-nums", tones[tone])}>{value ?? "—"}</div>
      {sub && <div className="mt-1 text-xs text-muted">{sub}</div>}
    </div>
  );
}

export function Button({ children, onClick, busy, disabled, tone = "accent", className, type = "button" }) {
  const styles = {
    accent: "bg-accent/15 text-accent border-accent/40 hover:bg-accent/25",
    bad: "bg-bad/15 text-bad border-bad/40 hover:bg-bad/25",
    ok: "bg-ok/15 text-ok border-ok/40 hover:bg-ok/25",
    plain: "bg-panel-2 text-text border-line hover:bg-line",
  };
  return (
    <button
      type={type}
      onClick={onClick}
      disabled={busy || disabled}
      className={clsx("inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-medium transition disabled:cursor-not-allowed disabled:opacity-50", styles[tone], className)}
    >
      {busy && <Spinner small />}
      {children}
    </button>
  );
}

export function Spinner({ small }) {
  return <span className={clsx("inline-block animate-spin rounded-full border-2 border-accent border-t-transparent", small ? "h-3 w-3" : "h-6 w-6")} />;
}

export function EmptyState({ text = "Nothing here yet." }) {
  return <div className="rounded-lg border border-dashed border-line p-6 text-center text-sm text-muted">{text}</div>;
}

export function ErrorText({ error }) {
  return error ? <div className="rounded-lg border border-bad/40 bg-bad/10 p-3 text-sm text-bad">{error}</div> : null;
}

export function HashText({ value, n = 10 }) {
  const [copied, setCopied] = useState(false);
  if (!value) return <span className="text-muted">—</span>;
  const short = value.length > 2 * n ? `${value.slice(0, n)}…${value.slice(-n)}` : value;
  return (
    <span className="inline-flex items-center gap-1 font-mono text-xs text-accent">
      <span title={value}>{short}</span>
      <button
        className="rounded px-1 text-muted hover:text-text"
        onClick={() => navigator.clipboard?.writeText(value).then(() => setCopied(true) || setTimeout(() => setCopied(false), 1200))}
        title="Copy"
      >
        {copied ? "✓" : "⧉"}
      </button>
    </span>
  );
}

export function BlockedCard({ result, title = "BLOCKED" }) {
  if (!result) return null;
  return (
    <div className="rounded-xl border border-bad/50 bg-bad/10 p-4">
      <div className="flex items-center gap-3">
        <span className="rounded bg-bad px-2 py-0.5 text-xs font-bold text-white">{title}</span>
        <span className="font-mono text-sm font-bold text-bad">{result.code}</span>
      </div>
      <p className="mt-2 text-sm">{result.reason}</p>
      {result.detail && Object.keys(result.detail).length > 0 && (
        <pre className="mt-2 overflow-x-auto rounded bg-bg p-2 font-mono text-xs text-muted">{JSON.stringify(result.detail, null, 2)}</pre>
      )}
    </div>
  );
}

export function OkCard({ title, children }) {
  return (
    <div className="rounded-xl border border-ok/50 bg-ok/10 p-4">
      <div className="mb-1 text-sm font-bold text-ok">{title}</div>
      <div className="text-sm">{children}</div>
    </div>
  );
}

/** Shows either a BlockedCard or the OK content for an API result. */
export function Outcome({ result, okTitle, children }) {
  if (!result) return null;
  if (result.blocked) return <BlockedCard result={result} />;
  return <OkCard title={okTitle}>{children}</OkCard>;
}

const verdictStyle = {
  SINGLE_SOURCE: "bg-bad text-white",
  MIXED_SOURCE: "bg-warn text-black",
  SETTER_MEMORY: "bg-accent text-black",
  FABRICATED: "bg-muted text-black",
  INCONCLUSIVE: "bg-line text-text",
};

export function VerdictBadge({ verdict }) {
  return <span className={clsx("rounded px-2 py-1 text-sm font-bold", verdictStyle[verdict])}>{verdict?.replace("_", " ")}</span>;
}

export function ConfidenceBar({ value }) {
  const pct = Math.round((value || 0) * 100);
  const colour = pct >= 80 ? "bg-ok" : pct >= 50 ? "bg-warn" : "bg-bad";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-40 overflow-hidden rounded bg-line">
        <div className={clsx("h-full", colour)} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-mono text-sm tabular-nums">{pct}%</span>
    </div>
  );
}

export function ByteMeter({ bytes, limit }) {
  const pct = Math.min(100, (bytes / limit) * 100);
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs text-muted">
        <span>Payload size</span>
        <span className="font-mono text-text">
          {bytes} / {limit} bytes
        </span>
      </div>
      <div className="h-3 overflow-hidden rounded bg-line">
        <div className={clsx("h-full", bytes <= limit ? "bg-ok" : "bg-bad")} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

const fieldColours = ["text-accent", "text-warn", "text-ok", "text-pink-400", "text-violet-400", "text-violet-300", "text-violet-200", "text-bad", "text-muted"];

export function HexFields({ fields }) {
  if (!fields) return null;
  return (
    <div>
      <div className="break-all rounded bg-bg p-3 font-mono text-xs leading-6">
        {fields.map((f, i) => (
          <span key={f.name} className={fieldColours[i % fieldColours.length]} title={`${f.name}: offset ${f.offset}, ${f.length} bytes`}>
            {f.hex.match(/../g).join(" ")}{" "}
          </span>
        ))}
      </div>
      <div className="mt-2 flex flex-wrap gap-3 text-xs">
        {fields.map((f, i) => (
          <span key={f.name} className={fieldColours[i % fieldColours.length]}>
            ■ {f.name} ({f.length} B)
          </span>
        ))}
      </div>
    </div>
  );
}

export function JsonDrawer({ data, label = "Raw response" }) {
  const [open, setOpen] = useState(false);
  if (data == null) return null;
  return (
    <div className="mt-2">
      <button className="text-xs text-muted hover:text-accent" onClick={() => setOpen(!open)}>
        {open ? "▾" : "▸"} {label}
      </button>
      {open && <pre className="mt-1 max-h-80 overflow-auto rounded bg-bg p-2 font-mono text-xs text-muted">{JSON.stringify(data, null, 2)}</pre>}
    </div>
  );
}

export function Check({ ok, label }) {
  return (
    <div className="flex items-center gap-2 text-sm">
      <span className={clsx("flex h-5 w-5 items-center justify-center rounded-full text-xs font-bold", ok ? "bg-ok text-black" : "bg-bad text-white")}>{ok ? "✓" : "✕"}</span>
      <span>{label}</span>
    </div>
  );
}

export function PageTitle({ title, sub }) {
  return (
    <div className="mb-4">
      <h1 className="text-2xl font-bold">{title}</h1>
      {sub && <p className="text-sm text-muted">{sub}</p>}
    </div>
  );
}

export class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }
  static getDerivedStateFromError(error) {
    return { error };
  }
  render() {
    if (this.state.error) return <ErrorText error={`This page crashed: ${this.state.error.message}`} />;
    return this.props.children;
  }
}

export const fmtIST = (iso) =>
  iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) + " IST" : "—";

export const mmss = (s) => {
  const a = Math.abs(Math.round(s));
  return `${s < 0 ? "-" : ""}${String(Math.floor(a / 60)).padStart(2, "0")}:${String(a % 60).padStart(2, "0")}`;
};
