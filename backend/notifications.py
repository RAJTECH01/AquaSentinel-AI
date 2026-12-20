"""Transactional event delivery. Destinations come from server configuration only."""
import asyncio
import hashlib
import json
import logging
import os
import re
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException

from admin import require_admin
from cloud import configured, store
from drift_jobs import sweep

router = APIRouter(prefix="/api/admin/notifications",dependencies=[Depends(require_admin)])
log = logging.getLogger("aquasentinel.mail")
wake = asyncio.Event()


def enabled():
    recipient = os.getenv("AQUA_NOTIFY_TO","")
    return bool(os.getenv("RESEND_API_KEY") and re.fullmatch(r"[^\s,;<>@]+@[^\s,;<>@]+",recipient))


def deliver(subject, text, key):
    if not enabled():
        raise HTTPException(503,"Email is not configured")
    body = dict(to=[os.environ["AQUA_NOTIFY_TO"]],
                **{"from":os.getenv("AQUA_EMAIL_FROM","AquaSentinel <onboarding@resend.dev>")},
                subject="AquaSentinel | "+subject, text=text)
    req = Request("https://api.resend.com/emails",data=json.dumps(body).encode(),headers={
        "Authorization":"Bearer "+os.environ["RESEND_API_KEY"],
        "Content-Type":"application/json", "User-Agent":"AquaSentinel/1.0","Idempotency-Key":key})
    try:
        with urlopen(req,timeout=10) as response:
            if not json.load(response).get("id"):
                raise ValueError
    except (OSError,ValueError,AttributeError):
        raise HTTPException(502,"Email provider did not confirm acceptance") from None


def drift_message(event):
    saved = store("drift_run", id=event["dataset"], event=event["id"])
    if not saved:
        return None
    report = saved["report"]
    labels = {"score": "V5 probability", "NO3": "Nitrate", "chloride": "Chloride",
              "fluoride": "Fluoride"}
    readings = ", ".join(
        f"{labels.get(name, name)} (PSI {report['features'][name]['psi']:.3f})"
        for name in report["high"]
    )
    return ("V5 model drift detected",
            f"Approved dataset {event['dataset'][:12]} · {report['window_year']} · "
            f"{report['n']} stations.\nHigh drift against {report['reference_year']}: {readings}."
            "\n\nReview sensor units, sampling coverage and missing values in the admin Quality view. "
            "PSI measures changes in data distribution."
            "\nhttps://aquasentinel-rajtech01.onrender.com/#/dashboard/quality")


def drain():
    if not enabled():
        return
    for event in store("claim"):
        try:
            kind = event["kind"]
            if kind=="model_drift":
                message = drift_message(event)
                if message:
                    deliver(*message, f"aqua-drift-{event['id']}-{event['dataset']}")
                    store("delivered",event=event["id"])
                continue
            subject = {"pending":"New upload awaiting review","approved":"Dataset approved",
                       "rejected":"Dataset rejected or withdrawn"}[kind]
            detail = f"Dataset {event['dataset'][:12]} · {event['samples']} samples."
            if kind=="approved":
                detail += f"\nMeasurements outside selected limits: {event['exceedances']}."
                if event["exceedances"]:
                    subject += " · limit exceedances recorded"
            deliver(subject,detail+"\n\nReview the historical measurements. No water safety certification."
                    "\nhttps://aquasentinel-rajtech01.onrender.com/#/datasets",
                    f"aqua-{event['id']}-{event['dataset']}-{kind}")
            store("delivered",event=event["id"])
        except HTTPException:
            log.warning("Queued event %s remains unconfirmed",event["id"])


async def worker():
    while True:
        wake.clear()
        try:
            if configured():
                await asyncio.to_thread(sweep)
            await asyncio.to_thread(drain)
        except Exception:
            log.warning("Unable to process email queue. Retrying later.")
        try:
            await asyncio.wait_for(wake.wait(),timeout=60)
        except asyncio.TimeoutError:
            pass


@router.get("")
def status():
    return dict(enabled=enabled(),**store("mail_counts"))


@router.post("/test")
def test_email(session=Depends(require_admin)):
    # Suppress duplicate clicks for one admin session, without exposing the session token.
    key=hashlib.sha256(session.encode()).hexdigest()
    deliver("Notification test","Your AquaSentinel notification channel is connected. "
            "No water quality alert was generated.","aqua-test-"+key)
    return {"accepted":True}
