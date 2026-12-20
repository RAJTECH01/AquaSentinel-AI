import { QualityCounts, type Quality } from "./Quality";
import React, { useState, useEffect } from "react";
type Props = { t: boolean; call: (path: string, body?: any) => Promise<any> };
type Entry = {
  id: string;
  status: string;
  reviewed_at: string;
  row_count: number;
};
type Counts = Record<string, number>;
type Summary = {
  quality?: Quality;
  samples: number;
  stations: number;
  recorded: number;
  status: Counts;
  parameters: Record<string, Counts>;
  annual: Record<string, Counts>;
};

function SummaryView({ report: r, t }: { report: Summary; t: boolean }) {
  const tr = (en: string, ta: string) => (t ? ta : en);
  return (
    <div className="reviewSummary">
      {r.quality && (
        <details>
          <summary>
            {tr("Quality and outlier checks", "தரமும் விலகல்களும்")}
          </summary>
          <QualityCounts report={r.quality} t={t} />
        </details>
      )}
      <div className="cards">
        <div>
          {tr("Stations", "நிலையங்கள்")}
          <strong>{r.stations}</strong>
        </div>
        <div>
          {tr("Samples", "மாதிரிகள்")}
          <strong>{r.samples}</strong>
        </div>
        <div>
          {tr("Recorded", "பதிவுகள்")}
          <strong>{r.recorded}</strong>
        </div>
        <div>
          {tr("Outside limits", "வரம்பு மீறல்")}
          <strong>{r.status.outside_limit || 0}</strong>
        </div>
      </div>
      <div className="panels">
        {(
          [
            ["Parameters", "அளவுருக்கள்", r.parameters],
            ["Years", "ஆண்டுகள்", r.annual],
          ] as [string, string, Record<string, Counts>][]
        ).map(([en, ta, rows]) => (
          <div key={en}>
            <h3>{tr(en, ta)}</h3>
            {Object.entries(rows).map(([key, v]) => {
              const outside = v.outside_limit || 0,
                review = v.above_acceptable_conditional_range || 0;
              const assessed = outside + review + (v.within_acceptable || 0);
              return (
                <div key={key} className="row">
                  <strong>{key}</strong> ·{" "}
                  {key === "EC"
                    ? tr("Reference only", "தகவலுக்கு மட்டும்")
                    : outside +
                      " / " +
                      assessed +
                      " " +
                      tr("outside limits", "வரம்பு மீறல்")}
                  <progress
                    aria-label={key}
                    value={outside}
                    max={assessed || 1}
                  />
                  {review} {tr("conditional", "மதிப்பாய்வு")} · {v.missing || 0}{" "}
                  {tr("missing", "விடுபட்டவை")}
                </div>
              );
            })}
          </div>
        ))}
      </div>
      <p>
        {tr(
          "Counts use the uploaded units. Ratios exclude missing values and informational EC. Historical screening only.",
          "பதிவேற்றிய அலகுகளின்படி எண்ணிக்கை. விடுபட்ட அளவுகளும் EC-யும் விகிதத்தில் சேராது. வரலாற்று மதிப்பீடு மட்டும்.",
        )}
      </p>
    </div>
  );
}

export function Review({
  r,
  t,
  call,
  refresh,
}: Props & { r: Entry; refresh: () => Promise<unknown> }) {
  const [report, show] = useState<Summary>();
  const [busy, wait] = useState(false);
  const [error, fail] = useState(false);
  const tr = (en: string, ta: string) => (t ? ta : en);
  const path = "admin/datasets/" + r.id;
  async function act(status?: string) {
    wait(true);
    fail(false);
    try {
      if (status) {
        await call(path + "/review", { expected: r.status, status });
        show(undefined);
        await refresh();
      } else if (report) show(undefined);
      else show(await call(path + "/preview"));
    } catch {
      fail(true);
      await refresh();
    } finally {
      wait(false);
    }
  }
  return (
    <div className="review">
      <div className="switches">
        <b>
          {r.status === "approved"
            ? tr("Published", "வெளியிடப்பட்டது")
            : r.status === "rejected"
              ? tr("Rejected", "நிராகரிக்கப்பட்டது")
              : tr("Pending review", "மதிப்பாய்வு நிலுவை")}
        </b>
        <span>
          {r.id.slice(0, 12)} · {r.reviewed_at?.slice(0, 10)}
        </span>
        <button disabled={busy} onClick={() => act()}>
          {report ? tr("Close", "மூடு") : tr("Review dataset", "தரவை மதிப்பிடு")}
        </button>
      </div>
      {error && (
        <p role="alert">
          {tr(
            "Review could not be saved or loaded. Check the latest status and try again.",
            "மதிப்பாய்வைப் பெறவோ சேமிக்கவோ முடியவில்லை. நிலையைச் சரிபார்க்கவும்.",
          )}
        </p>
      )}
      {report && (
        <>
          <SummaryView report={report} t={t} />
          <p>
            {tr(
              "Approval publishes these summary and outlier counts to everyone. Check the raw JSON and units before approving. Rejecting removes the public summary.",
              "ஒப்புதல் அளித்தால் சுருக்கமும் விலகல் எண்ணிக்கைகளும் அனைவருக்கும் தெரியும். முதலில் JSON மற்றும் அலகுகளைச் சரிபார்க்கவும். நிராகரித்தால் சுருக்கம் மறைக்கப்படும்.",
            )}
          </p>
          <div className="switches">
            {r.status !== "approved" && (
              <button disabled={busy} onClick={() => act("approved")}>
                {tr("Approve and publish", "ஒப்புதல் அளித்து வெளியிடு")}
              </button>
            )}
            {r.status !== "rejected" && (
              <button disabled={busy} onClick={() => act("rejected")}>
                {r.status === "approved"
                  ? tr("Withdraw from dashboard", "வெளியீட்டைத் திரும்பப் பெறு")
                  : tr("Reject", "நிராகரி")}
              </button>
            )}
          </div>
        </>
      )}
    </div>
  );
}

export function Published({ t, call }: Props) {
  const [list, set] = useState<Entry[]>();
  const [active, select] = useState("");
  const [report, show] = useState<Summary>();
  const [error, fail] = useState(false);
  const [retry, R] = useState(0);
  const tr = (en: string, ta: string) => (t ? ta : en);
  useEffect(() => {
    let live = true;
    fail(false);
    show(undefined);
    set(undefined);
    call("dashboard/uploads")
      .then((items) => {
        if (live) {
          set(items);
          select(items[0]?.id || "");
        }
      })
      .catch(() => live && fail(true));
    return () => {
      live = false;
    };
  }, [retry]);
  useEffect(() => {
    let live = true;
    if (active && list)
      call("dashboard/uploads/" + active)
        .then((data) => live && show(data))
        .catch(() => live && fail(true));
    return () => {
      live = false;
    };
  }, [active, list]);
  return (
    <div className="monitorBox">
      <h3>{tr("Approved uploads", "ஒப்புதல் பெற்ற தரவுகள்")}</h3>
      <p>
        {tr(
          "Each upload is shown separately from the statewide reference data and ML training.",
          "மாநிலத் தரவு மற்றும் மாதிரி பயிற்சியிலிருந்து ஒவ்வொரு பதிவேற்றமும் தனித்தனியாகக் காட்டப்படும்.",
        )}
      </p>
      {error ? (
        <button onClick={() => R(retry + 1)}>
          {tr("Reload available summaries", "சுருக்கங்களை மீண்டும் ஏற்று")}
        </button>
      ) : !list ? (
        <p>…</p>
      ) : list.length === 0 ? (
        <p>{tr("No published uploads yet.", "இன்னும் தரவு வெளியிடப்படவில்லை.")}</p>
      ) : (
        <>
          <select
            aria-label={tr("Approved dataset", "ஒப்புதல் பெற்ற தரவு")}
            value={active}
            onChange={(e) => {
              show(undefined);
              select(e.target.value);
            }}
          >
            {list.map((r) => (
              <option key={r.id} value={r.id}>
                {r.reviewed_at.slice(0, 10)} · {r.id.slice(0, 12)} ·{" "}
                {r.row_count} {tr("rows", "பதிவுகள்")}
              </option>
            ))}
          </select>
          {report ? <SummaryView t={t} report={report} /> : <p>…</p>}
        </>
      )}
    </div>
  );
}

export function MailStatus({ t, call }: Props) {
  const [info, set] = useState<{
    enabled: boolean;
    pending: number;
    sent: number;
  }>();
  const [test, testStatus] = useState<"idle" | "sending" | "sent" | "failed">(
    "idle",
  );
  const [retry, R] = useState(0);
  useEffect(() => {
    call("admin/notifications")
      .then(set)
      .catch(() => set(undefined));
  }, [retry]);
  return (
    <div className="monitorBox">
      <h3>{t ? "மின்னஞ்சல் அறிவிப்புகள்" : "Email notifications"}</h3>
      {info ? (
        <p>
          {info.enabled
            ? t
              ? "அமைக்கப்பட்டது"
              : "Configured"
            : t
              ? "அனுப்புதல் நிலுவை"
              : "Delivery not configured"}{" "}
          · {info.pending} {t ? "நிலுவை" : "queued"} · {info.sent}{" "}
          {t ? "சேவை ஏற்றது" : "accepted by provider"}
        </p>
      ) : (
        <p>{t ? "நிலை கிடைக்கவில்லை" : "Status unavailable"}</p>
      )}
      {info?.enabled && (
        <button
          disabled={test === "sending" || test === "sent"}
          onClick={async () => {
            testStatus("sending");
            try {
              await call("admin/notifications/test", {});
              testStatus("sent");
            } catch {
              testStatus("failed");
            }
          }}
        >
          {t ? "சோதனை மின்னஞ்சல் அனுப்பு" : "Send test email"}
        </button>
      )}
      {test === "sent" && (
        <p role="status">
          {t ? "மின்னஞ்சல் சேவை ஏற்றது" : "Test accepted by email provider"}
        </p>
      )}
      {test === "failed" && (
        <p role="alert">
          {t ? "அனுப்ப முடியவில்லை" : "Test email could not be sent"}
        </p>
      )}
      <button onClick={() => R(retry + 1)}>
        {t ? "நிலையைப் புதுப்பி" : "Refresh status"}
      </button>
    </div>
  );
}
