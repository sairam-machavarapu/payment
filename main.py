from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
import uvicorn

from parser import parse_statement
from categorizer import TransactionCategorizer
from exporter import export_to_excel, export_to_pdf
from db import fetch_expense_types, add_expense_type, save_transaction_rule

app = FastAPI()


@app.get("/")
async def root():
    return {
        "status": "API running",
        "routes": {
            "get_categories":   "GET  /api/categories/{db_name}",
            "create_category":  "POST /api/categories/{db_name}",
            "save_rule":        "POST /api/rules/{db_name}",
            "upload_statement": "POST /api/upload/{db_name}",
            "export_excel":     "GET  /api/export/excel/{db_name}",
            "export_pdf":       "GET  /api/export/pdf/{db_name}",
        },
    }


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:3000",
        "https://payment-frontend-xi-jet.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Per-db-name state: latest uploaded data and categorizer instances
_latest_data: dict[str, dict] = {}
_categorizers: dict[str, TransactionCategorizer] = {}


def _get_categorizer(db_name: str) -> TransactionCategorizer:
    if db_name not in _categorizers:
        _categorizers[db_name] = TransactionCategorizer(db_name)
    return _categorizers[db_name]


def _get_latest(db_name: str) -> dict:
    return _latest_data.get(db_name, {"transactions": [], "summary": {}})


class ContactInfo(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""

class CategoryCreate(BaseModel):
    name: str
    frequency: str = "monthly"
    contactInfo: ContactInfo = ContactInfo()

class TransactionRule(BaseModel):
    description: str
    category: str


@app.get("/api/categories/{db_name}")
async def get_categories(db_name: str):
    names = fetch_expense_types(db_name)
    return {"categories": names}


@app.post("/api/rules/{db_name}")
async def save_rule(db_name: str, body: TransactionRule):
    save_transaction_rule(db_name, body.description.strip(), body.category.strip())
    _get_categorizer(db_name).reload_categories()
    return {"ok": True}


@app.post("/api/categories/{db_name}")
async def create_category(db_name: str, body: CategoryCreate):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Category name cannot be empty")
    existing = fetch_expense_types(db_name)
    if name.lower() in [e.lower() for e in existing]:
        raise HTTPException(status_code=409, detail="Category already exists")
    inserted_id = add_expense_type(
        db_name=db_name,
        name=name,
        frequency=body.frequency,
        contact_info={"name": body.contactInfo.name, "email": body.contactInfo.email, "phone": body.contactInfo.phone},
    )
    return {"id": inserted_id, "name": name}


@app.post("/api/upload/{db_name}")
async def upload_statement(db_name: str, file: UploadFile = File(...)):
    try:
        content = await file.read()
        raw_transactions = parse_statement(content, file.filename)

        if not raw_transactions:
            raise HTTPException(status_code=400, detail="No transactions found in file")

        categorizer = _get_categorizer(db_name)
        categorizer.reload_categories()
        enriched_transactions = categorizer.categorize(raw_transactions)

        total_spent   = sum(t['amount'] for t in enriched_transactions if t['amount'] > 0)
        total_credits = abs(sum(t['amount'] for t in enriched_transactions if t['amount'] < 0))

        by_category = {}
        for t in enriched_transactions:
            if t['amount'] > 0:
                cat = t['category']
                by_category[cat] = by_category.get(cat, 0) + t['amount']

        top_category        = max(by_category, key=by_category.get) if by_category else "N/A"
        top_category_amount = by_category.get(top_category, 0) if top_category != "N/A" else 0

        dates      = [t['date'] for t in enriched_transactions]
        date_range = {"from": min(dates), "to": max(dates)} if dates else {"from": "", "to": ""}

        summary = {
            "total_spent":          round(total_spent, 2),
            "total_credits":        round(total_credits, 2),
            "total_transactions":   len(enriched_transactions),
            "top_category":         top_category,
            "top_category_amount":  round(top_category_amount, 2),
            "date_range":           date_range,
            "by_category":          {k: round(v, 2) for k, v in by_category.items()},
        }

        _latest_data[db_name] = {"transactions": enriched_transactions, "summary": summary}

        return {"transactions": enriched_transactions, "summary": summary}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/export/excel/{db_name}")
async def export_excel(db_name: str):
    data = _get_latest(db_name)
    if not data["transactions"]:
        raise HTTPException(status_code=404, detail="No data available to export")
    xlsx_data = export_to_excel(data["transactions"])
    return Response(
        content=xlsx_data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=report.xlsx"},
    )


@app.get("/api/export/pdf/{db_name}")
async def export_pdf(db_name: str):
    data = _get_latest(db_name)
    if not data["transactions"]:
        raise HTTPException(status_code=404, detail="No data available to export")
    pdf_data = export_to_pdf(data["transactions"], data["summary"])
    return Response(
        content=pdf_data,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=report.pdf"},
    )


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
