"""Single-process local admin. Provision with python admin.py."""
import secrets
import hashlib
import os
import time
from threading import Lock
from collections import OrderedDict

from fastapi import APIRouter, Depends, HTTPException, Response, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, SecretStr, Field
from measured_alerts import ack
from storage import DATA

router = APIRouter(prefix="/api/admin")
KEY = DATA/"admin.key"
bearer = HTTPBearer(auto_error=False)
sessions = {}
lock = Lock()
# Bounded per-process counters. Only use the server-provided client address.
failures = OrderedDict()
WINDOW = 60
MAX_FAILURES = 8


class Login(BaseModel):
    key: SecretStr = Field(min_length=1,max_length=512)


def require_admin(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    token = auth.credentials if auth else ""
    with lock:
        if sessions.get(token,0) <= time.monotonic():
            sessions.pop(token,None)
            raise HTTPException(401,"Admin login required")
    return token


@router.post("/login")
def login(body: Login, response: Response, request: Request = None):
    digest = os.getenv("AQUA_ADMIN_SHA256")
    if not digest and (os.getenv("RENDER") or not KEY.is_file()):
        raise HTTPException(503,"Admin login is not configured")
    if not digest:
        digest = hashlib.sha256(KEY.read_bytes().strip()).hexdigest()
    submitted = hashlib.sha256(body.key.get_secret_value().encode()).hexdigest()
    address = request.client.host if request and request.client else "local"
    with lock:
        now = time.monotonic()
        count, until = failures.get(address,(0,now+WINDOW))
        if now >= until:
            count, until = 0, now+WINDOW
        if count >= MAX_FAILURES:
            raise HTTPException(429,"Wait before retrying",headers={"Retry-After":str(int(until-now)+1)})
        if not secrets.compare_digest(submitted, digest):
            failures[address]=(count+1,until)
            failures.move_to_end(address)
            if len(failures)>2048:
                failures.popitem(last=False)
            raise HTTPException(401,"Invalid key")
        failures.pop(address,None)
    token = secrets.token_urlsafe(32)
    with lock:
        for old in list(sessions):
            if sessions[old] <= time.monotonic():
                del sessions[old]
        sessions[token] = time.monotonic()+1800
    response.headers["Cache-Control"] = "no-store"
    return dict(access_token=token,token_type="bearer",expires_in=1800)


@router.post("/logout")
def logout(token: str = Depends(require_admin)):
    with lock:
        sessions.pop(token,None)
    return {"logged_out":True}


@router.post("/pilot-alerts/{sample_id}/{parameter}/ack")
def acknowledge(sample_id:int, parameter:str, token:str=Depends(require_admin)):
    return {"updated":ack(sample_id,parameter)}


if __name__=="__main__":
    DATA.mkdir(exist_ok=True)
    with KEY.open("x",encoding="ascii") as f:
        f.write(secrets.token_urlsafe(32))
    print("Admin key created in backend/data/admin.key. Keep it private.")


