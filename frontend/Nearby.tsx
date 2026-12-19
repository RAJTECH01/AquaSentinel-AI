import React, { useEffect, useMemo, useRef, useState } from "react";
import { LocateFixed, MapPin, MapPinOff } from "lucide-react";
import L from "leaflet";

type Fix = { lat: number; lon: number; accuracy: number };
type Site = {
  station: string;
  lat: number;
  lon: number;
  status: string;
  district: string;
  date: string;
};
type Match = Site & { km: number; name: string };
type Translate = (en: string, ta: string) => string;
type Props = {
  tr: Translate;
  status: (s: string) => string;
  call: (path: string) => Promise<any>;
  year: string;
  radius: number;
};

function distance(a: Fix, b: Site) {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) *
      Math.cos(b.lat * rad) *
      Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(Math.min(1, h)));
}

function NearbyMap({
  origin,
  sites,
  radius,
  tr,
}: {
  origin: Fix;
  sites: Match[];
  radius: number;
  tr: Translate;
}) {
  const host = useRef<HTMLDivElement>(null);
  const location = tr("Your location", "உங்கள் இருப்பிடம்");
  useEffect(() => {
    const map = L.map(host.current!, { scrollWheelZoom: false });
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap contributors",
      maxZoom: 18,
    }).addTo(map);
    const centre: L.LatLngTuple = [origin.lat, origin.lon];
    L.circle(centre, {
      radius: radius * 1000,
      weight: 1,
      color: "#007b94",
      fillOpacity: 0.04,
      dashArray: "6 6",
    }).addTo(map);
    map.fitBounds(L.latLng(centre).toBounds(radius * 2000), {
      padding: [10, 10],
      maxZoom: 13,
    });
    L.circleMarker(centre, {
      radius: 8,
      weight: 3,
      color: "#fff",
      fillOpacity: 1,
      fillColor: "#003b5c",
    })
      .bindTooltip(location, { permanent: true, direction: "top" })
      .addTo(map);
    sites.forEach((s) => {
      const label = document.createElement("a");
      label.href = "#/sources/" + encodeURIComponent(s.station);
      label.textContent = s.name + " · " + s.km.toFixed(2) + " km ↗";
      L.marker([s.lat, s.lon], {
        title: s.name,
        icon: L.divIcon({
          className: "aquaPin " + s.status,
          iconSize: [16, 16],
        }),
      })
        .bindPopup(label)
        .addTo(map);
    });
    return () => {
      map.remove();
    };
  }, [origin, sites, radius, location]);
  return <div className="stateMap" ref={host} />;
}

export function useLocation() {
  const [origin, setOrigin] = useState<Fix>();
  const [searching, wait] = useState(false);
  const [problem, fail] = useState(0);
  const request = useRef(0);
  function reset() {
    request.current++;
    setOrigin(undefined);
    wait(false);
    fail(0);
  }
  useEffect(() => {
    return () => {
      request.current++;
    };
  }, []);
  function locate() {
    reset();
    if (!navigator.geolocation) {
      fail(4);
      return;
    }
    const id = request.current;
    wait(true);
    const reject = (code: number) => {
      if (id === request.current) {
        fail(code);
        wait(false);
      }
    };
    try {
      navigator.geolocation.getCurrentPosition(
        ({ coords }) => {
          if (request.current !== id) return;
          if (
            !Number.isFinite(coords.latitude) ||
            !Number.isFinite(coords.longitude)
          ) {
            reject(2);
            return;
          }
          setOrigin({
            lat: coords.latitude,
            lon: coords.longitude,
            accuracy: coords.accuracy,
          });
          wait(false);
        },
        (error) => reject(error.code),
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
      );
    } catch {
      reject(2);
    }
  }
  return { origin, searching, problem, locate, reset };
}

export function LocationBar({
  location,
  tr,
}: {
  location: ReturnType<typeof useLocation>;
  tr: Translate;
}) {
  const { origin, problem, searching, locate, reset } = location;
  return (
    <div className="monitorBox">
      <h3>
        {tr("Nearby monitoring stations", "அருகிலுள்ள கண்காணிப்பு நிலையங்கள்")}
      </h3>
      <p>
        {tr(
          "One location check. Distances are calculated on this device. OpenStreetMap loads tiles for the visible area.",
          "ஒருமுறை இருப்பிடம் பெறப்படும். தூரம் உங்கள் சாதனத்தில் கணக்கிடப்படும். OpenStreetMap காணும் பகுதியின் வரைபடத்தை ஏற்றும்.",
        )}
      </p>
      <div className="switches">
        <button aria-pressed={!!origin} disabled={searching} onClick={locate}>
          <LocateFixed size={18} />
          {searching
            ? tr("Locating…", "தேடுகிறது…")
            : origin
              ? tr("Update location", "இருப்பிடத்தைப் புதுப்பி")
              : tr("Use my location", "என் இருப்பிடத்தைப் பயன்படுத்து")}
        </button>
        {(origin || searching || problem > 0) && (
          <button onClick={reset}>
            <MapPinOff size={18} />
            {tr("Use manual map", "வரைபடத்தில் தேர்வு செய்")}
          </button>
        )}
      </div>
      {problem > 0 && (
        <p role="alert">
          {problem === 1
            ? tr("Location permission denied.", "இருப்பிட அனுமதி மறுக்கப்பட்டது.")
            : problem === 3
              ? tr(
                  "Location request timed out.",
                  "இருப்பிட கோரிக்கை நேரம் முடிந்தது.",
                )
              : tr("Location unavailable.", "இருப்பிடம் கிடைக்கவில்லை.")}{" "}
          {tr(
            "Tap the map below to search manually.",
            "கீழே வரைபடத்தில் தொட்டுத் தேடவும்.",
          )}
        </p>
      )}
    </div>
  );
}

export function Nearby({
  origin,
  year,
  radius,
  tr,
  status,
  call,
}: Props & { origin: Fix }) {
  const [data, save] = useState<{
    year: string;
    points: Site[];
    names: Map<string, string>;
  }>();
  const [error, fail] = useState(false);
  const [retry, R] = useState(0);
  const [limit, more] = useState(20);
  useEffect(() => {
    let active = true;
    fail(false);
    Promise.all([
      call("state/insights?points=true&year=" + year),
      call("state/sources"),
    ])
      .then(([a, b]) => {
        if (active)
          save({
            year,
            points: a.points,
            names: new Map(b.map((s: any) => [s.id, s.name])),
          });
      })
      .catch(() => {
        if (active) fail(true);
      });
    return () => {
      active = false;
    };
  }, [year, retry]);
  const sites = useMemo(
    () =>
      data?.year === year
        ? data.points
            .map((s) => ({
              ...s,
              km: distance(origin, s),
              name: data.names.get(s.station) || s.station,
            }))
            .filter((s) => s.km <= radius)
            .sort((a, b) => a.km - b.km)
        : [],
    [data, year, origin, radius],
  );
  useEffect(() => more(20), [year, origin, radius]);
  if (error)
    return (
      <button onClick={() => R(retry + 1)}>
        {tr("Retry nearby search", "மீண்டும் தேடு")}
      </button>
    );
  if (data?.year !== year)
    return (
      <p role="status">
        {tr("Finding nearby stations…", "அருகிலுள்ள நிலையங்களைத் தேடுகிறது…")}
      </p>
    );
  return (
    <div className="nearby">
      <p role="status">
        <b>
          {sites.length} {tr("stations", "நிலையங்கள்")} · {radius} km
        </b>{" "}
        · {tr("Location accuracy", "இருப்பிடத் துல்லியம்")} ±
        {Math.ceil(origin.accuracy)} m
      </p>
      {origin.accuracy > radius * 1000 && (
        <p>
          {tr(
            "Location uncertainty exceeds the search radius. Try a larger radius.",
            "இருப்பிடப் பிழை தேடல் எல்லையை விட அதிகம். எல்லையை அதிகரிக்கவும்.",
          )}
        </p>
      )}
      {sites.length === 0 ? (
        <p>
          {tr(
            "No matching Tamil Nadu monitoring stations. Try another year or a wider radius.",
            "இந்த எல்லையில் தமிழக நிலையங்கள் இல்லை. வேறு ஆண்டு அல்லது அதிக தூரத்தைத் தேர்வுசெய்யவும்.",
          )}
        </p>
      ) : (
        <>
          <p>
            {tr(
              "Nearest first by straight-line distance. Historical monitoring sites only. Public access and drinking water safety are unverified.",
              "நேர்கோட்டுத் தூரப்படி அருகிலுள்ளவை முதலில். வரலாற்றுக் கண்காணிப்பு நிலையங்கள் மட்டும். பொதுமக்கள் அணுகலும் குடிநீர் பாதுகாப்பும் உறுதி செய்யப்படவில்லை.",
            )}
          </p>
          <NearbyMap origin={origin} radius={radius} sites={sites} tr={tr} />
          {sites.slice(0, limit).map((s) => (
            <div className="stateAlert" key={s.station}>
              <div>
                <a href={"#/sources/" + encodeURIComponent(s.station)}>
                  <b>{s.name} ↗</b>
                </a>{" "}
                · {s.district}
                <div>
                  {s.station} · {s.date} ·{" "}
                  <i className={"aquaPin " + s.status} />
                  {status(s.status)}
                </div>
              </div>
              <b>
                <MapPin size={15} /> {s.km.toFixed(2)} km
              </b>
            </div>
          ))}
          {limit < sites.length && (
            <button onClick={() => more(limit + 20)}>
              {tr("More", "மேலும்")}
            </button>
          )}
        </>
      )}
    </div>
  );
}
