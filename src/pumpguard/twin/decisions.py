"""Human in the loop: every recommendation waits for an operator's decision.

The log is append-only and stored as JSON Lines, one record per line, so it can be
read by any tool and diffed in version control. Each decision carries a name, a time
and an optional comment.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

__all__ = ["Decision", "DecisionLog", "Recommendation", "SimulatedOperator"]

Kind = Literal["workover", "recalibrate", "hydraulic_inspection"]


@dataclass(frozen=True)
class Recommendation:
    id: str
    day: int
    kind: Kind
    target: str
    message: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Decision:
    recommendation_id: str
    approved: bool
    operator: str
    decided_at: str
    comment: str = ""

    def __post_init__(self) -> None:
        if not self.operator.strip():
            raise ValueError("a decision needs the operator's name")
        datetime.fromisoformat(self.decided_at)  # raises ValueError if malformed


class DecisionLog:
    """Recommendations and the decisions taken on them, in order."""

    def __init__(self) -> None:
        self.recommendations: list[Recommendation] = []
        self.decisions: list[Decision] = []

    def recommend(
        self, day: int, kind: Kind, target: str, message: str, **evidence: Any
    ) -> Recommendation:
        rec = Recommendation(
            id=f"R{len(self.recommendations) + 1:04d}",
            day=day,
            kind=kind,
            target=target,
            message=message,
            evidence=evidence,
        )
        self.recommendations.append(rec)
        return rec

    def decide(
        self, rec: Recommendation, approved: bool, operator: str, decided_at: str, comment: str = ""
    ) -> Decision:
        if rec not in self.recommendations:
            raise ValueError(f"unknown recommendation {rec.id}")
        if self.decision_for(rec.id) is not None:
            raise ValueError(f"recommendation {rec.id} was already decided")
        dec = Decision(rec.id, approved, operator, decided_at, comment)
        self.decisions.append(dec)
        return dec

    def decision_for(self, rec_id: str) -> Decision | None:
        return next((d for d in self.decisions if d.recommendation_id == rec_id), None)

    def pending(self) -> list[Recommendation]:
        return [r for r in self.recommendations if self.decision_for(r.id) is None]

    def records(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for rec in self.recommendations:
            out.append({"type": "recommendation", **asdict(rec)})
            dec = self.decision_for(rec.id)
            if dec is not None:
                out.append({"type": "decision", **asdict(dec)})
        return out

    def write_jsonl(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for rec in self.records():
                fh.write(json.dumps(rec, sort_keys=True, default=float) + "\n")
        return path

    @classmethod
    def read_jsonl(cls, path: str | Path) -> DecisionLog:
        log = cls()
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            kind = row.pop("type")
            if kind == "recommendation":
                log.recommendations.append(Recommendation(**row))
            elif kind == "decision":
                log.decisions.append(Decision(**row))
            else:
                raise ValueError(f"unknown record type {kind!r}")
        return log


@dataclass(frozen=True)
class SimulatedOperator:
    """Stands in for a person in simulations; always labelled as simulated."""

    name: str = "simulated operator"
    approve_workovers: bool = True
    approve_recalibrations: bool = True
    approve_inspections: bool = True
    start_date: date = date(2026, 1, 1)

    def timestamp(self, day: int) -> str:
        moment = datetime.combine(self.start_date, datetime.min.time(), tzinfo=timezone.utc)
        return (moment + timedelta(days=day, hours=8)).isoformat()

    def decide(self, log: DecisionLog, rec: Recommendation) -> Decision:
        approve = {
            "workover": self.approve_workovers,
            "recalibrate": self.approve_recalibrations,
            "hydraulic_inspection": self.approve_inspections,
        }[rec.kind]
        return log.decide(
            rec, approve, self.name, self.timestamp(rec.day), comment="simulated decision"
        )
