# GhostLock: blueprint for the "Ghost Paper" challenge

VertechX 14.0 · 24-hour build · team of 4 · written 10 Dec 2026, about an hour after the start.

---

## 0. The plan in one minute

Build **GhostLock**. Every exam centre gets its **own paper**: different questions, same difficulty. The paper stays encrypted (a "ghost") until three things agree:

- **People:** at least 3 of the 5 trustees approve.
- **Place:** the centre's own credential, unlocked by two officials.
- **Time:** the release time has been reached.

Centres that are offline at release time open their paper with a **112-byte release code** that fits in one SMS or a small QR code (the limit is 200 bytes). Every paper assignment is sealed in a tamper-evident ledger before the exam. When anything leaks, **LeakLens** names the most likely source (a centre, a single booklet, or the question setter who wrote it) and states its confidence in plain words.

Five modules, one owner each, plus a shared UI:

| Module | What it does | Owner |
|---|---|---|
| **Forge** | Builds 500 distinct, difficulty-balanced papers with at most 3 questions per setter per paper (the cap is 6) | P1 |
| **Vault** | Per-centre encryption, 3-of-5 trustee release, centre credentials, 112-byte offline code | P2 |
| **LeakLens** | Attributes altered, partial, mixed or fake leaks, with probabilities and a confidence statement | P3 |
| **Ledger** | Merkle commitments and a hash-chained audit log, so any edit after the fact is caught | P4 |
| **Consoles** | Pages for HQ, Trustee (phone), Centre (offline laptop) and Leak Lab | P4, with everyone adding their page |

### First 60 minutes (do this now)
1. Everyone reads sections 0–3 (about 10 minutes).
2. Assign P1–P4 (section 9).
3. Create a **Python 3.13** virtual environment so everyone runs the same version (see the README's setup steps).
4. Read the shared data formats in `docs/schemas.md` and agree on them before anyone writes code against them.
5. The repo skeleton is already in place: folders, shared formats, stubs that state each function's contract, contract tests and the Streamlit shell. Each owner fills in their module until their tests pass.

---

## 1. Why this problem exists (slide 1)

The challenge is modelled on India's real exam leaks. Each line of the brief matches something that actually happened:

| The brief says | What actually happened |
|---|---|
| "Insider threats" | **NEET-UG 2026** (3 May): the CBI chargesheet named **three NTA-appointed subject experts**, the people who set the questions, as the main source; 13 people were arrested.¹ **NEET-UG 2024**: the paper was stolen from a trunk in Hazaribagh; the principal and vice-principal of the centre school were charged, and 48 people were arrested.² |
| "Premature disclosure" | 2026: a "guess paper" was reportedly sold for ₹5 lakh two days before the exam and ₹30,000 the night before.³ 2024: the trunk was opened on the morning of the exam. |
| "Identical question papers make it difficult to trace the origin of a leak" | A single master paper for **~22.79 lakh candidates**. One leak forced the whole exam to be cancelled; the re-exam was on 21 June.⁴ |
| "Modified, incomplete or fabricated content can mislead investigations" | 2026: **120 of the guess paper's 410 questions** were in the exam,⁵ and **111 of 136 questions on a Latur tutor's phone** matched the NTA master set.⁶ The CBI relied on handwriting experts and academic experts' opinions.⁷ **UGC-NET 2024** was cancelled over a Telegram screenshot that the CBI later found was **doctored** (made by a school student on exam day).⁸ |
| "Unreliable connectivity" | The Radhakrishnan Committee (2024) recommended transmitting encrypted papers digitally and printing them at centres ("CPPT"). NTA kept GPS-tracked vehicles and police escorts instead,⁹ and most reforms were still not in place when the 2026 leak happened.¹⁰ |

The scale: 41 recruitment-exam leaks in 15 states over 5 years hit **1.4 crore applicants** (Indian Express, Feb 2024).¹¹ The Public Examinations (Prevention of Unfair Means) Act, 2024 allows fines of up to ₹1 crore.¹²

**Pitch line:** *"NEET 2024 leaked from a trunk. NEET 2026 leaked from the people who write the questions. Encryption alone stops the first; it can't stop the second. GhostLock stops the first, limits the second to at most 3 marks per paper, names the source in minutes, and turns 'cancel the exam for 22 lakh students' into 'drop 3 questions and rescore'."*

---

## 2. Decoding the fixed conditions (the hidden puzzles)

Each fixed condition is a design constraint in disguise. Judges will check whether you noticed.

| Condition | What it really means | Our decision |
|---|---|---|
| **500 centres; 20% offline at release** | 100 centres can't download anything at release time | Deliver encrypted papers **days ahead** (pre-positioning). At release, only a tiny key travels |
| **3,000 questions, 10 topics; 40 setters × 75** | 300 questions per topic. 40 ÷ 10 = **4 setters per topic** (state this as an assumption; the code supports any mapping) | `bank.json` records topic and setter for every question |
| **90 per paper, 9 per topic, ≤ 6 per setter** | 9 questions from 4 setters means some setter gives at least 3 (pigeonhole), so **3 is the best possible maximum** | Enforce **≤ 3 per setter**, beating the cap of 6. A fully corrupt setter touches at most **3 of 90 marks** of any paper |
| **5 trustees; ≥ 3 approvals AND valid centre credentials** | Threshold (3-of-5) plus a second, independent key that only the centre holds | Shamir 3-of-5 secret sharing combined with the centre's own key. Tolerates 2 absent or 2 corrupt trustees |
| **Offline release payload ≤ 200 bytes** | You can't send the paper (about 30–40 KB). Three ordinary signatures plus data don't fit either (Ed25519: 3 × 64 = 192 B; RSA: 256 B each) | **112-byte code**: 3 key shares (99 B) plus a 13-byte header. That is **one SMS** or a version-7 QR code |

**Numbers to put on a slide** (calculated from the conditions):
- Each question appears in about **15 papers**: 500 × 90 = 45,000 slots ÷ 3,000 questions.
- Two papers share about **2.7 questions** on average (3%), so one leaked paper barely touches any other.
- **3 leaked questions are enough to identify the centre**: the expected number of *other* papers containing the same 3 questions is about 14 × (14/499)² ≈ 0.011, so they point to one centre about 99% of the time.
- **Blast radius**: one leaking centre is about 0.2% of candidates; one corrupt setter is at most 3 of 90 marks per paper.
- **Setter-leak signature**: no paper holds more than 3 questions from one setter. So **any leak with 4 or more questions from the same setter cannot have come from a single exam paper.** It came from the setter stage. This one rule would have pointed the 2026 investigation at the subject experts immediately.

---

## 3. Architecture

```
 40 SETTERS ─items─▶ FORGE (air-gapped assembly) ─papers─▶ VAULT (one encrypted package per centre)
                        │ bank root                         │ assignment root
                        ▼                                   ▼
                    LEDGER  (Merkle commitments + hash-chained audit log, anchored externally)
                                                            │
         pre-position encrypted packages, days ahead        ▼
 500 CENTRES ◀──────────────── RELAY ◀── key shares ── TRUSTEES (5; any 3 release)
   online : HTTPS                │
   offline: 112-byte code by SMS / QR / phone call / a neighbouring centre
                                 ▼
              booklets printed or displayed, each with its own fingerprint
                                 │ leak found?
                                 ▼
                LEAKLENS (attribution + uncertainty) ─report─▶ LEDGER
```

**A useful property for the pitch:** the release code is **safe to send over any channel** (SMS, WhatsApp, a phone call, a neighbouring centre) because it opens nothing without that centre's own credential. The relay server is trusted to keep things *available*, never to keep them *secret*: it only ever holds ciphertext.

---

## 4. Module specifications

### 4.1 Forge: distinct, fair papers (P1)

**Question bank.** Use MedMCQA, multiple-choice questions from Indian medical entrance exams (Hugging Face `openlifescienceai/medmcqa`; check the licence on its dataset card). Pick 10 subjects with at least 300 questions each and take 300 per subject. Assign 4 synthetic setters per subject, 75 questions each. If the download fails, use a template-based synthetic bank as a fallback.

**Difficulty model.** Use the 2-parameter IRT model: P(correct | ability θ) = 1 / (1 + e^(−a(θ − b))). For the prototype, generate synthetic values b ~ N(0, 1) and a ~ U(0.7, 1.8). In production these come from pilot testing.

**Fairness target.** Every paper's **expected score curve** (the test characteristic curve, TCC = Σ P_i(θ)) must stay within ±0.5 marks of a target curve at θ = −1, 0 and +1. This is standard *automated parallel test assembly* (van der Linden, 2005), and naming it shows judges you know the field.

**Hard constraints per paper:** exactly 9 questions per topic, no duplicates, **at most 3 per setter**.
**Global constraints:** each question is used in at most 20 primary papers, and separately at most 20 backup papers (exposure cap). The pairwise overlap between any two primary papers is at most 10. Random assembly averages 2.7, and only about 15 of the 124,750 pairs exceed 10, so a short repair pass fixes them.

**Algorithm.** Fast and deterministic from a seed, so auditors can re-run it.
1. `seed = SHA256(bank_root ‖ public_random)`. The stretch version uses a drand beacon as `public_random`, so nobody, the admin included, can steer questions to centres.
2. For each paper and topic, the setter quota is (3,2,2,2), rotated so a different setter gets 3 each time.
3. Fill each quota from that setter's 75 questions, preferring the least-used ones and drawing from easy, medium and hard bands.
4. **Repair loop.** While the TCC deviation is above 0.5, swap a question for another from the *same setter and topic* (quotas stay intact) if the swap reduces the deviation and respects the exposure cap.
5. Generate **two variants per centre**: a primary and a backup that shares no questions with it.
6. Output `papers.json` and `metrics.json`.

**Metrics to show:** expected-score spread across 500 papers, maximum questions per setter (3), exposure histogram, pairwise-overlap histogram (X·Xᵀ on a 500 × 3000 0/1 matrix takes one numpy line) and generation time.

**Adaptive regeneration.** `exclude = {setters or questions known to be compromised}` → re-run for the affected papers (seconds) → online centres receive new packages; offline centres switch to their backup variant.

**Booklet fingerprints** (identify a leak down to the room or seat). For each booklet *k* in centre *c*, derive a **question order within each topic** and an **option order for each question** from `HMAC-SHA256(K_fp[c], k ‖ question_id)`. `K_fp[c]` is a per-centre secret stored at HQ and inside that centre's package. A leaker can't forge another booklet's pattern without the key, and LeakLens recomputes it.

**Fairness after the exam.** Score with IRT ability estimates, or equate scores per variant. Multi-shift exams like JEE Main already normalise scores across different papers. This answers the question "isn't a different paper per centre unfair?"

### 4.2 Vault: release only when people, place and time agree (P2)

**Building blocks** (Python `cryptography` and `pycryptodome`): AES-256-GCM, X25519, HKDF-SHA256, Ed25519, Argon2id, and Shamir secret sharing.

**Keys**
- **Centre credential.** The centre device generates an X25519 key pair at enrolment. The private key `sk_c` is stored encrypted under `Argon2id(PIN_superintendent ‖ PIN_observer)`, a two-person rule. In production it lives in a TPM or smart card.
- **Release secret.** `R[c,v]` is 32 random bytes per centre *c* and variant *v*, split 3-of-5 with Shamir. Each trustee app stores its 1,000 shares (500 centres × 2 variants) encrypted.
- **Package key.** `K = HKDF(R[c,v] ‖ X25519(eph_sk, pk_c), salt=exam_id, info="GL1|c|v|T")`. Opening needs **both** the trustees' shares **and** the centre's private key.

**Package (`.glk` file)** = header + AES-GCM ciphertext. The header holds `exam_id, centre, variant, not_before, eph_pk, nonce, merkle_proof, authority_sig`, and is bound to the ciphertext as additional authenticated data. Centres check the authority signature (Ed25519) and the Merkle proof when the package arrives, days before the exam.

**Dealer note (say it before judges ask).** The packaging station generates each `R`, splits it, and **erases it**. That's a declared trust assumption (section 5). The upgrade below removes it.

**Release protocol**
1. Release window opens at **T − 10 min**. Trustee apps refuse earlier, and the ledger records the attempt.
2. Each trustee enters a PIN and approves "exam E, slot S, all centres except {…}, variant 0 except {…}". The app sends its shares to the relay along with a signed approval record, which goes into the ledger.
3. Once 3 trustees have approved, **online centres** pull the shares and combine them locally. **Offline centres** get the 112-byte code.
4. The centre app takes two PINs to unlock `sk_c`, then reads the code (QR via webcam, or paste). It checks exam, centre, variant and time, combines the 3 shares into `R`, derives `K`, and decrypts. **The AES-GCM tag rejects any wrong or fake code.** It records the event in its local hash chain and prints or displays the fingerprinted booklets.

**Offline release code: 112 bytes (the limit is 200)**

| Bytes | Field |
|---|---|
| 1 | version and mode |
| 4 | exam and slot ID |
| 2 | centre ID |
| 1 | variant (0 = primary, 1 = backup) |
| 4 | not-before time (minutes since 2026-01-01) |
| 1 | trustee bitmap (e.g. trustees 1, 3, 4) |
| 99 | 3 × (1-byte trustee index + 32-byte share) |
| **112** | Base64 = **152 characters = one SMS** (GSM-7 allows 160) · QR version 7 at medium error correction |

With the drand time-lock upgrade, add the 48-byte beacon: 160 bytes, still under 200.

**Accountability without signatures.** Only trustee *j* ever held share *j*. If decryption works with shares {1, 3, 4}, then trustees 1, 3 and 4 released, or their shares were stolen. Either way it's recorded.

**Hot swap.** If a centre or setter is flagged before T, the trustees release **variant 1** instead. The code changes by one byte; nothing new has to reach the centre.

**What each attack gets the attacker**

| Attack | Result |
|---|---|
| Steal a package before T (the 2024 trunk) | Ciphertext only |
| Bribe 2 trustees | Nothing (3 needed) |
| Centre principal before T, with device and PINs | Nothing (no shares yet) |
| Hack the relay or server | Nothing (no centre key) |
| Intercept a code | Opens only that centre's paper, and only with that centre's credential |
| Send a fake code | Decryption fails |

**Stretch upgrades (only once the basics work)**
- **Threshold IBE, removing the dealer.** Use Boneh–Franklin identity-based encryption over BLS12-381, the same construction drand's `tlock` uses. Encrypt to the identity `"exam|slot|centre|variant"` with the trustees' *public* group key. Each trustee signs that identity with its key share, and 3 partial signatures combine (Lagrange interpolation) into a 48-byte BLS signature, **which is itself the decryption key**. Nobody ever holds a centre's release secret before T, and each partial signature can be checked against its trustee. Three partials (3 × 49 bytes) plus the 13-byte header is 160 bytes, so it still fits. Libraries: Go `drand/kyber` (`share`, `sign/tbls`, `encrypt/ibe`), or TypeScript `@noble/curves` with tlock-js's `ibe.ts` as a reference.
- **drand time-lock, so even all 5 trustees can't open early.** Also encrypt to drand round(T) using the public quicknet beacon from the League of Entropy. The 48-byte beacon appears only at T and rides in the release code. Libraries: Go `drand/tlock`, `tlock-js`.

### 4.3 Ledger: catch any edit after the fact (P4)

- **Merkle trees** in RFC 6962 style: leaf = H(0x00‖data), node = H(0x01‖left‖right).
- **Bank commitment.** Leaf = H(question_id ‖ salt ‖ canonical JSON). Salts stay secret so nobody can brute-force question text from the hashes. Publish `bank_root` before generation.
- **Assignment commitment.** Leaf = H(exam ‖ centre ‖ variant ‖ H(paper) ‖ H(K_fp)). Publish `assignment_root` before T. Every package carries its own inclusion proof, so the package hash can't be inside the leaf; each package is logged as a `package` ledger entry instead.
- **Audit log** (append-only JSON lines). Each entry has `{seq, ts, actor, type, data_hash, prev_hash, sig}`. Events covered: commit, package, pre-position acknowledgement, approval, release, decrypt, print, leak report. Offline centres keep a local chain and sync it later; HQ checks it has no gaps.
- **Anchoring.** Write a signed checkpoint (size, root, time) after commit and after release. Copy it to all 5 trustees and, as a stretch, stamp it with OpenTimestamps (free, anchored to Bitcoin) or an RFC 3161 timestamp service.
- **Verifier page.** Recompute the roots, check a claim like "centre 237 had variant 0" against its proof, and show exactly which entry changed.
- **Demo:** edit `papers.json` → the verifier flags *"leaf 237 differs from the commitment anchored at 09:00."*

### 4.4 LeakLens: evidence-based attribution with uncertainty (P3)

This is the module judges will remember. It answers the brief's hardest line: *"investigate altered, partial or mixed-source leaks and communicate uncertainty."*

**Pipeline**
1. **Intake.** Hash the artifact (SHA-256) and record source, received time and claimed time in the ledger (chain of custody).
2. **Split.** Break it into questions: regex on numbering (`Q12.`, `12)`) and option markers (`(a)`, `A)`).
3. **Match each leaked question to the bank.** Score with character 3–5-gram TF-IDF cosine (survives typos and OCR noise) plus rapidfuzz `token_set_ratio` (survives reordering). Sentence embeddings for paraphrases are a stretch. Turn scores into match probabilities `q[j][i]` using logistic calibration fitted on simulator data. Mark questions below a threshold as **unmatched** (fabricated, or outside the bank).
4. **Recover option order.** Fuzzy-match each leaked option to the canonical options to get a permutation, or "altered/missing".

**Hypotheses** (vectorised with numpy; all 500 centres take milliseconds)
- Centre *c* after release; refine to booklet *k* when option or question order survives.
- Setter *s* before assembly (pool = that setter's 75 questions).
- Bank-wide central insider (questions spread across many setters).
- Two-source mixture (pairs among the top 20 single hypotheses).
- Fabricated or unrelated.

**Likelihood** (φ = fraction of filler or fabricated questions; average over φ ∈ {0.05, 0.2, 0.5, 0.8} so guess papers padded with filler are handled):
`P(question j | centre c) = (1−φ) · Σ_{i ∈ paper_c} q[j][i] / 90  +  φ · u_j`
The setter version uses the setter's 75 questions; booklet refinement multiplies by `P(option order | booklet k)`. Posterior = prior × Π likelihoods, normalised with log-sum-exp.

**Which stage leaked (the "stage table")**

| Leak pattern | Verdict |
|---|---|
| Questions all fit one paper, and the option order matches a booklet | That centre, that booklet, after release |
| Questions fit one paper, option order shuffled | That centre after release (leaker retyped or shuffled) |
| **4+ questions from one setter**, or questions spread across papers | **Setter stage, before assembly** (the NEET 2026 pattern) |
| Many setters, no single paper | Bank or assembly (central insider) |
| Explained only by the union of 2 papers | Two sources (collusion or mixing) |
| Mostly unmatched | Fabricated, or a genuine guess paper |

**Timing alibi (cryptographic).** Centre *c*'s paper could not exist in plain text before its release time (the ledger records when 3 shares were released). If a leak was seen *before* that time, the centre hypothesis is impossible: the leak came from an earlier stage, or **its timestamp is doctored** (the UGC-NET 2024 case).

**"Leak or lucky guess?"** For the best centre, with overlap *k* out of *m* questions that matched the bank, compute the hypergeometric p-value P(X ≥ k), X ~ Hypergeom(3000, 90, m), with a Bonferroni correction for 500 centres. This separates a real leak from a coaching guess paper that matches a few questions by chance.

**How to communicate uncertainty** (the brief asks for this explicitly):
- Show the posterior for the top 5 hypotheses, plus "other".
- Use a verbal scale (adapted from intelligence analytic standards, ICD 203): almost certain (≥ 95%), very likely (80–95%), likely (55–80%), roughly even (45–55%), unlikely (20–45%), very unlikely (5–20%), almost no chance (< 5%).
- Give a per-question evidence table: matched question, match confidence, and how much it shifts the odds (log-likelihood ratio).
- Run a **fragility check**: which single question, if removed, would flip the verdict? Also run sensitivity to φ.
- Say **what evidence would settle it**, e.g. "an original photo would separate booklet 12 from booklet 37."
- Show **calibration**: on 1,000 simulated leaks, "when we say 90%, we're right about 90% of the time" (reliability diagram and Brier score).

**Recommended response**, printed in the report:
- Centre stage: re-test that centre only.
- Setter stage: **drop that setter's ≤ 3 questions from every paper and rescore**. That's no cancellation; even 3 corrupt setters (as in 2026) cost at most 9 of 90 questions.
- Fabricated: publish the evidence (not from our bank, or timing impossible) to avoid a needless cancellation.

**Simulator** (`leaklens/simulate.py`). Build leaks from a centre, booklet, setter, mixture, fabrication, or a guess paper padded with filler from non-bank questions. Apply typos, dropped words, synonym swaps, option shuffles and number changes. Measure top-1 accuracy against the number of leaked questions, calibration, and false accusations at ≥ 90% confidence. Those charts go on a slide.

### 4.5 Consoles (Streamlit pages; P4 owns the shell, each module owner builds their own page)
- **HQ:** bank stats → generate (fairness charts) → commit (roots) → package → pre-positioning map (500 tiles: synced or offline) → release status (0/3 → 3/3) → offline code (QR plus a byte breakdown) → ledger and verifier.
- **Trustee** (opened on phones over a hotspot): PIN → request details → Approve or Deny.
- **Centre** (second laptop, **Wi-Fi off**): two-PIN unlock → "package present, hash verified" → scan or paste code → decrypt → booklet preview with fingerprint → export a PDF.
- **Leak Lab:** paste text or upload → posterior bars, stage verdict, timing check, evidence table, recommendations → simulator charts.

---

## 5. Declared trust assumptions (make this a slide; the brief says "under declared trust assumptions")

| # | Assumption | If it breaks | Mitigation or upgrade |
|---|---|---|---|
| A1 | At most 2 of 5 trustees are corrupt before T | 3 colluding trustees + 1 centre official could open **that one centre's** paper early | Different organisations as trustees, signed approvals; drand time-lock means even all 5 can't |
| A2 | Centre private key protected (two PINs + device) | That centre's paper is exposed **only after** release | TPM or smart card; revoke the centre and release a backup to a substitute device |
| A3 | The packaging station is trusted while packaging (air-gapped, two-person rule, erases secrets) | Full compromise before T | Threshold IBE (no dealer) plus assembly in a trusted execution environment |
| A4 | Setters can be corrupt individually | Their leak is ≤ 3 marks per paper and identified by its pool signature | Drop the items and rescore; stricter vetting (NTA's own 2026 fix) |
| A5 | The relay and servers are trusted for availability only | Delay, never disclosure | SMS, QR and neighbouring-centre fallbacks |
| A6 | Trustee apps use a trusted clock | An early approval attempt | Refused and recorded; drand rounds give a public clock |

---

## 6. Requirement traceability (judges score against their slides; show this table)

| Slide requirement | GhostLock feature | How the demo proves it |
|---|---|---|
| Distinct, difficulty-balanced papers | Forge: TCC within ±0.5 marks | Fairness chart across 500 papers |
| Controlled setter exposure (≤ 6) | ≤ 3 per setter per paper | Metric shows max = 3 |
| Time-bound access + multi-authority release | 3-of-5 shares + release window | 2 approvals: still locked; 3rd: opens |
| Centre-specific access + collective authorisation | Centre key + trustee shares | A centre-237 code fails on centre 238 |
| Secure retrieval with restricted network | Pre-positioning + 112-byte code | Laptop in airplane mode opens via QR |
| Verifiable integrity of assignments / detect retrospective manipulation | Merkle commitments + anchored checkpoints | Edit the database → verifier flags it |
| Investigate altered, partial, mixed leaks + communicate uncertainty | LeakLens posterior, stage table, timing alibi, calibration | Three live leak cases (section 11) |
| Continuity despite connectivity failures | Offline decrypt, local log, later sync, backup variant | Centre works with Wi-Fi off |

---

## 7. Threat → defence (one slide)

| Threat (real case) | Defence |
|---|---|
| Paper stolen from a strongroom (NEET 2024) | No plain text exists before T; package useless without 3 trustees + centre key |
| Subject experts leak questions (NEET 2026) | ≤ 3 per setter per paper; pool signature identifies the setter; drop and rescore |
| Guess paper mixing real and filler questions (NEET 2026) | Filler-tolerant likelihood + hypergeometric test + stage table |
| Doctored "leak" screenshot (UGC-NET 2024) | Timing alibi + bank and assignment match → "fabricated" verdict with evidence |
| Records edited to frame someone or cover up | Merkle commitments + anchored, signed checkpoints |
| Network down at release (20% of centres) | Pre-positioned packages + 112-byte code over any channel |
| Compromise found before T | Release the backup variant (one-byte change) or regenerate in seconds |

---

## 8. Tech stack, repo, shared schemas

### 8.1 Stack
Python 3.13 · numpy, pandas, scikit-learn, rapidfuzz · cryptography, pycryptodome, argon2-cffi · streamlit, plotly · qrcode[pil], opencv-python (QR scanning) · fpdf2 (booklet PDFs) · datasets (MedMCQA). Optional: sentence-transformers, pytesseract, opentimestamps-client.

### 8.2 Repo layout
```
common/    config.py (fixed conditions, design numbers)  schemas.py (shared data shapes)
forge/     bank.py  assemble.py  metrics.py  fingerprint.py
vault/     shamir.py  keys.py  package.py  payload.py  release.py  centre.py
ledger/    merkle.py  log.py  commit.py  verify.py  anchor.py
leaklens/  extract.py  match.py  attribute.py  simulate.py  report.py
app/       Home.py  pages/{1_HQ,2_Trustee,3_Centre,4_Leak_Lab,5_Verify}.py
tests/     test_forge.py  test_vault.py  test_ledger.py  test_leaklens.py
docs/      BLUEPRINT.md  schemas.md
data/      generated and git-ignored: bank.json  papers.json  metrics.json  packages/  keys/  ledger.jsonl
samples/   demo leak texts
README.md  (setup, how to run, team, tools declared including AI)
```

### 8.3 Shared schemas (agree on these in hour 1)
```json
// data/bank.json: one entry per question
{"id": "Q0001", "topic": 0, "setter": 0, "b": -0.42, "a": 1.10,
 "stem": "...", "options": ["...", "...", "...", "..."], "answer": 2}

// data/papers.json (k_fp = the centre's secret booklet-fingerprint key)
{"exam_id": "GP26S1", "seed": "…", "centres": [
  {"centre": 1, "k_fp": "…64 hex…", "variants": [{"v": 0, "items": ["Q0012", "... 90 ids"]},
                                                 {"v": 1, "items": ["... 90 ids, none shared with v0"]}]}]}

// ledger entry (one JSON line)
{"seq": 41, "ts": "2026-12-10T13:30:02+05:30", "actor": "trustee-3", "type": "approve",
 "data_hash": "…", "prev_hash": "…", "sig": "…"}

// leak report
{"artifact_sha256": "…", "matched": 12, "unmatched": 2,
 "hypotheses": [{"kind": "booklet", "id": 237, "booklet": 41, "p": 0.94}, "…"],
 "stage": "centre-after-release", "verbal": "very likely", "timing": "consistent",
 "fragile_on": ["Q0877"], "recommend": "re-test centre 237"}
```

### 8.4 Golden-path commands (get this working end to end by hour 9)
```
python -m forge.bank      --source medmcqa                 # data/bank.json
python -m forge.assemble  --centres 500 --variants 2       # data/papers.json + metrics.json
python -m ledger.commit                                    # leaves.json + checkpoint.json
python -m vault.package                                    # data/packages/<centre>-<variant>.glk
python -m vault.release   --trustees 1,3,4 --centre 237 --offline   # prints the 112-byte code
python -m vault.centre    --package data/packages/237-0.glk --code <base64>
python -m leaklens.attribute --leak samples/telegram_leak.txt
python -m leaklens.simulate  --n 1000
python -m ledger.verify                                    # OK, or which centre-variant changed
```

### 8.5 Self-checks (assert-based; each owner writes their own)
- Shamir: any 3 of 5 shares rebuild the secret; any 2 fail to decrypt.
- Payload: `len(code) <= 200`, and a round trip through the parser returns the same fields.
- Forge: 9 per topic, ≤ 3 per setter, no duplicates, primary and backup share no questions, exposure ≤ 20 per variant set, TCC within tolerance.
- Merkle: inclusion proofs verify; changing one leaf changes the root.
- LeakLens: on unaltered 5-question leaks the simulator gets ≥ 95% top-1; the true source is never given < 5%.

---

## 9. Team split and timeline (starting now)

| Person | Owns | First deliverable (by about 15:00) |
|---|---|---|
| **P1** | Forge + data + booklet fingerprints | `bank.json` + `papers.json` meeting the constraints + `metrics.json` |
| **P2** | Vault (crypto, relay, centre flow) | Package and unpack one centre with 3 of 5 shares + a 112-byte code round trip |
| **P3** | LeakLens + simulator | Match pasted text to the bank and rank the 500 centres |
| **P4** (lead) | Ledger + Streamlit shell + integration + slides | Merkle commit and verify passing their tests, the HQ page wired to the golden path, demo script |

| Time | Milestone |
|---|---|
| 11:00–12:00 | Read blueprint, assign roles, set up the environment, agree on `docs/schemas.md` (the repo skeleton is ready) |
| 12:00–16:00 | Core modules with self-checks (each person alone, using mock files from the others) |
| 16:00–19:00 | **Golden path runs end to end from the command line** (most important milestone) |
| 19:00–23:00 | UI pages; LeakLens stage table, timing alibi and mixtures; backup-variant swap |
| 23:00–03:00 | Simulator and calibration charts; trustee approvals on phones; QR scan; booklet PDFs; polish |
| 03:00–05:00 | **Feature freeze.** README (setup, architecture, declared tools including AI). **Record a backup demo video** |
| 05:00–08:30 | Slides + rehearsal; each person presents and defends their own module |
| 08:30–10:00 | Buffer; final push to GitHub; submit |

Commit often, and each person from their own account: the rules say everyone must explain their contribution, and git history proves it.

---

## 10. Scope (MoSCoW)

- **Must:** Forge constraints and metrics · Vault encrypt + 3-of-5 + centre key + 112-byte offline code · Ledger commit and verify · LeakLens matching + centre and setter attribution + posterior + timing alibi · the demo-path UI.
- **Should:** booklet fingerprints · mixture detection · simulator and calibration chart · backup-variant swap · phones as trustees.
- **Could:** threshold IBE · drand time-lock · OpenTimestamps · OCR of photos · embeddings · real SMS.
- **Won't (say so in the limits slide):** TPM integration, candidate-to-centre allocation, a full CBT client.

---

## 11. Demo script (about 6 minutes)

1. **Hook (30 s).** The NEET 2026 numbers: cancelled for 22.79 lakh, three subject experts, 120 of 410, and investigators relying on handwriting experts. "We built the system that makes this traceable in minutes and containable without cancelling."
2. **Forge (45 s).** Generate 500 papers in seconds. Show expected scores all within ±0.5 marks, max 3 per setter, overlap histogram.
3. **Commit (15 s).** Roots published; checkpoint signed.
4. **Release (90 s).** **Invite two judges to approve as trustees** from a phone (a QR link opens the trustee page), with a teammate as the third. Two approvals: still locked. Third: opens. An online centre decrypts; then the **offline laptop in airplane mode scans the 112-byte QR** and opens. Show the byte breakdown "112 / 200".
5. **Tamper (30 s).** Edit an assignment; the verifier shows red with the exact entry.
6. **LeakLens (2 min).**
   (a) A retyped Telegram leak, 12 questions with 2 fakes: *"Centre 237, booklet 41: very likely (94%)."*
   (b) A guess paper of 60 questions with 14 genuine: *"Setter stage: 5 questions from setter P-17. A single paper can't hold that many. Almost certain."*
   (c) A screenshot "from 09:00": *"This content didn't exist before the 13:30 release. Timestamp fabricated."*
   Then the calibration chart.
7. **Close (30 s).** "Drop 3 questions and rescore instead of cancelling for 22 lakh students." Show the trust-assumptions slide and the limits.

---

## 12. Judge Q&A (rehearse these)

- **"Isn't a different paper per centre unfair?"** Same topic blueprint, expected-score curves matched within ±0.5 marks, and IRT scoring or equating afterwards. JEE Main already compares candidates across different papers.
- **"Why not just computer-based testing?"** CBT also leaks through insiders (2026 came from setters), and 20% of centres are offline. GhostLock works with CBT and with the committee's encrypt-and-print model.
- **"What if 3 trustees collude?"** That's declared assumption A1. The damage is limited to one centre, approvals are signed and logged, and the drand upgrade means even all 5 can't open early.
- **"Who knows the release secrets?"** In the prototype, the packaging station, which erases them. The production design uses threshold IBE, so nobody ever holds them (the drand/tlock construction).
- **"How does an offline centre know the code is real?"** A wrong code can't produce a valid AES-GCM tag. And a real code is useless anywhere else.
- **"Why not send the paper in the 200 bytes?"** 90 questions are about 30–40 KB. We send 99 bytes of key shares.
- **"Can a leaker beat the fingerprints by retyping and shuffling?"** Which questions appear survives retyping. Option order survives retyping. A full paraphrase plus shuffle drops the verdict to centre level, and the report says so.
- **"Can someone frame another centre?"** They'd need that centre's paper and its fingerprint key. Inconsistent evidence lowers confidence, and the timing alibi helps.
- **"Is a guess paper a leak or a good guess?"** The hypergeometric test against chance, plus the setter-concentration rule.
- **"Scale?"** Packaging 500 centres takes seconds; attribution is matrix maths in milliseconds.

---

## 13. Risks and fallbacks

| Risk | Fallback |
|---|---|
| Library won't install on Python 3.15 | Use 3.13 (it's already on the laptop) |
| Dataset download blocked | Template-based synthetic bank (P1 writes it as plan B in hour 1) |
| Phones can't reach the laptop over venue Wi-Fi | Phone hotspot; or show 3 trustee tabs on one screen |
| QR scanning is flaky | Paste the Base64 code |
| Threshold IBE takes too long | Ship Shamir (already meets every requirement); present IBE as the production design |
| Live demo crashes | The 04:00 backup video |

---

## Sources
1. CBI chargesheet: three NTA subject experts as primary source (LatestLaws): https://www.latestlaws.com/latest-news/neet-ug-2026-paper-leak-three-nta-subject-experts-identified-as-primary-source-of-leak-says-cbi-chargesheet-240272 · 13 charged, no government official involved (Hindustan Times): https://www.hindustantimes.com/india-news/cbi-files-charge-sheet-against-13-in-neet-paper-leak-case-no-govt-role-handwritten-notes-searches-at-92-locations-101785267066703.html
2. NEET 2024: paper stolen from a trunk in Hazaribagh (PTI via ThePrint): https://www.facebook.com/PressTrustofIndia/posts/the-cbi-on-thursday-said-that-it-did-not-come-across-any-evidence-to-establish-t/1314871127511180/ · principal and vice-principal charged (Times of India): https://timesofindia.indiatimes.com/city/patna/neet-ug-paper-leak-cbi-files-2nd-chargesheet/articleshow/113534000.cms · 48 arrested (The Hindu): https://www.thehindu.com/news/national/cbi-files-second-chargesheet-in-neet-ug-2024-paper-leak-case-against-six-accused/article68663363.ece
3. Guess paper prices (DNA India post): https://www.facebook.com/dnaindia/posts/neet-ug-2026-paper-leak-row-guess-paper-with-100-strikingly-similar-questions-tr/1453036280199645/
4. 22.79 lakh students (Asianet Newsable): https://newsable.asianetnews.com/india/neetug-2026-cancelled-paper-leak-sparks-protests-across-india-articleshow-yecx3z8 · re-exam 21 June (CNBC TV18): https://www.cnbctv18.com/education/cbi-arrests-another-nta-expert-linked-to-neet-ug-2026-physics-paper-leak-11-held-so-far-ws-l-19911916.htm
5. 120 of 410 guess-paper questions in the exam (Tribune): https://www.tribuneindia.com/news/india/neet-ug-scrapped-over-paper-leak-cbi-steps-in-amid-nationwide-uproar/
6. 111 of 136 questions matched the master set (Indian Express): https://indianexpress.com/article/cities/delhi/neet-ug-2026-paper-leak-111-of-136-questions-on-latur-tutors-phone-matched-nta-master-set-cbi-tells-delhi-court-10788377/
7. Forensic, handwriting and academic-expert opinions in the chargesheet (ETV Bharat): https://www.etvbharat.com/en/bharat/cbi-files-charge-sheet-in-neet-ug-2026-paper-leak-case-enn26072808723
8. UGC-NET 2024 doctored screenshot (The Hindu): https://www.thehindu.com/news/national/cbi-likely-to-file-charge-sheet-against-youth-who-circulated-doctored-screenshot-of-ugc-net-paper/article68392225.ece · cancellation (PIB): https://www.pib.gov.in/PressReleasePage.aspx?PRID=2026809&reg=48&lang=2
9. Radhakrishnan Committee and CPPT (Drishti IAS): https://www.drishtiias.com/daily-updates/daily-news-analysis/neet-ug-2026-paper-leak-crisis-in-indias-examination-systemd
10. Reforms not implemented (Economic Times): https://m.economictimes.com/news/india/neet-ug-2026-paper-leak-shocker-most-key-reforms-suggested-by-radhakrishnan-panel-to-fix-nta-still-not-implemented/articleshow/131048388.cms · NTA's post-leak overhaul (ThePrint, Nov 2026): https://theprint.in/india/education/double-the-strength-subject-specific-question-vaults-nta-is-reinventing-itself-after-neet-paper-leak/3108469/
11. 41 leaks, 1.4 crore applicants (Indian Express): https://indianexpress.com/article/express-exclusive/the-big-all-india-exam-leak-over-5-years-1-4-crore-job-seekers-in-15-states-bore-the-brunt-9145910/
12. Public Examinations Act 2024 (PIB): https://www.pib.gov.in/PressReleasePage.aspx?PRID=2292218&reg=1&lang=1
- Background methods: automated parallel test assembly (van der Linden, *Linear Models for Optimal Test Design*, 2005); Boneh–Franklin IBE (CRYPTO 2001); drand timelock encryption (`drand/tlock`); Certificate-Transparency-style Merkle logs (RFC 6962); estimative language (US ICD 203).
