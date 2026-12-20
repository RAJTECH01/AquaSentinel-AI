import React, { useState, useEffect } from "react";
import { History, Trash2 } from "lucide-react";

type Run = {
  station: string;
  as_of: string;
  measured_no3: number;
  version: string;
  score: number;
  cutoff: number;
  predicted_exceedance: boolean;
  runAt: string;
};
const key = "aquasentinel.nitrateHistory.v1";
const maxRuns = 50;
function read() {
  try {
    const entries = JSON.parse(localStorage.getItem(key) || "[]");
    if (!Array.isArray(entries)) return [];
    return entries
      .filter(
        (r: any) =>
          r &&
          typeof r.station === "string" &&
          typeof r.version === "string" &&
          typeof r.as_of === "string" &&
          Number.isFinite(Date.parse(r.runAt)) &&
          Number.isFinite(r.measured_no3) &&
          Number.isFinite(r.score) &&
          Number.isFinite(r.cutoff) &&
          typeof r.predicted_exceedance === "boolean",
      )
      .slice(0, maxRuns) as Run[];
  } catch {
    return [];
  }
}

export function usePredictionHistory() {
  const [runs, set] = useState<Run[]>(read);
  const [temporary, warn] = useState(false);
  useEffect(() => {
    const sync = (e: StorageEvent) => {
      if (e.key === key || e.key === null) {
        set(read());
        warn(false);
      }
    };
    window.addEventListener("storage", sync);
    return () => window.removeEventListener("storage", sync);
  }, []);
  function append(result: Omit<Run, "runAt">) {
    const {
      station,
      as_of,
      measured_no3,
      version,
      score,
      cutoff,
      predicted_exceedance,
    } = result;
    const run = {
      station,
      as_of,
      measured_no3,
      version,
      score,
      cutoff,
      predicted_exceedance,
      runAt: new Date().toISOString(),
    };
    const next = [run, ...(temporary ? runs : read())].slice(0, maxRuns);
    set(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
      warn(false);
    } catch {
      warn(true);
    }
  }
  function clear() {
    try {
      localStorage.removeItem(key);
      set([]);
      warn(false);
    } catch {
      warn(true);
    }
  }
  return { runs, temporary, append, clear };
}

export function PredictionHistory({
  history,
  t,
  busy,
}: {
  history: ReturnType<typeof usePredictionHistory>;
  t: boolean;
  busy: boolean;
}) {
  const { runs, clear, temporary } = history;
  const [filter, F] = useState("");
  const [confirm, C] = useState(false);
  const stations = [...new Set(runs.map((r) => r.station))].sort();
  const active = stations.includes(filter) ? filter : "";
  const matches = runs.filter((r) => !active || r.station === active);
  const tr = (en: string, ta: string) => (t ? ta : en);
  return (
    <div className="monitorBox runHistory">
      <h3>
        <History size={19} /> {tr("Prediction history", "கணிப்பு வரலாறு")} ·{" "}
        {matches.length}
      </h3>
      <p>
        {tr(
          "Last 50 successful runs on this browser. Times are local. Scores are research estimates, not safety ratings.",
          "இந்த உலாவியில் கடைசி 50 வெற்றிகரமான கணிப்புகள் மட்டும். உள்ளூர் நேரம். ஆய்வு மதிப்பெண்கள் குடிநீர் பாதுகாப்பை உறுதிப்படுத்தாது.",
        )}
      </p>
      {temporary && (
        <p role="alert">
          {tr(
            "Browser storage unavailable. Changes may be lost on reload.",
            "உலாவியில் சேமிக்க இயலவில்லை. மீண்டும் ஏற்றும்போது மாற்றங்கள் இழக்கப்படலாம்.",
          )}
        </p>
      )}
      {runs.length === 0 ? (
        <p>
          {tr(
            "Run a prediction above to see it here.",
            "மேலே கணிப்பை இயக்கினால் முடிவு இங்கு தோன்றும்.",
          )}
        </p>
      ) : (
        <>
          <div className="switches">
            <select
              aria-label={tr(
                "Filter history by station",
                "நிலைய வாரியான கணிப்புகள்",
              )}
              value={active}
              onChange={(e) => F(e.target.value)}
            >
              <option value="">{tr("All stations", "அனைத்து நிலையங்கள்")}</option>
              {stations.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
            {confirm ? (
              <>
                <span>
                  {tr(
                    "Delete all runs on this browser?",
                    "இந்த உலாவியிலுள்ள அனைத்து கணிப்புகளையும் நீக்கவா?",
                  )}
                </span>
                <button
                  disabled={busy}
                  onClick={() => {
                    clear();
                    C(false);
                    F("");
                  }}
                >
                  {tr("Delete all", "அனைத்தையும் நீக்கு")}
                </button>
                <button onClick={() => C(false)}>
                  {tr("Cancel", "ரத்து செய்")}
                </button>
              </>
            ) : (
              <button disabled={busy} onClick={() => C(true)}>
                <Trash2 size={16} />
                {tr("Clear history", "வரலாற்றை நீக்கு")}
              </button>
            )}
          </div>
          {matches.map((r) => (
            <details key={r.runAt + r.station}>
              <summary>
                <b>{r.station}</b> ·{" "}
                {new Date(r.runAt).toLocaleString(t ? "ta-IN" : "en-IN")} ·{" "}
                {r.version === "nitrate-v5"
                  ? tr("Probability", "நிகழ்தகவு") +
                    " " +
                    (r.score * 100).toFixed(1) +
                    "%"
                  : tr("Score", "மதிப்பெண்") + " " + r.score.toFixed(3)}
              </summary>
              <p>
                {tr(
                  "Latest measurement at prediction time",
                  "கணிப்பின்போது கடைசி அளவீடு",
                )}{" "}
                · {r.as_of} · NO₃ {r.measured_no3} mg/L
              </p>
              <p>
                <b>
                  {tr(
                    "Next sample above 45 mg/L?",
                    "அடுத்த மாதிரி 45 mg/L ஐ மீறுமா?",
                  )}{" "}
                  {r.predicted_exceedance ? tr("Yes", "ஆம்") : tr("No", "இல்லை")}
                </b>{" "}
                · {tr("Cutoff", "வரம்பு")}{" "}
                {r.version === "nitrate-v5"
                  ? (100 * r.cutoff).toFixed(0) + "%"
                  : r.cutoff}{" "}
                · {r.version}
              </p>
              <a href={"#/sources/" + encodeURIComponent(r.station)}>
                {tr("View station measurements", "நிலைய அளவீடுகள்")} ↗
              </a>
            </details>
          ))}
        </>
      )}
    </div>
  );
}
