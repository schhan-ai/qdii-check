from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


QuotaStatus = str
IndexType = str


@dataclass
class FundSnapshot:
    code: str
    name: str
    index_type: IndexType
    quota_status: QuotaStatus = "unknown"
    quota_amount: float | None = None
    quota_text: str = ""
    returns: dict[str, float | None] = field(
        default_factory=lambda: {"1m": None, "6m": None, "1y": None}
    )
    fees: dict[str, str | None] = field(default_factory=dict)
    tracking_error: str | None = None
    source_urls: list[str] = field(default_factory=list)
    collected_at: str = ""
    notes: list[str] = field(default_factory=list)
    quota_week_high_amount: float | None = None
    quota_week_high_date: str | None = None
    quota_week_low_amount: float | None = None
    quota_week_low_date: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "name": self.name,
            "index_type": self.index_type,
            "quota_status": self.quota_status,
            "quota_amount": self.quota_amount,
            "quota_text": self.quota_text,
            "returns": self.returns,
            "fees": self.fees,
            "tracking_error": self.tracking_error,
            "source_urls": self.source_urls,
            "collected_at": self.collected_at,
            "notes": self.notes,
            "quota_week_high_amount": self.quota_week_high_amount,
            "quota_week_high_date": self.quota_week_high_date,
            "quota_week_low_amount": self.quota_week_low_amount,
            "quota_week_low_date": self.quota_week_low_date,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FundSnapshot":
        return cls(
            code=str(data.get("code", "")),
            name=str(data.get("name", "")),
            index_type=str(data.get("index_type", "unknown")),
            quota_status=str(data.get("quota_status", "unknown")),
            quota_amount=data.get("quota_amount"),
            quota_text=str(data.get("quota_text", "")),
            returns=dict(data.get("returns", {})),
            fees=dict(data.get("fees", {})),
            tracking_error=data.get("tracking_error"),
            source_urls=list(data.get("source_urls", [])),
            collected_at=str(data.get("collected_at", "")),
            notes=list(data.get("notes", [])),
            quota_week_high_amount=data.get("quota_week_high_amount"),
            quota_week_high_date=data.get("quota_week_high_date"),
            quota_week_low_amount=data.get("quota_week_low_amount"),
            quota_week_low_date=data.get("quota_week_low_date"),
        )
