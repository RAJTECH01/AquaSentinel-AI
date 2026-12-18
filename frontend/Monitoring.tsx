import React, { useEffect, useState, useRef } from "react";
import L from "leaflet";
import { HeatLayer } from "leaflet.heat";
import { MarkerClusterGroup } from "leaflet.markercluster";
import "leaflet.markercluster/dist/MarkerCluster.Default.css";
import "./monitor.css";

type Props = {
  tr: (en: string, ta: string) => string;
  status: (value: string) => string;
  call: (path: string, body?: any) => Promise<any>;
};
const keys = ["NO3", "fluoride", "TDS", "chloride", "pH", "EC"];
function unit(k: string) {
  return k === "pH" ? "" : k === "EC" ? "µS/cm" : "mg/L";
}
function useData(path: string, call: Props["call"]) {
  const [state, set] = useState<{ path: string; data?: any; error?: string }>({
    path: "",
  });
  const [retry, R] = useState(0);
  useEffect(() => {
    let alive = true;
    set({ path });
    call(path)
      .then((data) => {
        if (alive) set({ path, data });
      })
      .catch((e) => {
        if (alive) set({ path, error: e.message });
      });
    return () => {
      alive = false;
    };
  }, [path, retry]);
  return {
    data: state.path === path ? state.data : null,
    error: state.error,
    reload: () => R((v) => v + 1),
  };
}

type Point = {
  lat: number;
  lon: number;
  station: string;
  district: string;
  date: string;
  status: string;
  values: Record<string, number | null>;
};
function StateMap({
  points,
  heat,
  toggle,
  status,
  tr,
}: Pick<Props, "status" | "tr"> & {
  points: Point[];
  heat: boolean;
  toggle: (b: boolean) => void;
}) {
  const host = useRef<HTMLDivElement>(null);

  const [selected, pick] = useState<Point>();
  const hotspots = points.filter((p) => p.status === "outside_limit");
  useEffect(() => {
    if (!points.length) return;
    const m = L.map(host.current!, {
      zoomAnimation: false,
      maxZoom: 18,
      scrollWheelZoom: false,
    });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
    }).addTo(m);
    m.fitBounds(L.latLngBounds(points.map((p) => [p.lat, p.lon])), {
      padding: [22, 22],
      maxZoom: 12,
    });
    const clusters = new MarkerClusterGroup({
      animate: false,
      maxClusterRadius: 46,
      showCoverageOnHover: false,
      iconCreateFunction: (c) =>
        L.divIcon({
          className: "aquaCluster",
          iconSize: [44, 44],
          html: String(c.getChildCount()),
        }),
    });
    const markers = points.map((p) => {
      const marker = L.marker([p.lat, p.lon], {
        title: p.station,
        icon: L.divIcon({
          className: "aquaPin " + p.status,
          iconSize: [16, 16],
        }),
      });
      marker.on("click", () => pick(p));
      return marker;
    });
    clusters.addLayers(markers);
    const layer = new HeatLayer(
      points
        .filter((p) => p.status === "outside_limit")
        .map((p) => [p.lat, p.lon, 1]),
      {
        maxZoom: 9,
        radius: 20,
        blur: 17,
        minOpacity: 0.3,
        gradient: {
          0.15: "#0099b0",
          0.45: "#ffd366",
          0.8: "#ff7045",
          1: "#bf2340",
        },
      },
    );
    function display(on: boolean) {
      // Both plugins support Leaflet 1.x at runtime but publish Leaflet 2 types.
      if (!(layer instanceof L.Layer) || !(clusters instanceof L.Layer))
        throw Error("Leaflet version mismatch");
      if (on) {
        m.removeLayer(clusters);
        layer.addTo(m);
      } else {
        m.removeLayer(layer);
        clusters.addTo(m);
      }
    }
    display(false);
    update.current = display;
    return () => {
      update.current = undefined;
      m.remove();
    };
  }, [points]);
  const update = useRef<((on: boolean) => void) | undefined>(undefined);
  useEffect(() => {
    update.current?.(heat);
    pick(undefined);
  }, [heat, points]);
  if (!points.length) return <p>{tr("No station matches", "நிலையம் இல்லை")}</p>;
  return (
    <div className="monitor">
      <div className="switches">
        <button aria-pressed={!heat} onClick={() => toggle(false)}>
          {tr("Station clusters", "நிலையக் குழுக்கள்")} · {points.length}
        </button>
        <button aria-pressed={heat} onClick={() => toggle(true)}>
          {tr("Exceedance heatmap", "வரம்பு மீறல் வெப்ப வரைபடம்")} ·{" "}
          {hotspots.length}
        </button>
      </div>
      <p>
        {tr(
          "Latest sample per station in the selected period.",
          "தேர்ந்த காலத்தில் ஒவ்வொரு நிலையத்தின் கடைசி மாதிரி.",
        )}{" "}
        {heat
          ? tr(
              "Colour shows the density of stations outside limits, affected by sampling coverage and zoom.",
              "நிறம் வரம்பு மீறிய நிலையங்களின் அடர்த்தியைக் காட்டும். அளவீட்டு பரப்பும் வரைபட அளவும் இதை பாதிக்கும்.",
            )
          : tr(
              "Tap a cluster to zoom or select a station to inspect its measurements.",
              "குழுவைத் தொட்டு பெரிதாக்கவும். அளவீடுகளைக் காண நிலையத்தைத் தேர்ந்தெடுக்கவும்.",
            )}
      </p>
      {heat && !hotspots.length && (
        <p>
          {tr(
            "No measured exceedances. EC has no screening threshold.",
            "பதிவான வரம்பு மீறல்கள் இல்லை. EC க்கு வரம்பு இல்லை.",
          )}
        </p>
      )}
      <div className="stateMap" ref={host} />
      {heat ? (
        <div className="scale">
          {tr("Sparse", "குறைவு")} <span />
          {tr("Dense", "அதிகம்")}
        </div>
      ) : (
        <div className="legend">
          {[
            "outside_limit",
            "above_acceptable_conditional_range",
            "within_acceptable",
            "missing",
            "informational",
          ].map((k) => (
            <span key={k}>
              <i className={"aquaPin " + k} />
              {k === "missing" ? tr("Incomplete", "முழுமையற்றது") : status(k)}
            </span>
          ))}
        </div>
      )}
      {selected && (
        <div className="monitorBox" role="status">
          <a href={"#/sources/" + encodeURIComponent(selected.station)}>
            {selected.station} ↗
          </a>{" "}
          · {selected.district} · {selected.date} · {status(selected.status)}
          <p>
            {Object.entries(selected.values)
              .map(([k, v]) => status(k) + " " + (v ?? "—") + " " + unit(k))
              .join(" · ")}
          </p>
        </div>
      )}
      <a href="#/compare">
        {tr("Explore nearby sources", "அருகிலுள்ள நிலையங்கள்")} →
      </a>
    </div>
  );
}

function Trend({ trend, status, tr }: any) {
  const [choice, set] = useState("NO3");
  const [index, I] = useState(-1);
  const available = keys.filter((k) => trend[k]);
  const k = available.includes(choice) ? choice : available[0];
  if (!k) return null;
  const values: { month: string; n: number; mean: number | null }[] = trend[k];
  const max = Math.max(0.01, ...values.map((r) => r.mean ?? 0));
  const active = values[index] || values[values.length - 1];
  return (
    <div className="monitorBox">
      <h3>{tr("Historical water quality", "வரலாற்று நீர் தரம்")}</h3>
      <div className="switches">
        {available.map((key) => (
          <button
            key={key}
            aria-pressed={k === key}
            onClick={() => {
              set(key);
              I(-1);
            }}
          >
            {status(key)}
          </button>
        ))}
      </div>
      <p>
        {tr(
          "Monthly mean · recorded values only",
          "மாத சராசரி · பதிவான மதிப்புகள் மட்டும்",
        )}
      </p>
      <strong aria-live="polite">
        {active.month} · {active.mean ?? "—"} {unit(k)} · n = {active.n}
      </strong>
      <div className="histogram">
        {values.map((r, i) => (
          <button
            key={r.month}
            aria-label={r.month + " · " + (r.mean ?? "—") + " " + unit(k)}
            aria-pressed={active === r}
            onClick={() => I(i)}
            onMouseEnter={() => I(i)}
            onFocus={() => I(i)}
          >
            <span style={{ height: ((r.mean ?? 0) * 100) / max + "%" }} />
            <em>{r.month.slice(2).replace("-", "/")}</em>
          </button>
        ))}
      </div>
    </div>
  );
}

export function Analytics({
  filter,
  drill,
  ...p
}: Props & { filter: string; drill?: (district: string) => void }) {
  const { data, error, reload } = useData("state/insights?" + filter, p.call);
  const { tr } = p;
  if (!data)
    return error ? (
      <button onClick={reload}>{tr("Retry analytics", "மீண்டும் முயல்க")}</button>
    ) : (
      <p>…</p>
    );
  if (!data.districts.length) return null;
  return (
    <div className="monitorGrid">
      <Trend trend={data.trend} {...p} />
      <div className="monitorBox">
        <h3>
          {tr("District comparison", "மாவட்ட ஒப்பீடு")} · {data.districts.length}
        </h3>
        <p>
          {tr(
            "Outside limits / assessed measurements · excludes EC and unknowns",
            "வரம்பு மீறல் / மதிப்பிட்ட அளவீடுகள் · EC மற்றும் தெரியாதவை நீங்கலாக",
          )}
        </p>
        {drill && data.districts.length === 1 && (
          <button onClick={() => drill("")}>
            {tr("All districts", "அனைத்து மாவட்டங்கள்")}
          </button>
        )}
        <div className="districts">
          {data.districts.map((d: any) => (
            <div key={d.district}>
              {drill ? (
                <button onClick={() => drill(d.district)}>
                  {d.district} ↗
                </button>
              ) : (
                <b>{d.district}</b>
              )}
              <strong>
                {d.exceedance}/{d.assessed} ·{" "}
                {d.assessed
                  ? ((100 * d.exceedance) / d.assessed).toFixed(1) + "%"
                  : "—"}
              </strong>
              <progress max={d.assessed || 1} value={d.exceedance} />
              <div>
                {d.stations} {tr("stations", "நிலையங்கள்")} · {d.samples}{" "}
                {tr("samples", "மாதிரிகள்")} · {d.review}{" "}
                {tr("reviews", "மதிப்பாய்வுகள்")}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export function Monitoring({ mode, ...p }: Props & { mode: "alerts" | "map" }) {
  const { tr, status, call } = p;
  const [heat, toggle] = useState(false);
  const alerts = mode === "alerts";
  const [filter, F] = useState("");
  const [offset, O] = useState(0);
  const [station, S] = useState("");
  const [busy, B] = useState(false);
  const [message, M] = useState("");
  const names = useData("state/districts", call);
  const query = new URLSearchParams(filter);
  const set = (k: string, v: string) => {
    if (v) query.set(k, v);
    else query.delete(k);
    F(query.toString());
    O(0);
    M("");
  };
  const { data, error, reload } = useData(
    (alerts ? "state/alerts?offset=" + offset : "state/insights?points=true") +
      "&" +
      filter,
    call,
  );
  const select = (
    key: string,
    label: string,
    items: string[],
    display = (k: string) => k,
  ) => (
    <select
      aria-label={label}
      value={query.get(key) || ""}
      onChange={(e) => set(key, e.target.value)}
    >
      <option value="">{label}</option>
      {items.map((k) => (
        <option key={k} value={k}>
          {display(k)}
        </option>
      ))}
    </select>
  );
  return (
    <>
      <div className="filters">
        {select(
          "district",
          tr("All districts", "அனைத்து மாவட்டங்கள்"),
          names.data || [],
        )}
        {select("year", "2020 – 2023", ["2023", "2022", "2021", "2020"])}
        {select(
          "parameter",
          tr("All parameters", "அனைத்து அளவுருக்கள்"),
          alerts ? keys.filter((k) => k !== "EC") : keys,
          status,
        )}
        {alerts &&
          select(
            "category",
            tr("All categories", "எல்லா வகைகளும்"),
            ["exceedance", "review"],
            status,
          )}
      </div>
      {names.error && (
        <button onClick={names.reload}>
          {tr("Reload districts", "மாவட்டங்களை மீட்டெடு")}
        </button>
      )}
      {alerts && (
        <div className="switches">
          <input
            placeholder={tr("Station code", "நிலையக் குறியீடு")}
            value={station}
            onChange={(e) => S(e.target.value)}
            onBlur={() => set("station", station.trim())}
            onKeyDown={(e) => {
              if (e.key === "Enter") e.currentTarget.blur();
            }}
          />
          <label>
            <input
              type="checkbox"
              checked={query.has("pending")}
              onChange={(e) => set("pending", e.target.checked ? "true" : "")}
            />{" "}
            {tr("Pending only", "நிலுவை மட்டும்")}
          </label>
        </div>
      )}
      {error ? (
        <button onClick={reload}>{tr("Retry", "மீண்டும் முயல்க")}</button>
      ) : !data ? (
        <p>{tr("Loading…", "ஏற்றப்படுகிறது…")}</p>
      ) : alerts ? (
        <>
          <p>
            {tr(
              "Historical flags per measurement. Unacknowledged exceedances first, newest first within each group.",
              "வரலாற்று அளவீடுகள். நிலுவை வரம்பு மீறல்கள் முதலில், ஒவ்வொரு பிரிவிலும் புதியவை முதலில்.",
            )}
          </p>
          <h3>
            {data.total.toLocaleString()} {tr("matches", "பதிவுகள்")}
          </h3>
          {message && (
            <p role="alert">
              {message} <a href="#/login">{tr("Sign in", "உள்நுழை")}</a>
            </p>
          )}
          {data.items.map((r: any) => (
            <div className="stateAlert" key={r.id + r.parameter}>
              <div>
                <b>
                  <i className={"aquaPin " + r.category} />
                  {status(r.category)} · {status(r.parameter)} {r.value}{" "}
                  {status(r.unit)}
                </b>
                <div>
                  <a href={"#/sources/" + encodeURIComponent(r.source_id)}>
                    {r.source_id} ↗
                  </a>{" "}
                  · {r.district} · {r.collected_at}
                </div>
              </div>
              {r.acknowledged_at ? (
                <span>✓ {r.acknowledged_at.slice(0, 10)}</span>
              ) : (
                <button
                  disabled={busy}
                  onClick={async () => {
                    B(true);
                    M("");
                    try {
                      await call(
                        "admin/state-alerts/" +
                          r.id +
                          "/" +
                          r.parameter +
                          "/ack",
                        {},
                      );
                      if (
                        query.has("pending") &&
                        data.items.length === 1 &&
                        offset
                      )
                        O(offset - 40);
                      reload();
                    } catch (e: any) {
                      M(
                        e.message.includes("sign")
                          ? tr("Admin required", "நிர்வாகி தேவை")
                          : tr("Could not save", "சேமிக்க முடியவில்லை"),
                      );
                    } finally {
                      B(false);
                    }
                  }}
                >
                  {tr("Acknowledge", "பதிவுசெய்")}
                </button>
              )}
            </div>
          ))}
          <div className="switches">
            {[-1, 1].map((i) => (
              <button
                key={i}
                disabled={i < 0 ? !offset : offset + 40 >= data.total}
                onClick={() => {
                  O(offset + 40 * i);
                  window.scrollTo(0, 0);
                }}
              >
                {i < 0 ? tr("Previous", "முந்தையவை") : tr("Next", "அடுத்தவை")}
              </button>
            ))}
          </div>
        </>
      ) : (
        <StateMap {...p} heat={heat} toggle={toggle} points={data.points} />
      )}
    </>
  );
}
