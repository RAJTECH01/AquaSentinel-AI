"""Optional, explicitly requested natural-language explanation of server-calculated facts."""
import json
import os
import threading
import time
from urllib.request import Request, HTTPRedirectHandler, build_opener
from uuid import UUID
from typing import Literal

from fastapi import HTTPException
from borewell import router, Strict, report_analysis

_lock = threading.Lock()
_last_call = 0.0


class Explain(Strict):
    language: Literal["en", "ta"] = "en"
    intent: Literal["summary", "changes", "next_steps"] = "summary"
    consent: Literal[True]


def ready():
    return bool(os.getenv("OPENAI_API_KEY") and os.getenv("AQUA_REPORT_MODEL"))


@router.get("/agent/status")
def agent_status():
    return {"configured": ready(), "provider": "OpenAI", "external_calls_require_consent": True}


def fallback(analysis, language):
    count = sum(f["status"] in ("outside_limit", "above_acceptable_conditional_range") for f in analysis["findings"])
    missing = sum(f["status"] == "missing" for f in analysis["findings"])
    if language == "ta":
        return (f"{count} அளவீடுகள் அமைக்கப்பட்ட ஏற்றுக்கொள்ளத்தக்க வரம்பிற்கு வெளியே உள்ளன. "
                f"{missing} அளவீடுகள் இல்லை. ஒரே ஆழ்துளைக் கிணற்றின் முந்தைய மாதிரியுடன் மட்டுமே ஒப்பீடு செய்யப்படுகிறது. "
                "இரண்டு அறிக்கைகளின் மாற்றம் மட்டும் நீண்டகாலப் போக்கை நிரூபிக்காது. ஆர்சனிக் மற்றும் நுண்ணுயிர் சோதனைகள் இதில் மதிப்பிடப்படவில்லை. "
                "இது குடிநீர் பாதுகாப்புச் சான்றிதழ் அல்ல. அடுத்த சோதனைகள் குறித்து அங்கீகரிக்கப்பட்ட ஆய்வகத்தை அணுகவும்.")
    return (f"{count} readings exceed configured acceptable bounds; {missing} readings are missing. "
            "Comparison uses only an earlier sample from this same borewell. Two readings alone do not establish a trend. "
            "Arsenic and microbiology are not assessed. This is not a drinking-water safety certificate. "
            "Discuss further testing with an accredited laboratory.")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_explanation(facts, body):
    instructions = (
        "You explain borewell laboratory measurements. Use only supplied server-calculated facts. "
        "Do not invent results, causes, laboratory verification, future predictions, or water safety. "
        "Never certify water safe or give treatment/medical instructions. Missing is not zero. "
        "Qualified (< or >) results are bounds, never exact values. EC has no configured drinking limit. "
        "Conditional ceilings are not proof of acceptability; alternate-source availability is unknown. "
        "A change between two samples does not establish a trend; lower pH is not necessarily better. "
        "Mention missing arsenic/microbiology testing and recommend laboratory review. "
        "Use concise plain text, under 220 words. Language: " + body.language + "; focus: " + body.intent
    )
    payload = {"model": os.environ["AQUA_REPORT_MODEL"], "instructions": instructions,
               "input": json.dumps(facts, allow_nan=False), "store": False, "max_output_tokens": 1500}
    req = Request("https://api.openai.com/v1/responses", data=json.dumps(payload).encode(),
                  headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"], "Content-Type": "application/json"})
    with build_opener(NoRedirect()).open(req, timeout=25) as response:
        raw = response.read(65537)
    if len(raw) > 65536:
        raise ValueError("Response too large")
    result = json.loads(raw)
    if result.get("status") != "completed":
        raise ValueError("Incomplete response")
    text = "\n".join(c["text"] for item in result.get("output", []) if item.get("type") == "message"
                     for c in item.get("content", []) if c.get("type") == "output_text")
    if not text.strip() or len(text) > 12000:
        raise ValueError("Invalid response")
    return text


@router.post("/{source_id}/reports/{report_id}/explain")
def explain(source_id: UUID, report_id: UUID, body: Explain):
    global _last_call
    analysis = report_analysis(source_id, report_id)
    base = {"text": fallback(analysis, body.language), "mode": "rules", "reason": "not_configured"}
    if not ready():
        return base
    if not _lock.acquire(blocking=False):
        raise HTTPException(429, "An explanation is already running. Try again shortly.")
    try:
        if time.monotonic() - _last_call < 10:
            raise HTTPException(429, "Wait ten seconds between AI explanations")
        _last_call = time.monotonic()
        # No names, source identifiers, locations, lab names, uploaded text or evidence.
        facts = {k: analysis[k] for k in ("sampled_at", "previous_sampled_at", "standard", "findings", "unassessed", "warning")}
        try:
            return {"text": request_explanation(facts, body), "mode": "openai", "reason": None}
        except (OSError, ValueError, KeyError, TypeError):
            return {**base, "reason": "provider_unavailable"}
    finally:
        _lock.release()
