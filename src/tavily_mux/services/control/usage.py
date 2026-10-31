from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from tavily_mux.common.time import ensure_utc, utc_now
from tavily_mux.domain.enums import UsageSnapshotSource
from tavily_mux.persistence.models import TavilyKey, UsageSnapshot
from tavily_mux.services.control.models import (
    UsageTimelinePoint,
    UsageTimelineResponse,
)
from tavily_mux.services.errors import NotFoundError


def get_usage_timeline(
    session: Session,
    pool_id: str,
    key_id: str,
    *,
    range_minutes: int,
) -> UsageTimelineResponse:
    key = session.get(TavilyKey, key_id)
    if key is None or key.pool_id != pool_id:
        raise NotFoundError("Tavily key not found")

    ends_at = utc_now()
    starts_at = ends_at - timedelta(minutes=range_minutes)
    rows = session.execute(
        select(
            UsageSnapshot.captured_at,
            UsageSnapshot.effective_remaining,
        )
        .where(
            UsageSnapshot.key_id == key_id,
            UsageSnapshot.source == UsageSnapshotSource.AUTOMATIC.value,
            UsageSnapshot.captured_at >= starts_at,
            UsageSnapshot.captured_at <= ends_at,
        )
        .order_by(UsageSnapshot.captured_at.asc())
    ).all()
    return UsageTimelineResponse(
        starts_at=starts_at,
        ends_at=ends_at,
        range_minutes=range_minutes,
        points=[
            UsageTimelinePoint(
                captured_at=ensure_utc(captured_at),
                effective_remaining=effective_remaining,
            )
            for captured_at, effective_remaining in rows
        ],
    )
