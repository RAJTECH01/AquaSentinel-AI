import json
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="AquaSentinel historical monitoring")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"],allow_methods=["GET"])
data = json.loads((Path(__file__).parent/"data/pilot.json").read_text(encoding="utf8"))

@app.get("/api/readings")
def readings():
    return data
