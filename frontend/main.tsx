import { Published } from "./Review";
import { Nearby, LocationBar, useLocation } from "./Nearby";
import { Analytics, Monitoring } from "./Monitoring";
import { Datasets, Prediction } from "./PhaseSix";
import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Droplets, ArrowRight } from "lucide-react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./style.css";
import {
  LayoutDashboard,
  Map,
  Database,
  FlaskConical,
  BrainCircuit,
  Scale,
  Bell,
  FileChartColumn,
  Settings,
  Info,
  Lock,
  Menu,
  X,
  Layers,
  Radio,
  BookOpen,
  Activity,
} from "lucide-react";
const icons = [
  LayoutDashboard,
  Map,
  Radio,
  FlaskConical,
  BrainCircuit,
  Scale,
  Bell,
  Database,
  FileChartColumn,
  Settings,
  Info,
  Lock,
];
const Ocean = React.lazy(() => import("./Ocean"));
const api =
  import.meta.env.VITE_API_BASE_URL ||
  "https://aquasentinel-rajtech01-api.onrender.com";
const tabs = [
  "dashboard",
  "map",
  "sources",
  "assessment",
  "prediction",
  "compare",
  "alerts",
  "datasets",
  "reports",
  "settings",
  "about",
  "login",
];
const en = [
  "Dashboard",
  "Water map",
  "Stations",
  "Assessment",
  "AI research",
  "Compare",
  "Alerts",
  "Dataset",
  "Reports",
  "Settings",
  "About",
  "Admin",
];
const ta = [
  "கண்ணோட்டம்",
  "வரைபடம்",
  "நிலையங்கள்",
  "நீர் மதிப்பீடு",
  "AI ஆய்வு",
  "ஒப்பீடு",
  "எச்சரிக்கை",
  "தரவு",
  "அறிக்கைகள்",
  "அமைப்புகள்",
  "திட்டம்",
  "நிர்வாகி",
];
const units = {
  pH: "unitless",
  NO3: "mg/L",
  TDS: "mg/L",
  chloride: "mg/L",
  fluoride: "mg/L",
  EC: "uS/cm",
};
let token = "";
async function call(path: string, body?: any, file = false) {
  const res = await fetch(api + "/api/" + path, {
    method: body ? "POST" : "GET",
    headers: {
      ...(token && /^(admin|reports)\//.test(path)
        ? { Authorization: "Bearer " + token }
        : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: JSON.stringify(body),
  });
  if (res.status === 401) {
    token = "";
    throw Error("Please sign in again");
  }
  if (res.status === 429)
    throw Error("Too many attempts. Try again in one minute.");
  if (!res.ok) throw Error("Request failed · " + res.status);
  return file ? res.blob() : res.json();
}
function MapView({ rows, point, setPoint }: any) {
  useEffect(() => {
    const m = L.map("geo").setView(point, 9);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
    }).addTo(m);
    m.on("click", (e) => setPoint([e.latlng.lat, e.latlng.wrap().lng]));
    L.circleMarker(point, { color: "#003B5C" }).addTo(m);
    rows.forEach((r: any) =>
      L.circleMarker([r.latitude, r.longitude], {
        radius: 7,
        color: "#003B5C",
        fillColor: "#00D4E8",
        fillOpacity: 1,
      })
        .bindTooltip(
          document.createTextNode(r.name).textContent!.replaceAll("<", "&lt;"),
        )
        .addTo(m),
    );
    return () => {
      m.remove();
    };
  }, [rows, point]);
  return <div id="geo" />;
}
function App() {
  const gps = useLocation();
  const assessmentRequest = React.useRef(0);
  const [pilot, Pilot] = useState(false);
  const [open, O] = useState(false);
  const [hash, H] = useState(location.hash),
    [t, T] = useState(localStorage.lang === "ta"),
    [dark, D] = useState(localStorage.dark === "true"),
    [data, S] = useState<any>(),
    [err, E] = useState(""),
    [q, Q] = useState(""),
    [filter, F] = useState(""),
    [point, P] = useState([12.4, 78.35]),
    [n, N] = useState(0),
    [limit, B] = useState(30);
  const [, page, id] = hash.split("/"),
    labels = t ? ta : en,
    idx = tabs.indexOf(page),
    map = idx === 5,
    uploaded = idx === 0 && id === "uploads",
    dash = [0, 7, 8].includes(idx) && !uploaded,
    query = new URLSearchParams(filter);
  const path = dash
    ? "dashboard?" + filter
    : map && !gps.origin && !gps.searching
      ? "state/sources/compare?lat=" +
        point[0] +
        "&lon=" +
        point[1] +
        "&limit=100&" +
        filter
      : idx === 2
        ? "state/sources"
        : idx === 6 && pilot
          ? "alerts/measured"
          : "";
  useEffect(() => {
    window.onhashchange = () => {
      O(false);
      Pilot(false);
      gps.reset();
      assessmentRequest.current++;
      H(location.hash);
      Q("");
      F("");
      S(null);
      E("");
      B(30);
      window.scrollTo(0, 0);
    };
  }, []);
  useEffect(() => {
    let active = true;
    S(null);
    E("");
    if (path)
      call(path)
        .then((d) => {
          if (active) S(d);
        })
        .catch((e) => active && E(e.message));
    return () => {
      active = false;
    };
  }, [path, n, hash]);
  function set(k: string, v: string) {
    if (v) query.set(k, v);
    else query.delete(k);
    F(query.toString());
  }
  async function run(f: () => Promise<any>) {
    E("");
    try {
      await f();
    } catch (e: any) {
      E(e.message);
    }
  }
  const list = Array.isArray(data)
    ? data.filter(
        (r) =>
          JSON.stringify(r).toLowerCase().includes(q.toLowerCase()) &&
          (!id || encodeURIComponent(r.id) === id),
      )
    : [];
  const yr = (
    <select
      aria-label={t ? "ஆண்டு" : "Year"}
      value={query.get("year") || (map ? "2023" : "")}
      onChange={(e) => set("year", e.target.value)}
    >
      {!map && <option value="">2020 – 2023</option>}
      {[2023, 2022, 2021, 2020].map((y) => (
        <option key={y}>{y}</option>
      ))}
    </select>
  );
  useEffect(() => {
    document.documentElement.lang = t ? "ta" : "en";
    document.title = (labels[idx] || "AquaSentinel") + " · AquaSentinel AI";
  }, [idx, t]);
  const tr = (x: string, y: string) => (t ? y : x);
  const status = (k: string) =>
    (
      ({
        within_acceptable: tr("Within limits", "வரம்பிற்குள்"),
        outside_limit: tr("Outside limits", "வரம்பு மீறல்"),
        above_acceptable_conditional_range: tr(
          "Conditional review",
          "நிபந்தனை மதிப்பாய்வு",
        ),
        review: tr("Review", "மதிப்பாய்வு"),
        exceedance: tr("Exceedance", "வரம்பு மீறல்"),
        missing: tr("Missing", "தரவு இல்லை"),
        conflict: tr("Conflicting", "முரண்பாடு"),
        informational: tr("For reference", "தகவலுக்கு மட்டும்"),
        chloride: tr("Chloride", "குளோரைடு"),
        fluoride: tr("Fluoride", "ஃப்ளூரைடு"),
        unitless: tr("Unitless", "அலகில்லை"),
      }) as Record<string, string>
    )[k] || k;
  const common = { tr, status, call };
  const toggle = (
    <button
      onClick={() => {
        localStorage.lang = t ? "en" : "ta";
        T(!t);
      }}
    >
      {t ? "English" : "தமிழ்"}
    </button>
  );
  const logo = (
    <a className="logo" href="#/">
      <Droplets /> AquaSentinel AI
    </a>
  );
  if (!page)
    return (
      <main>
        <React.Suspense fallback={null}>
          <Ocean />
        </React.Suspense>
        <header>
          {logo}
          <a href="#/about">{labels[10]}</a>
          {toggle}
          <a href="#/login">{labels[11]}</a>
        </header>
        <article>
          <small>{tr("TAMIL NADU", "தமிழ்நாடு")}　 /　 2020 — 2023</small>
          <h1>
            {t ? (
              "ஒவ்வொரு துளியும்"
            ) : (
              <>
                Every <i>Drop</i>
              </>
            )}
            <br />
            {t ? "ஒரு கதை." : "Tells a Story."}
          </h1>
          <p>
            {t
              ? "நிலத்தடி நீர் தரம் மற்றும் வரலாற்றுப் பதிவுகளை ஆராயுங்கள்."
              : "Explore groundwater quality across Tamil Nadu. Compare monitoring stations and see how water chemistry changes over time."}
          </p>
          <a className="cta" href="#/dashboard">
            {labels[0]} <ArrowRight />
          </a>
          　<a href="#/map">{labels[1]} ↗</a>
        </article>
      </main>
    );
  return (
    <div className={dark ? "shell dark" : "shell"}>
      <aside className={open ? "show" : ""}>
        <button
          className="mobile"
          onClick={() => O(false)}
          aria-label={tr("Close", "மூடு")}
        >
          <X />
        </button>
        {logo}
        {tabs.map((k, i) => (
          <a
            className={i === idx ? "on" : ""}
            key={k}
            href={"#/" + k}
            onClick={() => O(false)}
          >
            {React.createElement(icons[i], { size: 18 })}
            {labels[i]}
          </a>
        ))}
      </aside>
      <section key={hash}>
        <header>
          <button
            className="mobile"
            aria-label={tr("Menu", "பட்டி")}
            onClick={() => O(true)}
          >
            <Menu />
          </button>
          <small>
            <a href="#/">AQUASENTINEL　 /　 TN</a>
          </small>
          {toggle}
        </header>
        <h2>{labels[idx] || "404"}</h2>
        {err && (
          <p role="alert">
            {t
              ? err.includes("Too many attempts")
                ? "ஒரு நிமிடம் கழித்து மீண்டும் முயலவும்."
                : err.includes("அளவீட்டை")
                  ? err
                  : err.includes("sign")
                    ? "மீண்டும் உள்நுழையவும்"
                    : "தரவைப் பெற முடியவில்லை. இணைப்பையும் உள்ளீட்டையும் சரிபார்க்கவும்."
              : err}{" "}
            {path && (
              <button onClick={() => N(n + 1)}>
                {tr("Retry", "மீண்டும் முயல்க")}
              </button>
            )}
          </p>
        )}
        {path && !data && !err && (
          <p>{tr("Loading monitoring data…", "தரவு ஏற்றப்படுகிறது…")}</p>
        )}
        {idx === 0 && (
          <div className="switches">
            <button
              aria-pressed={!uploaded}
              onClick={() => (location.hash = "/dashboard")}
            >
              {tr("Statewide", "மாநிலத் தரவு")}
            </button>
            <button
              aria-pressed={uploaded}
              onClick={() => (location.hash = "/dashboard/uploads")}
            >
              {tr("Approved uploads", "ஒப்புதல் பெற்ற தரவுகள்")}
            </button>
          </div>
        )}
        {uploaded && <Published t={t} call={call} />}
        {dash && (
          <>
            <div className="filters">
              {yr}
              <input
                placeholder={tr("District", "மாவட்டம் (ஆங்கிலத்தில்)")}
                key={query.get("district") || ""}
                defaultValue={query.get("district") || ""}
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur();
                }}
                onBlur={(e) => set("district", e.target.value.trim())}
              />
              <input
                placeholder={tr("Station code", "நிலையக் குறியீடு")}
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur();
                }}
                onBlur={(e) => set("station", e.target.value.trim())}
              />
              <select
                aria-label={tr("Parameter", "அளவுரு")}
                value={query.get("parameter") || ""}
                onChange={(e) => set("parameter", e.target.value)}
              >
                <option value="">
                  {tr("All parameters", "அனைத்து அளவுருக்கள்")}
                </option>
                {Object.keys(units).map((k) => (
                  <option key={k} value={k}>
                    {status(k)}
                  </option>
                ))}
              </select>
            </div>
            {data?.status && (
              <>
                <div className="cards">
                  {["stations", "samples", "recorded", "slots"].map((k, i) => (
                    <div key={k}>
                      {React.createElement(
                        [Radio, Layers, BookOpen, Activity][i],
                        { size: 20 },
                      )}
                      {t
                        ? ["நிலையங்கள்", "மாதிரிகள்", "பதிவுகள்", "மொத்தப் புலங்கள்"][i]
                        : k}
                      <strong>{data[k].toLocaleString()}</strong>
                    </div>
                  ))}
                </div>
                <div className="panels">
                  <div>
                    <h3>{t ? "மதிப்பீடு" : "Measurement distribution"}</h3>
                    {Object.entries(data.status).map(([k, v]: any) => (
                      <div className="row" key={k}>
                        {status(k)}{" "}
                        <b>
                          {v.toLocaleString()} ·{" "}
                          {((100 * v) / data.slots).toFixed(1)}%
                        </b>
                        <progress value={v} max={data.slots} />
                      </div>
                    ))}
                    {!data.slots && tr("No matches", "பதிவுகள் இல்லை")}
                  </div>
                  <div>
                    <h3>{tr("Annual measurements", "ஆண்டுவாரி அளவீடுகள்")}</h3>
                    {Object.entries(data.annual).map(([k, v]: any) => (
                      <div className="row" key={k}>
                        {k}　
                        {Object.values<number>(v).reduce((a, b) => a + b, 0)}{" "}
                        {tr("measurements", "அளவீடுகள்")} · {v.outside_limit || 0}{" "}
                        {status("outside_limit")}
                      </div>
                    ))}
                  </div>
                </div>
                <p>
                  {t
                    ? "வரலாற்றுப் பதிவுகள். அலகுகள் உறுதி செய்யப்படவில்லை. ஆர்சனிக் மற்றும் நுண்ணுயிர் சோதனைத் தகவல்கள் இல்லை."
                    : data.warning}
                </p>
              </>
            )}
            {idx === 0 && (
              <Analytics
                filter={filter}
                drill={(district) => set("district", district)}
                {...common}
              />
            )}
            {idx === 8 &&
              ["pdf", "csv"].map((k) => (
                <button
                  key={k}
                  disabled={
                    !data?.status ||
                    ["year", "district", "station", "parameter"].some(
                      (key) =>
                        String(data.filters?.[key] ?? "") !==
                        (query.get(key) ?? ""),
                    )
                  }
                  onClick={() =>
                    run(async () => {
                      const a = document.createElement("a");
                      a.href = URL.createObjectURL(
                        await call(
                          "reports/export?format=" + k + "&" + filter,
                          undefined,
                          true,
                        ),
                      );
                      a.download = "AquaSentinel." + k;
                      a.click();
                      setTimeout(() => URL.revokeObjectURL(a.href), 5000);
                    })
                  }
                >
                  {tr("Download", "பதிவிறக்கு")} {k.toUpperCase()}
                </button>
              ))}
          </>
        )}
        {map && (
          <>
            {yr}
            <select
              aria-label={tr("Radius", "சுற்றளவு")}
              value={query.get("radius_km") || "25"}
              onChange={(e) => set("radius_km", e.target.value)}
            >
              {[25, 5, 10, 50, 100].map((k) => (
                <option value={k} key={k}>
                  {k} km
                </option>
              ))}
            </select>
            <LocationBar tr={tr} location={gps} />
            {gps.origin ? (
              <Nearby
                origin={gps.origin}
                {...common}
                radius={Number(query.get("radius_km") || 25)}
                year={query.get("year") || "2023"}
              />
            ) : (
              !gps.searching && (
                <>
                  {" "}
                  <p>
                    {tr(
                      "Click the map to change the search centre. Latest visits within the selected year.",
                      "தேடல் மையத்தை மாற்ற வரைபடத்தைத் தொடவும். தேர்ந்த ஆண்டின் சமீபத்திய பதிவுகள்.",
                    )}
                  </p>
                  <MapView
                    rows={data?.ranked || []}
                    point={point}
                    setPoint={P}
                  />
                  {data?.ranked && (
                    <>
                      <p>
                        {data.comparable_count}{" "}
                        {tr("comparable", "ஒப்பிடக்கூடியவை")} ·{" "}
                        {data.incomplete_count}{" "}
                        {tr("incomplete", "முழுமையற்றவை")}.{" "}
                        {t
                          ? "வரம்பு மீறல், மதிப்பாய்வு, சமீபத்திய தேதி, தூரம், நிலையக் குறியீடு என வரிசைப்படுத்தப்பட்டுள்ளது."
                          : data.order}
                      </p>
                      {[...data.ranked, ...data.unranked].map((r, i) => (
                        <details key={r.id}>
                          <summary>
                            {r.missing.length
                              ? tr("Unranked", "தரவரிசை இல்லை")
                              : i + 1}
                            　{r.name} · {r.distance_km} km · {r.collected_at} ·{" "}
                            {tr("Outside", "வரம்பு மீறல்")}{" "}
                            {r.outside.map(status).join(", ") || "—"}
                          </summary>
                          {Object.entries(r.measurements).map(([k, v]: any) => (
                            <p key={k}>
                              {status(k)}{" "}
                              {v.value ?? tr("Unknown", "தெரியவில்லை")}{" "}
                              {status(v.unit || "")} · {status(v.status)}
                            </p>
                          ))}
                        </details>
                      ))}
                    </>
                  )}
                </>
              )
            )}{" "}
          </>
        )}
        {idx === 1 && <Monitoring mode="map" {...common} />}
        {idx === 6 && (
          <>
            <div className="switches">
              {[false, true].map((b) => (
                <button
                  key={String(b)}
                  aria-pressed={pilot === b}
                  onClick={() => {
                    Pilot(b);
                    Q("");
                    B(30);
                  }}
                >
                  {b
                    ? tr("Pilot", "முன்னோடி")
                    : tr("Statewide", "மாநிலம் முழுவதும்")}
                </button>
              ))}
            </div>
            {!pilot && <Monitoring mode="alerts" {...common} />}
          </>
        )}
        {idx === 2 && id && list.length > 0 && (
          <Analytics filter={"station=" + id} {...common} />
        )}
        {(idx === 2 || (idx === 6 && pilot)) && (
          <>
            <input
              placeholder={tr("Search", "தேடுக")}
              value={q}
              onChange={(e) => Q(e.target.value)}
            />
            {data && (
              <p>
                {list.length} {tr("matches", "பதிவுகள்")}
              </p>
            )}
            {list.slice(0, limit).map((r, i) => (
              <div className="row" key={i}>
                {idx === 2 ? (
                  <a
                    href={
                      id ? "#/sources" : "#/sources/" + encodeURIComponent(r.id)
                    }
                  >
                    {r.name} · {r.id} · {r.district}
                  </a>
                ) : (
                  <>
                    {r.source_id} · {r.collected_at} · {status(r.parameter)}{" "}
                    {r.value} {status(r.unit)} · {status(r.category)}{" "}
                    {r.acknowledged_at || (
                      <button
                        onClick={() =>
                          run(async () => {
                            await call(
                              "admin/pilot-alerts/" +
                                r.sample_id +
                                "/" +
                                r.parameter +
                                "/ack",
                              {},
                            );
                            N(n + 1);
                          })
                        }
                      >
                        {tr("Acknowledge", "பதிவுசெய்")}
                      </button>
                    )}
                  </>
                )}
              </div>
            ))}
            {limit < list.length && (
              <button onClick={() => B(limit + 30)}>
                {tr("More", "மேலும்")}
              </button>
            )}
          </>
        )}
        {idx === 3 && (
          <>
            <form
              onChange={() => {
                assessmentRequest.current++;
                S(null);
                E("");
              }}
              onSubmit={(e) => {
                e.preventDefault();
                const v = Object.fromEntries(new FormData(e.currentTarget));
                const request = ++assessmentRequest.current;
                const values = Object.entries(units).filter(
                  ([k]) => v[k] !== "",
                );
                if (!values.length) {
                  E(
                    tr(
                      "Enter at least one measurement.",
                      "குறைந்தது ஒரு அளவீட்டை உள்ளிடவும்.",
                    ),
                  );
                  return;
                }
                E("");
                S(null);
                const payload = Object.fromEntries(
                  values.map(([k, unit]) => [k, { unit, value: Number(v[k]) }]),
                );
                call("assessments", payload)
                  .then((result) => {
                    if (request === assessmentRequest.current) S(result);
                  })
                  .catch((error) => {
                    if (request === assessmentRequest.current) E(error.message);
                  });
              }}
            >
              {Object.entries(units).map(([k, u]) => (
                <label key={k}>
                  {status(k)} · {status(u)}
                  <input
                    type="number"
                    step="any"
                    min="0"
                    max={k === "pH" ? 14 : undefined}
                    name={k}
                  />
                </label>
              ))}
              <button>{tr("Analyse", "மதிப்பிடு")}</button>
            </form>
            {data?.results &&
              Object.entries(data.results).map(([k, v]: any) => (
                <p key={k}>
                  {status(k)} · {status(v.status)}
                </p>
              ))}
            <p>
              {t && data?.condition
                ? "மாற்று ஆதாரம் இல்லாதபோது மட்டுமே நிபந்தனை வரம்பு பொருந்தும். மாற்று ஆதாரத்தின் நிலை தெரியவில்லை."
                : data?.condition}
            </p>
          </>
        )}
        {idx === 7 && <Datasets t={t} call={call} token={token} api={api} />}
        {idx === 4 && (
          <>
            <h3>
              {tr(
                "Next-visit nitrate · Histogram gradient boosting",
                "அடுத்த சோதனையில் நைட்ரேட் · ஹிஸ்டோகிராம் கிரேடியன்ட் பூஸ்டிங்",
              )}
            </h3>
            <Prediction t={t} call={call} />
          </>
        )}
        {idx === 9 && (
          <button
            onClick={() => {
              localStorage.dark = String(!dark);
              D(!dark);
            }}
          >
            {tr("Light / Dark", "பகல் / இரவு")}
          </button>
        )}
        {idx === 10 && (
          <p>
            {tr(
              "Explore historical monitoring from the National Water Data Portal. Source comparisons cover six parameters. EC is informational.",
              "தேசிய நீர்த் தரவுத் தளத்தின் வரலாற்றுப் பதிவுகள். ஆறு அளவுருக்கள் உள்ளன. EC தகவலுக்கு மட்டும்.",
            )}
          </p>
        )}
        {idx === 11 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const f = e.currentTarget;
              run(async () => {
                token = (await call("admin/login", { key: f.pass.value }))
                  .access_token;
                f.reset();
                location.hash = "/reports";
              });
            }}
          >
            <input
              type="password"
              name="pass"
              required
              autoComplete="current-password"
              placeholder={tr("Admin key", "நிர்வாகச் சாவி")}
            />
            <button>{tr("Login", "உள்நுழை")}</button>
          </form>
        )}
        {token && (
          <button
            onClick={() =>
              run(async () => {
                await call("admin/logout", {});
                token = "";
                location.hash = "/login";
                N(n + 1);
              })
            }
          >
            {tr("Logout", "வெளியேறு")}
          </button>
        )}
        <footer>
          {t
            ? "வரலாற்றுத் தரவு மட்டும். குடிநீர் பாதுகாப்பு உறுதிப்படுத்தப்படவில்லை."
            : "Historical records only. Units assumed. Drinking water safety unverified."}
        </footer>
      </section>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
