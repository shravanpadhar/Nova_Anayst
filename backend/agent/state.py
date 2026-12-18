"""Agent state + LLM output schemas."""
from __future__ import annotations

from typing import Any, Optional, TypedDict

from pydantic import BaseModel, Field, field_validator


class PlanStep(BaseModel):
    id: str
    goal: str
    tool_hint: str = "run_sql"


class Plan(BaseModel):
    intent: str = ""
    assumptions: list[str] = Field(default_factory=list)
    needs_chart: bool = False
    steps: list[PlanStep] = Field(default_factory=list)
    unanswerable_reason: Optional[str] = None

    @field_validator("steps")
    @classmethod
    def cap(cls, v: list[PlanStep]) -> list[PlanStep]:
        return v[:5]


class ExecutorAction(BaseModel):
    thought: str = ""
    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class SuggestedStep(BaseModel):
    goal: str
    tool_hint: str = "run_sql"


class CriticVerdict(BaseModel):
    verdict: str = "sufficient"
    gaps: list[str] = Field(default_factory=list)
    suggested_step: Optional[SuggestedStep] = None

    @field_validator("verdict")
    @classmethod
    def norm(cls, v: str) -> str:
        return "gap" if str(v).lower().startswith("gap") else "sufficient"


class KeyNumber(BaseModel):
    label: str
    value: str
    raw: Optional[float] = None
    unit: str = ""
    source_step: str = ""
    verified: bool = False

    @field_validator("value", mode="before")
    @classmethod
    def as_str(cls, v: Any) -> str:
        return str(v)

    @field_validator("raw", mode="before")
    @classmethod
    def as_float(cls, v: Any) -> Optional[float]:
        if v is None or v == "":
            return None
        try:
            return float(str(v).replace(",", "").rstrip("%"))
        except ValueError:
            return None


class Report(BaseModel):
    headline: str
    answer_markdown: str = ""
    key_numbers: list[KeyNumber] = Field(default_factory=list)
    method: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    caveats: list[str] = Field(default_factory=list)
    governance_notes: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)


class AgentState(TypedDict, total=False):
    question: str
    dataset_id: str
    schema_card: str
    metrics: str
    plan: dict
    step_idx: int
    tool_calls: int
    executor_calls: int
    observations: list[dict]
    critic_loops: int
    critic: dict
    charts: list[dict]
    report: dict
    usage: dict
    errors: list[str]
    llm_calls: int
    seq: int
