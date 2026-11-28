import os
import sqlite3
from datetime import datetime
import pandas as pd
from groq import Groq
from dotenv import load_dotenv
from services.extractor import InvoiceSchema
from services.rag_policy import PolicyVectorRetriever

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL_NAME = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
DB_PATH = "procurement.db"


def init_audit_table():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS reconciliation_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT,
            invoice_number TEXT,
            po_number TEXT,
            vendor_name TEXT,
            billed_total REAL,
            approved_total REAL,
            variance_amount REAL,
            status TEXT,
            anomalies TEXT,
            cited_policies TEXT,
            audit_summary TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def get_po_from_db(po_number: str) -> pd.DataFrame:
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        "SELECT * FROM purchase_orders WHERE UPPER(po_number) = UPPER(?)",
        conn,
        params=(po_number.strip(),),
    )
    conn.close()
    return df


def check_duplicate_invoice(invoice_number: str) -> bool:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM reconciliation_logs WHERE UPPER(invoice_number) = UPPER(?)",
        (invoice_number.strip(),),
    )
    count = cur.fetchone()[0]
    conn.close()
    return count > 0


def save_audit_log(record: dict):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO reconciliation_logs (
            timestamp, invoice_number, po_number, vendor_name,
            billed_total, approved_total, variance_amount,
            status, anomalies, cited_policies, audit_summary
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record["timestamp"],
            record["invoice_number"],
            record["po_number"],
            record["vendor_name"],
            record["billed_total"],
            record["approved_total"],
            record["variance_amount"],
            record["status"],
            record["anomalies"],
            record["cited_policies"],
            record["audit_summary"],
        ),
    )
    conn.commit()
    conn.close()


def fetch_audit_logs() -> pd.DataFrame:
    init_audit_table()
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        "SELECT * FROM reconciliation_logs ORDER BY id DESC",
        conn,
    )
    conn.close()
    return df


def run_reconciliation_agent(invoice: InvoiceSchema) -> dict:
    init_audit_table()
    trace = [
        f"1. Extracted structured invoice `{invoice.invoice_number}` referencing PO `{invoice.po_number}`."
    ]

    is_duplicate = check_duplicate_invoice(invoice.invoice_number)
    if is_duplicate:
        trace.append(f"2. Duplicate Check: Invoice `{invoice.invoice_number}` already exists in audit log.")
    else:
        trace.append(f"2. Duplicate Check: Invoice `{invoice.invoice_number}` is unique.")

    po_df = get_po_from_db(invoice.po_number)
    anomalies = []
    approved_total = 0.0

    if po_df.empty:
        trace.append(f"3. PO Lookup: No matching PO found for `{invoice.po_number}`.")
        status = "REJECTED"
        anomalies.append(f"Invalid / Missing PO `{invoice.po_number}` in procurement database.")
        variance = invoice.grand_total
        po_context = "No PO record found."
    else:
        po = po_df.iloc[0]
        approved_total = float(po["total_approved_amount"])
        variance = round(float(invoice.grand_total) - approved_total, 2)
        trace.append(f"3. PO Lookup: Matched `{po['po_number']}` (Approved Total: ₹{approved_total:,.2f}).")

        if invoice.vendor_name.strip().lower() != str(po["vendor_name"]).strip().lower():
            anomalies.append(
                f"Vendor Mismatch: Billed '{invoice.vendor_name}', Approved '{po['vendor_name']}'."
            )
        if int(invoice.quantity) != int(po["approved_qty"]):
            anomalies.append(
                f"Quantity Mismatch: Billed {invoice.quantity}, Approved {po['approved_qty']}."
            )
        if float(invoice.unit_price) != float(po["unit_price"]):
            pct_diff = ((float(invoice.unit_price) - float(po["unit_price"])) / float(po["unit_price"])) * 100
            anomalies.append(
                f"Unit Price Variance ({pct_diff:+.1f}%): Billed ₹{invoice.unit_price:,.2f}, Approved ₹{float(po['unit_price']):,.2f}."
            )
        if abs(float(invoice.grand_total) - approved_total) > 1.0:
            anomalies.append(
                f"Grand Total Variance (₹{variance:+,.2f}): Billed ₹{invoice.grand_total:,.2f}, Approved ₹{approved_total:,.2f}."
            )

        if is_duplicate:
            anomalies.append(f"Duplicate Submission: Invoice `{invoice.invoice_number}` was previously processed.")

        status = "APPROVED" if len(anomalies) == 0 else "FLAGGED FOR AUDIT"
        po_context = po.to_dict()

    # RAG Policy Retrieval
    retriever = PolicyVectorRetriever()
    rag_query = f"{status} {' '.join(anomalies)} {invoice.item_description} invoice PO reconciliation"
    retrieved_policies = retriever.retrieve_relevant_policies(rag_query, top_k=2)
    cited_policy_text = " | ".join([p["policy"] for p in retrieved_policies])
    trace.append("4. Policy RAG: Retrieved top matching procurement policy rules.")

    # AI Auditor Executive Summary
    audit_prompt = f"""
    You are a Senior Financial Risk & AP Audit Agent at a global financial institution.
    Analyze the reconciliation outcome and produce a concise, executive-ready 3-bullet summary
    (Findings, Policy & Risk Impact, Recommended Action).

    Status: {status}
    Invoice Extracted: {invoice.model_dump()}
    PO Reference: {po_context}
    Anomalies Detected: {anomalies}
    Relevant Policy Rules: {[p['policy'] for p in retrieved_policies]}
    """
    resp = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[{"role": "user", "content": audit_prompt}],
        temperature=0.2,
    )
    audit_summary = resp.choices[0].message.content
    trace.append("5. Auditor Agent: Generated executive audit recommendation and logged trail.")

    record = {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "invoice_number": invoice.invoice_number,
        "po_number": invoice.po_number,
        "vendor_name": invoice.vendor_name,
        "billed_total": float(invoice.grand_total),
        "approved_total": approved_total,
        "variance_amount": variance,
        "status": status,
        "anomalies": "; ".join(anomalies) if anomalies else "None",
        "cited_policies": cited_policy_text,
        "audit_summary": audit_summary,
    }
    save_audit_log(record)

    return {
        "status": status,
        "anomalies": anomalies,
        "variance_amount": variance,
        "approved_total": approved_total,
        "retrieved_policies": retrieved_policies,
        "audit_summary": audit_summary,
        "agent_trace": trace,
    }
