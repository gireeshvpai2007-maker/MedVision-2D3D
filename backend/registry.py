"""Local research registry. Use synthetic data until approved for real records."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/patients", tags=["Research registry"])
VIEWS = ("front", "rear", "left", "right")


class Session(BaseModel):
    knee: Literal["left", "right", "both"]

    class Config:
        extra = "forbid"


@contextmanager
def database():
    root = Path(os.environ.get("MEDVISION_DATA_DIR", Path.home() / ".medvision")).resolve()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(root / "registry.sqlite3", timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.executescript("""
            PRAGMA foreign_keys = ON;
            CREATE TABLE IF NOT EXISTS patients (
                patient_id TEXT PRIMARY KEY NOT NULL,
                created_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY NOT NULL,
                patient_id TEXT NOT NULL REFERENCES patients(patient_id),
                knee TEXT NOT NULL CHECK(knee IN ('left','right','both')),
                created_utc TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS sessions_patient ON sessions(patient_id);
        """)
        with db:
            yield db, root
    finally:
        db.close()


def require_patient(db, patient_id):
    row = db.execute("SELECT * FROM patients WHERE patient_id=?", (str(patient_id),)).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown patient ID")
    return dict(row)


def describe(root, row):
    folder = Path("sessions") / row["session_id"]

    def artifact(name):
        path = folder / name
        return {"path": path.as_posix(), "present": (root / path).is_file()}

    return {**dict(row), "cameras": {v: artifact(v + ".mp4") for v in VIEWS},
            "results": artifact("aligned.jsonl")}


@router.post("", status_code=201)
def create_patient():
    patient_id = str(uuid4())
    with database() as (db, _):
        db.execute("INSERT INTO patients(patient_id) VALUES (?)", (patient_id,))
        return require_patient(db, patient_id)


@router.get("/{patient_id}")
def get_patient(patient_id: UUID):
    with database() as (db, root):
        patient = require_patient(db, patient_id)
        rows = db.execute("SELECT * FROM sessions WHERE patient_id=? ORDER BY rowid",
                          (str(patient_id),))
        return {**patient, "sessions": [describe(root, row) for row in rows]}


@router.post("/{patient_id}/sessions", status_code=201)
def create_session(patient_id: UUID, session: Session):
    session_id = str(uuid4())
    with database() as (db, root):
        require_patient(db, patient_id)
        db.execute("INSERT INTO sessions(session_id, patient_id, knee) VALUES (?, ?, ?)",
                   (session_id, str(patient_id), session.knee))
        row = db.execute("SELECT * FROM sessions WHERE session_id=?", (session_id,)).fetchone()
        (root / "sessions" / session_id).mkdir(mode=0o700, parents=True)
        return describe(root, row)
