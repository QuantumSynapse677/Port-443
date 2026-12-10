import { useState } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip } from "react-leaflet";
import clsx from "clsx";
import * as api from "../api/endpoints";
import { Card, ErrorText, PageTitle, StatTile, mmss, usePoll } from "../components/ui";

const STATUS_COLOUR = { sealed: "#64748b", released: "#f59e0b", opened: "#22c55e" };

function LeafletMap({ centres, onTileError }) {
  return (
    <MapContainer center={[22.5, 79]} zoom={4.5} zoomSnap={0.5} style={{ height: 460, borderRadius: 12 }} scrollWheelZoom>
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" eventHandlers={{ tileerror: onTileError }} />
      {centres.map((c) => (
        <CircleMarker key={c.id} center={[c.lat, c.lon]} radius={4} pathOptions={{ color: STATUS_COLOUR[c.status], fillOpacity: 0.85, weight: 1 }}>
          <Tooltip>{c.name} · {c.status}{c.online ? "" : " · offline"}</Tooltip>
        </CircleMarker>
      ))}
      {centres.filter((c) => !c.online).map((c) => (
        <CircleMarker key={`ring-${c.id}`} center={[c.lat, c.lon]} radius={7} pathOptions={{ color: "#ffffff", weight: 1, dashArray: "2 3", fill: false }} />
      ))}
    </MapContainer>
  );
}

function SvgMap({ centres }) {
  const W = 700, H = 460;
  const x = (lon) => ((lon - 68) / 30) * W;
  const y = (lat) => ((36 - lat) / 29) * H;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full rounded-xl bg-panel-2" style={{ height: 460 }}>
      {centres.map((c) => (
        <g key={c.id}>
          <circle cx={x(c.lon)} cy={y(c.lat)} r={3.5} fill={STATUS_COLOUR[c.status]}>
            <title>{c.name} · {c.status}</title>
          </circle>
          {!c.online && <circle cx={x(c.lon)} cy={y(c.lat)} r={6.5} fill="none" stroke="#fff" strokeDasharray="2 2" strokeWidth={0.7} />}
        </g>
      ))}
    </svg>
  );
}

export default function Dashboard() {
  const { data: centres, error } = usePoll(api.dashboardCentres, 3000);
  const { data: status } = usePoll(api.releaseStatus, 2000);
  const { data: feed } = usePoll(() => api.audit(30), 2000);
  const [svg, setSvg] = useState(false);
  const [tileErrors, setTileErrors] = useState(0);
  const counts = { sealed: 0, released: 0, opened: 0 };
  (centres || []).forEach((c) => (counts[c.status] = (counts[c.status] || 0) + 1));
  const onTileError = () => setTileErrors((n) => (n + 1 >= 3 ? (setSvg(true), n + 1) : n + 1));

  return (
    <div>
      <PageTitle title="Exam operations" sub="500 centres; each holds its own sealed paper until people, place and time all agree." />
      <ErrorText error={error} />
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-7">
        <StatTile label="Sealed" value={counts.sealed} />
        <StatTile label="Released" value={counts.released} tone="warn" />
        <StatTile label="Opened" value={counts.opened} tone="ok" />
        <StatTile label="Online" value={status?.online_total} />
        <StatTile label="Offline" value={status?.offline_total} sub="dashed ring on the map" />
        <StatTile label="Approvals" value={status ? `${status.approvals}/${status.threshold}` : null} tone={status?.approvals >= 3 ? "ok" : "warn"} />
        <StatTile label="Time to T" value={status ? (status.seconds_to_T > 0 ? mmss(status.seconds_to_T) : "passed") : null} tone={status?.time_key_available ? "ok" : "default"} />
      </div>
      <div className="grid gap-4 xl:grid-cols-3">
        <Card
          className="xl:col-span-2"
          title="Centre map"
          actions={<button className="text-xs text-accent" onClick={() => setSvg(!svg)}>{svg ? "Show map tiles" : "Show plain map"}{tileErrors >= 3 && " (tiles failed)"}</button>}
        >
          {centres ? (svg ? <SvgMap centres={centres} /> : <LeafletMap centres={centres} onTileError={onTileError} />) : <div className="h-[460px]" />}
          <div className="mt-2 flex gap-4 text-xs text-muted">
            {Object.entries(STATUS_COLOUR).map(([k, v]) => <span key={k}><span style={{ color: v }}>●</span> {k}</span>)}
          </div>
        </Card>
        <Card title="Live audit feed">
          <div className="max-h-[500px] space-y-1 overflow-y-auto">
            {(feed || []).map((e) => (
              <div key={e.seq} className={clsx("rounded px-2 py-1 font-mono text-xs", e.outcome === "blocked" ? "bg-bad/15 text-bad" : "text-muted")}>
                #{e.seq} {e.actor} · {e.action}
                {e.outcome === "blocked" && e.detail?.code && <b> · {e.detail.code}</b>}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
