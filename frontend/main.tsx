import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Droplets, ArrowRight } from "lucide-react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import "./style.css";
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
  "Pilot alerts",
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
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: JSON.stringify(body),
  });
  if (res.status === 401) {
    token = "";
    throw Error("Please sign in again");
  }
  if (!res.ok) throw Error("Request failed · " + res.status);
  return file ? res.blob() : res.json();
}
function MapView({ rows, point, setPoint }: any) {
  useEffect(() => {
    const m = L.map("geo").setView(point, 9);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
    }).addTo(m);
    m.on("click", (e) => setPoint([e.latlng.lat, e.latlng.lng]));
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
    map = idx === 1 || idx === 5,
    dash = [0, 7, 8].includes(idx),
    query = new URLSearchParams(filter);
  const path = dash
    ? "dashboard?" + filter
    : map
      ? "state/sources/compare?lat=" +
        point[0] +
        "&lon=" +
        point[1] +
        "&limit=100&" +
        filter
      : idx === 2
        ? "state/sources"
        : idx === 6
          ? "alerts/measured"
          : "";
  useEffect(() => {
    window.onhashchange = () => {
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
          (!id || r.id === decodeURIComponent(id)),
      )
    : [];
  const yr = (
    <select
      value={query.get("year") || ""}
      onChange={(e) => set("year", e.target.value)}
    >
      {!map && <option value="">2020 – 2023</option>}
      {[2023, 2022, 2021, 2020].map((y) => (
        <option key={y}>{y}</option>
      ))}
    </select>
  );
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
        <React.Suspense fallback={null}><Ocean /></React.Suspense>
        <header>
          {logo}
          <a href="#/about">{labels[10]}</a>
          {toggle}
          <a href="#/login">{labels[11]}</a>
        </header>
        <article>
          <small>TAMIL NADU　 /　 2020 — 2023</small>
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
      <aside>
        {logo}
        {tabs.map((k, i) => (
          <a className={i === idx ? "on" : ""} key={k} href={"#/" + k}>
            {labels[i]}
          </a>
        ))}
      </aside>
      <section>
        <header>
          <small>AQUASENTINEL　 /　 TN</small>
          {toggle}
        </header>
        <h2>{labels[idx] || "404"}</h2>
        {err && (
          <p role="alert">
            {err} <button onClick={() => N(n + 1)}>Retry</button>
          </p>
        )}
        {path && !data && !err && <p>Loading monitoring data…</p>}
        {dash && (
          <>
            {yr}
            <input
              placeholder="District"
              defaultValue={query.get("district") || ""}
              onBlur={(e) => set("district", e.target.value.trim())}
            />
            <input
              placeholder="Station code"
              onBlur={(e) => set("station", e.target.value.trim())}
            />
            <select onChange={(e) => set("parameter", e.target.value)}>
              <option value="">All parameters</option>
              {Object.keys(units).map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
            {data?.status && (
              <>
                <div className="cards">
                  {["stations", "samples", "recorded", "slots"].map((k, i) => (
                    <div key={k}>
                      {t ? ["நிலையங்கள்", "மாதிரிகள்", "பதிவுகள்", "மொத்தம்"][i] : k}
                      <strong>{data[k].toLocaleString()}</strong>
                    </div>
                  ))}
                </div>
                <h3>{t ? "மதிப்பீடு" : "Measurement distribution"}</h3>
                {Object.entries(data.status).map(([k, v]: any) => (
                  <div className="row" key={k}>
                    {k.replaceAll("_", " ")} · {v.toLocaleString()}
                    <progress value={v} max={data.slots} />
                  </div>
                ))}
                {!data.slots && "No matches"}
                <h3>Annual measurements</h3>
                {Object.entries(data.annual).map(([k, v]: any) => (
                  <div className="row" key={k}>
                    {k}　{Object.values<number>(v).reduce((a, b) => a + b, 0)}{" "}
                    measurements · {v.outside_limit || 0} outside limits
                  </div>
                ))}
                <p>{data.warning}</p>
              </>
            )}
            {idx === 8 &&
              ["pdf", "csv"].map((k) => (
                <button
                  key={k}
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
                  Download {k.toUpperCase()}
                </button>
              ))}
          </>
        )}
        {map && (
          <>
            {yr}
            <select onChange={(e) => set("radius_km", e.target.value)}>
              {[25, 5, 10, 50, 100].map((k) => (
                <option value={k} key={k}>
                  {k} km
                </option>
              ))}
            </select>
            <p>
              Click the map to change the search centre. Latest visits within
              the selected year.
            </p>
            <MapView rows={data?.ranked || []} point={point} setPoint={P} />
            {data?.ranked && (
              <>
                <p>
                  {data.comparable_count} comparable · {data.incomplete_count}{" "}
                  incomplete. {data.order}
                </p>
                {[...data.ranked, ...data.unranked].map((r, i) => (
                  <details key={r.id}>
                    <summary>
                      {r.missing.length ? "Unranked" : i + 1}　{r.name} ·{" "}
                      {r.distance_km} km · {r.collected_at} · Outside{" "}
                      {r.outside.join(", ") || "—"}
                    </summary>
                    {Object.entries(r.measurements).map(([k, v]: any) => (
                      <p key={k}>
                        {k} {v.value ?? "Unknown"} {v.unit} · {v.status}
                      </p>
                    ))}
                  </details>
                ))}
              </>
            )}
          </>
        )}
        {[2, 6].includes(idx) && (
          <>
            <input
              placeholder="Search"
              value={q}
              onChange={(e) => Q(e.target.value)}
            />
            {data && <p>{list.length} matches</p>}
            {list.slice(0, limit).map((r, i) => (
              <div className="row" key={i}>
                {idx === 2 ? (
                  <a href={"#/sources/" + encodeURIComponent(r.id)}>
                    {r.name} · {r.id} · {r.district}
                  </a>
                ) : (
                  <>
                    {r.source_id} · {r.collected_at} · {r.parameter} {r.value}{" "}
                    {r.unit} · {r.category}{" "}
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
                        Acknowledge
                      </button>
                    )}
                  </>
                )}
              </div>
            ))}
            {limit < list.length && (
              <button onClick={() => B(limit + 30)}>More</button>
            )}
          </>
        )}
        {idx === 3 && (
          <>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const v = Object.fromEntries(new FormData(e.currentTarget));
                run(async () =>
                  S(
                    await call(
                      "assessments",
                      Object.fromEntries(
                        Object.entries(units)
                          .filter(([k]) => v[k] !== "")
                          .map(([k, unit]) => [
                            k,
                            { unit, value: Number(v[k]) },
                          ]),
                      ),
                    ),
                  ),
                );
              }}
            >
              {Object.entries(units).map(([k, u]) => (
                <label key={k}>
                  {k} · {u}
                  <input type="number" step="any" min="0" name={k} />
                </label>
              ))}
              <button>Analyse</button>
            </form>
            {data?.results &&
              Object.entries(data.results).map(([k, v]: any) => (
                <p key={k}>
                  {k} · {v.status}
                </p>
              ))}
            <p>{data?.condition}</p>
          </>
        )}
        {idx === 4 && (
          <>
            <h3>Next-visit nitrate · Histogram gradient boosting</h3>
            <p>
              2023 evaluation · 4,156 pairs. Recall 86.96%, precision 63.68%, F1
              73.52%. Previous-status F1 73.37%. 791 false positives. Further
              validation required. Live predictions unavailable.
            </p>
          </>
        )}
        {idx === 9 && (
          <button
            onClick={() => {
              localStorage.dark = String(!dark);
              D(!dark);
            }}
          >
            Light / Dark
          </button>
        )}
        {idx === 10 && (
          <p>
            Explore historical monitoring from the National Water Data Portal.
            Source comparisons cover six parameters. EC is informational.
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
              placeholder="Admin key"
            />
            <button>Login</button>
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
            Logout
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

