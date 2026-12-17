# Chitranji — Texas academic planner

The app reads the versioned public records in `../Database/Texas`. It does not use private student records, invent missing catalogs, or expose an upstream fetch/proxy endpoint. The other state folders are intentional placeholders.

## Run locally

Requirements: Python 3.10+ and Node.js 22.13+; install locked dependencies without lifecycle scripts; no secrets.

```sh
npm --prefix App ci --ignore-scripts --omit=optional
python3 App/build.py
npm --prefix App test
npm --prefix App run dev
```

Open http://127.0.0.1:8787. Build output is a single Worker-compatible JavaScript module in `App/dist/server/index.js`; regenerate it rather than committing the compiled database twice.

## Data trust and coverage

The first release is based on the reviewed snapshot dated 2026-12-16. 474 institutions/campuses, 11,652 raw state inventory rows, 15,922 historical federal completion records, 348 minimum-credit records, 3 catalog plans (including credit-only plans), and 11 schools with non-historical grading scales. Counts are coverage, not a guarantee of completeness, current enrollment, or course-level verification. Federal completion periods differ from catalog periods. The latest official catalogs and deadline-specific policies must still be checked.

Release gates: verify relational schema, primary/foreign keys and integrity; require approved/reviewed source observations and allowlisted official HTTPS origins; recompute retained source fingerprints; require Texas partition and exact federal reporting IDs; validate grade points against the applicable scale; match evidence only within the same institution, CIP and conservative broad award level; exclude unresolved or malformed inventory listings. A state listing, historical federal completion, minimum credit report, and exact institution catalog plan are distinct kinds of evidence. An overlap is not proof that two credentials are equivalent or that the program is currently available. Sources have observed dates; historical grading scales are not offered as current calculators.

## Private academic PDF import

Students can select a text-based transcript or degree audit PDF in their browser. A pinned Mozilla PDF.js release is served from the same origin as the application, not a CDN. File contents, extracted fields and student-entered corrections are kept in browser memory; there is no upload endpoint, telemetry, storage or external AI service. The PDF is not rendered and active document features are not executed. The import has size, page, text and processing-time bounds and a clear/cancel action.

The first conservative parser recognizes course-like lines, term labels and explicitly labeled cumulative GPA, GPA hours and applied degree credits. Repeated course attempts remain separate. Ambiguous rows and conflicting totals are withheld rather than guessed. All candidates must be reviewed against the original PDF; student confirmation is required before moving prior GPA/hours into the GPA planner or confirmed applicable credits into an explicitly selected catalog plan. Changing plans resets applied credits rather than silently carrying them into a different program. Course rows are not automatically counted toward the degree. Some institutional layouts, image scans, rotated or complex multi-column text, encrypted PDFs, table-only totals and OCR are not supported. Add school-specific adapters and test with redacted, consented documents before expanding automatic extraction. Never commit real student transcripts or extracted personal data.

PDF.js is locked through `package-lock.json`; use `npm ci --ignore-scripts --omit=optional` and check dependency advisories before each release. PDF.js assets are included in the generated Worker rather than checked into Git. Hosting bundle limits and real-browser privacy and parsing behavior must be tested before production.

## Read-only API

All routes are same-origin. GET/HEAD only. Search results use bounded offset/limit pagination.

| Endpoint | Purpose |
|---|---|
| `/api/v1/status` | Release date, coverage, gate results |
| `/api/v1/states` | Populated state(s) |
| `/api/v1/sources` | Provenance and observation dates |
| `/api/v1/schools?q=Arlington&limit=30` | School search |
| `/api/v1/schools/{id}` | Identity, coverage and available plans |
| `/api/v1/schools/{id}/programs?evidence=historic` | Listed programs and supporting historical records |
| `/api/v1/schools/{id}/grading` | Available grading scales, caveats and policies |
| `/api/v1/schools/{id}/minimum-credits` | State-reported minimum hours |
| `/api/v1/plans/{id}` | Catalog-specific requirement groups |

## Review an official update

Use the [IPEDS complete files page](https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx) to confirm the release and data dictionary. The sync script is a **staging** utility, not an automatic publication job:

```sh
python3 App/sync_official.py --year 2025
```

It fetches the selected directory and completions ZIP exports directly from NCES (verified TLS, fixed official host/path, restricted redirects, size/format/schema bounds, duplicate reporting key and coverage checks). It stages source hashes, retrieval dates, changed/new/missing identities and Texas rows in ignored `App/.cache/review`. Local `--hd-file` and `--completions-file` inputs are explicitly unverified. Confirm official release and dictionary, cross-check Texas Higher Education Coordinating Board data, compare institutional policies and catalogs, investigate conflicts, update the canonical JSON with provenance, then rebuild and rerun tests. Do not publish identity conflicts or unreviewed changes. NCES release publication is periodic, not a live school catalog. Live download and THECB/campus catalog adapters are not yet verified/configured; do not claim a successful refresh until a download and independent review actually succeeds.

## Security boundary

No login, student-data server, analytics, cookies, grade persistence, API keys, or external browser connections are implemented here. GPA and credits entered in the planner are calculated in browser memory. Closing/reloading loses entries. The Worker offers only public academic records with explicit route/method/input validation, strict browser content policy, limited result sizes, no unrestricted proxy, no cross-origin allowance and generic errors.

Before introducing accounts, saved transcripts, payments or public production traffic: require independent threat modeling and security testing; hosting-level WAF/DDoS and rate limits; strong authentication with MFA for admins; server-side authorization and least privilege; encryption and retention/deletion policies; secrets manager; protected Git branches and mandatory review/testing; monitoring and incident response. GitHub is public: **never put student records, credentials or private operational logs here.** The app is a planning aid, not an official degree audit.
