"""Public read-only campaign creative placements."""
import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.entities import SalesBanner

router = APIRouter(prefix="/banners", tags=["campaign banners"])


@router.get("/active")
def active_banners(placement: str = Query(default="homepage", max_length=64), session: Session = Depends(get_db)):
    now = dt.datetime.utcnow()
    rows = session.scalars(select(SalesBanner).where(
        SalesBanner.status == "Active", SalesBanner.is_deleted.is_(False),
        SalesBanner.placement.in_([placement, "all-sites"]),
        or_(SalesBanner.starts_at.is_(None), SalesBanner.starts_at <= now),
        or_(SalesBanner.ends_at.is_(None), SalesBanner.ends_at >= now),
    ).order_by(SalesBanner.created_at.desc()).limit(12)).all()
    return [{"id": row.id, "title": row.title, "location": row.location, "image_url": row.image_url,
             "target_url": row.target_url, "placement": row.placement} for row in rows]
