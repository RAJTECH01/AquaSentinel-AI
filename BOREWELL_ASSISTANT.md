# AquaSentinel: Intelligent Borewell Assessment and Source Comparison

The private admin screen at `#/borewells` supports named borewells, reviewed test-report transcription, persisted history, selected-parameter assessment and comparison with the latest strictly earlier sample from the same borewell. These measurements do not feed the research forecast model or public datasets.

## Supported input

- UTF-8 CSV with exactly `parameter,value,unit` columns, TXT, or text PDF up to 2 MiB / 10 PDF pages.
- Six parameters: pH, nitrate (NO3), TDS, fluoride, chloride, EC. Missing values remain missing. No arsenic or microbiological assessment.
- Concentrations: mg/L or ug/L; nitrate may explicitly use mg/L as N (converted by 62/14). EC: uS/cm or mS/cm; pH: unitless.
- Ambiguous PDF tables are not guessed. Scans/photos require manual transcription; OCR is not implemented.
- Review the borewell, sampling date, laboratory, values, units and qualifiers before saving. Review does not authenticate a laboratory. Original files are discarded; reviewed values, short extraction excerpts and file digest are stored.
- One report per borewell per sample date. Duplicate dates return a conflict rather than overwrite. Corrections/deletion and multiple samples on one day are not yet supported.

Example synthetic CSV:

```csv
parameter,value,unit
pH,7,unitless
NO3,55,mg/L
TDS,420,mg/L
fluoride,0.8,mg/L
chloride,80,mg/L
EC,600,uS/cm
```

## Optional OpenAI explanation

The assessment and comparison are deterministic server tools. The optional assistant explains their output through the Responses API; this is not an autonomous laboratory decision maker or a new ML forecast model.

Set backend environment variables only:

```text
OPENAI_API_KEY=<configure securely in Render>
AQUA_REPORT_MODEL=<Responses-compatible text model available to your API project>
```

No key is included in this repository or sent to the browser. Separate OpenAI API billing applies. The user explicitly requests each explanation. Only normalized findings, dates and configured limits are sent; names, locations, identifiers, laboratory names and source document text are excluded. Requests use `store: false` (this is not a promise of zero provider retention), a 25-second timeout, no redirects, one concurrent call and a ten-second process-wide cooldown. Failures and missing configuration return a clearly labelled rule-based summary. AI text is untrusted advice and must be checked against the displayed results.

## Storage and deployment

Local development uses `backend/data/borewell.sqlite3`. All routes require the existing admin session. This is a shared admin workspace, not per-user tenant isolation.

Before deploying this feature to Render, apply `backend/upgrade_borewell.sql` to the existing AquaSentinel Supabase project. It creates two private tables and a separate token-checked RPC using the existing server `AQUA_STORE_TOKEN`. It does not replace the dataset RPC or change its grants. Direct anonymous/authenticated table access is revoked and RLS enabled. Cloud storage fails closed if unavailable; no ephemeral local fallback.

The new report tables are not included in the existing application-level dataset/drift backup routines. Configure appropriate database backups before relying on this feature for original record retention. Keep original laboratory reports separately.

Run backend unit tests, frontend type check/build, and the fixture browser suite (`backend/ci_browser.py`). Tests use temporary local databases and synthetic data; mocked provider tests do not verify a real OpenAI account. Apply the migration and configure the chosen model/key before a real cloud smoke test. No production migration or deployment is implied by local tests.
