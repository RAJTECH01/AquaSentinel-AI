import { Review, MailStatus } from "./Review";
import { PhaseNine } from "./PhaseNine";
import { Reasons, Evaluation } from "./Explain";
import { PredictionHistory, usePredictionHistory } from "./PredictionHistory";
import React, { useEffect, useState } from "react";

type Props = { t: boolean; call: (path: string, body?: any) => Promise<any> };

export function Prediction({ t, call }: Props) {
  const history = usePredictionHistory();
  const [model, choose] = useState<"v3" | "v4" | "v5">("v3");
  const [stations, setStations] = useState<any[]>([]);
  const [selected, select] = useState("");
  const [result, show] = useState<any>();
  const [error, fail] = useState(false);
  const [busy, wait] = useState(false);
  useEffect(() => {
    call("state/sources")
      .then(setStations)
      .catch(() => fail(true));
  }, []);
  return (
    <>
      <div className="switches">
        {(["v3", "v4", "v5"] as const).map((key) => (
          <button
            key={key}
            disabled={busy}
            aria-pressed={model === key}
            onClick={() => {
              choose(key);
              show(null);
              fail(false);
            }}
          >
            {key === "v3"
              ? t
                ? "V3 · அதிக கண்டறிதல்"
                : "V3 · Higher recall"
              : key === "v4"
                ? t
                  ? "V4 · குறைவான தவறான எச்சரிக்கைகள்"
                  : "V4 · Fewer false alarms"
                : t
                  ? "V5 · அளவுத்திருத்திய நிகழ்தகவு"
                  : "V5 · Calibrated"}
          </button>
        ))}
      </div>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          show(null);
          fail(false);
          wait(true);
          try {
            const prediction = await call("predictions", {
              station: selected,
              model,
            });
            show(prediction);
            history.append(prediction);
          } catch {
            fail(true);
          } finally {
            wait(false);
          }
        }}
      >
        <label>
          {t ? "கண்காணிப்பு நிலையம்" : "Monitoring station"}
          <select
            required
            disabled={busy}
            value={selected}
            onChange={(e) => {
              select(e.target.value);
              show(null);
              fail(false);
            }}
          >
            <option value="">
              {t ? "நிலையத்தைத் தேர்வு செய்க" : "Choose a station"}
            </option>
            {stations.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name} · {r.district} · {r.id}
              </option>
            ))}
          </select>
        </label>
        <button disabled={!selected || busy}>
          {busy ? "…" : t ? "ஆய்வுக் கணிப்பு" : "Run research prediction"}
        </button>
        {error && (
          <p role="alert">
            {t
              ? "நிலையத் தரவு அல்லது சமீபத்திய நைட்ரேட் அளவு கிடைக்கவில்லை."
              : "Station data or latest nitrate unavailable. Check the connection and station."}
          </p>
        )}
        {result && (
          <div role="status">
            <p>
              {t ? "கடைசி பதிவு" : "Last observation"} · {result.as_of} · NO₃{" "}
              {result.measured_no3} mg/L
            </p>
            <strong>
              {t
                ? "அடுத்த மாதிரியில் NO₃ > 45 mg/L எனக் கணிப்பா?"
                : "Predicted NO₃ above 45 mg/L at next sample?"}{" "}
              {result.predicted_exceedance
                ? t
                  ? "ஆம்"
                  : "Yes"
                : t
                  ? "இல்லை"
                  : "No"}
            </strong>
            {typeof result.probability === "number" ? (
              <p className="v5Probability">
                {result.version} ·{" "}
                {t ? "வரம்பு மீறும் நிகழ்தகவு" : "Estimated exceedance probability"}{" "}
                {(result.probability * 100).toFixed(1)}% ·{" "}
                {t ? "முடிவு வரம்பு" : "Decision cutoff"}{" "}
                {(result.cutoff * 100).toFixed(0)}%
              </p>
            ) : (
              <p>
                {result.version} · {t ? "மதிப்பெண்" : "Score"}{" "}
                {result.score.toFixed(3)} · {t ? "வரம்பு" : "Cutoff"}{" "}
                {result.cutoff}
              </p>
            )}
          </div>
        )}
        <small>
          {model === "v5"
            ? t
              ? "வரலாற்றுத் தரவின் அடிப்படையில் அடுத்த மாதிரிக்கான ஆய்வுக் கணிப்பு. அலகுகள் ஊகிக்கப்பட்டவை. தற்போதைய குடிநீர் பாதுகாப்பை அறிய ஆய்வகச் சோதனை தேவை."
              : "Retrospective research estimate for the next sample. Units are assumed. Current drinking water safety requires laboratory testing."
            : t
              ? "2020–23 வரலாற்று ஆய்வு மட்டும். அலகுகள் ஊகிக்கப்பட்டவை. இது நிகழ்தகவோ இன்றைய குடிநீர் பாதுகாப்பு மதிப்பீடோ அல்ல."
              : "Historical research only (2020–23). Assumed units. The score is uncalibrated. It cannot establish current drinking water safety."}
        </small>
      </form>
      {result?.explanation && (
        <Reasons
          key={result.station + result.version}
          info={result.explanation}
          t={t}
        />
      )}
      {model === "v5" ? (
        <PhaseNine t={t} call={call} />
      ) : (
        <Evaluation t={t} model={model} call={call} />
      )}
      <PredictionHistory history={history} busy={busy} t={t} />
    </>
  );
}

export function Datasets({
  t,
  call,
  token,
  api,
}: Props & { token: string; api: string }) {
  const [file, choose] = useState<File>();
  const [history, list] = useState<any[]>([]);
  const [message, say] = useState("");
  const [preview, check] = useState(false);
  const [busy, wait] = useState(false);
  const [problem, warn] = useState("");
  const failed = t
    ? "தரவு கிடைக்கவில்லை. மீண்டும் உள்நுழைந்து முயலவும்."
    : "Storage unavailable or session expired. Sign in and retry.";
  const refresh = () =>
    call("admin/datasets")
      .then(list)
      .catch(() => warn(failed));
  useEffect(() => {
    if (token) void refresh();
  }, [token]);
  if (!token)
    return (
      <a href="#/login">
        {t
          ? "CSV பதிவேற்ற நிர்வாகியாக உள்நுழையவும்"
          : "Sign in as admin to upload CSV"}
      </a>
    );
  const header =
    "station,date,latitude,longitude,EC,pH,TDS,NO3,chloride,fluoride";
  async function submit() {
    if (!file) return;
    wait(true);
    warn("");
    say("");
    try {
      const response = await fetch(
        api +
          "/api/admin/datasets?filename=" +
          encodeURIComponent(file.name) +
          "&preview=" +
          !preview,
        {
          method: "POST",
          redirect: "error",
          headers: {
            Authorization: "Bearer " + token,
            "Content-Type": "text/csv",
          },
          body: file,
        },
      );
      const data = await response.json();
      if (!response.ok) {
        check(false);
        warn(
          Array.isArray(data.detail)
            ? data.detail
                .map((r: any) => (r.row ? "#" + r.row + " " + r.error : r.msg))
                .join(" · ")
            : data.detail || failed,
        );
        return;
      }
      say(
        data.row_count +
          " · " +
          (data.preview
            ? t
              ? "சரிபார்க்கப்பட்டது"
              : "Rows validated"
            : data.duplicate
              ? t
                ? "ஏற்கனவே உள்ளது"
                : "Already imported"
              : t
                ? "சேமிக்கப்பட்டது"
                : "Rows saved"),
      );
      check(data.preview);
      if (!data.preview) await refresh();
    } catch {
      warn(failed);
    } finally {
      wait(false);
    }
  }
  return (
    <div className="imports">
      <h3>{t ? "நிர்வாகத் தரவுகள்" : "Admin datasets"}</h3>
      <p>
        {t
          ? "புதிய பதிவுகள் மதிப்பாய்வுக்காகக் காத்திருக்கும். ஒப்புதல் அளித்தால் சுருக்கம் மட்டும் வெளியிடப்படும்."
          : "Uploads start pending. Only approved summaries appear on the dashboard. Leave unknown measurements blank."}
      </p>
      <p>
        UTF-8 · 2 MiB · ≤ 5,000 · YYYY-MM-DD · EC µS/cm · pH · TDS, NO₃, Cl, F
        mg/L
      </p>
      <a
        href={
          "data:text/csv;charset=utf-8," + encodeURIComponent(header + "\n")
        }
        download="AquaSentinel-template.csv"
      >
        {t ? "CSV மாதிரி" : "Download CSV template"}
      </a>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <input
          aria-label="CSV"
          type="file"
          accept=".csv"
          disabled={busy}
          onChange={(e) => {
            choose(e.target.files?.[0]);
            check(false);
            warn("");
            say("");
          }}
        />
        <button disabled={!file || busy}>
          {busy
            ? "…"
            : preview
              ? t
                ? "சேமி"
                : "Import validated rows"
              : t
                ? "சரிபார்"
                : "Validate CSV"}
        </button>
      </form>
      <p role="status">{message}</p>
      {problem && <p role="alert">{problem}</p>}
      <MailStatus t={t} call={call} />
      {history.map((r) => (
        <div className="row" key={r.id}>
          {r.filename} · {r.created_at.slice(0, 10)} · {r.row_count}{" "}
          {t ? "பதிவுகள்" : "rows"}{" "}
          <button
            onClick={async () => {
              try {
                const rows = await call("admin/datasets/" + r.id);
                const link = document.createElement("a");
                link.href = URL.createObjectURL(
                  new Blob([JSON.stringify(rows, null, 2)], {
                    type: "application/json",
                  }),
                );
                link.download = r.id + ".json";
                link.click();
                setTimeout(() => URL.revokeObjectURL(link.href), 3000);
              } catch {
                warn(failed);
              }
            }}
          >
            JSON ↓
          </button>
          <Review key={r.status} r={r} t={t} call={call} refresh={refresh} />
        </div>
      ))}
    </div>
  );
}
