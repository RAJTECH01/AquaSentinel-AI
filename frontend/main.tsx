import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { Droplets, ArrowRight } from "lucide-react";
import "./style.css";
import HeroWater from "./HeroWater";

// Keep mapping libraries, research and admin views out of the landing page.
const Workspace = React.lazy(() =>
  import("./Workspace").catch(() => ({
    default: ({ t }: { t: boolean }) => (
      <button onClick={() => window.location.reload()}>
        {t ? "மீண்டும் ஏற்று" : "Reload page"}
      </button>
    ),
  })),
);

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
  "borewells",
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
  "Borewell assistant",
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
  "கிணறு உதவியாளர்",
];

function App() {
  const [hash, setHash] = useState(location.hash);
  const [t, T] = useState(localStorage.lang === "ta");
  const labels = t ? ta : en;
  const page = hash.split("/")[1];
  const idx = tabs.indexOf(page);
  const tr = (x: string, y: string) => (t ? y : x);

  useEffect(() => {
    const navigate = () => {
      setHash(location.hash);
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    document.documentElement.lang = t ? "ta" : "en";
    document.title =
      (labels[idx] || "Intelligent Borewell Assessment and Source Comparison") +
      " · AquaSentinel";
  }, [idx, t]);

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
        <HeroWater />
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
          <div className="hero-actions">
            <a className="cta" href="#/dashboard">
              {labels[0]} <ArrowRight />
            </a>
            <a className="hero-map-link" href="#/map">
              {labels[1]} <span aria-hidden="true">↗</span>
            </a>
          </div>
        </article>
      </main>
    );
  return (
    <React.Suspense
      fallback={<p role="status">{tr("Loading…", "ஏற்றுகிறது…")}</p>}
    >
      <Workspace key={hash} {...{ hash, t, labels, logo, toggle, tabs, idx }} />
    </React.Suspense>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
