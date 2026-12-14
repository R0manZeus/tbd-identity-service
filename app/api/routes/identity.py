from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.identity import AdminProfileUpdate, ProfileResponse, ProfileUpdate
from app.core.auth import Principal, get_current_user
from app.core.database import get_session
from app.models.identity import Subscription, UserProfile
from app.services.entitlements import FEATURES, normalize_plan

router = APIRouter(prefix="/identity", tags=["Identity and entitlements"])
admin_router = APIRouter(prefix="/admin/identity", tags=["Identity administration"])


async def profile_for(p: Principal, s: AsyncSession) -> UserProfile:
    r = await s.get(UserProfile, p.subject)
    if r is None:
        r = UserProfile(user_id=p.subject, email=p.email, plan=normalize_plan(p.plan), is_admin=p.is_admin)
        s.add(r)
        await s.flush()
    elif p.email and not r.email:
        r.email = p.email
    return r


def is_admin(p: Principal):
    if not p.is_admin:
        raise HTTPException(403, "Admin access required")


@router.get("/me", response_model=ProfileResponse)
async def get_me(p: Principal = Depends(get_current_user), s: AsyncSession = Depends(get_session)):
    r = await profile_for(p, s)
    await s.commit()
    return r


@router.patch("/me", response_model=ProfileResponse)
async def update_me(
    payload: ProfileUpdate, p: Principal = Depends(get_current_user), s: AsyncSession = Depends(get_session)
):
    r = await profile_for(p, s)
    if payload.display_name is not None:
        r.display_name = payload.display_name.strip() or None
    await s.commit()
    await s.refresh(r)
    return r


@router.get("/entitlements")
async def entitlements(p: Principal = Depends(get_current_user), s: AsyncSession = Depends(get_session)):
    r = await profile_for(p, s)
    await s.commit()
    return {
        "plan": normalize_plan(r.plan),
        "is_admin": r.is_admin,
        "features": sorted(FEATURES[normalize_plan(r.plan)]),
    }


@router.get("/subscriptions")
async def subscriptions(p: Principal = Depends(get_current_user), s: AsyncSession = Depends(get_session)):
    rows = (
        await s.scalars(
            select(Subscription)
            .where(Subscription.user_id == p.subject)
            .order_by(Subscription.created_at.desc())
        )
    ).all()
    return {"subscriptions": rows}


@admin_router.patch("/{user_id}")
async def admin_update(
    user_id: str,
    payload: AdminProfileUpdate,
    p: Principal = Depends(get_current_user),
    s: AsyncSession = Depends(get_session),
):
    is_admin(p)
    r = await s.get(UserProfile, user_id)
    if r is None:
        raise HTTPException(404, "Profile not found")
    data = payload.model_dump(exclude_unset=True)
    if "plan" in data and data["plan"] not in {"free", "starter", "pro"}:
        raise HTTPException(422, "Invalid plan")
    for k, v in data.items():
        setattr(r, k, v)
    await s.commit()
    await s.refresh(r)
    return r
