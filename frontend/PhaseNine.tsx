import React, { useEffect, useState } from "react";
import { label } from "./Explain";
import "./phase9.css";

type Translator = (english: string, tamil: string) => string;
type DriftStatus = "low" | "watch" | "high" | "insufficient";

export type Drift = {
  n: number;
  minimum: number;
  reference_n: number;
  reference_year: number;
  thresholds: { watch: number; high: number };
  features: Record<
    string,
    { psi: number | null; status: DriftStatus; valid: number; missing: number }
  >;
  later_outcomes?: {
    n: number;
    positives: number;
    after: string;
    brier: number | null;
    predicted: number | null;
    observed: number | null;
  };
};

type Metrics = {
  cutoff: number;
  precision: number;
  recall: number;
  f1: number;
  average_precision: number;
  brier: number;
  ece: number;
  bins: { bin: number; n: number; mean: number; observed: number }[];
};
type Cohort = { n: number; positives: number; models: Record<Model, Metrics> };
const cohorts = ["temporal", "station_disjoint", "followup"] as const;
const models = ["hist", "xgboost", "raw", "v5"] as const;
type Model = (typeof models)[number];
type Report = Record<(typeof cohorts)[number], Cohort> & {
  drift: Record<string, Drift>;
  importance: { group: string; drop: number }[];
};

const percent = (value: number) => (100 * value).toFixed(2) + "%";
const count = (value: number) => value.toLocaleString("en-IN");

export function DriftPanel({ stats, tr }: { stats: Drift; tr: Translator }) {
  const statuses: Record<DriftStatus, string> = {
    high: tr("High", "அதிகம்"),
    watch: tr("Watch", "கவனிக்கவும்"),
    low: tr("Low", "குறைவு"),
    insufficient: tr("Insufficient data", "தரவு போதவில்லை"),
  };
  const outcomes = stats.later_outcomes;
  return (
    <section className="monitorBox phase9Drift">
      <h3>{tr("Model drift", "மாதிரி தரவுப் பகிர்வு மாற்றம்")}</h3>
      <p>
        {count(stats.n)} {tr("stations", "நிலையங்கள்")} · {stats.reference_year}{" "}
        {tr("reference", "அடிப்படை")} · {count(stats.reference_n)}{" "}
        {tr("stations", "நிலையங்கள்")}
      </p>
      <div
        className="phase9Scroll"
        tabIndex={0}
        aria-label={tr("Drift metrics", "பகிர்வு மாற்ற அளவுகள்")}
      >
        <table>
          <thead>
            <tr>
              <th scope="col">{tr("Feature", "காரணி")}</th>
              <th scope="col">PSI</th>
              <th scope="col">{tr("Status", "நிலை")}</th>
              <th scope="col">{tr("Valid", "செல்லும் பதிவுகள்")}</th>
              <th scope="col">{tr("Missing", "பதிவு இல்லை")}</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(stats.features).map(([key, item]) => (
              <tr key={key}>
                <th scope="row">
                  {key === "score"
                    ? tr("V5 probability", "V5 நிகழ்தகவு")
                    : key === "NO3"
                      ? "NO₃"
                      : key === "chloride"
                        ? tr("Chloride", "குளோரைடு")
                        : key === "fluoride"
                          ? tr("Fluoride", "ஃப்ளூரைடு")
                          : key}
                </th>
                <td>{item.psi === null ? "—" : item.psi.toFixed(3)}</td>
                <td>
                  <span className={"phase9Status " + item.status}>
                    {statuses[item.status]}
                  </span>
                </td>
                <td>{count(item.valid)}</td>
                <td>{count(item.missing)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>
        {tr(
          `PSI compares distributions. Watch ≥ ${stats.thresholds.watch}, high ≥ ${stats.thresholds.high}. At least ${stats.minimum} usable values per group. Sampling coverage and missing readings can affect PSI.`,
          `PSI தரவுப் பகிர்வுகளை ஒப்பிடுகிறது. கவனம் ≥ ${stats.thresholds.watch}, அதிகம் ≥ ${stats.thresholds.high}. ஒவ்வொரு குழுவிலும் குறைந்தது ${stats.minimum} செல்லும் பதிவுகள் தேவை. மாதிரி எடுப்பு மற்றும் விடுபட்ட பதிவுகள் PSI-ஐ மாற்றலாம்.`,
        )}
      </p>
      {outcomes && (
        <div>
          <h4>{tr("Later measured outcomes", "பின்னர் அளவிடப்பட்ட முடிவுகள்")}</h4>
          <p>
            {outcomes.n} {tr("matched pairs", "பொருந்திய இணைகள்")} ·{" "}
            {outcomes.positives} {tr("exceedances", "வரம்பு மீறல்கள்")} ·{" "}
            {tr("after", "தேதிக்குப் பின்")} {outcomes.after}
          </p>
          <p>
            {outcomes.brier !== null &&
            outcomes.predicted !== null &&
            outcomes.observed !== null
              ? `Brier ${outcomes.brier.toFixed(4)} · ${tr("Mean prediction", "சராசரிக் கணிப்பு")} ${percent(outcomes.predicted)} · ${tr("Observed", "அளவிடப்பட்டது")} ${percent(outcomes.observed)}`
              : tr(
                  "Performance requires at least 100 matched station pairs with both outcome classes.",
                  "செயல்திறனை மதிப்பிட இரு வகை முடிவுகளும் குறைந்தது 100 நிலைய இணைகளும் தேவை.",
                )}
          </p>
        </div>
      )}
    </section>
  );
}

export function PhaseNine({
  t,
  call,
}: {
  t: boolean;
  call: (path: string) => Promise<Report>;
}) {
  const tr: Translator = (en, ta) => (t ? ta : en);
  const [report, setReport] = useState<Report>();
  const [failed, setFailed] = useState(false);
  const [cohort, choose] = useState<(typeof cohorts)[number]>("temporal");
  const [year, setYear] = useState("2024");
  useEffect(() => {
    let current = true;
    call("ml/validation?model=v5")
      .then((data) => {
        if (current) setReport(data);
      })
      .catch(() => {
        if (current) setFailed(true);
      });
    return () => {
      current = false;
    };
  }, [call]);

  if (failed)
    return (
      <p role="alert">
        {tr("V5 validation unavailable.", "V5 சரிபார்ப்பு கிடைக்கவில்லை.")}
      </p>
    );
  if (!report)
    return (
      <p role="status">
        {tr("Loading V5 validation…", "V5 சரிபார்ப்புத் தரவு ஏற்றப்படுகிறது…")}
      </p>
    );

  const names = {
    temporal: tr("Later years", "பிந்தைய ஆண்டுகள்"),
    station_disjoint: tr("Unseen stations", "புதிய நிலையங்கள்"),
    followup: tr("Follow-up visits", "அடுத்தகட்ட மாதிரிகள்"),
  };
  const notes = {
    temporal: tr(
      "First eligible later visit per station from the same government network.",
      "அதே அரசுத் தரவுத் தொகுப்பில் ஒவ்வொரு நிலையத்திலும் தகுதியான முதல் பிந்தைய மாதிரி.",
    ),
    station_disjoint: tr(
      "Separate model fit and calibration excluded all holdout stations. Results come from the same government network.",
      "தனியாகப் பயிற்சியும் அளவுத்திருத்தமும் செய்தபோது இந்தச் சோதனை நிலையங்கள் விலக்கப்பட்டன. முடிவுகள் அதே அரசுத் தரவுத் தொகுப்பிலிருந்து வந்தவை.",
    ),
    followup: tr(
      "Small exploratory cohort using a subsequent visit. Results have high uncertainty.",
      "அடுத்த மாதிரியைப் பயன்படுத்தும் சிறிய ஆய்வுக் குழு. முடிவுகளில் அதிக நிச்சயமின்மை உள்ளது.",
    ),
  };
  const modelLabels = {
    hist: tr("Histogram boosting", "ஹிஸ்டோகிராம் பூஸ்டிங்"),
    xgboost: "XGBoost",
    raw: tr("Raw ensemble", "அளவுத்திருத்தமில்லாத கூட்டு மாதிரி"),
    v5: tr("V5 calibrated", "அளவுத்திருத்திய V5"),
  };
  const selected = report[cohort];
  return (
    <>
      <section className="monitorBox phase9Validation">
        <h3>
          {tr("Model comparison and validation", "மாதிரி ஒப்பீடும் சரிபார்ப்பும்")}
        </h3>
        <div className="switches">
          {cohorts.map((key) => (
            <button
              key={key}
              type="button"
              aria-pressed={key === cohort}
              onClick={() => choose(key)}
            >
              {names[key]}
            </button>
          ))}
        </div>
        <p>
          {count(selected.n)} {tr("pairs", "இணைகள்")} ·{" "}
          {count(selected.positives)} {tr("exceedances", "வரம்பு மீறல்கள்")}.{" "}
          {notes[cohort]}
        </p>
        <div
          className="phase9Scroll"
          tabIndex={0}
          aria-label={tr("Model metrics", "மாதிரிச் செயல்திறன் அளவுகள்")}
        >
          <table>
            <thead>
              <tr>
                <th scope="col">{tr("Model", "மாதிரி")}</th>
                <th scope="col">F1</th>
                <th scope="col">{tr("Recall", "கண்டறிதல் விகிதம்")}</th>
                <th scope="col">{tr("Precision", "துல்லியம்")}</th>
                <th scope="col">AP</th>
                <th scope="col">Brier</th>
                <th scope="col">ECE</th>
                <th scope="col">{tr("Cutoff", "வரம்பு")}</th>
              </tr>
            </thead>
            <tbody>
              {models.map((key) => {
                const m = selected.models[key];
                return (
                  <tr key={key}>
                    <th scope="row">{modelLabels[key]}</th>
                    <td>{percent(m.f1)}</td>
                    <td>{percent(m.recall)}</td>
                    <td>{percent(m.precision)}</td>
                    <td>{percent(m.average_precision)}</td>
                    <td>{m.brier.toFixed(4)}</td>
                    <td>{percent(m.ece)}</td>
                    <td>{m.cutoff}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p>
          {tr(
            "AP is average precision. Lower Brier and expected calibration error (ECE) indicate better probability estimates on this cohort.",
            "AP என்பது சராசரித் துல்லியம். குறைந்த Brier மற்றும் எதிர்பார்க்கப்படும் அளவுத்திருத்தப் பிழை (ECE) இந்தக் குழுவில் மேம்பட்ட நிகழ்தகவைக் குறிக்கின்றன.",
          )}
        </p>
        <details>
          <summary>
            {tr(
              "Calibration by probability range",
              "நிகழ்தகவு வரம்பு வாரியான அளவுத்திருத்தம்",
            )}
          </summary>
          <div
            className="phase9Scroll"
            tabIndex={0}
            aria-label={tr("Calibration ranges", "அளவுத்திருத்த வரம்புகள்")}
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">{tr("Range", "வரம்பு")}</th>
                  <th scope="col">{tr("Pairs", "இணைகள்")}</th>
                  <th scope="col">{tr("Mean prediction", "சராசரிக் கணிப்பு")}</th>
                  <th scope="col">{tr("Observed", "அளவிடப்பட்டது")}</th>
                </tr>
              </thead>
              <tbody>
                {selected.models.v5.bins.map((row) => (
                  <tr key={row.bin}>
                    <th scope="row">
                      {row.bin * 10}–{(row.bin + 1) * 10}%
                    </th>
                    <td>{count(row.n)}</td>
                    <td>{percent(row.mean)}</td>
                    <td>{percent(row.observed)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </section>
      <section className="monitorBox importance">
        <h3>{tr("Feature importance", "காரணிகளின் முக்கியத்துவம்")} · V5</h3>
        <p>
          {tr(
            "Average drop in precision–recall performance after shuffling each feature group on the later-year cohort.",
            "பிந்தைய ஆண்டுகளின் தரவில் ஒவ்வொரு காரணிக் குழுவையும் கலக்கிய பின் துல்லியம்–கண்டறிதல் செயல்திறனில் சராசரிக் குறைவு.",
          )}
        </p>
        {report.importance.map(({ group, drop }) => (
          <div className="effect" key={group}>
            <span>{label(group, t)}</span>
            <b>{drop.toFixed(4)}</b>
          </div>
        ))}
      </section>
      <div className="switches">
        {Object.keys(report.drift).map((key) => (
          <button
            type="button"
            aria-pressed={key === year}
            key={key}
            onClick={() => setYear(key)}
          >
            {tr("Drift", "பகிர்வு மாற்றம்")} · {key}
          </button>
        ))}
      </div>
      <DriftPanel stats={report.drift[year]} tr={tr} />
    </>
  );
}
