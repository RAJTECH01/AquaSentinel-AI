# V6 research upgrade: initial audit

Status: audit in progress; no V6 model trained or promoted.

## Reproduction update

Frozen V5 external evaluation was rerun from the checksum-verified local CGWB 2023 and 2024 PDFs. The complete regenerated JSON compared equal to the released `external-v5.json`; the released file was restored unchanged. Reproduction output is retained outside the repository at `../v5-reproduced.json`. This reproduces inference and evaluation, not a fresh training run.

CI failure was reproduced locally: Pillow 13.0.0, pulled transitively by ReportLab, is flagged with CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9. The audit reports no fixed version. PyPI currently reports 13.0.0 as latest and no 13.1 release. Do not invent a patched pin or suppress the advisory to make CI green. Remediation requires a verified patched release or removing/replacing the dependency while preserving PDF exports. Diagnosis is complete; remediation remains open.

## Verified evidence

- Local `backend/data/state.sqlite3`: direct SQL counts confirm 16,929 samples and 2,409 stations.
- `backend/state_db.py` builds the pinned 2020–2023 cohort and rejects unexpected counts. Concentration units are marked assumed in this historical source, not independently established by field metadata.
- `backend/external-v5.json` reports 158 CGWB 2023–2024 matched pairs, 69 positives, 57 true positives, 12 false negatives, 43 false positives and 46 true negatives. F1=0.6745562130; recall=0.8260869565. These are verified stored results, not a fresh reproduction.
- `backend/train_v5.py` uses Histogram Gradient Boosting and XGBoost, mean margins, logistic calibration and development-fold threshold selection. The external cutoff is 0.33.
- `backend/external_validate.py` checks source PDF hashes, location labels, unique 100 m matching and a 100 m exclusion buffer around training locations. This validates the existing protocol, not proof that wells are hydraulically connected.
- Local host: 12 logical CPUs, approximately 16 GiB physical RAM. GPU and available memory have not yet been verified.

## Release state

The private borewell migration was applied successfully to the existing AquaSentinel Supabase project. Direct anonymous/authenticated SELECT is denied on both new tables; RLS is enabled; a missing server token cannot call the report RPC successfully.

Report assistant commit `a14f6cf784dcd2bc871d88e3bcd16b11cf0d6bc6` was pushed to main. GitHub Actions run 51033771072 passed backend unit tests and the frontend/browser job, but failed the dependency-audit step. The failure details still need diagnosis. CI-gated Render deployment has not been verified; do not bypass this gate.

## Required experiments

1. Reproduce frozen V5 predictions without overwriting released artifacts. Record source and artifact hashes.
2. Verify official TabICL/TabPFN package and checkpoint licenses, versions and hardware constraints separately; an initial documentation search is not compatibility verification.
3. Define immutable chronological, station-disjoint and geographic folds before tuning. Reserve external data for final evaluation; the already-inspected 158-pair cohort cannot serve as a new blind holdout after iterative tuning against it.
4. Build features using only measurements available at each forecast origin. Fit imputers and transforms inside training folds. Keep future outcomes out of rolling statistics and graph edges/features.
5. Evaluate graph variants separately with split-safe, time-safe message passing. Proximity edges indicate a modelling assumption, not groundwater connectivity.
6. Benchmark optional foundation models/GNNs offline; do not add their heavyweight dependencies to the Render API runtime. Mark unavailable candidates as not run, never assign invented scores.
7. Select ensemble members/weights, calibration and thresholds using development data only. Compare identical held-out samples and include latency/memory alongside discrimination/calibration metrics.
8. Require independent improvement and operational acceptance before any V6 promotion. Preserve V5 serving and rollback paths.

No V6 accuracy improvement, completed foundation-model benchmark, completed GNN experiment or V6 production deployment is claimed.
