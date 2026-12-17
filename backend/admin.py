"""Single-process local admin. Provision with python admin.py."""
import secrets
import hashlib
import os
import time
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, SecretStr
from measured_alerts import ack
from storage import DATA

router = APIRouter(prefix="/api/admin")
KEY = DATA/"admin.key"
bearer = HTTPBearer(auto_error=False)
sessions = {}
lock = Lock()


class Login(BaseModel):
    key: SecretStr


def require_admin(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    token = auth.credentials if auth else ""
    with lock:
        if sessions.get(token,0) <= time.monotonic():
            sessions.pop(token,None)
            raise HTTPException(401,"Admin login required")
    return token


@router.post("/login")
def login(body: Login, response: Response):
    digest = os.getenv("AQUA_ADMIN_SHA256")
    if not digest and not KEY.is_file():
        raise HTTPException(503,"Admin login is not configured")
    if not digest:
        digest = hashlib.sha256(KEY.read_bytes().strip()).hexdigest()
    submitted = hashlib.sha256(body.key.get_secret_value().encode()).hexdigest()
    if not secrets.compare_digest(submitted, digest):
        raise HTTPException(401,"Invalid key")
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


