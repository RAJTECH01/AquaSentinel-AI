import React, { useEffect, useState } from "react";
import "./explain.css";

const labels: Record<string, [string, string]> = {
  nitrate: ["Nitrate & history", "நைட்ரேட் வரலாறு"],
  location: ["Coordinates", "இருப்பிடம்"],
  season: ["Month", "மாதம்"],
  conductivity: ["EC & dissolved solids", "EC மற்றும் கரைந்த திடப்பொருட்கள்"],
  chloride: ["Chloride", "குளோரைடு"],
  fluoride: ["Fluoride", "ஃப்ளூரைடு"],
  NO3: ["Latest nitrate", "கடைசி நைட்ரேட்"],
  month: ["Sample month", "மாதிரி மாதம்"],
  visits: ["Nitrate readings", "நைட்ரேட் பதிவுகள்"],
  mean: ["Mean nitrate", "சராசரி நைட்ரேட்"],
  median: ["Median nitrate", "நைட்ரேட் இடைநிலை"],
  fraction_above: ["Share above 45", "45க்கு மேல் உள்ள பங்கு"],
  recent_mean: ["Last three mean", "கடைசி மூன்றின் சராசரி"],
  change: ["Nitrate change", "நைட்ரேட் மாற்றம்"],
  latitude: ["Latitude", "அட்சரேகை"],
  longitude: ["Longitude", "தீர்க்கரேகை"],
  minimum: ["Lowest nitrate", "குறைந்த நைட்ரேட்"],
  maximum: ["Highest nitrate", "அதிக நைட்ரேட்"],
  spread: ["Nitrate standard deviation", "நைட்ரேட் திட்ட விலக்கம்"],
  previous: ["Previous nitrate", "முந்தைய நைட்ரேட்"],
  opposite_season: ["Other half-year mean", "மற்ற அரையாண்டின் சராசரி"],
  weighted_mean: [
    "Recency-weighted nitrate",
    "சமீபத்திய பதிவுகளுக்கு அதிக எடையுள்ள சராசரி",
  ],
  ratio: ["NO₃ / EC", "NO₃ / EC"],
  recent_fraction: [
    "Last three share above 45",
    "கடைசி மூன்றில் 45க்கு மேல் உள்ள பங்கு",
  ],
  ec_change: ["EC change", "EC மாற்றம்"],
};
export const label = (key: string, t: boolean) =>
  labels[key]?.[t ? 1 : 0] || key;
const pct = (p: number) => (100 * p).toFixed(2) + "%";
const signed = (n: number) => (n > 0 ? "+" : "") + n.toFixed(3);
type Change = { feature: string; value: number | null; delta: number };
type Explanation = {
  contributions: Change[];
  baseline: number;
  raw_score: number;
};
type Scores = {
  precision: number;
  recall: number;
  f1: number;
  average_precision: number;
  confusion: number[][];
};
type Group = { group: string; drop: number; sd: number };
type Report = {
  n: number;
  positives: number;
  importance: Record<string, Group[]>;
  v3: Scores;
  v4: Scores;
  baseline: Scores;
  audit: Record<string, number>;
  f1_delta_v3_ci: number[];
  station_disjoint: { n: number; model: Scores; baseline: Scores };
};

export function Reasons({ info, t }: { info: Explanation; t: boolean }) {
  const [all, expand] = useState(false);
  const rows = info.contributions;
  const max = Math.max(...rows.map((r) => Math.abs(r.delta)), 1e-8);
  return (
    <div className="monitorBox reasons">
      <h3>{t ? "இந்த மதிப்பெண் ஏன்?" : "What moved this score?"}</h3>
      <p>
        {t
          ? "மாதிரியின் தொடக்க மதிப்பிலிருந்து ஒவ்வொரு காரணியும் ஏற்படுத்திய மாற்றம் (log odds). வலது உயர்வு, இடது குறைவு. இவை காரண விளைவுகளை நிரூபிக்காது."
          : "Each bar shows a feature’s contribution along the decision paths, in log odds. Right raises the score and left lowers it. These associations do not establish causes."}
      </p>
      {(all ? rows : rows.slice(0, 5)).map((row) => (
        <div className="effect" key={row.feature}>
          <span>
            {label(row.feature, t)} ·{" "}
            {row.value === null
              ? t
                ? "பதிவு இல்லை"
                : "missing"
              : Number(row.value.toFixed(3))}
          </span>
          <b>{signed(row.delta)}</b>
          <div className="axis">
            <span
              style={{
                width: (Math.abs(row.delta) * 50) / max + "%",
                ...(row.delta >= 0
                  ? { left: "50%" }
                  : { right: "50%", background: "#df9858" }),
              }}
            />
          </div>
        </div>
      ))}
      {rows.length > 5 && (
        <button onClick={() => expand(!all)}>
          {all
            ? t
              ? "சுருக்கு"
              : "Show less"
            : t
              ? "அனைத்து காரணிகள்"
              : "All contributing features"}
        </button>
      )}
      <p>
        {t ? "தொடக்க மதிப்பு" : "Base log odds"} {info.baseline.toFixed(3)} →{" "}
        {t ? "இறுதி மதிப்பு" : "Final log odds"} {info.raw_score.toFixed(3)}
      </p>
    </div>
  );
}

export function Evaluation({
  t,
  model,
  call,
}: {
  t: boolean;
  model: "v3" | "v4";
  call: (path: string) => Promise<Report>;
}) {
  const [report, set] = useState<Report>();
  const [error, fail] = useState(false);
  const [retry, R] = useState(0);
  useEffect(() => {
    fail(false);
    call("ml/validation")
      .then(set)
      .catch(() => fail(true));
  }, [retry]);
  if (error)
    return (
      <button onClick={() => R(retry + 1)}>
        {t ? "மதிப்பீட்டை மீண்டும் ஏற்று" : "Retry validation results"}
      </button>
    );
  if (!report) return <p>…</p>;
  const tr = (a: string, b: string) => (t ? b : a);
  const groups = report.importance[model];
  const test = report.station_disjoint;
  const metrics: [string, (s: Scores) => string | number][] = [
    [tr("Precision", "துல்லியம்"), (s) => pct(s.precision)],
    [tr("Recall", "கண்டறிதல்"), (s) => pct(s.recall)],
    ["F1", (s) => pct(s.f1)],
    [
      tr("Average precision", "சராசரி துல்லியம்"),
      (s) => pct(s.average_precision),
    ],
    [tr("False alarms", "தவறான எச்சரிக்கைகள்"), (s) => s.confusion[0][1]],
    [tr("Misses", "விடுபட்டவை"), (s) => s.confusion[1][0]],
  ];
  return (
    <div className="monitorGrid evaluation">
      <div className="monitorBox">
        <h3>{tr("Later-year validation", "பிந்தைய ஆண்டு மதிப்பீடு")}</h3>
        <p>
          {report.n.toLocaleString()}{" "}
          {tr(
            "stations · first later sample only",
            "நிலையங்கள் · அடுத்த முதல் மாதிரி மட்டும்",
          )}{" "}
          · {report.positives} {tr("above 45", "வரம்பு மீறல்கள்")}
        </p>
        <p>
          2024 · {report.audit["2024"]} / 2025 · {report.audit["2025"]}.{" "}
          {tr(
            "Same monitoring network. Baseline repeats the last measured status.",
            "அதே கண்காணிப்பு வலையமைப்பு. கடைசி அளவீட்டின் நிலையே அடிப்படை கணிப்பு.",
          )}
        </p>
        <table>
          <thead>
            <tr>
              <th>{tr("Metric", "அளவீடு")}</th>
              <th>{tr("Prior", "முந்தைய நிலை")}</th>
              <th>V3</th>
              <th>V4</th>
            </tr>
          </thead>
          <tbody>
            {metrics.map(([name, get]) => (
              <tr key={name}>
                <th>{name}</th>
                <td>{get(report.baseline)}</td>
                <td className={model === "v3" ? "chosen" : ""}>
                  {get(report.v3)}
                </td>
                <td className={model === "v4" ? "chosen" : ""}>
                  {get(report.v4)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p>
          {tr(
            "V4 reduced false alarms but missed more exceedances. Its F1 advantage is uncertain.",
            "V4 இல் தவறான எச்சரிக்கைகள் குறைந்தாலும் அதிக மீறல்கள் விடுபட்டன. F1 முன்னேற்றம் உறுதியில்லை.",
          )}
        </p>
        <details>
          <summary>
            {tr(
              "Uncertainty and unseen stations",
              "நிச்சயமின்மையும் புதிய நிலையங்களும்",
            )}
          </summary>
          <p>
            V4 − V3 · F1 · 95% CI ·{" "}
            {report.f1_delta_v3_ci.map((p) => (100 * p).toFixed(2)).join(" … ")}{" "}
            {tr("percentage points", "சதவீதப் புள்ளிகள்")}
          </p>
          <p>
            {test.n}{" "}
            {tr(
              "stations excluded from tuning and training a separate V4 fit.",
              "நிலையங்களைத் தவிர்த்து தனியாகப் பயிற்சி அளிக்கப்பட்ட V4 மாதிரி.",
            )}{" "}
            F1 · V4 {pct(test.model.f1)} / {tr("Prior", "அடிப்படை")}{" "}
            {pct(test.baseline.f1)}
          </p>
        </details>
      </div>
      <div className="monitorBox importance">
        <h3>
          {tr("Feature importance", "காரணிகளின் முக்கியத்துவம்")} ·{" "}
          {model.toUpperCase()}
        </h3>
        <p>
          {tr(
            "Drop in average precision when a group is shuffled, in percentage points. Mean ± standard deviation over 15 repeats.",
            "ஒரு குழுவின் மதிப்புகளைக் கலந்த பின் சராசரி துல்லியத்தின் சரிவு, சதவீதப் புள்ளிகளில். 15 சுற்றுகளின் சராசரி ± திட்ட விலக்கம்.",
          )}
        </p>
        {groups.map((g) => (
          <div className="effect" key={g.group}>
            <span>{label(g.group, t)}</span>
            <b>
              {(g.drop * 100).toFixed(2)} ± {(g.sd * 100).toFixed(2)}
            </b>
            <progress
              aria-label={label(g.group, t)}
              value={Math.max(0, g.drop)}
              max={groups[0].drop}
            />
          </div>
        ))}
        <p>
          {tr(
            "Near-zero or negative changes give little evidence of a useful contribution on this sample.",
            "பூஜ்யத்திற்கு அருகிலோ எதிர்மறையாகவோ உள்ள மாற்றங்கள் இந்த மாதிரியில் பயனை உறுதிப்படுத்தவில்லை.",
          )}
        </p>
      </div>
    </div>
  );
}
