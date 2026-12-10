import { useEffect, useState } from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import clsx from "clsx";
import { onTimeServerDown } from "./api/client";
import * as api from "./api/endpoints";
import { ErrorBoundary, fmtIST, mmss, usePoll } from "./components/ui";
import Dashboard from "./pages/Dashboard";
import Setter from "./pages/Setter";
import Papers from "./pages/Papers";
import Trustees from "./pages/Trustees";
import Centres from "./pages/Centres";
import Offline from "./pages/Offline";
import Ledger from "./pages/Ledger";
import Print from "./pages/Print";
import Scan from "./pages/Scan";
import Trace from "./pages/Trace";
import Benchmark from "./pages/Benchmark";
import Attacks from "./pages/Attacks";
import Audit from "./pages/Audit";

const NAV = [
  ["/", "Dashboard"], ["/setter", "Setter eSign"], ["/papers", "Papers"], ["/trustees", "Trustees"], ["/centres", "Centres"],
  ["/offline", "Offline SMS"], ["/ledger", "Ledger"], ["/print", "Print"], ["/scan", "Scan"], ["/trace", "Leak tracer"],
  ["/benchmark", "Benchmark"], ["/attack", "Attack console"], ["/audit", "Audit log"],
];

function TopBar({ presenter, setPresenter }) {
  const { data: status } = usePoll(api.releaseStatus, 1000);
  const { data: chain } = usePoll(api.auditVerify, 5000);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, []);
  const secondsToT = status ? (new Date(status.T).getTime() - now) / 1000 : null;
  const released = status && secondsToT <= 0 && status.approvals >= status.threshold;
  return (
    <header className="flex flex-wrap items-center gap-4 border-b border-line bg-panel px-5 py-3">
      <div className="font-mono text-sm text-muted">{status?.exam_id || "No exam provisioned"}</div>
      {status && <div className="text-sm">T: <span className="font-mono">{fmtIST(status.T)}</span></div>}
      {status && (
        <div
          className={clsx(
            "rounded-lg px-3 py-1 font-mono text-lg font-bold tabular-nums",
            released ? "bg-ok/20 text-ok" : secondsToT < 60 ? "bg-bad/20 text-bad" : "bg-panel-2 text-text",
          )}
        >
          {released ? "RELEASED" : secondsToT > 0 ? `T − ${mmss(secondsToT)}` : `T passed · ${status.approvals}/${status.threshold}`}
        </div>
      )}
      {status && (
        <div className="text-sm">
          Approvals <span className={clsx("font-bold", status.approvals >= status.threshold ? "text-ok" : "text-warn")}>{status.approvals}/{status.threshold}</span>
        </div>
      )}
      <div className="ml-auto flex items-center gap-3">
        <span className={clsx("rounded px-2 py-1 text-xs font-bold", chain?.valid ? "bg-ok/20 text-ok" : "bg-bad/20 text-bad")}>
          {chain ? (chain.valid ? `AUDIT CHAIN OK · ${chain.entries}` : `AUDIT CHAIN BROKEN at ${chain.first_bad_seq}`) : "AUDIT …"}
        </span>
        <button className="rounded border border-line px-2 py-1 text-xs text-muted hover:text-text" onClick={() => setPresenter(!presenter)}>
          {presenter ? "Presenter on" : "Presenter off"}
        </button>
      </div>
    </header>
  );
}

export default function App() {
  const [presenter, setPresenter] = useState(false);
  const [timeServerDown, setDown] = useState(false);
  useEffect(() => onTimeServerDown(setDown), []);
  return (
    <div className={clsx("flex h-full", presenter && "presenter")}>
      <nav className="w-52 shrink-0 overflow-y-auto border-r border-line bg-panel-2 p-3">
        <div className="mb-4 px-2">
          <div className="text-lg font-black tracking-tight text-accent">GHOST PAPER</div>
          <div className="text-xs text-muted">Port 443 · VertechX 14.0</div>
        </div>
        {NAV.map(([to, label]) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) => clsx("block rounded-lg px-3 py-2 text-sm", isActive ? "bg-accent/15 text-accent" : "text-muted hover:bg-line hover:text-text")}
          >
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar presenter={presenter} setPresenter={setPresenter} />
        {timeServerDown && (
          <div className="bg-bad/20 px-5 py-2 text-sm text-bad">
            Time server not running. From backend/: venv/Scripts/python.exe -m uvicorn timeserver.main:app --port 8001
          </div>
        )}
        <main className="flex-1 overflow-y-auto p-5">
          <ErrorBoundary>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/setter" element={<Setter />} />
              <Route path="/papers" element={<Papers />} />
              <Route path="/trustees" element={<Trustees />} />
              <Route path="/centres" element={<Centres />} />
              <Route path="/offline" element={<Offline />} />
              <Route path="/ledger" element={<Ledger />} />
              <Route path="/print" element={<Print />} />
              <Route path="/scan" element={<Scan />} />
              <Route path="/trace" element={<Trace />} />
              <Route path="/benchmark" element={<Benchmark />} />
              <Route path="/attack" element={<Attacks />} />
              <Route path="/audit" element={<Audit />} />
            </Routes>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
