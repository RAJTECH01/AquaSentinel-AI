# Phase 8 · Data quality and provenance

## Data acquisition on 20 December 2026

The [Tamil Nadu half-yearly resource](https://nwdp.nwic.gov.in/dataset/graund-water-qualiy-manual-half-yearly-tamil-nadu/resource/b8a99f60-4910-46a3-9907-fe5ab4305a38) lists a 1972–2025 series. Its [CSV](https://nwdp.nwic.gov.in/dataset/ec277fd5-25d3-418e-90b2-5939691cbc22/resource/b8a99f60-4910-46a3-9907-fe5ab4305a38/download/ground_water_quality_manual_half_yearly_1972_2025.csv) contains 113,586 rows spanning 1972-01-01 to 2025-07-09. The file downloaded again for this review has the same SHA-256 as the original application snapshot, `5d02896d335efe04fa3b36400a929432f8cf60e0a55145705306205d4afd673a`. The portal's license label is Other (Non-Commercial). Keep attribution and review terms before redistribution or commercial use.

The original application and ML inputs cover 2020–23. The new quality view exposes a separate subset from 2024 (1,037 rows) and 2025 (24 rows). It has 1,039 distinct station codes, 1,061 visits, 19 districts and 6,366 readings. Its coverage cannot support a like-for-like statewide trend comparison with 2020–23. These later visits overlap published research validation. Do not use them as fresh independent validation after tuning.

The [CGWB chemical catalog](https://nwdp.nwic.gov.in/en/dataset/ground-water-quality-manual-chemical-parameters-cgwb-f-gfg) lists separate Tamil Nadu releases with the portal label Other (Open).

- [1961–2025 export](https://nwdp.nwic.gov.in/dataset/7bb1e7c7-bcc1-48bb-8bcd-32c19473804a/resource/9946e904-573a-4fca-8eec-d259a27e8903/download/gwq_chemical_parameter_manual_cgwb_tn_1961_2025.csv) has 8,419 rows dated 2000–24. The nitrate-N and fluoride columns are empty. The arsenic column has 474 populated cells. These are not matched to state stations. SHA-256 `7bea133c4d9ef51a58ed5641e4f721d56a943c458b5b9d878b59c67e488e8db9`.
- [2026–2030 export](https://nwdp.nwic.gov.in/dataset/7bb1e7c7-bcc1-48bb-8bcd-32c19473804a/resource/12b8d891-7d8d-4234-862c-8c57ede744e9/download/gwq_chemical_parameter_manual_cgwb_tn_2026_2030.csv) has a header and zero rows at the time of this check. SHA-256 `916f76881073cc36898cd23ab384e1f554860082cb9835261f97466c542de831`. Recheck for future releases before importing.
- [Physical data](https://nwdp.nwic.gov.in/en/dataset/ground-water-quality-manual-physical-parameters-cgwb) covers temperature and turbidity. The downloaded Tamil Nadu 2026–2030 export is also empty.

## Units and selected screening thresholds

The [BIS catalog](https://standards.bis.gov.in/website/standard-details?encryptedId=eyJpdiI6IlhsVzR2UDd6SS9nZWU0VnpjY0NVV0E9PSIsInZhbHVlIjoiL1kwemJVeXZnVWExaElxeWtPeExqdz09IiwibWFjIjoiOGI2NDM3MmQzYjViM2NmZjdkODI3ZjczMGRkZTc5Y2RjNDA3ODA4NWM2MzZjYmNhYmMzNTZmYmU1YmVhNDU4MiIsInRhZyI6IiJ9) lists IS 10500:2012, second revision, reviewed 2023 and amendments through 2021. The application's five configured limits match the [government table on page 4](https://cdnbbsr.s3waas.gov.in/s3kv0321b7d280cf7d8590e1720361386f/uploads/2024/10/2024102286.pdf#page=4). See also [JJM monitoring protocol, Annexure II](https://jaljeevanmission.gov.in/sites/default/files/guideline/UniformDrinkingWaterQualityMonitoringProtocol.pdf). The full consolidated amendment text was unavailable for this check. This is a subset check for research use. It does not establish compliance or drinking-water safety.

| Parameter | App unit | Acceptable range or maximum | Conditional maximum only when no alternate source exists |
|---|---|---|---|
| pH | unitless | 6.5–8.5 | no relaxation |
| TDS | mg/L | 500 | 2,000 |
| Nitrate as NO₃ | mg/L | 45 | no relaxation |
| Chloride as Cl | mg/L | 250 | 1,000 |
| Fluoride as F | mg/L | 1 | 1.5 |
| Conductivity | µS/cm | informational | no threshold in the cited table |

CGWB explicitly labels EC in µS/cm, TDS, chloride and fluoride in mg/L, and **nitrate nitrogen** in mgN/L. The Tamil Nadu state headers and datastore fields do not declare EC or concentration units. Confirmation from the state provider and measurement conditions remain outstanding. All 1,061 later state pairs satisfy NO₃ ≈ 4.428 × NO₃-N to within 0.001 in raw units. This supports the chemical basis distinction, not the scale. Compare [conversion guidance](https://www.waterboards.ca.gov/rwqcb3/water_issues/programs/ilp/docs/tna/tna_instructions.pdf#page=26). The app reads the original NO₃ column, never substitutes NO₃-N, and does not infer one agency's units from another. Uploaders must use the documented CSV units and verify laboratory metadata before approval.

## Method and results

For each dataset and parameter, exclude missing, conflicting and invalid readings. Compute inclusive linear quartiles. Flag values strictly beyond Q1 − 1.5 × IQR or Q3 + 1.5 × IQR. Skip statistical scoring with fewer than 8 valid values or zero IQR. Do not discard observations or alter BIS classifications. Filtering does not recalculate the fences.

| Cohort | Visits | Valid readings | Conflicts | Missing | IQR flags | Outside limits | Conditional reviews |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2020–23 | 16,929 | 101,440 | 124 | 10 | 5,616 | 11,466 | 16,327 |
| 2024–25 | 1,061 | 6,366 | 0 | 0 | 352 | 620 | 1,038 |

Flags count readings, and one reading can be in both categories. The 352 later outliers comprise EC 74, pH 0, TDS 71, NO₃ 98, chloride 102 and fluoride 7. The IQR rule can flag real environmental variation. Review original records before making corrections.

## Operation

From backend with requirements installed, run `python build_data.py`, `python state_db.py`, `python precompute.py` and `python build_quality.py` on a fresh installation. For an existing pinned state database, only the last command is needed. Render runs it against its checksum-pinned download. The build stops for unexpected snapshots, coordinates, duplicate station dates or record counts.

Open Dashboard → Data quality at `#/dashboard/quality`. GET `/api/quality?period=recent` serves the 2024–25 view. The historical option returns a 2020–23 quality summary. Maps show visits and comparisons use the latest matching visit with all five assessed measurements, ordered by exceedances, conditional reviews and recency. The view does not replace statewide alert acknowledgements, reports or ML inputs.

Each approval stores aggregate quality counts in the existing review summary. Public queries use the approved summary only. Admin GET `/api/admin/datasets/{id}/quality` checks approval and reads private records without external map tiles. Revocation blocks later access to the quality view. Previously viewed copies cannot be recalled. Pending and rejected uploads remain accessible in the existing admin review workflow. No schema migration, pending upload approval, email blast or model retraining is required.

## Filtered PDF and CSV

Sign in as admin and open **Dashboard → Data quality**. Select the 2024–25 government cohort or an approved upload. The PDF summarizes matching visits and reading counts. The CSV includes a row per matching visit, the six readings, flags, units and cohort reference. Screen pagination does not reduce the export size. IQR bands remain those of the full selected cohort. The baseline 2020–23 report is available from **Reports**.

`POST /api/reports/quality/export` accepts `format` (`pdf` or `csv`), `dataset` (`recent` or the approved upload digest), `view`, `parameter` and `search` as JSON. It requires an admin session and rechecks approval before delivering an upload file. The filter text stays in the request body. Responses use `Cache-Control: no-store`. Keep downloaded private reports in a secure location.
