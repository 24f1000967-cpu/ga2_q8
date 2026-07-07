import re
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

SUFFIXES = (
    "Inc|LLC|Ltd|Corp|Corporation|Industries|Company|Co|Solutions|Group|"
    "Enterprises|Technologies|Systems|Partners|Associates|Services|Holdings|"
    "International|Global"
)

VENDOR_LABEL_RE = re.compile(
    r'(?:vendor|seller|supplier|from|bill\s*from|company|payee)\s*[:\-]\s*([^\n\r]+)',
    re.IGNORECASE,
)

VENDOR_SUFFIX_RE = re.compile(
    r'\b((?:[A-Z][\w&.\-]*\s+){1,4}(?:' + SUFFIXES + r')\.?'
    r'(?:\s+(?:' + SUFFIXES + r')\.?)*)'
)

CURRENCY_CODE_RE = re.compile(r'\b(USD|EUR|GBP|JPY|INR|AUD|CAD|CHF|CNY)\b', re.IGNORECASE)

SYMBOL_TO_CODE = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
}

AMOUNT_LABEL_RE = re.compile(
    r'(?:total\s*due|amount\s*due|balance\s*due|grand\s*total|total\s*amount|'
    r'total|amount)\s*[:\-]?\s*(?:USD|EUR|GBP|JPY|INR|AUD|CAD|CHF|CNY)?\s*'
    r'[\$€£¥]?\s*([\d,]+(?:\.\d{1,2})?)',
    re.IGNORECASE,
)

GENERIC_AMOUNT_RE = re.compile(
    r'[\$€£¥]\s*([\d,]+(?:\.\d{1,2})?)|(?:USD|EUR|GBP|JPY|INR|AUD|CAD|CHF|CNY)\s*([\d,]+(?:\.\d{1,2})?)',
    re.IGNORECASE,
)

DATE_RE = re.compile(r'\b(\d{4}-\d{2}-\d{2})\b')

# Fallback: common alternate date formats, normalized to YYYY-MM-DD
ALT_DATE_RE = re.compile(r'\b(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})\b')

MONTHS = {
    "jan": "01", "feb": "02", "mar": "03", "apr": "04", "may": "05", "jun": "06",
    "jul": "07", "aug": "08", "sep": "09", "oct": "10", "nov": "11", "dec": "12",
}
TEXT_DATE_RE = re.compile(
    r'\b(\d{1,2})?\s*(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s*,?\s*(\d{1,2})?,?\s*(\d{4})\b',
    re.IGNORECASE,
)


class ExtractRequest(BaseModel):
    text: Optional[str] = ""


class InvoiceExtraction(BaseModel):
    vendor: str
    amount: float
    currency: str
    date: str


def extract_vendor(text: str) -> str:
    m = VENDOR_LABEL_RE.search(text)
    if m:
        candidate = m.group(1).strip().rstrip(",")
        if candidate:
            return candidate

    m = VENDOR_SUFFIX_RE.search(text)
    if m:
        return m.group(1).strip()

    first_line = text.strip().splitlines()[0].strip() if text.strip() else ""
    return first_line if first_line else "Unknown Vendor"


def extract_currency(text: str) -> str:
    m = CURRENCY_CODE_RE.search(text)
    if m:
        return m.group(1).upper()

    for symbol, code in SYMBOL_TO_CODE.items():
        if symbol in text:
            return code

    return "USD"


def extract_amount(text: str) -> float:
    m = AMOUNT_LABEL_RE.search(text)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass

    m = GENERIC_AMOUNT_RE.search(text)
    if m:
        raw = m.group(1) or m.group(2)
        if raw:
            try:
                return float(raw.replace(",", ""))
            except ValueError:
                pass

    return 0.0


def extract_date(text: str) -> str:
    m = DATE_RE.search(text)
    if m:
        return m.group(1)

    m = ALT_DATE_RE.search(text)
    if m:
        a, b, year = m.groups()
        a, b = int(a), int(b)
        # Heuristic: if first part > 12, it's a day (DD/MM/YYYY), else assume MM/DD/YYYY
        if a > 12:
            day, month = a, b
        else:
            month, day = a, b
        try:
            return f"{year}-{month:02d}-{day:02d}"
        except Exception:
            pass

    m = TEXT_DATE_RE.search(text)
    if m:
        day1, mon, day2, year = m.groups()
        day = day1 or day2
        month = MONTHS.get(mon[:3].lower(), "01")
        try:
            day_num = int(day) if day else 1
            return f"{year}-{month}-{day_num:02d}"
        except Exception:
            pass

    return "1970-01-01"


@app.post("/extract", response_model=InvoiceExtraction)
async def extract(payload: ExtractRequest):
    text = payload.text or ""

    try:
        vendor = extract_vendor(text)
    except Exception:
        vendor = "Unknown Vendor"

    try:
        amount = extract_amount(text)
    except Exception:
        amount = 0.0

    try:
        currency = extract_currency(text)
    except Exception:
        currency = "USD"

    try:
        date = extract_date(text)
    except Exception:
        date = "1970-01-01"

    return InvoiceExtraction(vendor=vendor, amount=amount, currency=currency, date=date)


@app.get("/")
async def root():
    return {"status": "ok"}
