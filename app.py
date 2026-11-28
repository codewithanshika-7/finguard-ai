import io
import sqlite3
import pandas as pd
import streamlit as st
from services.extractor import extract_text_from_pdf, parse_invoice_with_llm
from services.reconciler import (
    init_audit_table,
    fetch_audit_logs,
    run_reconciliation_agent,
)

st.set_page_config(
    page_title="FinGuard AI | Enterprise AP Reconciliation",
    page_icon="🛡️",
    layout="wide",
)

# Custom Fintech Card Styling
st.markdown(
    """
    <style>
        .main-header {
            background: linear-gradient(90deg, #0f172a 0%, #1e293b 100%);
            padding: 1.4rem 1.8rem;
            border-radius: 12px;
            border: 1px solid #334155;
            margin-bottom: 1.2rem;
        }
        .main-header h1 {
            color: #f8fafc;
            font-size: 1.75rem;
            margin: 0;
        }
        .main-header p {
            color: #94a3b8;
            margin: 0.35rem 0 0 0;
            font-size: 0.95rem;
        }
        .badge-flagged {
            background-color: rgba(239, 68, 68, 0.16);
            color: #fca5a5;
            border: 1px solid #ef4444;
            padding: 0.35rem 0.75rem;
            border-radius: 999px;
            font-weight: 600;
            display: inline-block;
        }
        .badge-approved {
            background-color: rgba(16, 185, 129, 0.16);
            color: #6ee7b7;
            border: 1px solid #10b981;
            padding: 0.35rem 0.75rem;
            border-radius: 999px;
            font-weight: 600;
            display: inline-block;
        }
        .badge-rejected {
            background-color: rgba(245, 158, 11, 0.16);
            color: #fcd34d;
            border: 1px solid #f59e0b;
            padding: 0.35rem 0.75rem;
            border-radius: 999px;
            font-weight: 600;
            display: inline-block;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

init_audit_table()

st.markdown(
    """
    <div class="main-header">
        <h1>FinGuard AI — Accounts Payable & PO Reconciliation Engine</h1>
        <p>Structured LLM Extraction • SQL Three-Way Matching • Policy RAG Grounding • Persistent Audit Trail</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# Sidebar: Procurement Master Data
with st.sidebar:
    st.header("Master Purchase Orders")
    try:
        conn = sqlite3.connect("procurement.db")
        po_df = pd.read_sql_query("SELECT * FROM purchase_orders", conn)
        conn.close()
        st.dataframe(po_df, use_container_width=True, hide_index=True)
    except Exception:
        st.info("Run `python sample_data.py` to initialize POs.")

    st.divider()
    st.caption("Architecture: PDF → Pydantic/Groq → SQLite PO → Policy RAG → Audit Log")

# Top KPI Row
logs_df = fetch_audit_logs()
total_processed = len(logs_df)
flagged_count = int((logs_df["status"] != "APPROVED").sum()) if total_processed > 0 else 0
approved_count = int((logs_df["status"] == "APPROVED").sum()) if total_processed > 0 else 0
total_variance = float(logs_df["variance_amount"].sum()) if total_processed > 0 else 0.0

k1, k2, k3, k4 = st.columns(4)
k1.metric("Invoices Audited", total_processed)
k2.metric("Approved", approved_count)
k3.metric("Flagged / Rejected", flagged_count)
k4.metric("Net Variance (₹)", f"₹{total_variance:,.2f}")

tab1, tab2 = st.tabs(["⚡ Batch Reconciliation Agent", "📊 Audit Trail & Excel Export"])

with tab1:
    uploaded_files = st.file_uploader(
        "Upload Vendor Invoice PDFs (Single or Batch)",
        type=["pdf"],
        accept_multiple_files=True,
    )

    if uploaded_files and st.button("Run Reconciliation Pipeline", type="primary"):
        for pdf_file in uploaded_files:
            with st.container(border=True):
                st.subheader(f"Invoice File: `{pdf_file.name}`")
                with st.spinner("Running extraction, SQL matching, policy RAG, and audit summary..."):
                    raw_text = extract_text_from_pdf(pdf_file)
                    invoice_obj = parse_invoice_with_llm(raw_text)
                    result = run_reconciliation_agent(invoice_obj)

                status = result["status"]
                badge_class = (
                    "badge-approved"
                    if status == "APPROVED"
                    else ("badge-flagged" if status == "FLAGGED FOR AUDIT" else "badge-rejected")
                )
                st.markdown(f'<span class="{badge_class}">Status: {status}</span>', unsafe_allow_html=True)

                c_left, c_right = st.columns([1, 1.3])
                with c_left:
                    st.markdown("**Extracted Structured Payload (JSON)**")
                    st.json(invoice_obj.model_dump())

                with c_right:
                    st.markdown("**Detected Anomalies**")
                    if result["anomalies"]:
                        for item in result["anomalies"]:
                            st.warning(item)
                    else:
                        st.success("All PO line items, quantities, and totals match.")

                    st.markdown("**Policy RAG Citations**")
                    for pol in result["retrieved_policies"]:
                        st.caption(f"• {pol['policy']} *(similarity: {pol['score']})*")

                    st.markdown("**AI Auditor Executive Summary**")
                    st.info(result["audit_summary"])

                with st.expander("View Agent Execution Trace"):
                    for step in result["agent_trace"]:
                        st.write(step)

with tab2:
    current_logs = fetch_audit_logs()
    if current_logs.empty:
        st.info("No audit records yet. Run reconciliation on an invoice in the first tab.")
    else:
        st.dataframe(current_logs, use_container_width=True, hide_index=True)

        buffer = io.BytesIO()
        with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
            current_logs.to_excel(writer, index=False, sheet_name="Audit_Logs")
        buffer.seek(0)

        st.download_button(
            label="📥 Download Audit Report (Excel .xlsx)",
            data=buffer,
            file_name="finguard_audit_report.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )