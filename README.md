# FinGuard AI — Accounts Payable & PO Reconciliation Engine

An AI-assisted Accounts Payable (AP) workflow that extracts structured invoice data from PDFs, reconciles invoices against Purchase Orders (POs) in SQLite, checks for duplicates and policy rules via retrieval, and generates executive audit summaries with persistent audit logging and Excel export.

## Key Features
## Dashboard Preview
![FinGuard AI Dashboard](Screenshot 2026-11-28 220258.png)
- **Structured LLM Extraction:** Uses Pydantic schemas and Groq LLM JSON mode to extract invoice fields (`invoice_number`, `po_number`, `vendor_name`, `quantity`, `unit_price`, `gst_amount`, `grand_total`) from PDF text.
- **Deterministic PO Reconciliation & Duplicate Check:** Matches extracted invoice data against SQLite `purchase_orders` records, flags unit price/quantity/total variances, and detects duplicate invoice submissions.
- **Policy RAG Grounding:** Retrieves relevant rules from `data/procurement_policy.txt` using cosine similarity over token vectors to cite applicable procurement policies.
- **AI Auditor Summary & Audit Trail:** Generates a 3-point executive audit summary, displays step-by-step agent execution trace, logs runs to SQLite (`reconciliation_logs`), and exports reports to `.xlsx`.
- **Batch Processing:** Supports uploading and reconciling multiple vendor invoice PDFs in a single run.

## Architecture Flow
1. **PDF Ingestion (`pypdf`)** → Extracts text from uploaded invoice PDFs.
2. **Structured Extraction (`services/extractor.py`)** → Parses raw text into `InvoiceSchema` via Groq API.
3. **Reconciliation & Policy RAG (`services/reconciler.py`, `services/rag_policy.py`)** → Checks SQLite PO table and audit log for mismatches/duplicates, retrieves matching policy rules, and generates an executive audit summary.
4. **Dashboard & Export (`app.py`)** → Displays KPIs, batch reconciliation cards, agent trace, and `.xlsx` export.

## Project Structure
```text
finguard-ai/
├── app.py
├── sample_data.py
├── requirements.txt
├── .gitignore
├── data/
│   └── procurement_policy.txt
└── services/
    ├── __init__.py
    ├── extractor.py
    ├── rag_policy.py
    └── reconciler.py
