import sqlite3
from fpdf import FPDF


def create_po_database():
    conn = sqlite3.connect("procurement.db")
    cursor = conn.cursor()

    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS purchase_orders (
            po_number TEXT PRIMARY KEY,
            vendor_name TEXT,
            item_description TEXT,
            approved_qty INTEGER,
            unit_price REAL,
            gst_rate REAL,
            total_approved_amount REAL
        )
        """
    )

    sample_pos = [
        ("PO-2026-101", "Apex Tech Supplies", "Dell Latitude Laptops", 5, 60000.0, 18.0, 354000.0),
        ("PO-2026-102", "CloudServe India", "Annual Cloud Hosting", 1, 120000.0, 18.0, 141600.0),
    ]

    cursor.executemany(
        "INSERT OR REPLACE INTO purchase_orders VALUES (?, ?, ?, ?, ?, ?, ?)",
        sample_pos,
    )
    conn.commit()
    conn.close()
    print("SQLite PO Database created successfully!")


def make_pdf(filename: str, text_block: str):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=12)
    for line in text_block.strip().split("\n"):
        pdf.cell(0, 10, text=line.strip(), new_x="LMARGIN", new_y="NEXT")
    pdf.output(filename)
    print(f"Created {filename}")


if __name__ == "__main__":
    create_po_database()

    mismatch_invoice = """
    TAX INVOICE
    Invoice Number: INV-9981
    Invoice Date: 2026-11-25
    PO Reference: PO-2026-101
    Vendor Name: Apex Tech Supplies
    Item Description: Dell Latitude Laptops
    Quantity: 5
    Unit Price: 65000.00
    Subtotal: 325000.00
    GST (18%): 58500.00
    Grand Total: 383500.00
    """

    approved_invoice = """
    TAX INVOICE
    Invoice Number: INV-2045
    Invoice Date: 2026-11-26
    PO Reference: PO-2026-102
    Vendor Name: CloudServe India
    Item Description: Annual Cloud Hosting
    Quantity: 1
    Unit Price: 120000.00
    Subtotal: 120000.00
    GST (18%): 21600.00
    Grand Total: 141600.00
    """

    make_pdf("test_invoice_mismatch.pdf", mismatch_invoice)
    make_pdf("test_invoice_approved.pdf", approved_invoice)