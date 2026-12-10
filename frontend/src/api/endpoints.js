import { api } from "./client";

const get = (url, params) => api.get(url, { params }).then((r) => r.data);
const post = (url, body) => api.post(url, body ?? {}).then((r) => r.data);

// core
export const health = () => get("/health");
export const audit = (limit = 50) => get("/audit", { limit });
export const auditVerify = () => get("/audit/verify");
// bank and eSign
export const bankStats = () => get("/bank/stats");
export const bankSetters = () => get("/bank/setters");
export const bankQuestions = (params) => get("/bank/questions", params);
export const esignHash = (question) => post("/esign/hash", { question });
export const esignOtp = (setter_id) => post("/esign/otp", { setter_id });
export const esignSign = (txn_id, otp, doc_hash) => post("/esign/sign", { txn_id, otp, doc_hash });
export const submitQuestion = (body) => post("/questions/submit", body);
export const verifyQuestion = (qid) => get(`/questions/${qid}/verify`);
// papers
export const generatePapers = () => post("/papers/generate", {});
export const papersReport = () => get("/papers/report");
export const papersFairness = () => get("/papers/fairness");
// vault and release
export const provision = (minutes_from_now) => post("/vault/provision", { minutes_from_now });
export const releaseStatus = () => get("/release/status");
export const trustees = () => get("/trustees");
export const approve = (j) => post(`/trustees/${j}/approve`);
export const releaseAndOpen = (c) => post(`/centres/${c}/release-and-open`);
export const dashboardCentres = () => get("/dashboard/centres");
export const manifest = (c) => get(`/vault/manifest/${c}`);
// offline and ledger
export const dispatchSms = () => post("/offline/dispatch", {});
export const inbox = (c) => get(`/offline/inbox/${c}`);
export const describeSms = (id) => get(`/offline/describe/${id}`);
export const openSms = (c, message_id) => post(`/offline/${c}/open-sms`, { message_id });
export const smsQrUrl = (id) => `/api/offline/qr/${id}.png`;
export const ledgerCommit = () => post("/ledger/commit");
export const ledger = () => get("/ledger");
export const ledgerProof = (c) => get(`/ledger/proof/${c}`);
export const ledgerVerify = (proof) => post("/ledger/verify", proof);
export const ledgerVerifyAll = () => get("/ledger/verify-all");
// print and scan
export const printVerify = (c) => get(`/print/${c}/verify`);
export const makeCopies = (c, seats) => post(`/print/${c}/copies`, { seats });
export const listCopies = (c) => get(`/print/${c}/copies`);
export const pdfUrl = (copyId) => `/api/print/copy/${copyId}.pdf`;
export const pageQrUrl = (copyId, page) => `/api/print/copy/${copyId}/qr/${page}.png`;
export const signReceipt = (printer_id, copy_ids) => post("/print/receipt", { printer_id, copy_ids });
export const verifyReceipt = (id) => get(`/print/receipt/${id}/verify`);
export const scanVerify = (qr, scanned_at_seat) => post("/scan/verify", { qr, scanned_at_seat: scanned_at_seat || null });
// leak tracer
export const traceText = (text) => post("/trace/text", { text });
export const traceImage = (file) => {
  const form = new FormData();
  form.append("file", file);
  return api.post("/trace/image", form).then((r) => r.data);
};
export const traceSample = (kind, seed) => post("/trace/sample", { kind, seed });
// benchmark
export const benchmarkRun = (n, seed) => post("/benchmark/run", { n, seed });
export const benchmarkStatus = () => get("/benchmark/status");
export const benchmarkResults = () => get("/benchmark/results");
// attacks
export const attacks = () => get("/attacks");
export const attackPreconditions = () => get("/attacks/preconditions");
export const runAttack = (id) => post(`/attacks/${id}/run`);
