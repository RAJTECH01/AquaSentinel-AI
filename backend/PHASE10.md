# Phase 10 · CGWB external validation and scheduled drift monitoring

## External validation

The Central Ground Water Board (CGWB) publishes all-India station-level groundwater chemistry PDFs. The test uses the Tamil Nadu records from the 2023 and 2024 pre-monsoon releases. It evaluates the frozen Phase 9 V5 artifact at its published 0.33 cutoff. The input is one CGWB visit from May 2023, and the outcome is measured nitrate above 45 mg/L in May 2024. May follows the published survey period because the PDF rows lack collection days. The model uses the month as a feature. CGWB reports nitrate as NO₃ in mg/L. The 2023 release omits TDS, so the corresponding model input is missing.

[CGWB data catalog](https://cgwb.gov.in/en/ground-water-quality) · [2023 national survey documentation](https://gwdata.cgwb.gov.in/download/Yearbook/National%20Ground%20Water%20Quality%20Report%202024.pdf#page=27) · [2024 Tamil Nadu bulletin](https://gwdata.cgwb.gov.in/download/Bulletin/Tamilnadu%20GWQ%20Bulletin%20Pre-monsoon%202024.pdf#page=10)

The test extracted 916 Tamil Nadu rows in 2023 and 306 in 2024. It required one unambiguous candidate in each direction within 100 m, the same normalized district and a matching normalized station name at the end of the 2024 location field, which also includes the block. Pairs within 100 m of a station location in the 2020–23 State dataset were excluded. Missing, censored or zero nitrate entries and unparsable rows were excluded. The 158 matched locations span 24 districts. The reports have no common stable well ID, so a matched location is an inferred match. They represent an annual, single-prior-visit cohort with 43.7% observed exceedance prevalence. These results apply to that cohort.

| Model | F1 | Recall | Precision | Average precision | Brier | ECE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| V5 | 0.675 | 82.61% | 57.00% | 0.643 | 0.2150 | 4.70% |
| Previous nitrate status | 0.530 | 50.72% | 55.56% | 0.497 | 0.3924 | — |

Of 69 measured exceedances, V5 identified 57. It flagged 43 of 89 non-exceedances. The 2,000-resample location bootstrap gives an F1 interval of 0.585–0.750 and a paired improvement over previous status of +0.059 to +0.239 at 95%. The interval reflects uncertainty from resampling the matched cohort. It does not capture station linkage error or shifts between monitoring networks. The backend's prediction inputs, model artifacts, calibration and cutoff were kept frozen.

The raw PDFs and row-level extracts stay out of Git. Source URLs and checksums are in `external-v5.json`. To reproduce, build the pinned State database, install `requirements.txt` and `requirements-ml.txt`, and run:

```sh
python external_validate.py /path/to/2023.pdf /path/to/2024.pdf
```

## Scheduled checks and email

The Render backend checks for approved datasets on startup, after an approval wakes the existing background worker, and every minute while the service is active. A GitHub Actions workflow wakes the free backend four times a day at 17 minutes past 00:00, 06:00, 12:00 and 18:00 UTC. The workflow can also be dispatched manually. It checks for a recent successful cycle on the live service. Keep post-deployment monitoring separate from the push checks Render waits for. Its network access is limited to the published health and drift API requests. It needs no email or database credentials.

Each approved dataset is checked against the frozen 2023 reference. PSI uses the dataset's latest calendar year and one latest observation per station. Each field needs at least 100 valid observations in both groups. Watch begins at 0.10. PSI of at least 0.25 in a year after the reference queues one email per dataset and monitor version. The email includes affected features and their PSI, station count and the approved dataset's abbreviated ID. It uses the existing server-side Resend recipient setting. High PSI signals a distribution shift that merits checking sampling coverage and units.

The worker writes a private Supabase record and the queue item in one transaction, with an approval-state check and uniqueness on dataset and version. It skips withdrawn datasets when claiming unsent drift emails. The existing delivery worker retries failed requests and records provider acceptance; the Admin Quality view shows the latest check and queue state. Datasets without new observations eventually need refreshed uploads for new drift evidence. The scheduler scans approved data already in AquaSentinel.

## Interfaces

- `GET /api/ml/external-validation` publishes the aggregate CGWB findings. The V5 prediction tab displays them in English and Tamil.
- `GET /api/ml/drift` includes `automatic.status` and the UTC timestamp of the last successful scan.
- The existing admin-only approved quality endpoint shows the stored drift report and email state. Public upload summaries continue to return quality counts.
- For an existing database install, apply `upgrade_drift.sql` before deployment. It adds one private table and operations to the existing token-checked RPC. The existing RPC grants and cron backups remain in place.
