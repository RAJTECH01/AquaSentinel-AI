# Historical monitoring API

From backend/ in a Python 3.11 virtual environment run

    python -m pip install -r requirements.txt
    python build_data.py
    python -m unittest
    python -m uvicorn main:app

GET http://127.0.0.1:8000/api/readings returns source, sha256, ml_status and readings. Use Vite port 5173.
The importer fetches the NWDP Tamil Nadu half-yearly monitoring CSV, or accepts a local path. It verifies SHA256 before processing. Dates use DD-MM-YYYY. Row numbers include the header. See data/exclusions.csv for rejected row IDs. Historical fluoride categories follow dossier v3 p.11. No prediction or potability determination.

## Local database and historical queue

Startup imports data/pilot.json into data/monitoring.sqlite3. Use python storage.py to repeat the import manually. Keep one database per snapshot. Back up the database before changing snapshots to preserve acknowledgements. SQLite is local to each machine.

- GET /api/alerts?category=exceedance returns historical results above 1.5 mg/L.
- GET /api/alerts?category=review returns historical results above 1.0 through 1.5 mg/L.
- Add pending=true to filter unacknowledged entries. Without filters the list includes both categories. Join reading_id to readings.row. Timestamps are UTC. No notifications are sent.
- Local operator only: python storage.py --ack ROW_ID acknowledges one entry for the current rule. The HTTP API is read-only.
- GET /api/ml/feasibility screens the 2020–2023 pilot. Require two distinct dates and maximum pairwise Haversine span <=100 m. Positive means median above 1.5 mg/L. Cell indices are floor(median coordinate * 5) in latitude, longitude order. This exploratory grid cannot replace geographically independent validation.

Pilot result: 102 eligible stations (46 Dharmapuri, 56 Krishnagiri). Three single-date exclusions. Both positives are in Krishnagiri in the same 0.2 degree cell. No model is released. Before training, audit candidate districts for comparable sampling and establish separate positive regions for training and evaluation.

## Blueprint phase 1 audit

Run from backend with Python 3.11 (English month names). After downloading the pinned file via build_data.py, run python audit.py data/TamilNadu.csv. See audit-results.json for a reference run. No changes to the live API or database.

Statewide counts cover every row. Recorded includes literal zeros, not guaranteed valid tests. 19,976 rows have zero NO3 with blank NO3-N. Verify source encoding and units before training. No arsenic column. For temporal screening use 2020–2023 only, nonempty station codes and a coarse TN bounding box. Pilot districts are Dharmapuri and Krishnagiri. Group exact values by station/date and parameter. Disagreeing values invalidate that parameter for that date. Complete means six unambiguous recorded fields, not verified quality.

Pair adjacent events per station, never skip a missing or conflicting target. Development target dates through 2022, holdout target dates in 2023. Each pair uses the preceding observed visit, including earlier 2023 visits for rolling evaluation. Rises count crossings from at or below to above. Exploratory raw NO3 >45 and fluoride >1.5 are screening assumptions, not verified standards. No zero-valued target affects these pairs.

Pilot NO3 has 242/500 and 102/191 positives versus fluoride 73/500 and 6/191. Prioritize next-visit NO3 at monitored stations. This is separate from unseen-location fluoride screening. Verify station continuity, unit metadata and qualifiers first. Freeze splits and compare against prior status and prevalence. Exclude target-event chemistry, especially NO3-N. Fit preprocessing on development folds only. Report repeated-station uncertainty. Counts alone do not validate predictions.

## Six-parameter pilot and measured assessment

Run python build_data.py from backend/ to create the JSON and populate local SQLite. Existing installations can run python multi.py path/to/TamilNadu.csv with the pinned file and existing data/pilot.json. Use python -m uvicorn main:app. No database or raw CSV needs to be committed. This is a fixed 2020–2023 two-district cohort, not a general upload service.

Sources are monitoring codes. Coordinates belong to dated samples. Sample ID equals original CSV row including header. The 799 retained rows yield 4,794 measurements. Values preserve original text and column name. Use Nitrate (NO3), never the NO3-N column. Units except dimensionless pH are assumptions because the snapshot lacks explicit unit metadata. Treat all comparisons as provisional until verified against agency documentation.

- GET /api/sources lists monitoring stations.
- GET /api/sources/TNGWOB32588/samples lists historical dates and locations.
- GET /api/assessments/10992 returns the sample, provenance, version, thresholds and six results. Use readings.row as the sample ID. This endpoint only evaluates stored samples. The alerts endpoint remains fluoride only.
- Each limit tuple is lower bound, upper bound, conditional ceiling. Null ceiling means no relaxation. The conditional range is above acceptable and only relevant in the absence of an alternate source. EC has no configured cutoff. Missing is never a pass. Neither selected chemistry nor an entire record certifies potability.

Reference subset of IS 10500:2012 second revision, not a full amendments audit.
[JJM monitoring protocol, Annexure II](https://jaljeevanmission.gov.in/sites/default/files/guideline/UniformDrinkingWaterQualityMonitoringProtocol.pdf) and [government table for chloride and NO3](https://cdnbbsr.s3waas.gov.in/s3kv0266fc7957b9e9cb3bf46b8d7e1293/uploads/2025/02/2025021450.pdf#page=3).

## Phase 2 historical screening

GET /api/alerts/measured includes all five configured parameters. Filter with parameter=NO3 and pending=true. Do not add the legacy fluoride queue to these totals. The 1,603 flags cover 723 samples. Review means above acceptable but within the conditional range. EC is informational. No notification is sent. Run python measured_alerts.py SAMPLE_ID PARAMETER locally to acknowledge. Fluoride acknowledgements are shared with the legacy queue. Historical pH temperature and concentration units need confirmation. Selected reference [IS 10500 table](https://cdnbbsr.s3waas.gov.in/s3kv029fa2fa9e5eab759ef2d8f5a4f009/uploads/2024/06/2024061635.pdf#page=2).

POST /api/assessments accepts a JSON object such as {"NO3":{"value":46,"unit":"mg/L"}}. Use NO3 as nitrate, pH unitless, EC uS/cm, other parameters mg/L. Omitted parameters stay missing. Manual screening does not create alerts or change the dataset.

## Phase 3 research run

After building data, install requirements-ml.txt with pip and run python train.py with an optional pinned CSV path. Outputs under data/ are splits.csv, comparison.json and research.joblib. Only load trusted local artifacts. See nitrate-comparison.json for results and confusion matrices [[TN,FP],[FN,TP]]. Average precision uses stepwise precision-recall integration.

For each consecutive pair, use six values from the first visit only. A quarantined visit interrupts the sequence. The outcome is next recorded NO3 above 45 on the assumed mg/L scale. Train through 2022. Evaluate rolling 2023 visits with a fixed 0.5 cutoff, allowing earlier observed 2023 inputs. This tests repeated visits, not unseen areas. The split was screened for class coverage in Phase 1. No tuning on 2023. Prevalence predicts no positives at this cutoff so precision is undefined.

Random forest has the best candidate average precision and F1, but the previous-status rule has higher F1 and 17 fewer false positives. No prediction endpoint or predicted alerts released. Confirm units, measurement timing and station continuity. Require independent later data, station-aware uncertainty and calibration review before release.

## Statewide v2 experiment

After the pilot setup and ML dependency install, run python statewide.py with the pinned CSV path (default data/TamilNadu.csv). Outputs in data/ include state-v2.joblib, state-splits.csv and state-comparison.json. Keep local models private. See the committed metrics report. Raw NO3 >45 is provisional. This experiment assumes stable station identity and comparable methods across districts. Zero-valued NO3 does not occur in the eligible pairs.

Use 2020–2021 target dates to fit candidates, select forest vs histogram gradient boosting and cutoff by 2022 F1, refit through 2022, then evaluate rolling 2023 visits. Conflict dates cannot supply a nitrate label. History summaries use only observed nitrate up to the input visit. Missing predictors use native tree handling. The station-disjoint sensitivity run separately fits fixed boosting on the other four hash buckets and evaluates 2023 in bucket zero at 0.50. It requires prior measurements at those sites. This does not establish geographic transfer.

At 0.35 the statewide model misses 208 versus 373 for persistence but produces 791 versus 514 false positives. The 2,000 station bootstrap replicates give a 95% F1 difference interval spanning zero. The 191 pilot cases are a previously examined subset. Do not claim independent replication or release live predictions. Require fresh prospective testing and calibration.

## Phase 4 historical comparison

GET /api/sources/compare?lat=12.4&lon=78.35&year=2023&radius_km=25&limit=10
uses the two-district database only. One latest visit per station within the requested year. Require all five assessed parameters, with EC for context only. Separate incomplete samples in unranked. Order by counts outside limits then conditional reviews, recency, Haversine distance and ID. Limit applies to each list. This descriptive ordering treats parameters equally and does not measure health risk. Display sample date, missing tests, unit caveats and the warning. No verified public source or availability is implied.

## Phase 4 statewide dashboard, admin and reports

In backend/ install requirements.txt, run python build_data.py then python state_db.py (accepts the same optional CSV path). This rebuilds only the derived state index from the pinned 2020–23 cohort. State codes group visits by date, first row supplies coordinates and each distinct conflicting analyte is suppressed separately. Read raw_rows against the pinned NWDP file. Pilot alerts and legacy URLs are unchanged.

Run python admin.py once to provision a random private key in ignored data/admin.key. Keep this local. Never embed it in a frontend bundle. Start python -m uvicorn main:app on loopback with one worker. Sessions live in memory for 30 minutes or until logout/restart. No shared deployment without HTTPS and additional identity controls.

- POST /api/admin/login with JSON containing key. Send the returned access_token as Authorization Bearer on protected requests. Keep tokens in memory. POST /api/admin/logout revokes the current token.
- POST /api/admin/pilot-alerts/{sample_id}/{parameter}/ack requires admin and only handles pilot records.
- GET /api/dashboard and GET /api/reports/export?format=pdf or format=csv accept optional district, year, station and parameter. Reports require admin. Dashboard counts slots per sample and parameter including gaps. Recorded excludes conflicts and missing. PDF summarizes the filtered set. CSV includes row IDs and the snapshot hash.
- GET /api/state/sources accepts optional district. GET /api/state/sources/compare?lat=11.01&lon=76.96 uses statewide history with the same ranking rules. State sample IDs reference the raw snapshot, not the pilot assessment endpoint.
- Public read data is historical. These are aggregate monitoring results, not safety determinations. Run python -m unittest for tests.

[Phase 6 setup, admin imports and research inference](PHASE6.md)

## Statewide historical monitoring (Phase 7)

- GET /api/state/districts lists all districts in the pinned samples.
- GET /api/state/insights accepts year, district, station and parameter. Add points=true for the latest sample per matching station. Outside-limit measurements take precedence over conditional reviews, then unknowns, within limits and informational EC.
- District denominators count assessed parameter readings, excluding EC, missing, conflicting and invalid measurements. Monthly arithmetic means use valid observations, with the count shown for each month. Changing sample coverage affects comparisons.
- GET /api/state/alerts accepts the same filters plus category (exceedance or review), pending, offset and limit (1–100). A flag represents one historical parameter measurement. Admin POST /api/admin/state-alerts/{sample}/{parameter}/ack persists acknowledgement under a separate statewide snapshot and rule version. Pilot flags remain separate.
- The map heat layer uses one equally weighted point for each station whose latest matching sample is outside limits. Density depends on zoom and sampling coverage. It does not estimate concentrations between stations. No live sensors, predictive alerts or water safety certification are implied.

[Model versions, independent checks and feature explanations](VALIDATION.md)

[Admin approval, notification delivery and recovery](OPERATIONS.md)

[Phase 8 data quality, government coverage, standards and approved datasets](PHASE8.md)

## Phase 9 nitrate calibration and monitoring

See [Phase 9](PHASE9.md) for the XGBoost comparison, holdouts, drift checks and reproduction steps.

## Phase 10 external validation and monitoring

See [Phase 10](PHASE10.md) for the CGWB cohort, scheduled drift checks and email workflow.

## Phase 11 municipal evidence and recovery

See [Phase 11](PHASE11.md) for the exact sample matches, official lab lookup and drift restore drill.
