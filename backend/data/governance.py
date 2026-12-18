"""Governance policy model + governed views."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Action = Literal["allow", "mask", "block"]
REDACTED = "[REDACTED]"


class ColumnPolicy(BaseModel):
    table: str
    column: str
    action: Action = "allow"
    reason: str = ""
    source: Literal["auto", "user"] = "auto"
    pii_type: str | None = None
    rule: str | None = None


class SqlPolicy(BaseModel):
    max_rows: int = 5000
    timeout_s: float = 8.0


class Policy(BaseModel):
    columns: list[ColumnPolicy] = Field(default_factory=list)
    sql: SqlPolicy = Field(default_factory=SqlPolicy)

    def action(self, table: str, column: str) -> Action:
        for c in self.columns:
            if c.table == table and c.column == column:
                return c.action
        return "allow"

    def by_action(self, action: Action) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {}
        for c in self.columns:
            if c.action == action:
                out.setdefault(c.table, set()).add(c.column)
        return out

    def blocked(self) -> dict[str, set[str]]:
        return self.by_action("block")

    def masked(self) -> dict[str, set[str]]:
        return self.by_action("mask")

    def reason(self, table: str, column: str) -> str:
        for c in self.columns:
            if c.table == table and c.column == column:
                return c.reason
        return ""

    def restricted(self) -> list[ColumnPolicy]:
        return [c for c in self.columns if c.action != "allow"]


def demo_policy(max_rows: int = 5000, timeout_s: float = 8.0) -> Policy:
    """v1's demo policy: block the person-level id, mask free-text review comments."""
    return Policy(
        columns=[
            ColumnPolicy(table="customers", column="customer_unique_id", action="block", pii_type="person_id",
                         rule="name:unique_person_id",
                         reason="Identifies a real person across orders; blocked to prevent re-identification."),
            ColumnPolicy(table="reviews", column="review_comment_message", action="mask", pii_type="free_text",
                         rule="name:comment", reason="Free-text comments can contain names, phones or addresses."),
            ColumnPolicy(table="reviews", column="review_comment_title", action="mask", pii_type="free_text",
                         rule="name:comment", reason="Free-text titles can contain personal data."),
        ],
        sql=SqlPolicy(max_rows=max_rows, timeout_s=timeout_s),
    )


def q(ident: str) -> str:
    return '"' + ident.replace('"', '""') + '"'


def governed_view_sql(table: str, columns: list[str], policy: Policy) -> str:
    parts = []
    for col in columns:
        act = policy.action(table, col)
        if act == "block":
            continue
        if act == "mask":
            parts.append(f"CASE WHEN {q(col)} IS NULL THEN NULL ELSE '{REDACTED}' END AS {q(col)}")
        else:
            parts.append(q(col))
    if not parts:
        parts = ["NULL AS no_allowed_columns"]
    return f"CREATE OR REPLACE VIEW main.{q(table)} AS SELECT {', '.join(parts)} FROM _raw.{q(table)}"
