import React, { useEffect, useState } from "react";
import "./evidence.css";

type Lab = { district: string; name: string; name_ta: string; address: string };
type Source = {
  id: string;
  name: string;
  name_ta: string;
  district: string;
  authority: string;
  type: "tap" | "borewell";
  label: string;
  evidence_status: "historical" | "dated";
  sample_id: string;
  collected_on: string | null;
  tested_on: string | null;
  page: number;
  review_note?: "summary_ph_conflict";
  report: {
    authority: string;
    document: string;
    url: string;
    issued_on: string;
  };
  results: { parameter: string; value: number; unit: string }[];
  evidence_gaps: string[];
};
type Catalog = {
  sources: Source[];
  labs: Lab[];
  reviewed_on: string;
  lab_directory: string;
  lab_locator: string;
  report_locator: string;
};
type Translate = (english: string, tamil: string) => string;

const labFallback = "https://ejalshakti.gov.in/WQMIS/Main/location_lab";
const districtTamil: Record<string, string> = {
  Dharmapuri: "தருமபுரி",
  Krishnagiri: "கிருஷ்ணகிரி",
  Vellore: "வேலூர்",
  Villupuram: "விழுப்புரம்",
};
const parameterNames: Record<string, [string, string]> = {
  pH: ["pH", "pH"],
  TDS: ["Dissolved solids", "கரைந்த திடப்பொருட்கள்"],
  EC: ["Conductivity", "மின் கடத்துத்திறன்"],
  NO3: ["Nitrate (NO₃)", "நைட்ரேட் (NO₃)"],
  chloride: ["Chloride", "குளோரைடு"],
  fluoride: ["Fluoride", "ஃப்ளூரைடு"],
  fecal_coliform: ["Fecal coliform", "மலக் கோலிஃபார்ம்"],
  ecoli: ["E. coli", "ஈ. கோலை"],
  arsenic: ["Arsenic", "ஆர்சனிக்"],
};
const normalize = (district: string) =>
  /^(viluppuram|vizhuppuram)$/i.test(district) ? "Villupuram" : district;

function SourceCard({
  row,
  t,
  tr,
}: {
  row: Source;
  t: boolean;
  tr: Translate;
}) {
  const name = (k: string) => parameterNames[k]?.[t ? 1 : 0] ?? k;
  return (
    <article className="monitorBox evidenceCard">
      <div className="evidenceMeta">
        <span>
          {row.evidence_status === "historical"
            ? tr("Historical lab report", "வரலாற்று ஆய்வக அறிக்கை")
            : tr("Dated lab report", "தேதியிட்ட ஆய்வக அறிக்கை")}
        </span>
        <span>
          {row.type === "tap"
            ? tr("Municipal tap", "நகராட்சிக் குழாய்")
            : tr(
                "Municipal borewell sample point",
                "நகராட்சி ஆழ்துளை மாதிரி இடம்",
              )}
        </span>
      </div>
      <h3>{t ? row.name_ta : row.name}</h3>
      <p>
        {row.authority} · {t ? districtTamil[row.district] : row.district}
      </p>
      <dl className="evidenceDetails">
        <div>
          <dt>{tr("Sample ID", "மாதிரி எண்")}</dt>
          <dd>{row.sample_id}</dd>
        </div>
        <div>
          <dt>
            {row.collected_on
              ? tr("Collected on", "சேகரித்த தேதி")
              : tr("Tested on", "சோதித்த தேதி")}
          </dt>
          <dd>{row.collected_on ?? row.tested_on}</dd>
        </div>
        <div>
          <dt>{tr("Point named in report", "அறிக்கையில் உள்ள இடம்")}</dt>
          <dd>{row.label}</dd>
        </div>
        <div>
          <dt>{tr("Public access today", "தற்போதைய பொது அணுகல்")}</dt>
          <dd>{tr("Unverified", "உறுதிசெய்யப்படவில்லை")}</dd>
        </div>
      </dl>
      <details>
        <summary>
          {tr("View recorded measurements", "பதிவான அளவுகளைப் பார்க்க")}
        </summary>
        <dl className="evidenceDetails evidenceReadings">
          {row.results.map(({ parameter, value, unit }) => (
            <div key={parameter}>
              <dt>{name(parameter)}</dt>
              <dd>
                {value}
                {unit && " " + unit}
              </dd>
            </div>
          ))}
        </dl>
        {!!row.evidence_gaps.length && (
          <p>
            {tr(
              "No result on this report page for",
              "இந்த அறிக்கைப் பக்கத்தில் முடிவு இல்லை",
            )}{" "}
            {row.evidence_gaps.map(name).join(", ")}.
          </p>
        )}
      </details>
      {row.review_note === "summary_ph_conflict" && (
        <p className="evidenceNote">
          {tr(
            "The report's summary and its listed pH value disagree. Confirm with the laboratory before using this result.",
            "அறிக்கையின் சுருக்கமும் அதில் பதிவான pH அளவும் முரண்படுகின்றன. இந்த முடிவைப் பயன்படுத்தும் முன் ஆய்வகத்திடம் உறுதிசெய்யவும்.",
          )}
        </p>
      )}
      <p className="evidenceFoot">
        {row.report.authority} · {row.report.issued_on}
      </p>
      <a href={row.report.url} target="_blank" rel="noreferrer">
        {tr("Official lab report", "அதிகாரப்பூர்வ ஆய்வக அறிக்கை")} ·{" "}
        {tr("page", "பக்கம்")} {row.page} ↗
      </a>
    </article>
  );
}

export function PublicEvidence({
  t,
  call,
}: {
  t: boolean;
  call: (path: string) => Promise<Catalog | string[]>;
}) {
  const tr: Translate = (en, ta) => (t ? ta : en);
  const [catalog, setCatalog] = useState<Catalog>();
  const [districts, setDistricts] = useState<string[]>([]);
  const [district, setDistrict] = useState("");
  const [query, setQuery] = useState("");
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let mounted = true;
    call("public-evidence")
      .then((report) => {
        if (mounted) setCatalog(report as Catalog);
      })
      .catch(() => {
        if (mounted) setFailed(true);
      });
    call("state/districts")
      .then((items) => {
        if (mounted) setDistricts(items as string[]);
      })
      .catch(() => {});
    return () => {
      mounted = false;
    };
  }, [call]);
  const options = [
    ...new Set([
      ...districts.map(normalize),
      ...(catalog?.sources.map((row) => row.district) ?? []),
      ...(catalog?.labs.map((lab) => lab.district) ?? []),
    ]),
  ].sort();
  const term = query.trim().toLocaleLowerCase();
  const sources =
    catalog?.sources.filter(
      (row) =>
        (!district || row.district === district) &&
        [row.name, row.name_ta, row.sample_id, row.label, row.district].some(
          (text) => text.toLocaleLowerCase().includes(term),
        ),
    ) ?? [];
  const labs =
    catalog?.labs.filter((lab) => !district || lab.district === district) ?? [];
  return (
    <section className="publicEvidence" aria-labelledby="evidence-title">
      <div className="monitorBox evidenceIntro">
        <h2 id="evidence-title">
          {tr("Public water source evidence", "பொது நீர் ஆதாரச் சான்றுகள்")}
        </h2>
        <p>
          {tr(
            "Read the official report for the exact municipal sample point. Each result describes a dated sample. Current water quality and public access remain unverified.",
            "நகராட்சி மாதிரி எடுக்கப்பட்ட அதே இடத்துக்கான அதிகாரப்பூர்வ அறிக்கையைப் பார்க்கவும். ஒவ்வொரு முடிவும் குறிப்பிட்ட தேதியின் மாதிரிக்கு உரியது. இன்றைய நீர்த் தரமும் பொது அணுகலும் உறுதிசெய்யப்படவில்லை.",
          )}
        </p>
        <div className="evidenceFilters">
          <label>
            {tr("District", "மாவட்டம்")}
            <select
              aria-label={tr("Evidence district", "சான்று மாவட்டம்")}
              value={district}
              onChange={(e) => setDistrict(e.target.value)}
            >
              <option value="">{tr("All districts", "அனைத்து மாவட்டங்கள்")}</option>
              {options.map((item) => (
                <option key={item} value={item}>
                  {t ? (districtTamil[item] ?? item) : item}
                </option>
              ))}
            </select>
          </label>
          <label>
            {tr("Name or sample ID", "பெயர் அல்லது மாதிரி எண்")}
            <input value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
        </div>
        {catalog && (
          <p className="evidenceFoot">
            {tr("Catalog reviewed", "பட்டியல் மதிப்பாய்வு")} · {catalog.reviewed_on}
          </p>
        )}
      </div>
      {failed && (
        <p role="alert">
          {tr(
            "Evidence catalog unavailable. The official lab locator is available below.",
            "சான்றுப் பட்டியல் கிடைக்கவில்லை. அதிகாரப்பூர்வ ஆய்வகத் தேடல் கீழே உள்ளது.",
          )}
        </p>
      )}
      {!failed && !catalog && (
        <p role="status">
          {tr("Loading source evidence…", "ஆதாரச் சான்றுகள் ஏற்றப்படுகின்றன…")}
        </p>
      )}
      {catalog && !sources.length && (
        <p className="monitorBox" role="status">
          {tr(
            "No verified report matches this search. Use the official report search or find a testing lab below.",
            "இந்தத் தேடலுக்குப் பொருந்தும் உறுதிசெய்யப்பட்ட அறிக்கை கிடைக்கவில்லை. அதிகாரப்பூர்வ அறிக்கைத் தேடல் அல்லது ஆய்வகத் தேடலைப் பயன்படுத்தவும்.",
          )}
        </p>
      )}
      <div className="evidenceGrid">
        {sources.map((row) => (
          <SourceCard key={row.id} row={row} t={t} tr={tr} />
        ))}
      </div>
      <section className="monitorBox evidenceLabs">
        <h3>
          {tr("Find a water testing lab", "நீர் பரிசோதனை ஆய்வகத்தைத் தேடுங்கள்")}
        </h3>
        {!labs.length && district && catalog && (
          <p>
            {tr(
              "Use the statewide locator for this district.",
              "இந்த மாவட்டத்துக்கு மாநில ஆய்வகத் தேடலைப் பயன்படுத்தவும்.",
            )}
          </p>
        )}
        {!!labs.length && (
          <ul>
            {labs.map((lab) => (
              <li key={lab.district}>
                <strong>{t ? lab.name_ta : lab.name}</strong>
                <span>{lab.address}</span>
              </li>
            ))}
          </ul>
        )}
        <div className="evidenceLinks">
          <a
            href={catalog?.lab_locator ?? labFallback}
            target="_blank"
            rel="noreferrer"
          >
            {tr("JJM lab locator", "JJM ஆய்வகத் தேடல்")} ↗
          </a>
          {catalog && (
            <>
              <a href={catalog.lab_directory} target="_blank" rel="noreferrer">
                {tr("Tamil Nadu lab directory", "தமிழ்நாடு ஆய்வகப் பட்டியல்")} ↗
              </a>
              <a href={catalog.report_locator} target="_blank" rel="noreferrer">
                {tr("JJM test report search", "JJM சோதனை அறிக்கைத் தேடல்")} ↗
              </a>
            </>
          )}
        </div>
      </section>
    </section>
  );
}
