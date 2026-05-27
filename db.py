from pymongo import MongoClient
from pymongo.errors import ConnectionFailure
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)

MONGO_URI = "mongodb://23.20.157.70:27019"

_client = None

def get_client():
    global _client
    if _client is None:
        _client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
    return _client

def fetch_expense_types(db_name: str):
    """Returns list of active expense type names from the expensetypes collection."""
    try:
        db = get_client()[db_name]
        docs = db["expensetypes"].find(
            {"availableStatus": True, "deletedBy": None},
            {"name": 1, "_id": 0}
        )
        names = [doc["name"] for doc in docs if doc.get("name")]
        logger.info(f"[{db_name}] Loaded {len(names)} expense types from DB")
        return names
    except ConnectionFailure as e:
        logger.error(f"[{db_name}] MongoDB connection failed: {e}")
        return []
    except Exception as e:
        logger.error(f"[{db_name}] Failed to fetch expense types: {e}")
        return []


def add_expense_type(db_name: str, name: str, frequency: str = "monthly", contact_info: dict = None):
    """Insert a new expense type following the full expensetypes schema."""
    now = datetime.now(timezone.utc)
    doc = {
        "name": name,
        "isPredefined": False,
        "availableStatus": True,
        "contactInfo": contact_info or {"name": "", "email": "", "phone": ""},
        "frequency": frequency,
        "deletedBy": None,
        "createdAt": now,
        "updatedAt": now,
        "__v": 0,
    }
    db = get_client()[db_name]
    result = db["expensetypes"].insert_one(doc)
    return str(result.inserted_id)


import re as _re

def _extract_pattern(description: str) -> str:
    """
    Extract a stable merchant prefix from a description.
    Splits on whitespace AND on *, #, / within tokens to isolate the merchant name.
    e.g. "AMAZON MKTPL*BY1LS9PQ2 Amzn.com/bill WA" -> "AMAZON MKTPL"
         "Amazon.com*B74CN1G01 Amzn.com/bill WA"    -> "AMAZON.COM"
         "THE HOME DEPOT #0134 CUMMING GA"           -> "THE HOME DEPOT"
    """
    # First split on special chars to get clean tokens
    tokens = _re.split(r'[*#/\\\s]+', description.strip())
    pattern_parts = []
    for token in tokens:
        if not token:
            continue
        # Stop if token is purely numeric or a short code (all caps+digits, len<6 with digit)
        if _re.search(r'\d', token):
            break
        pattern_parts.append(token.upper())
        if len(pattern_parts) >= 3:
            break
    return ' '.join(pattern_parts) if pattern_parts else description.upper()[:20]


def save_transaction_rule(db_name: str, description: str, category: str):
    """
    Upsert a rule using a pattern extracted from the description
    so similar transactions (same merchant, different codes) all match.
    """
    pattern = _extract_pattern(description)
    now = datetime.now(timezone.utc)
    db = get_client()[db_name]
    db["transaction_rules"].update_one(
        {"pattern": pattern},
        {"$set": {"category": category, "updatedAt": now}, "$setOnInsert": {"createdAt": now, "pattern": pattern}},
        upsert=True,
    )


def fetch_transaction_rules(db_name: str) -> list:
    """Returns list of {pattern, category} rules."""
    try:
        db = get_client()[db_name]
        docs = db["transaction_rules"].find({}, {"pattern": 1, "category": 1, "_id": 0})
        return [{"pattern": d["pattern"], "category": d["category"]} for d in docs if d.get("pattern")]
    except Exception as e:
        logger.error(f"[{db_name}] Failed to fetch transaction rules: {e}")
        return []
