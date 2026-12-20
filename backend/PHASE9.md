# Phase 9 · Nitrate model calibration and drift

The model estimates whether nitrate exceeds 45 mg/L at the next recorded sample. It uses a station’s available history through the forecast date. Units are provisional. A current water assessment requires a current sample and broader laboratory testing.

## Training and calibration

V5 averages the raw margins of histogram gradient boosting and XGBoost, then applies Platt scaling. Both models use the same feature contract as V4. The development set contains 14,481 adjacent station pairs from 2020–23. Platt scaling and decision thresholds were fitted using 8,487 rolling predictions for target years 2022 and 2023. Each rolling fit used only earlier years. Threshold selection maximized mean F1 among development cutoffs with at least 82% recall in both folds. V5 uses a cutoff of 0.33.

The portable JSON artifact is checked against native CPU inference on all development and temporal evaluation pairs to an absolute tolerance of 0.000002. Render serves it with the existing Python runtime dependencies.

## Validation

The table uses 1,026 held-out later visits from the Tamil Nadu government monitoring series, including 281 exceedances. The first-visit cohort was also reported in Phase 7. Its metrics should be treated as retrospective. Thresholds for the four comparison rows were chosen on the rolling development folds.

| Model | F1 | Recall | Precision | Average precision | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Histogram gradient boosting | 0.6741 | 0.7509 | 0.6116 | 0.6926 | 0.1304 | 3.85% |
| XGBoost | 0.6667 | 0.7473 | 0.6017 | 0.6951 | 0.1299 | 3.63% |
| Raw ensemble | 0.6698 | 0.7509 | 0.6046 | 0.6941 | 0.1300 | 3.78% |
| V5 calibrated ensemble | 0.6688 | 0.7509 | 0.6029 | 0.6941 | 0.1300 | 3.58% |

ECE is expected calibration error across ten equal-width probability bins. V5 reduced it by 0.20 percentage points relative to the raw ensemble. The precise Brier score moved from 0.129977 to 0.129963. The paired 95% interval for the F1 change versus V3 spans −0.0280 to +0.0208. The prediction page defaults to V3 because it detected 236 of 281 exceedances versus 211 for V5. V5 is available for calibrated probability research.

For the station holdout, both component models, calibration and thresholds were refitted without the reserved station IDs. The 276 later held-out pairs included 72 exceedances. Raw and calibrated ECE were 7.21% and 6.12%. V5 F1 was 0.6584. The separate follow-up analysis used one second later visit for each of 22 stations. That subset had seven exceedances and V5 F1 of 0.4706.

Both checks use the same agency series. Validation across a separate monitoring network still requires dated nitrate measurements with compatible units, station history and follow-up. The Phase 8 provenance audit describes the reviewed CGWB files. [Phase 8 data sources](PHASE8.md)

## Monitoring

The distribution check uses one latest visit per station per window. It compares input features and V5 probabilities against 2,232 stations with 2023 reference visits. The Population Stability Index (PSI) uses reference deciles, a missing-value bucket and half-count smoothing. Watch begins at 0.10 and high begins at 0.25, with at least 100 nonmissing values required on each side. Changes in sampled stations, season and missingness can affect PSI.

The published 2024 window contains 1,035 stations. pH is high (0.276). Nitrate (0.131) and fluoride (0.147) warrant review. The V5 probability PSI is 0.084. The 24 stations in 2025 are below the minimum.

An approved upload is checked when an admin opens its quality report. Performance is shown for a batch with at least 100 eligible station pairs and both classes. Targets must be later than 2025-07-09. The check uses the first later target per station, skips the pair if it lacks a usable outcome or history, estimates probability from prior visits within the upload, and reports Brier and predicted versus observed event rates. The upload contributes diagnostics without affecting model training or public forecasts. Public approved-upload summaries still contain aggregate quality counts.

## API and reproduction

- `POST /api/predictions` accepts `{"station":"TNGWOB10001","model":"v5"}`. V5 returns a research `probability` and additive log-odds explanation.
- `GET /api/ml/validation?model=v5` returns the comparison, reliability bins, cohort sizes and feature importance. With no query, the endpoint serves V4.
- `GET /api/ml/drift` returns the published comparison windows. Private diagnostics appear in `GET /api/admin/datasets/{id}/quality` for approved uploads.

After the pinned data build and `state_db.py`, install `requirements.txt` and `requirements-ml.txt`. Run `python train_v5.py` from `backend/` with `data/TamilNadu.csv` present. The run records the training package versions and source checksum in `evaluation-v5.json` and writes `nitrate-v5.json` and `drift-reference.json`. The data checksum is shared with the Phase 8 audit.
