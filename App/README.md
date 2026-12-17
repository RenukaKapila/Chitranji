# Chitranji — Texas academic planner

The app reads the versioned public records in `../Database/Texas`. It does not use private student records, invent missing catalogs, or expose an upstream fetch/proxy endpoint. The other state folders are intentional placeholders.

## Run locally

Requirements: Python 3.10+ and Node.js 22.13+; install locked dependencies without lifecycle scripts; no secrets.

```sh
npm --prefix App ci --ignore-scripts --omit=optional
python3 App/build.py
npm --prefix App test
# Optional browser checks (synthetic PDFs):
cd App && npx playwright install chromium && npm run test:browser && cd ..
npm --prefix App run dev
```

Open http://127.0.0.1:8787. Build output is a single Worker-compatible JavaScript module in `App/dist/server/index.js`; regenerate it rather than committing the compiled database twice.

## Data trust and coverage

The first release is based on the reviewed snapshot dated 2026-12-16. 474 institutions/campuses, 11,652 raw state inventory rows, 15,922 historical federal completion records, 348 minimum-credit records, 3 catalog plans (including credit-only plans), and 11 schools with non-historical grading scales. Counts are coverage, not a guarantee of completeness, current enrollment, or course-level verification. Federal completion periods differ from catalog periods. The latest official catalogs and deadline-specific policies must still be checked.

Release gates: verify relational schema, primary/foreign keys and integrity; require approved/reviewed source observations and allowlisted official HTTPS origins; recompute retained source fingerprints; require Texas partition and exact federal reporting IDs; validate grade points against the applicable scale; match evidence only within the same institution, CIP and conservative broad award level; exclude unresolved or malformed inventory listings. A state listing, historical federal completion, minimum credit report, and exact institution catalog plan are distinct kinds of evidence. An overlap is not proof that two credentials are equivalent or that the program is currently available. Sources have observed dates; historical grading scales are not offered as current calculators.

## Private academic PDF import

Students can select a text-based or scanned English transcript or degree audit PDF in their browser. A pinned Mozilla PDF.js release is served from the same origin as the application, not a CDN. File contents, extracted fields and student-entered corrections are kept in browser memory; there is no upload endpoint, telemetry, storage or external AI service. Only scanned pages are rasterized, locally, without document actions or annotations; active document features are not executed. The import has size, page, text and processing-time bounds and a clear/cancel action.

The conservative parser recognizes course-like lines, term labels and explicitly labeled cumulative GPA, GPA hours and applied degree credits. Repeated course attempts remain separate. Ambiguous rows and conflicting totals are withheld rather than guessed. All candidates must be reviewed against the original PDF; student confirmation is required before moving prior GPA/hours into the GPA planner or confirmed applicable credits into an explicitly selected catalog plan. Changing plans resets applied credits rather than silently carrying them into a different program. Students can edit and explicitly confirm individual course rows. Exact course-code requirement matches and conservative prerequisite-aware term suggestions are advisory; repeated attempts, electives, unknown course grade requirements, official offerings and manual rules remain unresolved. Transfer evaluation uses exact sending/receiving institution and course mappings; the initial TCC-to-UTA calculus mappings are conditional, not awarded transfer credit. Local OCR uses locked Tesseract.js and English data; at most eight pages, bounded pixels and processing time. Poor confidence is withheld. The optional UTA/PeopleSoft-style template only interprets clearly labeled columns and numerically consistent totals; actual redacted UTA documents are still needed for format validation. Complex multi-column layouts, unrecognized text, encrypted PDFs and ambiguous values require manual review. Add school-specific adapters and test with redacted, consented documents before expanding automatic extraction. Never commit real student transcripts or extracted personal data.

PDF.js is locked through `package-lock.json`; use `npm ci --ignore-scripts --omit=optional` and check dependency advisories before each release. PDF.js assets are included in the generated Worker; large OCR assets are generated into dist/assets and served by the same-origin OCR_ASSETS binding. The local server implements that binding. The Wrangler configuration prepares the binding for deployment; no deployment has been performed. No generated assets are committed. Hosting bundle limits and real-browser privacy and parsing behavior must be tested before production.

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
| `/api/v1/schools/{id}/transfers` | Public source-backed transfer candidates |
| `/api/v1/schools/{id}/minimum-credits` | State-reported minimum hours |
| `/api/v1/plans/{id}` | Catalog-specific requirement groups |

## Review an official update

Use the [IPEDS complete files page](https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx) to confirm the release and data dictionary. The sync script is a **staging** utility, not an automatic publication job:

```sh
python3 App/sync_official.py --latest
# Or select a specific published release:
python3 App/sync_official.py --year 2025
```

It fetches the selected directory and completions ZIP exports directly from NCES (verified TLS, fixed official host/path, restricted redirects, size/format/schema bounds, duplicate reporting key and coverage checks). It stages source hashes, retrieval dates, changed/new/missing identities (including ZIP changes), and Texas rows in ignored `App/.cache/review`. The report explicitly identifies its approved baseline, compares original archive hashes only for the same release year, and lists missing/changed canonical completion keys plus additional raw keys. Prior THECB identity evidence is attached as a research lead, not live verification. Cross-year differences are normal historical changes, not necessarily corrections. Additional raw keys are not approved new programs. Local `--hd-file` and `--completions-file` inputs are explicitly unverified. Confirm official release and dictionary, cross-check Texas Higher Education Coordinating Board data, compare institutional policies and catalogs, investigate conflicts, update the canonical JSON with provenance, then rebuild and rerun tests. Do not publish identity conflicts or unreviewed changes. NCES release publication is periodic, not a live school catalog. Live download and THECB/campus catalog adapters are not yet verified/configured; do not claim a successful refresh until a download and independent review actually succeeds.

### Automated review

The verification workflow runs build and tests on relevant pull requests and main-branch changes. On the first day of each month at 13:23 UTC, it probes the official NCES ZIP paths from the current year down to the latest approved baseline and stages the newest accessible directory/completion pair. Only an explicit 404/410 triggers fallback; unexpected responses fail closed. An accessible pair does not prove final release status, so confirm the release and dictionary independently. Manual dispatch can override discovery with an explicit year. The job only reads the repository, quarantines results, and retains a seven-day review artifact; it cannot commit or publish changes. Inspect the artifact and independently review state and institution evidence before proposing canonical JSON changes. A green run means the gates executed successfully, not that all Texas schools or programs were independently verified.

### Safe historical-count proposal

The monthly job can generate a narrow canonical update proposal when the directory archive is unchanged, the release year and canonical row keys are identical, and only a bounded set of nonnegative historic counts changes. It retrieves the official archives a second time, checks exact fingerprints and numeric consistency, builds an isolated candidate, then runs the release gates before proposing a pull request. New years, changed identities, reporting flags, unknown keys and significant changes remain quarantined. A pull request is not publication: the default branch must not be updated without protected checks and review. Enable GitHub Actions permission to create pull requests if appropriate. The optional repository variable `AUTO_MERGE_VERIFIED_COUNTS=true` can queue auto-merge only after GitHub auto-merge is enabled and strict branch protection requires the validate check. The workflow dispatches CI explicitly on the proposal branch. Missing or inaccessible protection settings leave the PR open. No job force-pushes or bypasses main protection. This opt-in is not enabled by this change. Live state/campus synchronization remains a separate research task.

## Security boundary

No login, student-data server, analytics, cookies, grade persistence, API keys, or external browser connections are implemented here. GPA and credits entered in the planner are calculated in browser memory. Closing/reloading loses entries. The Worker offers only public academic records with explicit route/method/input validation, strict browser content policy, limited result sizes, no unrestricted proxy, no cross-origin allowance and generic errors.

Before introducing accounts, saved transcripts, payments or public production traffic: require independent threat modeling and security testing; hosting-level WAF/DDoS and rate limits; strong authentication with MFA for admins; server-side authorization and least privilege; encryption and retention/deletion policies; secrets manager; protected Git branches and mandatory review/testing; monitoring and incident response. GitHub is public: **never put student records, credentials or private operational logs here.** The app is a planning aid, not an official degree audit.
