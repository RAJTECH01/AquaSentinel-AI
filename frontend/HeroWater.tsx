import React from "react";
import "./hero.css";

const Ocean = React.lazy(() =>
  import("./Ocean").catch(() => ({ default: () => <></> })),
);

function WaterIllustration() {
  return (
    <div className="ocean waterIllustration" aria-hidden="true">
      <svg className="tides" viewBox="0 0 1200 300" preserveAspectRatio="none">
        <defs>
          <linearGradient id="swell" x2="0" y2="1">
            <stop stopColor="#00c3d9" />
            <stop offset=".18" stopColor="#007ea3" />
            <stop offset="1" stopColor="#003b5c" />
          </linearGradient>
          <linearGradient id="current" x2="0" y2="1">
            <stop stopColor="#00a1bc" />
            <stop offset=".06" stopColor="#006588" />
            <stop offset="1" stopColor="#002644" />
          </linearGradient>
          <path
            id="crest"
            d="M0 90 q150 -66 300 0 t300 0 t300 0 t300 0 t300 0 t300 0 t300 0 t300 0 V310 H0Z"
          />
          <path
            id="surf"
            d="M0 126 q150 64 300 0 t300 0 t300 0 t300 0 t300 0 t300 0 t300 0 t300 0 V310 H0Z"
          />
        </defs>
        <g className="drift" fill="url(#swell)" opacity=".55">
          <use href="#crest" />
        </g>
        <g
          className="drift"
          fill="url(#swell)"
          stroke="#7deffb"
          strokeWidth="1.4"
        >
          <use href="#surf" />
        </g>
        <g className="drift" fill="url(#current)">
          <use href="#crest" y="90" />
        </g>
      </svg>
      <svg className="waterDrop" viewBox="0 0 240 320">
        <defs>
          <radialGradient id="glass" cx=".52" cy=".5" r=".51">
            <stop stopColor="#001934" />
            <stop offset=".56" stopColor="#003451" />
            <stop offset=".82" stopColor="#008cac" />
            <stop offset=".94" stopColor="#00d4e8" />
            <stop offset="1" stopColor="#caffff" />
          </radialGradient>
          <linearGradient id="shine" x2=".4" y2="1">
            <stop stopColor="#fff" />
            <stop offset="1" stopColor="#00d4e8" stopOpacity="0" />
          </linearGradient>
        </defs>
        <path
          fill="url(#glass)"
          stroke="#80faff"
          strokeWidth="2"
          d="M120 5 C103 45 11 133 11 200 A109 109 0 0 0 229 200 C229 133 137 45 120 5Z"
        />
        <path fill="url(#shine)" d="M114 34 Q14 151 32 211 Q42 131 114 34" />
        <path fill="url(#shine)" d="M43 244 Q108 321 207 234 Q139 350 43 244" />
        <ellipse
          cx="58"
          cy="143"
          rx="6"
          ry="17"
          transform="rotate(29 58 143)"
          fill="#ecffff"
        />
      </svg>
    </div>
  );
}

export default function HeroWater() {
  return (
    <>
      <React.Suspense fallback={null}>
        <Ocean />
      </React.Suspense>
      <WaterIllustration />
    </>
  );
}
