import re
from db import fetch_expense_types, fetch_transaction_rules

_PAYMENT_KEYWORDS = {"PAYMENT", "THANK YOU"}

# Words too generic to use alone as match signals
_STOP_WORDS = {
    "and", "or", "the", "a", "an", "of", "to", "in", "for",
    "with", "by", "on", "at", "from", "bill", "charge", "charges",
    "service", "services", "expense", "expenses", "monthly", "fee", "fees",
}

# Regex to detect junk/test entries — must have at least 2 real words
_JUNK_RE = re.compile(r"^[a-zA-Z0-9\s&/\-\.]+$")


def _is_valid_category(name: str) -> bool:
    """Reject single-word gibberish, pure symbols, or very short test entries."""
    stripped = name.strip()
    if len(stripped) < 4:
        return False
    if not _JUNK_RE.match(stripped):
        return False
    # Must have at least one meaningful alpha token after stop-word removal
    tokens = re.findall(r"[a-zA-Z]+", stripped)
    meaningful = [t for t in tokens if t.lower() not in _STOP_WORDS and len(t) > 2]
    return len(meaningful) >= 1


def _keywords_from_name(name: str) -> list[str]:
    """
    Derive keyword tokens from a category name, ignoring stop words.
    "Electricity Bill"             -> ["ELECTRICITY"]
    "Software Subscription"        -> ["SOFTWARE", "SUBSCRIPTION"]
    "Generator Fuel / Backup Power"-> ["GENERATOR", "FUEL", "BACKUP", "POWER"]
    """
    tokens = re.findall(r"[a-zA-Z]+", name)
    return [t.upper() for t in tokens if t.lower() not in _STOP_WORDS and len(t) > 2]


def _build_index(category_names: list[str]):
    """
    Returns list of (keywords, name) for valid categories only,
    sorted so more-specific (more keywords) names are tried first.
    """
    index = []
    for name in category_names:
        if not _is_valid_category(name):
            continue
        kws = _keywords_from_name(name)
        if kws:
            index.append((kws, name))
    index.sort(key=lambda x: -len(x[0]))
    return index


def _match(desc_upper: str, index: list) -> tuple[str, float]:
    """
    Score each category by how many of its keywords appear in the description.
    Require ALL keywords to match (AND logic) for high confidence,
    fall back to majority match (>= 50%) for partial confidence.
    Returns (category_name, confidence) or ("Others", 0.5) if nothing fits.
    """
    best_name  = None
    best_score = 0.0

    for keywords, name in index:
        matched = sum(1 for kw in keywords if kw in desc_upper)
        score   = matched / len(keywords)
        if score > best_score:
            best_score = score
            best_name  = name

    if best_score >= 1.0:
        return best_name, 1.0
    if best_score >= 0.5:
        return best_name, round(best_score, 2)

    return None, 0.0


class TransactionCategorizer:
    def __init__(self, db_name: str):
        self._db_name = db_name
        self.category_names: list[str] = []
        self._index: list = []
        self._load_categories()

    def _load_categories(self):
        self.category_names = fetch_expense_types(self._db_name)
        self._index = _build_index(self.category_names)
        # list of {pattern, category} — sorted longest pattern first for specificity
        self._rules = sorted(fetch_transaction_rules(self._db_name), key=lambda r: -len(r["pattern"]))

    def reload_categories(self):
        self._load_categories()

    def _find_rule(self, description: str):
        """Return category if description starts with any saved pattern, else None."""
        desc_upper = description.upper()
        for rule in self._rules:
            if desc_upper.startswith(rule["pattern"]):
                return rule["category"]
        return None

    def categorize(self, transactions: list[dict]) -> list[dict]:
        fallback = "Miscellaneous Expense" if "Miscellaneous Expense" in self.category_names else "Others"

        enriched = []
        for t in transactions:
            desc_upper = t["description"].upper()
            amount     = t["amount"]

            if any(kw in desc_upper for kw in _PAYMENT_KEYWORDS):
                category, confidence = "Payment", 1.0
            elif amount < 0:
                category, confidence = "Refund/Credit", 1.0
            elif (rule := self._find_rule(t["description"])):
                category, confidence = rule, 1.0
            else:
                category, confidence = _match(desc_upper, self._index)
                if category is None:
                    category, confidence = fallback, 0.5

            enriched.append({**t, "category": category, "confidence": confidence})

        return enriched
