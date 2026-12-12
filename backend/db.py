"""SQLite persistence for ClaimDesk.

One database for the whole product (the brief: both apps share the same
backend and database). Claims are the source of truth; policies and
garages are reference data loaded from the kit JSON files.
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "claimdesk.db"
DATA = ROOT / "data"
UPLOAD_DIR = ROOT / "uploads"

JSON_COLUMNS = ("declarations", "documents_submitted", "estimate", "flags",
                "missing_documents", "triage")

SCHEMA = """
CREATE TABLE IF NOT EXISTS policies (
    policy_no TEXT PRIMARY KEY,
    reg_no    TEXT,
    data      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS garages (
    garage_id TEXT PRIMARY KEY,
    data      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS claims (
    claim_id               TEXT PRIMARY KEY,
    policy_no              TEXT,
    claim_type             TEXT,
    incident_date          TEXT,
    reported_at            TEXT,
    garage_id              TEXT,
    description            TEXT,
    declarations           TEXT,
    documents_submitted    TEXT,
    estimate               TEXT,
    status                 TEXT,
    status_updated_at      TEXT,
    reminders_sent         INTEGER DEFAULT 0,
    last_reminder_at       TEXT,
    approved_amount_inr    INTEGER,
    estimated_payable_inr  INTEGER,
    flags                  TEXT,
    missing_documents      TEXT,
    triage                 TEXT,
    ncb_confirmed          INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS claim_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id    TEXT NOT NULL,
    ts          TEXT NOT NULL,
    actor       TEXT,
    action      TEXT,
    from_status TEXT,
    to_status   TEXT,
    note        TEXT
);
CREATE TABLE IF NOT EXISTS outbox (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id  TEXT,
    ts        TEXT,
    to_role   TEXT,
    template  TEXT,
    message   TEXT
);
CREATE TABLE IF NOT EXISTS photos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id    TEXT,
    filename    TEXT,
    uploaded_at TEXT,
    size        INTEGER
);
CREATE TABLE IF NOT EXISTS document_files (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id    TEXT,
    doc_type    TEXT,
    filename    TEXT,
    uploaded_at TEXT,
    size        INTEGER
);
"""


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    UPLOAD_DIR.mkdir(exist_ok=True)
    with connect() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM policies").fetchone()[0] == 0:
            for p in json.load(open(DATA / "policies.json"))["policies"]:
                conn.execute("INSERT INTO policies VALUES (?,?,?)",
                             (p["policy_no"], p["vehicle"]["reg_no"], json.dumps(p)))
        if conn.execute("SELECT COUNT(*) FROM garages").fetchone()[0] == 0:
            for g in json.load(open(DATA / "garages.json"))["garages"]:
                conn.execute("INSERT INTO garages VALUES (?,?)",
                             (g["garage_id"], json.dumps(g)))


def reset_db():
    """POST /api/admin/reset: claims back to exactly the seed data.
    Audit trail, outbox, photos and uploaded files go too."""
    init_db()
    seed = json.load(open(DATA / "seed_claims.json"))["claims"]
    with connect() as conn:
        for table in ("claims", "claim_events", "outbox", "photos", "document_files"):
            conn.execute(f"DELETE FROM {table}")
        for c in seed:
            conn.execute("INSERT INTO claims (claim_id) VALUES (?)", (c["claim_id"],))
            update_claim(c["claim_id"], **normalize_claim(c), conn=conn)
    if UPLOAD_DIR.exists():
        for child in UPLOAD_DIR.iterdir():
            if child.is_file():
                child.unlink()
            elif child.is_dir():
                for f in child.iterdir():
                    f.unlink()


def normalize_claim(c: dict) -> dict:
    """Map a kit claim dict (seed or posted) onto DB columns."""
    return {
        "policy_no": c.get("policy_no"),
        "claim_type": c.get("claim_type"),
        "incident_date": c.get("incident_date"),
        "reported_at": c.get("reported_at"),
        "garage_id": c.get("garage_id"),
        "description": c.get("description"),
        "declarations": c.get("declarations") or {},
        "documents_submitted": c.get("documents_submitted") or [],
        "estimate": c.get("estimate") or [],
        "status": c.get("status"),
        "status_updated_at": c.get("status_updated_at") or c.get("reported_at"),
        "reminders_sent": c.get("reminders_sent") or 0,
        "last_reminder_at": c.get("last_reminder_at"),
        "approved_amount_inr": c.get("approved_amount_inr"),
        "estimated_payable_inr": c.get("estimated_payable_inr"),
        "flags": c.get("flags") or [],
        "missing_documents": c.get("missing_documents") or [],
        "triage": c.get("triage") or {},
        "ncb_confirmed": 1 if c.get("ncb_confirmed") else 0,
    }


def update_claim(claim_id: str, conn=None, **fields):
    """Upsert arbitrary claim fields. JSON columns are encoded."""
    if not fields:
        return
    own = conn is None
    if own:
        conn = connect()
    try:
        cols, vals = [], []
        for key, value in fields.items():
            if key in JSON_COLUMNS:
                value = json.dumps(value)
            cols.append(key)
            vals.append(value)
        sets = ", ".join(f"{c} = ?" for c in cols)
        conn.execute(f"UPDATE claims SET {sets} WHERE claim_id = ?", [*vals, claim_id])
    finally:
        if own:
            conn.commit()
            conn.close()


def row_to_claim(row) -> dict:
    c = dict(row)
    for col in JSON_COLUMNS:
        c[col] = json.loads(c[col] or "null") if c[col] else {}
        if col in ("declarations", "triage") and not isinstance(c[col], dict):
            c[col] = {}
    return c


def get_claim(claim_id: str):
    with connect() as conn:
        row = conn.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    return row_to_claim(row) if row else None


def is_withdrawn(claim_id: str) -> bool:
    """True when the customer withdrew the claim after the NCB advisory.

    Such claims land in REJECTED, but they are a customer choice, not a
    coverage decision — the UIs word them very differently.
    """
    with connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM claim_events WHERE claim_id = ? AND action = 'customer_withdrew' "
            "LIMIT 1", (claim_id,)).fetchone()
    return bool(row)


def list_claims(status=None, policy_no=None, flag=None, sort=None):
    query = "SELECT * FROM claims"
    clauses, params = [], []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if policy_no:
        clauses.append("policy_no = ?")
        params.append(policy_no)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    claims = [row_to_claim(r) for r in rows]
    for c in claims:
        c["withdrawn"] = is_withdrawn(c["claim_id"])
    if flag:
        claims = [c for c in claims if flag in (c.get("flags") or [])]
    sort = sort or "newest"
    if sort == "oldest":
        claims.sort(key=lambda c: c.get("reported_at") or "")
    elif sort == "payout_desc":
        claims.sort(key=lambda c: c.get("estimated_payable_inr") or 0, reverse=True)
    else:  # newest first
        claims.sort(key=lambda c: c.get("reported_at") or "", reverse=True)
    return claims


def add_event(claim_id, actor, action, from_status=None, to_status=None, note=None, ts=None):
    with connect() as conn:
        conn.execute(
            "INSERT INTO claim_events (claim_id, ts, actor, action, from_status, to_status, note) "
            "VALUES (?,?,?,?,?,?,?)",
            (claim_id, ts or now_iso(), actor, action, from_status, to_status, note),
        )


def list_events(claim_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM claim_events WHERE claim_id = ? ORDER BY id", (claim_id,)).fetchall()
    return [dict(r) for r in rows]


def add_outbox_rows(claim_id, rows, ts=None):
    if not rows:
        return
    ts = ts or now_iso()
    with connect() as conn:
        for r in rows:
            conn.execute(
                "INSERT INTO outbox (claim_id, ts, to_role, template, message) VALUES (?,?,?,?,?)",
                (claim_id, ts, r.get("to"), r.get("template"), r.get("message")),
            )


def list_outbox(claim_id=None):
    query = "SELECT * FROM outbox"
    params = []
    if claim_id:
        query += " WHERE claim_id = ?"
        params.append(claim_id)
    with connect() as conn:
        rows = conn.execute(query + " ORDER BY id", params).fetchall()
    return [dict(r) for r in rows]


def add_photo(claim_id, filename, size, ts=None):
    with connect() as conn:
        conn.execute(
            "INSERT INTO photos (claim_id, filename, uploaded_at, size) VALUES (?,?,?,?)",
            (claim_id, filename, ts or now_iso(), size),
        )


def list_photos(claim_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM photos WHERE claim_id = ? ORDER BY id", (claim_id,)).fetchall()
    return [dict(r) for r in rows]


def add_document_file(claim_id, doc_type, filename, size, ts=None):
    with connect() as conn:
        conn.execute(
            "INSERT INTO document_files (claim_id, doc_type, filename, uploaded_at, size) "
            "VALUES (?,?,?,?,?)",
            (claim_id, doc_type, filename, ts or now_iso(), size),
        )


def list_document_files(claim_id):
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM document_files WHERE claim_id = ? ORDER BY id",
            (claim_id,)).fetchall()
    return [dict(r) for r in rows]


def get_policy(policy_no=None, reg_no=None):
    matches = search_policies(policy_no=policy_no, reg_no=reg_no)
    return matches[0] if matches else None


def search_policies(policy_no=None, reg_no=None):
    """All policies matching the policy number OR the registration number.
    A registration can in principle carry more than one policy, so callers
    get a list and can let the customer choose."""
    with connect() as conn:
        if policy_no:
            rows = conn.execute("SELECT data FROM policies WHERE policy_no = ?",
                                (policy_no,)).fetchall()
        elif reg_no:
            rows = conn.execute("SELECT data FROM policies WHERE reg_no = ?",
                               (reg_no.upper(),)).fetchall()
        else:
            return []
    return [json.loads(r["data"]) for r in rows]


def list_garages():
    with connect() as conn:
        rows = conn.execute("SELECT data FROM garages").fetchall()
    return [json.loads(r["data"]) for r in rows]


def get_garage(garage_id):
    with connect() as conn:
        row = conn.execute("SELECT data FROM garages WHERE garage_id = ?",
                           (garage_id,)).fetchone()
    return json.loads(row["data"]) if row else None


def next_claim_id():
    """Generate the next claim id: CL-0117 after the seed's CL-0116."""
    with connect() as conn:
        rows = conn.execute("SELECT claim_id FROM claims").fetchall()
    highest = 0
    for r in rows:
        cid = r["claim_id"] or ""
        if cid.startswith("CL-"):
            try:
                highest = max(highest, int(cid.split("-")[1]))
            except (IndexError, ValueError):
                pass
    return f"CL-{highest + 1:04d}"
