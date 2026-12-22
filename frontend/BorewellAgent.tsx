import React, { useEffect, useRef, useState } from "react";
import "./borewell.css";

const parameters = ["pH", "NO3", "TDS", "fluoride", "chloride", "EC"];
const unit = (p: string) =>
  p === "pH" ? "unitless" : p === "EC" ? "uS/cm" : "mg/L";
const empty = () =>
  Object.fromEntries(
    parameters.map((p) => [
      p,
      { value: "", unit: unit(p), qualifier: "exact", evidence: "" },
    ]),
  );
const labels: Record<string, [string, string]> = {
  missing: ["Not reported", "பதிவு இல்லை"],
  within_acceptable: ["Within selected limit", "தேர்ந்தெடுத்த வரம்பிற்குள்"],
  outside_limit: ["Outside selected limit", "தேர்ந்தெடுத்த வரம்பிற்கு வெளியே"],
  above_acceptable_conditional_range: [
    "Above acceptable; conditional range",
    "ஏற்றுக்கொள்ளத்தக்க வரம்பிற்கு மேல்; நிபந்தனை வரம்பு",
  ],
  informational: ["Informational only", "தகவலுக்கு மட்டும்"],
  qualified_result_review: ["Bound only — review", "எல்லை மதிப்பு — சரிபார்க்கவும்"],
};

export function BorewellAgent({
  t,
  token,
  api,
}: {
  t: boolean;
  token: string;
  api: string;
}) {
  const tr = (en: string, ta: string) => (t ? ta : en);
  const [sources, setSources] = useState<any[]>([]),
    [source, setSource] = useState("");
  const [history, setHistory] = useState<any[]>([]),
    [analysis, setAnalysis] = useState<any>(null);
  const [name, setName] = useState(""),
    [location, setLocation] = useState("");
  const [date, setDate] = useState(""),
    [lab, setLab] = useState("");
  const [rows, setRows] = useState<any>(empty),
    [reviewed, setReviewed] = useState(false);
  const [preview, setPreview] = useState<any>(null),
    [error, setError] = useState("");
  const [busy, setBusy] = useState(false),
    [configured, setConfigured] = useState(false);
  const [explanation, setExplanation] = useState<any>(null);
  const sequence = useRef(0);
  useEffect(
    () => () => {
      sequence.current++;
    },
    [],
  );
  async function request(path: string, body?: any, file?: File) {
    const res = await fetch(api + "/api/admin/borewells" + path, {
      method: body || file ? "POST" : "GET",
      redirect: "error",
      headers: {
        Authorization: "Bearer " + token,
        ...(file
          ? { "Content-Type": "application/octet-stream" }
          : body
            ? { "Content-Type": "application/json" }
            : {}),
      },
      body: file || (body ? JSON.stringify(body) : undefined),
    });
    const result = await res.json();
    if (!res.ok)
      throw Error(
        res.status === 401
          ? tr(
              "Session expired. Sign in again.",
              "அமர்வு முடிந்தது. மீண்டும் உள்நுழையவும்.",
            )
          : typeof result.detail === "string"
            ? result.detail
            : "Request failed: " + res.status,
      );
    return result;
  }
  async function run(task: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (!token) return;
    let active = true;
    Promise.all([request(""), request("/agent/status")])
      .then(([s, a]) => {
        if (active) {
          setSources(s);
          setConfigured(a.configured);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [token]);
  function edit(p: string, field: string, value: string) {
    setRows((r: any) => ({ ...r, [p]: { ...r[p], [field]: value } }));
    setReviewed(false);
  }
  if (!token)
    return (
      <section className="borewell">
        <h2>
          {tr("Borewell report assistant", "ஆழ்துளைக் கிணறு அறிக்கை உதவியாளர்")}
        </h2>
        <p>
          {tr(
            "Private report history requires admin sign-in.",
            "தனிப்பட்ட அறிக்கைகளுக்கு நிர்வாகி உள்நுழைவு தேவை.",
          )}
        </p>
        <a href="#/login">{tr("Sign in", "உள்நுழையவும்")}</a>
      </section>
    );
  return (
    <section className="borewell">
      <h2>
        {tr("Borewell report assistant", "ஆழ்துளைக் கிணறு அறிக்கை உதவியாளர்")}
      </h2>
      <p>
        {tr(
          "Upload → review values and units → compare the same borewell → explain.",
          "பதிவேற்றம் → மதிப்புகள் மற்றும் அலகுகள் சரிபார்ப்பு → அதே கிணற்றுடன் ஒப்பீடு → விளக்கம்.",
        )}
      </p>
      <p className="borewell-note">
        {tr(
          "Private to this shared admin workspace. Selected-parameter screening does not certify drinking-water safety. Original files are not retained; reviewed values and short extraction excerpts are saved.",
          "இந்த நிர்வாகப் பணியிடத்தில் மட்டும். தேர்ந்தெடுத்த அளவீடுகள் குடிநீர் பாதுகாப்பை உறுதிசெய்யாது. மூலக் கோப்புகள் சேமிக்கப்படாது; சரிபார்த்த மதிப்புகளும் சிறிய உரைப் பகுதிகளும் சேமிக்கப்படும்.",
        )}
      </p>
      {error && <p role="alert">{error}</p>}
      {busy && <p role="status">{tr("Working…", "செயல்படுகிறது…")}</p>}
      <fieldset disabled={busy}>
        <legend>
          {tr("1. Choose the borewell", "1. கிணற்றைத் தேர்ந்தெடுக்கவும்")}
        </legend>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void run(async () => {
              const s = await request("", { name, location });
              setSources(await request(""));
              setName("");
              setLocation("");
              setSource(s.id);
              setHistory([]);
              setAnalysis(null);
              setExplanation(null);
              setRows(empty());
              setPreview(null);
              setReviewed(false);
              setDate("");
              setLab("");
            });
          }}
          className="borewell-form"
        >
          <label>
            {tr("Borewell name", "கிணற்றின் பெயர்")}
            <input
              required
              maxLength={80}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <label>
            {tr("Location description", "இட விவரம்")}
            <input
              required
              maxLength={160}
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            />
          </label>
          <button>{tr("Create borewell", "கிணற்றைச் சேர்க்கவும்")}</button>
        </form>
        <label>
          {tr("Saved borewell", "சேமித்த கிணறு")}
          <select
            value={source}
            onChange={(e) => {
              const id = e.target.value;
              const seq = ++sequence.current;
              setSource(id);
              setHistory([]);
              setAnalysis(null);
              setExplanation(null);
              setRows(empty());
              setPreview(null);
              setReviewed(false);
              setDate("");
              setLab("");
              if (id)
                void run(async () => {
                  const h = await request(`/${id}/reports`);
                  if (seq === sequence.current) setHistory(h);
                });
            }}
          >
            <option value="">
              {tr(
                "Select explicitly; names are not auto-matched",
                "தேர்ந்தெடுக்கவும்; பெயரால் தானாக இணைக்கப்படாது",
              )}
            </option>
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name} — {s.location}
              </option>
            ))}
          </select>
        </label>
      </fieldset>
      {source && (
        <>
          <fieldset disabled={busy}>
            <legend>
              {tr(
                "2. Upload and verify a single sample",
                "2. ஒரு மாதிரியைப் பதிவேற்றி சரிபார்க்கவும்",
              )}
            </legend>
            <label>
              {tr(
                "Report file (PDF, CSV or TXT, up to 2 MiB)",
                "அறிக்கை (PDF, CSV, TXT; 2 MiB வரை)",
              )}
              <input
                key={source}
                type="file"
                accept=".pdf,.csv,.txt"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  e.target.value = "";
                  if (!f) return;
                  if (f.size > 2 * 1024 * 1024) {
                    setError(
                      tr("Maximum file size is 2 MiB", "அதிகபட்சம் 2 MiB"),
                    );
                    return;
                  }
                  void run(async () => {
                    const p = await request(
                      "/extract?filename=" + encodeURIComponent(f.name),
                      undefined,
                      f,
                    );
                    setPreview(p);
                    setDate("");
                    setLab("");
                    setAnalysis(null);
                    setExplanation(null);
                    setRows({
                      ...empty(),
                      ...Object.fromEntries(
                        Object.entries(p.observations).map(([k, v]: any) => [
                          k,
                          { ...v, value: String(v.value) },
                        ]),
                      ),
                    });
                    setReviewed(false);
                  });
                }}
              />
            </label>
            <p>
              {tr(
                "Text PDFs only (10 pages maximum). Scans/photos and ambiguous tables require manual transcription. CSV header: parameter,value,unit",
                "உரை PDF மட்டும் (10 பக்கங்கள் வரை). ஸ்கேன்/புகைப்படங்கள், தெளிவற்ற அட்டவணைகளை கைமுறையாக உள்ளிடவும். CSV தலைப்பு: parameter,value,unit",
              )}
            </p>
            {preview && (
              <details>
                <summary>
                  {tr(
                    "Extraction warnings and original text",
                    "பிரித்தெடுத்த உரை மற்றும் எச்சரிக்கைகள்",
                  )}
                </summary>
                {preview.warnings.map((w: string, i: number) => (
                  <p key={i}>{w}</p>
                ))}
                <pre>{preview.text_preview}</pre>
              </details>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void run(async () => {
                  const observations = Object.fromEntries(
                    parameters.map((p) => [
                      p,
                      {
                        ...rows[p],
                        value:
                          rows[p].value === "" ? null : Number(rows[p].value),
                        qualifier:
                          rows[p].value === ""
                            ? "not_tested"
                            : rows[p].qualifier,
                      },
                    ]),
                  );
                  const result = await request(`/${source}/reports`, {
                    sampled_at: date,
                    laboratory: lab,
                    filename: preview?.filename || "manual entry",
                    file_sha256: preview?.file_sha256 || null,
                    observations,
                    reviewed,
                  });
                  setAnalysis(result.analysis);
                  setExplanation(null);
                  setHistory(await request(`/${source}/reports`));
                  setReviewed(false);
                });
              }}
            >
              <div className="borewell-form">
                <label>
                  {tr("Sample date", "மாதிரி தேதி")}
                  <input
                    type="date"
                    required
                    value={date}
                    max={new Date().toISOString().slice(0, 10)}
                    onChange={(e) => {
                      setDate(e.target.value);
                      setReviewed(false);
                    }}
                  />
                </label>
                <label>
                  {tr("Laboratory name", "ஆய்வகத்தின் பெயர்")}
                  <input
                    required
                    maxLength={120}
                    value={lab}
                    onChange={(e) => {
                      setLab(e.target.value);
                      setReviewed(false);
                    }}
                  />
                </label>
              </div>
              <div className="borewell-readings">
                {parameters.map((p) => (
                  <div key={p} className="borewell-reading">
                    <label>
                      {p}
                      <input
                        aria-label={p + " value"}
                        type="number"
                        min="0"
                        max="1000000000"
                        step="any"
                        value={rows[p].value}
                        onChange={(e) => edit(p, "value", e.target.value)}
                      />
                    </label>
                    <label>
                      {tr("Unit", "அலகு")}
                      <select
                        aria-label={p + " unit"}
                        value={rows[p].unit}
                        onChange={(e) => edit(p, "unit", e.target.value)}
                      >
                        <option value="">
                          {tr("Choose unit", "அலகைத் தேர்வு செய்")}
                        </option>
                        {(p === "pH"
                          ? ["unitless"]
                          : p === "EC"
                            ? ["uS/cm", "mS/cm"]
                            : p === "NO3"
                              ? ["mg/L", "ug/L", "mg/L as N"]
                              : ["mg/L", "ug/L"]
                        ).map((u) => (
                          <option key={u}>{u}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      {tr("Result type", "மதிப்பு வகை")}
                      <select
                        aria-label={p + " qualifier"}
                        value={rows[p].qualifier}
                        onChange={(e) => edit(p, "qualifier", e.target.value)}
                      >
                        <option value="exact">=</option>
                        <option value="<">&lt;</option>
                        <option value=">">&gt;</option>
                        <option value="not_tested">
                          {tr("Not tested", "சோதிக்கவில்லை")}
                        </option>
                      </select>
                    </label>
                  </div>
                ))}
              </div>
              <label className="borewell-check">
                <input
                  type="checkbox"
                  required
                  checked={reviewed}
                  onChange={(e) => setReviewed(e.target.checked)}
                />
                {tr(
                  "I checked the borewell, sample date, results and units against the original. This does not independently verify the laboratory.",
                  "மூல அறிக்கையுடன் கிணறு, தேதி, மதிப்புகள், அலகுகளை சரிபார்த்தேன். இது ஆய்வகத்தின் சுயாதீன சரிபார்ப்பு அல்ல.",
                )}
              </label>
              <button disabled={!reviewed}>
                {tr("Save and analyse", "சேமித்து மதிப்பிடவும்")}
              </button>
            </form>
          </fieldset>
          <fieldset disabled={busy}>
            <legend>{tr("3. Report history", "3. முந்தைய அறிக்கைகள்")}</legend>
            {history.length === 0 ? (
              <p>
                {tr(
                  "No saved reports for this borewell.",
                  "இந்தக் கிணற்றுக்கு அறிக்கைகள் இல்லை.",
                )}
              </p>
            ) : (
              <div className="borewell-history">
                {history.map((r) => (
                  <button
                    key={r.id}
                    onClick={() =>
                      void run(async () => {
                        setExplanation(null);
                        setAnalysis(
                          await request(`/${source}/reports/${r.id}/analysis`),
                        );
                      })
                    }
                  >
                    {r.sampled_at} · {r.laboratory}
                  </button>
                ))}
              </div>
            )}
          </fieldset>
        </>
      )}
      {analysis && (
        <section aria-label="Report analysis">
          <h3>
            {tr("Measured results and comparison", "அளவீடுகள் மற்றும் ஒப்பீடு")}
          </h3>
          <p>
            {analysis.sampled_at} ←{" "}
            {analysis.previous_sampled_at ||
              tr("No earlier report", "முந்தைய அறிக்கை இல்லை")}
          </p>
          <p>{analysis.standard}</p>
          <div className="borewell-scroll">
            <table>
              <thead>
                <tr>
                  {[
                    tr("Parameter", "அளவீடு"),
                    tr("Current", "தற்போது"),
                    tr("Previous", "முன்பு"),
                    tr("Change", "மாற்றம்"),
                    tr("Assessment", "மதிப்பீடு"),
                  ].map((x) => (
                    <th key={x}>{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {analysis.findings.map((f: any) => (
                  <tr key={f.parameter}>
                    <th>
                      {f.parameter} ({f.unit})
                    </th>
                    <td>
                      {f.value === null
                        ? "—"
                        : (f.qualifier === "exact" ? "" : f.qualifier) +
                          f.value}
                    </td>
                    <td>
                      {f.previous_value === null
                        ? "—"
                        : (f.previous_qualifier === "exact"
                            ? ""
                            : f.previous_qualifier) + f.previous_value}
                    </td>
                    <td>
                      {f.delta === null
                        ? "—"
                        : (f.delta > 0 ? "+" : "") + f.delta}
                    </td>
                    <td>{labels[f.status]?.[t ? 1 : 0] || f.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>
            {tr(
              "Missing results are not zero. A difference between two samples is not a long-term trend. Arsenic, microbiology and other unreported parameters are not assessed. Conditional ceilings require absence of an alternate source; availability is unknown. Contact an accredited laboratory for further testing.",
              "விடுபட்ட மதிப்புகள் பூஜ்ஜியம் அல்ல. இரண்டு மாதிரிகளின் வேறுபாடு நீண்டகாலப் போக்கு அல்ல. ஆர்சனிக், நுண்ணுயிர் மற்றும் பிற பதிவு செய்யாத அளவீடுகள் மதிப்பிடப்படவில்லை. நிபந்தனை உச்சவரம்பு மாற்று நீராதாரம் இல்லாதபோது மட்டும் பொருந்தும்; அது தெரியவில்லை. கூடுதல் சோதனைக்கு அங்கீகரிக்கப்பட்ட ஆய்வகத்தை அணுகவும்.",
            )}
          </p>
          <h3>{tr("AI explanation (optional)", "AI விளக்கம் (விருப்பம்)")}</h3>
          <p>
            {configured
              ? tr(
                  "Clicking sends only measurements, dates and calculated findings to OpenAI. Names, location and original text are excluded. AI text may be mistaken; verify against the table above.",
                  "கிளிக் செய்தால் அளவீடுகள், தேதிகள், கணக்கிட்ட முடிவுகள் மட்டும் OpenAI-க்கு அனுப்பப்படும். பெயர், இடம், மூல உரை அனுப்பப்படாது. AI உரையில் தவறுகள் இருக்கலாம்; மேலுள்ள அட்டவணையுடன் சரிபார்க்கவும்.",
                )
              : tr(
                  "OpenAI is not configured. Assessment and comparison already work; the buttons provide a rule-based summary.",
                  "OpenAI அமைக்கப்படவில்லை. மதிப்பீடும் ஒப்பீடும் செயல்படும்; பொத்தான்கள் விதிகளின் அடிப்படையில் சுருக்கம் வழங்கும்.",
                )}
          </p>
          <div className="borewell-history">
            {(
              [
                ["summary", "Explain results", "முடிவுகளை விளக்கு"],
                ["changes", "Explain changes", "மாற்றங்களை விளக்கு"],
                ["next_steps", "Next testing steps", "அடுத்த சோதனைகள்"],
              ] as const
            ).map(([intent, en, ta]) => (
              <button
                disabled={busy}
                key={intent}
                onClick={() =>
                  void run(async () => {
                    setExplanation(null);
                    setExplanation(
                      await request(
                        `/${source}/reports/${analysis.report_id}/explain`,
                        { language: t ? "ta" : "en", intent, consent: true },
                      ),
                    );
                  })
                }
              >
                {tr(en, ta)}
              </button>
            ))}
          </div>
          {explanation && (
            <div aria-live="polite">
              <strong>
                {explanation.mode === "openai"
                  ? tr("AI-generated explanation", "AI உருவாக்கிய விளக்கம்")
                  : tr("Rule-based summary", "விதிகளின் அடிப்படையிலான சுருக்கம்")}
              </strong>
              {explanation.reason === "provider_unavailable" && (
                <p>
                  {tr(
                    "AI provider unavailable; showing the rule-based summary.",
                    "AI சேவை கிடைக்கவில்லை; விதிகளின் சுருக்கம் காட்டப்படுகிறது.",
                  )}
                </p>
              )}
              <p style={{ whiteSpace: "pre-wrap" }}>{explanation.text}</p>
            </div>
          )}
        </section>
      )}
    </section>
  );
}
