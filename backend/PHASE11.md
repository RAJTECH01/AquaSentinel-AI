# Phase 11 · Municipal water evidence and drift recovery

## Public evidence

Open **Stations → Public source evidence and labs**. Compare and Water map also link to this view. Search by district, published sampling-point name or sample ID. This small curated catalog covers four municipal sampling points. The application uses a separate catalog ID for each point and exposes the official sample ID, report page, issuing lab, date and a subset of reported results. Search never joins a monitoring well, nearby point or prediction to a municipal sample.

| Municipal sampling point | Official sample ID | Evidence date |
| --- | --- | --- |
| Periyar Street Tap, Vellore | 61814 | Collected 2019-09-18 |
| Old Town Tap, Vellore | 61822 | Collected 2019-09-18 |
| Chinna Kottakuppam Irular Colony II, Villupuram | 697 | Tested 2024-07-15 |
| Chinna Kottakuppam Irular Colony III, Villupuram | 698 | Tested 2024-07-15 |

[Vellore TWAD report, page 4](https://www.tnurbantree.tn.gov.in/vellore/wp-content/uploads/sites/139/2019/11/Water-Testing.pdf#page=4) · [Page 6](https://www.tnurbantree.tn.gov.in/vellore/wp-content/uploads/sites/139/2019/11/Water-Testing.pdf#page=6) · [Kottakuppam TWAD report, page 12](https://www.tnurbantree.tn.gov.in/kottakuppam/wp-content/uploads/sites/179/2024/07/Water-Test-Report-24.07.2024.pdf#page=12) · [Page 13](https://www.tnurbantree.tn.gov.in/kottakuppam/wp-content/uploads/sites/179/2024/07/Water-Test-Report-24.07.2024.pdf#page=13)

The catalog uses the July Kottakuppam PDF. The collection date is unavailable for the two included borewell samples, so the page displays the test date. In these two records the report summary disagrees with the pH shown in the table. The UI flags that discrepancy and preserves the recorded number. Fecal coliform is shown as its own analyte. The old Vellore chemistry reports do not supply a microbiology result. Water quality and public access today remain unverified for all listed points. An age above 365 days displays a historical label. This cutoff is a UI convention with no regulatory meaning. There are no reported coordinates for the selected points and the application does not give directions to them.

The lab fallback uses district-level TWAD directory records for Dharmapuri, Krishnagiri, Vellore and Villupuram. The official lab locator and JJM test report search remain available for any district. Verify hours and sample requirements with the lab. [Tamil Nadu WQMIS lab directory](https://ejalshakti.gov.in/WQMIS/Main/lab_parameterlist?st_id=29) · [JJM lab locator](https://ejalshakti.gov.in/WQMIS/Main/location_lab)

The report sources, checksums, review date and exact sample-to-point links are in `public-source-evidence.json`. Retain the official sample ID and page when adding a record. Record the collection and test dates separately and keep missing results absent. Review additions against the original report and never substitute a similarly named or nearby site.

- `GET /api/public-evidence?district=Vellore` returns matching sources, district labs and official fallback URLs. If the district has no matching records, it returns empty lists and the same lookup links.
- `GET /api/public-evidence/vellore-old-town-tap` returns that exact catalog entry. Unknown identifiers return 404.

## Drift backup and restore

The daily Supabase job uses the same schedule and seven-day retention. Snapshot format 2 adds `aqua.drift_runs` to the checksummed JSON in the same statement as uploads, observations, acknowledgements and email events. It preserves the report's alert event ID and the event's provider acceptance time. The capture task keeps any snapshot already saved for the current date. The next scheduled backup uses format 2 when it writes a new daily snapshot.

For an existing deployment, update the `aqua_recovery.snapshot_payload()` and `aqua_recovery.capture()` definitions in `backup.sql` after `upgrade_drift.sql`. The existing production job already invokes `capture()`. In a fresh installation, run `backup.sql` as owner to set up storage and the job.

Run `restore_check.sql` as owner in one session to verify a saved daily backup in temporary tables. When the latest saved backup predates rollout, uncomment the `SET LOCAL` line after `BEGIN` to test a freshly assembled payload. This mode is also useful after future schema additions. The script checks the checksum, schema version, observation counts and drift-to-email links. A drift alert must point to the same dataset as its report and retain its saved event ID. Legacy backups retain their original content and report `drift_included=false`. Keep the restore transaction's rollback in place.

For staging recovery, restore imports and observations first, then the events with their original IDs, then drift runs with their corresponding alert IDs. Resume mail after reconciling the restored provider-acceptance timestamps. Same-project recovery still requires a separate backup strategy for provider or account failure.
