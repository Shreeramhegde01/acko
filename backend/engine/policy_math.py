"""Policy math: car age and part depreciation (M-4)."""
from datetime import date, datetime

# Metal depreciation by car age in full months (02-rules M-4)
_METAL_TABLE = [
    (6, 0.00),    # 6 or less
    (12, 0.05),   # 7-12
    (24, 0.10),   # 13-24
    (36, 0.15),   # 25-36
    (48, 0.25),   # 37-48
    (60, 0.35),   # 49-60
]
_METAL_OVER_60 = 0.40

# Depreciation by part type (M-4). Metal depends on car age.
_PART_RATES = {
    "plastic": 0.50,
    "rubber": 0.50,
    "fibreglass": 0.30,
    "fiberglass": 0.30,  # tolerate the US spelling in claim data
    "glass": 0.00,
    "paint": 0.25,
    "labour": 0.00,
    "labor": 0.00,  # tolerate the US spelling
}

COMPULSORY_DEDUCTIBLE = 1000  # M-3


def parse_date(value):
    """Accept date or datetime strings and return a datetime.date."""
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    if not value:
        return None
    text = str(value).strip()
    if "T" in text or " " in text:
        text = text.replace(" ", "T").split("T")[0]
    return date.fromisoformat(text)


def parse_ts(value):
    """Parse an IST timestamp with no timezone suffix into a datetime."""
    if isinstance(value, datetime):
        return value
    if not value:
        return None
    text = str(value).strip().replace(" ", "T")
    if "T" not in text:
        return datetime.combine(date.fromisoformat(text), datetime.min.time())
    return datetime.fromisoformat(text)


def full_months_between(start: date, end: date) -> int:
    """Car age in FULL months. A month counts only when the day of the
    month has been reached: registered 15 Mar -> 1 month old on 15 Apr."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(0, months)


def metal_dep_rate(months: int) -> float:
    for max_months, rate in _METAL_TABLE:
        if months <= max_months:
            return rate
    return _METAL_OVER_60


def part_dep_rate(part_type: str, car_age_months: int) -> float:
    """Depreciation rate for one estimate line. Unknown part types get
    0% (logged as an assumption; the kit's data only uses the listed types)."""
    part = (part_type or "").strip().lower()
    if part == "metal":
        return metal_dep_rate(car_age_months)
    return _PART_RATES.get(part, 0.00)
