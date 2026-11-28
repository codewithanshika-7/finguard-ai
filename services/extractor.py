import os
import json
from pypdf import PdfReader
from pydantic import BaseModel, Field
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL_NAME = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")


class InvoiceSchema(BaseModel):
    invoice_number: str = Field(description="Unique vendor invoice identifier")
    po_number: str = Field(description="Referenced Purchase Order number")
    vendor_name: str = Field(description="Supplier or vendor legal name")
    item_description: str = Field(description="Billed product or service description")
    quantity: int = Field(description="Billed quantity")
    unit_price: float = Field(description="Per-unit price in INR")
    gst_amount: float = Field(description="Total GST tax amount in INR")
    grand_total: float = Field(description="Final payable invoice amount in INR")


def extract_text_from_pdf(uploaded_file) -> str:
    reader = PdfReader(uploaded_file)
    pages_text = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = page.extract_text() or ""
        pages_text.append(f"--- Page {idx} ---\n{txt}")
    return "\n".join(pages_text)


def parse_invoice_with_llm(raw_text: str) -> InvoiceSchema:
    prompt = f"""
    Extract structured financial invoice fields from the text below.
    Return ONLY valid JSON matching this schema:
    {{
        "invoice_number": "string",
        "po_number": "string",
        "vendor_name": "string",
        "item_description": "string",
        "quantity": 0,
        "unit_price": 0.0,
        "gst_amount": 0.0,
        "grand_total": 0.0
    }}

    Invoice Content:
    {raw_text}
    """
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {
                "role": "system",
                "content": "You are a precision financial AP extraction engine. Return strictly valid JSON with no markdown.",
            },
            {"role": "user", "content": prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.0,
    )
    data = json.loads(response.choices[0].message.content)
    return InvoiceSchema(**data)
