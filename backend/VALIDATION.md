# Nitrate research validation

For calibrated V5, see [Phase 9](PHASE9.md). This page describes V3 and V4.

POST /api/predictions accepts a station code and an optional model field (v3 or v4).
V3 remains the default because it missed fewer exceedances on the later-year cohort.
V4 is a research option with higher precision and fewer false positives. Both return
an uncalibrated score, not a current measurement or a health assessment.
GET /api/ml/validation returns evaluation-v4.json, including paired intervals and
the separate station holdout. Inputs to the live site still end in 2023. For some
stations the target visit is now known historically. This is a retrospective test.

## Reproduce

Run the pinned data build and state_db.py first. Keep the checksum-matched raw file
at data/TamilNadu.csv. Install requirements.txt and requirements-ml.txt on Python 3.12,
then run python train_v4.py in backend. Use the same versions recorded in the
report. The script verifies that the original V3 export is identical before deriving
its node means. It writes means-v3.json, nitrate-v4.json and evaluation-v4.json.
No training dependencies are needed for serving. Run python -m unittest with httpx
installed. The benchmark is now disclosed. Future tuning needs another untouched
cohort for a new independent evaluation.

## Protocol

- Target is next measured visit NO3 above 45, assuming mg/L. Missing or conflicting
  nitrate at either endpoint is excluded. No predicted safety decision or alert.
- V3 trained on targets through 2022. V4 uses 14,481 adjacent visit pairs through
  2023, adding prior nitrate, opposite half-year mean, exponentially weighted history,
  nitrate/EC ratio, recent exceedance fraction and change in EC. Only features
  available at the forecast origin are used.
- Reserve about 25% of station codes using a deterministic hash before tuning.
  Select tree size, iterations, regularization and threshold on the others by mean
  2022 and 2023 rolling F1, requiring recall >= 80% in each development fold.
  This constraint does not guarantee future recall. Refit V4 on all development
  stations and a separate copy excluding the reserved group.
- For each station use its first 2024–25 visit only, with latitude and longitude
  changes no greater than 0.005 degrees each. Of 1,061 raw rows, 22 later visits
  skipped, 11 unknown codes and 2 missing/conflicting origin nitrate values excluded.
  Compare both frozen models with previous measured status for 1,026 distinct stations.
  1,023 targets were in January 2024 and only 3 in July 2025. This is temporal
  validation within one government dataset. Coverage is partial, with no independent
  external provider. Do not generalize results to all regions or to 2025 alone.
- The separately fitted model is evaluated on 276 reserved stations in that same
  cohort. The published V4 model includes those stations during development.
- Paired F1 differences use 2,000 station bootstrap samples. V4 minus V3 spans
  zero, so a reliable improvement in F1 over V3 is not established. They differ in
  both training period and features, so changes cannot be attributed to one feature.

## Explanation

The per-prediction baseline is model bias plus each tree's training-count-weighted
mean leaf value. Each traversed split assigns the difference between child and
parent means to its feature. These contributions sum with the baseline to the
raw log odds. Applying the logistic function reproduces the prediction score.
This is path attribution, not SHAP. It depends on the learned split order.

Global importance reports mean drop in average precision after jointly permuting
each feature group across the holdout 15 times. The displayed standard deviation
measures shuffle variability. EC and TDS are grouped, and the nitrate/EC ratio is
in the nitrate group. Correlations and interactions affect both methods.
Negative values can occur. Neither explanation establishes causation.
