"""ClaimDesk backend API (port 8000).

Serves both apps (customer :3000, ops :3001) and the judges'
check_practice.py. Contract endpoints (02-rules Part C):

  POST /api/admin/reset      -> database back to exactly the seed data
  POST /api/claims           -> triage a newly filed claim
  POST /api/admin/run-sla    -> SLA job as of "now"
"""
import os
import re
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend import db
from backend.engine import flags, notifications
from backend.engine.sla import run_sla
from backend.engine.triage import triage

ROOT = Path(__file__).resolve().parent.parent
UPLOAD_DIR = db.UPLOAD_DIR

app = FastAPI(title="ClaimDesk API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", "http://127.0.0.1:3000",
        "http://localhost:3001", "http://127.0.0.1:3001",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)
UPLOAD_DIR.mkdir(exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.on_event("startup")
def startup():
    db.init_db()
    # Fresh database -> start from the seed data. A restart with existing
    # claims never wipes anything (Level 1: data survives a restart).
    if not db.list_claims():
        db.reset_db()
    # The SLA job also runs on a schedule: set ENABLE_SLA_SCHEDULE=1.
    # Off by default so a background tick can never mutate state between
    # the judges' reset and their run-sla call (logged in DECISION_LOG).
    if os.environ.get("ENABLE_SLA_SCHEDULE") == "1":
        import threading

        def tick():
            apply_sla(datetime.now())

        timer = threading.Timer(300.0, tick)
        timer.daemon = True
        timer.start()


# ---------------------------------------------------------------- helpers

def claim_view(c: dict) -> dict:
    """What the apps see: the claim plus its photos with URLs."""
    view = {k: c.get(k) for k in (
        "claim_id", "policy_no", "claim_type", "incident_date", "reported_at",
        "garage_id", "description", "declarations", "documents_submitted",
        "estimate", "status", "status_updated_at", "reminders_sent",
        "last_reminder_at", "approved_amount_inr", "estimated_payable_inr",
        "flags", "missing_documents", "triage", "ncb_confirmed")}
    view["withdrawn"] = db.is_withdrawn(c["claim_id"])
    view["photos"] = [
        {**p, "url": f"/uploads/{c['claim_id']}/{p['filename']}"}
        for p in db.list_photos(c["claim_id"])
    ]
    view["document_files"] = [
        {**f, "url": f"/uploads/{c['claim_id']}/{f['filename']}"}
        for f in db.list_document_files(c["claim_id"])
    ]
    # Seed claims predate the engine and can carry a null missing list. A claim
    # that says "documents needed" must always name the documents (B1), so
    # derive it live for those; freshly filed claims already store it.
    if not view["missing_documents"] and view["status"] in ("DOCS_PENDING",
                                                            "AUTO_CLOSED"):
        view["missing_documents"] = flags.missing_documents(c)
    return view


def detail_view(c: dict) -> dict:
    return {
        "claim": claim_view(c),
        "policy": db.get_policy(c.get("policy_no")),
        "garage": db.get_garage(c.get("garage_id")),
        "events": db.list_events(c["claim_id"]),
        "outbox": db.list_outbox(c["claim_id"]),
    }


def other_claims_for(claim_id):
    return [c for c in db.list_claims() if c["claim_id"] != claim_id]


def retriage(claim: dict, actor="engine", action="re-triaged",
             skip_ncb=None, send_outbox=True) -> dict:
    """Re-run triage for an existing claim (documents arrived, NCB
    confirmed). Never re-sends the ACK — that belongs to filing only."""
    policy = db.get_policy(claim.get("policy_no"))
    garage = db.get_garage(claim.get("garage_id"))
    others = other_claims_for(claim["claim_id"])
    result = triage(claim, policy, garage, others,
                    skip_ncb=skip_ncb if skip_ncb is not None
                    else bool(claim.get("ncb_confirmed")))
    old_status = claim.get("status")
    db.update_claim(claim["claim_id"],
                    status=result["status"],
                    status_updated_at=db.now_iso(),
                    flags=result["flags"],
                    missing_documents=result["missing_documents"],
                    estimated_payable_inr=result["estimated_payable_inr"],
                    triage=result)
    db.add_event(claim["claim_id"], actor, action, old_status, result["status"],
                 result["reason"])
    if send_outbox:
        rows = notifications.for_triage(claim, result)
        rows = [r for r in rows if r["template"] != "ACK"]
        db.add_outbox_rows(claim["claim_id"], rows)
    return result


def apply_sla(now) -> list:
    """Run the SLA job against the live database; returns the actions."""
    claims = db.list_claims()
    actions = run_sla(claims, now)
    for a in actions:
        db.update_claim(a["claim_id"], **a["updates"])
        claim = db.get_claim(a["claim_id"])
        db.add_event(a["claim_id"], "sla", a["rule"], claim.get("status"),
                     a["updates"].get("status", claim.get("status")),
                     f"{a['rule']} -> {a['action']} as of {now.isoformat() if isinstance(now, datetime) else now}")
        if a.get("outbox"):
            db.add_outbox_rows(a["claim_id"], [a["outbox"]])
    return [{"claim_id": a["claim_id"], "action": a["action"]} for a in actions]


# ------------------------------------------------- Part C: the contract

@app.post("/api/admin/reset")
def admin_reset():
    db.reset_db()
    return {"ok": True}


@app.post("/api/claims")
def file_claim(body: dict):
    claim_id = (body.get("claim_id") or "").strip() or db.next_claim_id()
    policy = db.get_policy(body.get("policy_no")) or \
        db.get_policy(reg_no=body.get("reg_no"))
    garage = db.get_garage(body.get("garage_id"))
    others = other_claims_for(claim_id)

    claim = {
        "claim_id": claim_id,
        "policy_no": body.get("policy_no"),
        "claim_type": body.get("claim_type"),
        "incident_date": body.get("incident_date"),
        "reported_at": body.get("reported_at") or db.now_iso(),
        "garage_id": body.get("garage_id"),
        "description": body.get("description", ""),
        "declarations": body.get("declarations") or {},
        "documents_submitted": body.get("documents_submitted") or [],
        "estimate": body.get("estimate") or [],
    }
    result = triage(claim, policy, garage, others)

    fields = db.normalize_claim(claim)
    fields.update(
        status=result["status"],
        status_updated_at=claim["reported_at"],
        flags=result["flags"],
        missing_documents=result["missing_documents"],
        estimated_payable_inr=result["estimated_payable_inr"],
        triage=result,
    )
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO claims (claim_id) VALUES (?)", (claim_id,))
    db.update_claim(claim_id, **fields)
    db.add_event(claim_id, "customer", "filed", None, result["status"],
                 result["reason"])
    db.add_outbox_rows(claim_id, notifications.for_triage(claim, result))

    return {
        "claim_id": claim_id,
        "status": result["status"],
        "flags": result["flags"],
        "estimated_payable_inr": result["estimated_payable_inr"],
        "missing_documents": result["missing_documents"],
        "notifications": result["notifications"],
    }


@app.post("/api/admin/run-sla")
def admin_run_sla(body: dict):
    now = body.get("now") or db.now_iso()
    if isinstance(now, str):
        now = now.replace(" ", "T")
    return {"actions": apply_sla(now)}


# ------------------------------------------------------------ reference

@app.get("/api/health")
def health():
    return {"ok": True, "claims": len(db.list_claims())}


@app.get("/api/policies")
def find_policy(policy_no: str = None, reg_no: str = None):
    """Look up by policy number OR by registration number. One match returns
    the policy object itself; several matches return {"policies": [...]} so
    the customer can pick which one they mean."""
    matches = db.search_policies(policy_no=policy_no, reg_no=reg_no)
    if not matches:
        raise HTTPException(404, "No policy found for those details.")
    if len(matches) == 1:
        return matches[0]
    return {"policies": matches}


@app.get("/api/garages")
def garages():
    return db.list_garages()


@app.get("/api/claims")
def claims_list(status: str = None, policy_no: str = None, flag: str = None,
               sort: str = Query("newest", pattern="^(newest|oldest|payout_desc)$")):
    return [claim_view(c) for c in db.list_claims(status, policy_no, flag, sort)]


@app.get("/api/claims/{claim_id}")
def claim_detail(claim_id: str):
    c = db.get_claim(claim_id)
    if not c:
        raise HTTPException(404, f"No claim {claim_id}.")
    return detail_view(c)


# ------------------------------------------------- customer app actions

@app.post("/api/claims/{claim_id}/documents")
def add_documents(claim_id: str, body: dict):
    c = db.get_claim(claim_id)
    if not c:
        raise HTTPException(404, f"No claim {claim_id}.")
    added = [d for d in (body.get("documents") or []) if d]
    submitted = list(c.get("documents_submitted") or [])
    for d in added:
        if d not in submitted:
            submitted.append(d)
    db.update_claim(claim_id, documents_submitted=submitted)
    db.add_event(claim_id, "customer", "documents_added", c["status"], c["status"],
                 ", ".join(added) or None)
    # DOCS_PENDING: new docs may change the triage. AUTO_CLOSED: the customer
    # was promised they can re-open "anytime with the documents" — uploading
    # re-triages and resumes the claim.
    if c["status"] in ("DOCS_PENDING", "AUTO_CLOSED"):
        c["documents_submitted"] = submitted
        retriage(c, actor="engine", action="re-triaged after documents")
    return db.get_claim(claim_id) and claim_view(db.get_claim(claim_id))


_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


@app.post("/api/claims/{claim_id}/photos")
async def upload_photos(claim_id: str, files: list[UploadFile] = File(...)):
    c = db.get_claim(claim_id)
    if not c:
        raise HTTPException(404, f"No claim {claim_id}.")
    folder = UPLOAD_DIR / claim_id
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for f in files:
        suffix = Path(f.filename or "photo.jpg").suffix or ".jpg"
        name = f"{uuid.uuid4().hex[:12]}{suffix}"
        data = await f.read()
        (folder / name).write_bytes(data)
        db.add_photo(claim_id, name, len(data))
        saved.append(name)
    db.add_event(claim_id, "customer", "photos_uploaded", c["status"], c["status"],
                 f"{len(saved)} photo(s)")
    # An uploaded photo counts as the PHOTOS document (brief, section 3.1).
    submitted = list(c.get("documents_submitted") or [])
    if "PHOTOS" not in submitted and saved:
        submitted.append("PHOTOS")
        db.update_claim(claim_id, documents_submitted=submitted)
    # DOCS_PENDING: new docs may change the triage. AUTO_CLOSED: re-opens the
    # claim, as the AUTO_CLOSED message promises.
    if c["status"] in ("DOCS_PENDING", "AUTO_CLOSED"):
        c = db.get_claim(claim_id)
        retriage(c, actor="engine", action="re-triaged after documents")
    return claim_view(db.get_claim(claim_id))


@app.post("/api/claims/{claim_id}/document-files")
async def upload_document_files(claim_id: str, files: list[UploadFile] = File(...),
                                doc_type: str = Form(...)):
    """Upload the actual document files (photo/PDF of the garage estimate, RC,
    FIR…). Marks the document received, shows up for ops as verification
    evidence, and re-triages like any other document arrival."""
    if doc_type not in ("RC", "DRIVING_LICENCE", "REPAIR_ESTIMATE", "FIR",
                        "BOTH_KEYS"):
        raise HTTPException(400, f"Unknown document type {doc_type!r}.")
    c = db.get_claim(claim_id)
    if not c:
        raise HTTPException(404, f"No claim {claim_id}.")
    folder = UPLOAD_DIR / claim_id
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    for f in files:
        suffix = Path(f.filename or "doc.pdf").suffix or ".pdf"
        name = f"{uuid.uuid4().hex[:12]}{suffix}"
        data = await f.read()
        (folder / name).write_bytes(data)
        db.add_document_file(claim_id, doc_type, name, len(data))
        saved.append(name)
    db.add_event(claim_id, "customer", "document_uploaded", c["status"], c["status"],
                 f"{doc_type}: {len(saved)} file(s)")
    submitted = list(c.get("documents_submitted") or [])
    if doc_type not in submitted:
        submitted.append(doc_type)
        db.update_claim(claim_id, documents_submitted=submitted)
    if c["status"] in ("DOCS_PENDING", "AUTO_CLOSED"):
        c = db.get_claim(claim_id)
        retriage(c, actor="engine", action="re-triaged after documents")
    return claim_view(db.get_claim(claim_id))


@app.post("/api/claims/{claim_id}/ncb-decision")
def ncb_decision(claim_id: str, body: dict):
    c = db.get_claim(claim_id)
    if not c:
        raise HTTPException(404, f"No claim {claim_id}.")
    if c["status"] != "CUSTOMER_CONFIRMATION_PENDING":
        raise HTTPException(409, "This claim is not waiting for an NCB decision.")
    if body.get("proceed"):
        db.update_claim(claim_id, ncb_confirmed=1)
        c["ncb_confirmed"] = 1
        result = retriage(c, actor="customer",
                          action="customer chose to claim despite NCB advisory")
        return claim_view(db.get_claim(claim_id))
    # PO-confirmed flow (12 Dec): a customer's own withdrawal is never stamped
    # REJECTED — that reads as a denial on their record. It closes softly as
    # AUTO_CLOSED, NCB intact, and re-opens automatically if they upload
    # documents later. The claim is still never paid without valid documents
    # (R3 gates every re-triage).
    db.update_claim(claim_id, status="AUTO_CLOSED", status_updated_at=db.now_iso())
    db.add_event(claim_id, "customer", "customer_withdrew",
                 "CUSTOMER_CONFIRMATION_PENDING", "AUTO_CLOSED",
                 "withdrew after NCB advisory: claim not worth it, NCB kept")
    db.add_outbox_rows(claim_id, [{
        "to": "customer", "template": "WITHDRAWN",
        "message": (f"We've closed claim {claim_id} as you asked. Your "
                    "no-claim bonus stays intact for renewal. Changed your "
                    "mind? Upload the documents anytime and we'll pick it "
                    "right back up."),
    }])
    return claim_view(db.get_claim(claim_id))


# ------------------------------------------------------- ops app actions

OPS_STATUSES = {
    "DOCS_PENDING", "MANUAL_REVIEW", "SENIOR_REVIEW", "FAST_TRACK_APPROVED",
    "APPROVED", "SETTLED", "REJECTED", "AUTO_CLOSED",
    "CUSTOMER_CONFIRMATION_PENDING", "REJECT_RECOMMENDED",
}


@app.post("/api/claims/{claim_id}/status")
def change_status(claim_id: str, body: dict):
    c = db.get_claim(claim_id)
    if not c:
        raise HTTPException(404, f"No claim {claim_id}.")
    new_status = body.get("status")
    if new_status not in OPS_STATUSES:
        raise HTTPException(400, f"Unknown status {new_status!r}.")
    if new_status == "REJECTED" and body.get("confirm") is not True:
        # B4: a human must confirm a rejection before the customer is told.
        raise HTTPException(400, "Confirm the rejection: pass confirm=true.")
    amount = body.get("approved_amount_inr")
    fields = {"status": new_status, "status_updated_at": db.now_iso()}
    note = body.get("note")
    if amount is not None:
        amount = max(0, int(amount))
        # Guardrail: ops can never pay more than the claim is worth — the
        # lesser of what the customer claimed and the engine's maximum
        # payable (which already applied depreciation, deductible and caps).
        claimed = sum(int(l.get("amount_inr") or 0)
                      for l in (c.get("estimate") or []))
        max_payable = c.get("estimated_payable_inr")
        if max_payable is not None:
            cap = int(max_payable) if claimed <= 0 else min(int(max_payable), claimed)
        else:
            cap = claimed
        if amount > cap:
            capped = (f"approved amount capped from ₹{int(body['approved_amount_inr']):,} "
                      f"to ₹{cap:,} — the maximum payable on this claim")
            amount = cap
            note = f"{note} — {capped}" if note else capped
        fields["approved_amount_inr"] = amount
    db.update_claim(claim_id, **fields)
    db.add_event(claim_id, body.get("actor") or "ops", "status_changed",
                 c["status"], new_status, note)
    rows = []
    if new_status in ("APPROVED", "SETTLED"):
        rows = [notifications.approved({"claim_id": claim_id},
                                       int(amount if amount is not None
                                           else c.get("estimated_payable_inr") or 0))]
    elif new_status == "REJECTED":
        rows = [notifications.rejected({"claim_id": claim_id},
                                       f"Reason: {body.get('note') or 'see claim history'}.")]
    db.add_outbox_rows(claim_id, rows)
    return claim_view(db.get_claim(claim_id))


@app.get("/api/admin/outbox")
def outbox(claim_id: str = None):
    return db.list_outbox(claim_id)
