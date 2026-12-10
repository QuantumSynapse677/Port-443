import axios from "axios";

const TOKEN = import.meta.env.VITE_INVESTIGATOR_TOKEN || "demo-investigator";
export const api = axios.create({ baseURL: "/api", timeout: 120000 });

api.interceptors.request.use((cfg) => {
  if (cfg.url?.startsWith("/trace")) cfg.headers["X-Investigator-Token"] = TOKEN;
  return cfg;
});

const timeServerListeners = new Set();
export function onTimeServerDown(fn) {
  timeServerListeners.add(fn);
  return () => timeServerListeners.delete(fn);
}

// A blocked action (403 with blocked: true) RESOLVES, so pages render a BlockedCard instead of an error.
api.interceptors.response.use(
  (res) => {
    timeServerListeners.forEach((fn) => fn(false));
    return res;
  },
  (err) => {
    const r = err.response;
    if (r?.status === 403 && r.data?.blocked) {
      return Promise.resolve({ data: { blocked: true, code: r.data.code, reason: r.data.reason, detail: r.data.detail } });
    }
    if (r?.status === 503) timeServerListeners.forEach((fn) => fn(true));
    const detail = r?.data?.detail;
    const msg = detail ? (typeof detail === "string" ? detail : JSON.stringify(detail)) : err.message;
    return Promise.reject(new Error(r ? `${r.status}: ${msg}` : msg));
  },
);
