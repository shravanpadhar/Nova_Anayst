"""PII detection: regex on up to 200 sampled non-null values + column-name rules.

Returns policy suggestions with the rule that matched. Sample values are never returned.
"""
from __future__ import annotations

import re

from .governance import ColumnPolicy, Policy, SqlPolicy, q
from .profiler import is_numeric
from .session import DataSession

EMAIL = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")
PHONE = re.compile(r"^(\+?\d{1,3}[\s-]?)?(\(?\d{2,5}\)?[\s-]?)?\d{3,5}[\s-]?\d{4}$")
PAN = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
AADHAAR = re.compile(r"^[2-9]\d{3}\s?\d{4}\s?\d{4}$")
CARD = re.compile(r"^(?:\d[ -]?){13,19}$")

NAME_RULES: list[tuple[re.Pattern, str, str, str]] = [
    (re.compile(r"(e_?mail)"), "email", "mask", "name:email"),
    (re.compile(r"(phone|mobile|whatsapp|^tel$|telephone|contact_no)"), "phone", "mask", "name:phone"),
    (re.compile(r"(^pan$|pan_?(no|number|card))"), "pan", "block", "name:pan"),
    (re.compile(r"(aadhaar|aadhar|ssn|passport|national_id)"), "government_id", "block", "name:government_id"),
    (re.compile(r"(card_?(no|number)|credit_?card|cc_?num)"), "card", "block", "name:card"),
    (re.compile(r"(unique_id$|person_id|patient_id|national)"), "person_id", "block", "name:unique_person_id"),
    (re.compile(r"(address|street|addr_?line)"), "address", "mask", "name:address"),
    (re.compile(r"(comment|message|feedback|notes?$|remarks)"), "free_text", "mask", "name:comment"),
    (re.compile(r"(^|_)(first|last|full|customer|person|contact|employee|patient)_?name$|^name$"), "person_name",
     "mask", "name:person_name"),
    (re.compile(r"(^dob$|birth_?date|date_of_birth)"), "date_of_birth", "mask", "name:dob"),
    (re.compile(r"(ip_?address|^ip$)"), "ip_address", "mask", "name:ip"),
]
NOT_PERSON = re.compile(r"(product|category|city|state|company|file|column|table|brand|store|seller_city|"
                        r"street_type|zip|prefix)")
REASONS = {
    "email": "Email addresses identify people.", "phone": "Phone numbers identify people.",
    "pan": "PAN numbers are government identifiers.", "government_id": "Government ID numbers are highly sensitive.",
    "card": "Card-like numbers may be payment data.", "person_id": "Identifies a real person across records.",
    "address": "Addresses locate people.", "free_text": "Free text can contain names, phones or addresses.",
    "person_name": "Person names identify people.", "date_of_birth": "Date of birth is personal data.",
    "ip_address": "IP addresses can identify people.",
}
VALUE_RULES = [("email", EMAIL, "mask"), ("pan", PAN, "block"), ("government_id", AADHAAR, "block"),
               ("phone", PHONE, "mask")]


def _luhn(s: str) -> bool:
    digits = [int(c) for c in s if c.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def detect_column(name: str, ctype: str, samples: list[str]) -> dict | None:
    lname = name.lower()
    for pattern, pii_type, action, rule in NAME_RULES:
        if pattern.search(lname):
            if pii_type == "person_name" and NOT_PERSON.search(lname):
                continue
            return {"pii_type": pii_type, "action": action, "rule": rule, "reason": REASONS[pii_type]}
    if is_numeric(ctype):
        return None  # numeric columns are only flagged by name rules
    vals = [v.strip() for v in samples if v and v.strip()]
    if len(vals) < 3:
        return None
    for pii_type, rx, action in VALUE_RULES:
        hits = sum(1 for v in vals if rx.match(v))
        if pii_type == "phone":
            hits = sum(1 for v in vals if rx.match(v) and 10 <= sum(ch.isdigit() for ch in v) <= 13)
        if hits >= 0.6 * len(vals):
            return {"pii_type": pii_type, "action": action, "rule": f"value:{pii_type}",
                    "reason": REASONS[pii_type] + f" ({hits}/{len(vals)} sampled values match)."}
    card_hits = sum(1 for v in vals if CARD.match(v) and _luhn(v))
    if card_hits >= 0.6 * len(vals):
        return {"pii_type": "card", "action": "block", "rule": "value:card_luhn", "reason": REASONS["card"]}
    long_text = sum(1 for v in vals if len(v) > 40 and v.count(" ") >= 5)
    if long_text >= 0.5 * len(vals):
        return {"pii_type": "free_text", "action": "mask", "rule": "value:long_free_text",
                "reason": REASONS["free_text"]}
    return None


def suggest_policy(s: DataSession, max_rows: int = 5000, timeout_s: float = 8.0) -> Policy:
    cols = []
    for table, columns in s.columns.items():
        for col in columns:
            ctype = s.types[table][col]
            samples: list[str] = []
            if not is_numeric(ctype):
                samples = [str(r[0]) for r in s.internal(
                    f"SELECT {q(col)}::VARCHAR FROM _raw.{q(table)} WHERE {q(col)} IS NOT NULL "
                    f"USING SAMPLE 200 ROWS (reservoir, 7)")]
            hit = detect_column(col, ctype, samples)
            if hit:
                cols.append(ColumnPolicy(table=table, column=col, action=hit["action"], reason=hit["reason"],
                                         source="auto", pii_type=hit["pii_type"], rule=hit["rule"]))
    return Policy(columns=cols, sql=SqlPolicy(max_rows=max_rows, timeout_s=timeout_s))
