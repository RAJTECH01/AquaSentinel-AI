import React, { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import { ClipboardCheck, Activity, Database, MapPin } from "lucide-react";
import "./quality.css";
import { DriftPanel, type Drift } from "./PhaseNine";

type Tr = (en: string, ta: string) => string;
type Visit = {
  station: string;
  date: string;
  district?: string;
  lat: number;
  lon: number;
  values: Record<string, number | null>;
  outside: string[];
  conditional: string[];
  outliers: string[];
  gaps: string[];
};
type Param = {
  recorded: number;
  missing: number;
  invalid: number;
  conflict: number;
  outliers: number;
  outside: number;
  conditional: number;
  unit: string;
  assessed: boolean;
  limits?: [number | null, number, number | null];
  fences?: number[];
};
export type Quality = {
  samples: number;
  stations: number;
  slots: number;
  recorded: number;
  outliers: number;
  outside: number;
  conditional: number;
  missing: number;
  invalid: number;
  conflict: number;
  source: string;
  standard: string;
  minimum: number;
  parameters: Record<string, Param>;
  monitoring?: Drift;
  automatic?: {
    checked_at: string;
    email: "accepted" | "queued" | "not_queued";
  } | null;
  visits?: Visit[];
  last_sample?: string;
  districts?: number;
};
type Props = {
  t: boolean;
  call: (path: string, body?: any, file?: boolean) => Promise<any>;
};
const fmt = (n: number) => n.toLocaleString("en-IN");
const unit = (p: Param, tr: Tr) =>
  p.unit === "uS/cm"
    ? "µS/cm"
    : p.unit === "unitless"
      ? tr("unitless", "அலகில்லை")
      : p.unit;
const name = (k: string, tr: Tr) =>
  (
    ({
      NO3: "NO₃",
      fluoride: tr("Fluoride", "ஃப்ளூரைடு"),
      chloride: tr("Chloride", "குளோரைடு"),
    }) as Record<string, string>
  )[k] || k;

export function QualityCounts({
  report: r,
  t,
}: {
  report: Quality;
  t: boolean;
}) {
  const tr: Tr = (a, b) => (t ? b : a);
  const stats = [
    [
      Database,
      tr("Valid readings", "செல்லுபடியாகும் அளவுகள்"),
      fmt(r.recorded) + " / " + fmt(r.slots),
    ],
    [MapPin, tr("Stations", "நிலையங்கள்"), fmt(r.stations)],
    [Activity, tr("IQR flags", "IQR குறிப்புகள்"), fmt(r.outliers)],
    [ClipboardCheck, tr("Outside limits", "வரம்பு மீறல்கள்"), fmt(r.outside)],
  ] as const;
  return (
    <div className="qReport">
      <div className="qStats">
        {stats.map(([Icon, title, value]) => (
          <div key={title}>
            <Icon size={18} />
            <span>{title}</span>
            <b>{value}</b>
          </div>
        ))}
      </div>
      <p>
        {fmt(r.samples)} {tr("samples", "மாதிரிகள்")} · {r.missing}{" "}
        {tr("missing", "விடுபட்டவை")} · {r.conflict}{" "}
        {tr("conflicts", "முரண்பாடுகள்")} · {r.invalid} {tr("invalid", "தவறானவை")}{" "}
        · {fmt(r.conditional)}{" "}
        {tr("conditional reviews", "நிபந்தனை மதிப்பாய்வுகள்")}
      </p>
      <div
        className="qTable"
        role="region"
        aria-label={tr("Quality by parameter", "அளவுருவின்படி தரம்")}
        tabIndex={0}
      >
        <table>
          <thead>
            <tr>
              {[
                tr("Parameter", "அளவுரு"),
                tr("Coverage", "நிறைவு"),
                tr("Gaps", "இடைவெளிகள்"),
                tr("Outliers", "விலகல்கள்"),
                tr("Outside", "மீறல்"),
                tr("Review", "மதிப்பாய்வு"),
                tr("Acceptable", "ஏற்புடையது"),
                tr("Conditional max", "நிபந்தனை உச்சம்"),
              ].map((x) => (
                <th key={x}>{x}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {Object.entries(r.parameters).map(([k, p]) => (
              <tr key={k}>
                <th scope="row">
                  {name(k, tr)} <span>{unit(p, tr)}</span>
                </th>
                <td>
                  <meter
                    min={0}
                    max={r.samples || 1}
                    value={p.recorded}
                    aria-label={k}
                  />
                  {((100 * p.recorded) / (r.samples || 1)).toFixed(2)}%
                </td>
                <td>{p.missing + p.conflict + p.invalid}</td>
                <td>{p.assessed ? fmt(p.outliers) : "—"}</td>
                <td>{p.limits ? fmt(p.outside) : "—"}</td>
                <td>{p.limits?.[2] ? fmt(p.conditional) : "—"}</td>
                <td>
                  {p.limits
                    ? (p.limits[0] != null ? p.limits[0] + "–" : "≤ ") +
                      p.limits[1]
                    : tr("Info only", "தகவல் மட்டும்")}
                </td>
                <td>{p.limits?.[2] ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="qNote">
        {tr(
          "Outliers are review hints, not violations. Each parameter uses the dataset’s 1.5 × IQR fences. A dash means not applicable, fewer than 8 valid values or zero spread between quartiles. No readings are removed.",
          "விலகல்கள் ஆய்வுக்கான குறிப்புகள் மட்டுமே. ஒவ்வொரு அளவுருவுக்கும் 1.5 × IQR முறை. 8-க்கும் குறைவான மதிப்புகள், IQR பூஜ்யம் அல்லது பொருந்தாத நிலையில் கோடு காட்டப்படும். அளவுகள் நீக்கப்படாது.",
        )}
      </p>
      <p className="qNote">
        {r.source === "upload"
          ? tr(
              "Units follow the CSV template. Verify the lab report before approval.",
              "CSV வடிவத்தின் அலகுகள். ஒப்புதலுக்கு முன் ஆய்வகப் பதிவைச் சரிபார்க்கவும்.",
            )
          : tr(
              "The state CSV does not declare concentration or EC units. Values use assumed units. NO₃ and NO₃-N are separate columns.",
              "மாநில CSV-ல் செறிவு, EC அலகுகள் குறிப்பிடப்படவில்லை. காட்டிய அலகுகள் அனுமானம். NO₃ மற்றும் NO₃-N தனித்தனி பத்திகள்.",
            )}{" "}
        {tr(
          "Conditional limits apply only if no alternate source is available. Drinking water safety is unverified.",
          "மாற்று ஆதாரம் இல்லாதபோது மட்டுமே நிபந்தனை வரம்பு பொருந்தும். குடிநீர் பாதுகாப்பு உறுதி செய்யப்படவில்லை.",
        )}
      </p>
      <a
        href="https://cdnbbsr.s3waas.gov.in/s3kv0321b7d280cf7d8590e1720361386f/uploads/2024/10/2024102286.pdf#page=4"
        target="_blank"
        rel="noreferrer"
      >
        {r.standard} ↗
      </a>
    </div>
  );
}

function Points({
  rows,
  privateMap,
  tr,
}: {
  rows: Visit[];
  privateMap: boolean;
  tr: Tr;
}) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!host.current || !rows.length) return;
    const map = L.map(host.current, {
      preferCanvas: true,
      scrollWheelZoom: false,
    });
    // No third-party tile requests for private coordinates.
    if (!privateMap)
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "© OpenStreetMap contributors",
      }).addTo(map);
    const bounds = L.latLngBounds([]);
    for (const r of rows) {
      const pt: L.LatLngTuple = [r.lat, r.lon];
      bounds.extend(pt);
      const label = document.createElement("span");
      label.textContent = [r.station, r.date, r.district, r.outside.join(", ")]
        .filter(Boolean)
        .join(" · ");
      L.circleMarker(pt, {
        radius: 6,
        weight: 1,
        color: "#fff",
        fillOpacity: 0.9,
        fillColor: r.outside.length
          ? "#bd3a29"
          : r.conditional.length
            ? "#a05e00"
            : "#006380",
      })
        .bindTooltip(label)
        .addTo(map);
    }
    map.fitBounds(bounds, { maxZoom: 12, padding: [18, 18] });
    return () => {
      map.remove();
    };
  }, [rows, privateMap]);
  return rows.length ? (
    <div
      ref={host}
      className="qMap"
      aria-label={tr("Sampling locations", "மாதிரி இடங்கள்")}
    />
  ) : null;
}

function Explore({
  report: r,
  t,
  call,
  source,
  admin,
}: Props & { report: Quality; source: string; admin: boolean }) {
  const tr: Tr = (a, b) => (t ? b : a);
  const [search, setSearch] = useState(""),
    [filter, setFilter] = useState("all"),
    [limit, setLimit] = useState(15);
  const [param, setParam] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState(false);
  async function download(format: "csv" | "pdf") {
    setExporting(true);
    setExportError(false);
    try {
      const content = await call(
        "reports/quality/export",
        {
          dataset: source,
          format,
          view: filter,
          search,
          parameter: param && filter !== "compare" ? param : null,
        },
        true,
      );
      const url = URL.createObjectURL(content);
      const link = document.createElement("a");
      link.href = url;
      link.download = "aquasentinel-quality." + format;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch {
      setExportError(true);
    } finally {
      setExporting(false);
    }
  }
  const rows = useMemo(() => {
    const matches = (v: Visit) =>
      [v.station, v.district, v.date]
        .join(" ")
        .toLowerCase()
        .includes(search.trim().toLowerCase());
    const filtered = (r.visits || []).filter(matches);
    if (filter === "compare") {
      const latest = new Map<string, Visit>();
      for (const v of filtered)
        if (!latest.has(v.station) || latest.get(v.station)!.date < v.date)
          latest.set(v.station, v);
      return [...latest.values()]
        .filter((v) => v.gaps.every((k) => k === "EC"))
        .sort(
          (a, b) =>
            a.outside.length - b.outside.length ||
            a.conditional.length - b.conditional.length ||
            b.date.localeCompare(a.date) ||
            (a.station < b.station ? -1 : a.station > b.station ? 1 : 0),
        );
    }
    return filtered
      .filter((v) => {
        if (filter === "all") return !param || v.values[param] != null;
        const group =
          v[filter as "outliers" | "outside" | "conditional" | "gaps"];
        return param ? group.includes(param) : group.length > 0;
      })
      .sort((a, b) => b.date.localeCompare(a.date));
  }, [r, search, filter, param]);
  return (
    <div className="qExplore">
      <h3>{tr("Explore measurements", "அளவுகளை ஆராய்க")}</h3>
      <div className="qTools">
        <select
          aria-label={tr("View readings", "அளவுகளைக் காண்க")}
          value={filter}
          onChange={(e) => {
            setFilter(e.target.value);
            setLimit(15);
            setParam("");
          }}
        >
          {Object.entries({
            all: tr("All samples", "அனைத்து மாதிரிகள்"),
            outside: tr("Exceedance alerts", "வரம்பு மீறல்கள்"),
            conditional: tr("Conditional reviews", "நிபந்தனை மதிப்பாய்வு"),
            outliers: tr("Statistical outliers", "புள்ளியியல் விலகல்கள்"),
            gaps: tr("Missing or invalid", "விடுபட்டவை அல்லது தவறு"),
            compare: tr("Compare stations", "நிலைய ஒப்பீடு"),
          }).map(([key, x]) => (
            <option value={key} key={key}>
              {x}
            </option>
          ))}
        </select>
        {filter !== "compare" && (
          <select
            aria-label={tr("Parameter", "அளவுரு")}
            value={param}
            onChange={(e) => {
              setParam(e.target.value);
              setLimit(15);
            }}
          >
            <option value="">{tr("All parameters", "அனைத்து அளவுருக்கள்")}</option>
            {Object.keys(r.parameters).map((k) => (
              <option key={k} value={k}>
                {name(k, tr)}
              </option>
            ))}
          </select>
        )}
        <input
          type="search"
          aria-label={tr("Filter samples", "மாதிரிகளைத் தேடு")}
          value={search}
          maxLength={120}
          placeholder={tr("Station, district or date", "நிலையம், மாவட்டம், தேதி")}
          onChange={(e) => {
            setSearch(e.target.value);
            setLimit(15);
          }}
        />
      </div>
      {filter === "compare" && (
        <p>
          {tr(
            "Latest matching sample per station with all five assessed parameters. Ordered by fewest exceedances, then reviews and recency.",
            "நிலையத்துக்கு ஐந்து அளவுருக்களும் உள்ள சமீபத்திய பொருந்தும் மாதிரி. குறைந்த மீறல்கள், மதிப்பாய்வுகள், சமீபத்திய தேதி வரிசையில்.",
          )}
        </p>
      )}
      <p>
        <b>
          {fmt(rows.length)}{" "}
          {tr(rows.length === 1 ? "match" : "matches", "பதிவுகள்")}
        </b>{" "}
        ·{" "}
        {tr(
          "Red = outside limits, amber = review, blue = other, including gaps.",
          "சிவப்பு = மீறல், மஞ்சள் = மதிப்பாய்வு, நீலம் = பிற, விடுபட்டவை உட்பட.",
        )}
      </p>
      {admin && (
        <div className="qTools qExport">
          {(["pdf", "csv"] as const).map((format) => (
            <button
              key={format}
              disabled={exporting}
              onClick={() => void download(format)}
            >
              {tr("Download filtered", "வடிகட்டிய பதிவிறக்கம்")}{" "}
              {format.toUpperCase()}
            </button>
          ))}
          {exportError && (
            <span role="alert">
              {tr(
                "Download failed. Check your session and dataset approval.",
                "பதிவிறக்கம் தோல்வியடைந்தது. உள்நுழைவையும் தரவு ஒப்புதலையும் சரிபார்க்கவும்.",
              )}
            </span>
          )}
        </div>
      )}
      {r.source === "upload" && (
        <p>
          {tr(
            "Private locations · background tiles disabled. Admin only.",
            "தனிப்பட்ட இடங்கள் · பின்னணி வரைபடம் முடக்கப்பட்டது. நிர்வாகிக்கு மட்டும்.",
          )}
        </p>
      )}
      <Points rows={rows} privateMap={r.source === "upload"} tr={tr} />
      {rows.slice(0, limit).map((v) => (
        <details key={v.station + "|" + v.date}>
          <summary>
            {v.station} · {v.date} {v.district}{" "}
            {v.outside.length > 0 && (
              <b>
                {" "}
                · {tr("Outside", "மீறல்")} {v.outside.join(", ")}
              </b>
            )}{" "}
            {v.outliers.length > 0 && (
              <span> · IQR {v.outliers.join(", ")}</span>
            )}
          </summary>
          <p>
            {v.lat}, {v.lon}
          </p>
          {Object.entries(v.values).map(([k, value]) => (
            <div key={k}>
              {name(k, tr)} · {value ?? "—"} {unit(r.parameters[k], tr)}{" "}
              {v.conditional.includes(k) && tr("· Review", "· மதிப்பாய்வு")}{" "}
              {v.gaps.includes(k) && tr("· Gap", "· விடுபட்டது")}
              {v.outliers.includes(k) && " · IQR"}
            </div>
          ))}
        </details>
      ))}
      {limit < rows.length && (
        <button onClick={() => setLimit(limit + 25)}>
          {tr("Show more", "மேலும் காண்க")}
        </button>
      )}
    </div>
  );
}

export function QualityDashboard({
  t,
  call,
  admin,
}: { admin: boolean } & Props) {
  const tr: Tr = (a, b) => (t ? b : a);
  const [source, setSource] = useState("recent"),
    [list, setList] = useState<{ id: string; row_count: number }[]>([]);
  const [result, setResult] = useState<{
    key: string;
    data?: Quality;
    failed?: boolean;
  }>();
  const [retry, reload] = useState(0),
    [listFailed, setListFailed] = useState(false);
  useEffect(() => {
    let active = true;
    setListFailed(false);
    call("dashboard/uploads")
      .then((data) => {
        if (active) {
          setList(data);
          setSource((current) =>
            current === "recent" ||
            current === "historical" ||
            data.some((row: { id: string }) => row.id === current)
              ? current
              : "recent",
          );
        }
      })
      .catch(() => {
        if (active) {
          setList([]);
          setListFailed(true);
        }
      });
    return () => {
      active = false;
    };
  }, [retry]);
  useEffect(() => {
    if (source === "recent" || source === "historical") return;
    const check = () => reload((n) => n + 1);
    window.addEventListener("focus", check);
    return () => window.removeEventListener("focus", check);
  }, [source]);
  useEffect(() => {
    let active = true;
    const url =
      source === "recent" || source === "historical"
        ? "quality?period=" + source
        : admin
          ? "admin/datasets/" + source + "/quality"
          : "dashboard/uploads/" + source;
    setResult(undefined);
    call(url)
      .then((d) => {
        if (active)
          setResult(
            d.legacy_summary
              ? { key: source, failed: true }
              : { key: source, data: d.quality || d },
          );
      })
      .catch(() => {
        if (active) setResult({ key: source, failed: true });
      });
    return () => {
      active = false;
    };
  }, [source, retry, admin]);
  const report = result?.key === source ? result.data : undefined;
  return (
    <div className="qPage">
      <div className="qTools">
        <h3>{tr("Data quality", "தரவுத் தரம்")}</h3>
        <select
          aria-label={tr("Quality dataset", "தர ஆய்வுக்கான தரவுத் தொகுப்பு")}
          value={source}
          onChange={(e) => setSource(e.target.value)}
        >
          <option value="recent">
            {tr("Government · 2024–25", "அரசு · 2024–25")}
          </option>
          <option value="historical">
            {tr("Baseline · 2020–23", "அடிப்படை · 2020–23")}
          </option>
          {list.map((i) => (
            <option key={i.id} value={i.id}>
              {tr("Approved", "ஒப்புதல்")} · {i.id.slice(0, 12)} · {i.row_count}
            </option>
          ))}
        </select>
        <button onClick={() => reload(retry + 1)}>
          {tr("Refresh", "புதுப்பி")}
        </button>
      </div>
      {listFailed && (
        <p role="alert">
          {tr(
            "Approved uploads unavailable.",
            "ஒப்புதல் பெற்ற பதிவேற்றங்கள் கிடைக்கவில்லை.",
          )}
        </p>
      )}
      {result?.failed ? (
        <p role="alert">
          {tr(
            "Dataset unavailable. Check approval and sign-in, then refresh.",
            "தரவு கிடைக்கவில்லை. ஒப்புதல், உள்நுழைவைச் சரிபார்த்துப் புதுப்பிக்கவும்.",
          )}
        </p>
      ) : !report ? (
        <p role="status">…</p>
      ) : (
        <>
          {source === "recent" && (
            <p>
              {tr("Partial coverage", "பகுதி தரவு")} · {report.districts}{" "}
              {tr("districts", "மாவட்டங்கள்")} · {tr("Last visit", "கடைசி மாதிரி")}{" "}
              {report.last_sample}.{" "}
              {tr(
                "Separate from the 2020–23 reference and ML inputs.",
                "2020–23 அடிப்படைத் தரவு மற்றும் கணிப்பிலிருந்து தனியாகக் காட்டப்படுகிறது.",
              )}
            </p>
          )}
          {report.source !== "upload" && (
            <a
              target="_blank"
              rel="noreferrer"
              href="https://nwdp.nwic.gov.in/dataset/graund-water-qualiy-manual-half-yearly-tamil-nadu"
            >
              National Water Data Portal ↗
            </a>
          )}
          {report.source === "upload" && !admin && (
            <p>
              {tr(
                "Public summary only. Sign in to inspect stations.",
                "பொதுச் சுருக்கம் மட்டும். நிலையங்களைப் பார்க்க உள்நுழையவும்.",
              )}
            </p>
          )}
          <QualityCounts report={report} t={t} />
          {admin && report.source === "upload" && report.monitoring && (
            <p>
              {report.automatic
                ? tr("Automatically checked", "தானாகச் சரிபார்க்கப்பட்டது") +
                  " · " +
                  new Date(report.automatic.checked_at).toLocaleString(
                    t ? "ta-IN" : "en-IN",
                    { timeZone: "Asia/Kolkata", timeZoneName: "short" },
                  ) +
                  " · " +
                  {
                    accepted: tr(
                      "Email accepted by provider",
                      "மின்னஞ்சல் சேவை ஏற்றுக்கொண்டது",
                    ),
                    queued: tr("Email queued", "மின்னஞ்சல் வரிசையில் உள்ளது"),
                    not_queued: tr(
                      "No drift email triggered",
                      "பகிர்வு மாற்ற மின்னஞ்சல் தூண்டப்படவில்லை",
                    ),
                  }[report.automatic.email]
                : tr(
                    "Automatic drift check pending",
                    "தானியங்கிப் பகிர்வு மாற்றச் சரிபார்ப்பு நிலுவையில் உள்ளது",
                  )}
            </p>
          )}
          {admin && report.monitoring && (
            <DriftPanel stats={report.monitoring} tr={tr} />
          )}
          {report.visits && (
            <Explore
              key={source}
              report={report}
              t={t}
              call={call}
              source={source}
              admin={admin}
            />
          )}
        </>
      )}
    </div>
  );
}
