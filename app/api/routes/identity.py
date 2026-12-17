
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.identity import (
    AdminProfileUpdate,
    ProfileResponse,
    ProfileUpdate,
    SubscriptionResponse,
)
from app.core.auth import Principal, get_current_user
from app.core.database import get_session
from app.models.identity import Subscription, UserProfile
from app.services.entitlements import FEATURES, normalize_plan

router = APIRouter(prefix="/identity", tags=["Identity and entitlements"])
admin_router = APIRouter(prefix="/admin/identity", tags=["Identity administration"])
internal_router = APIRouter(
    prefix="/internal/entitlements",
    tags=["Internal entitlements"],
)


async def profile_for(p: Principal, s: AsyncSession) -> UserProfile:
    """
    Get or provision a user's profile and default subscription.

    Profile and subscription creation happen in the same database
    transaction. Existing profile and subscription values are preserved.
    """
    now = datetime.now(UTC)

    # Create the profile only if it does not already exist.
    await s.execute(
        pg_insert(UserProfile)
        .values(
            user_id=p.subject,
            email=p.email,
            is_admin=False,
            plan="free",
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(
            index_elements=[UserProfile.user_id],
        )
    )

    profile = await s.scalar(
        select(UserProfile).where(
            UserProfile.user_id == p.subject,
        )
    )

    if profile is None:
        raise HTTPException(
            status_code=500,
            detail="Unable to provision user profile",
        )

    # Only populate an email that is currently missing.
    # Never overwrite an existing profile email from a JWT.
    if p.email and not profile.email:
        profile.email = p.email

    # The original Supabase signup trigger created a subscription
    # for every new profile. Repair a missing subscription without
    # overwriting an existing one.
    await s.execute(
        pg_insert(Subscription)
        .values(
            user_id=p.subject,
            plan="starter",
            status="trialing",
            trial_starts_at=now,
            trial_ends_at=now + timedelta(days=7),
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(
            constraint="uq_subscriptions_user_id",
        )
    )

    return profile


def entitlement_response(profile: UserProfile) -> dict:
    """
    Return effective entitlements using database-backed profile values.

    Admin users receive effective Pro access, matching the monolith.
    """
    plan = "pro" if profile.is_admin else normalize_plan(profile.plan)

    return {
        "user_id": profile.user_id,
        "plan": plan,
        "is_admin": profile.is_admin,
        "features": sorted(FEATURES[plan]),
    }


async def require_admin_profile(
    p: Principal,
    s: AsyncSession,
) -> UserProfile:
    """
    Check admin privileges against the Identity database.

    This deliberately does not provision a missing profile.
    """
    profile = await s.get(UserProfile, p.subject)

    if profile is None or not profile.is_admin:
        raise HTTPException(
            status_code=403,
            detail="Admin access required",
        )

    return profile


@router.get("/me", response_model=ProfileResponse)
async def get_me(
    p: Principal = Depends(get_current_user),
    s: AsyncSession = Depends(get_session),
):
    profile = await profile_for(p, s)
    await s.commit()
    return profile


@router.patch("/me", response_model=ProfileResponse)
async def update_me(
    payload: ProfileUpdate,
    p: Principal = Depends(get_current_user),
    s: AsyncSession = Depends(get_session),
):
    profile = await profile_for(p, s)

    if payload.display_name is not None:
        profile.display_name = payload.display_name.strip() or None

    await s.commit()
    await s.refresh(profile)
    return profile


@router.get("/entitlements")
async def entitlements(
    p: Principal = Depends(get_current_user),
    s: AsyncSession = Depends(get_session),
):
    profile = await profile_for(p, s)
    await s.commit()
    return entitlement_response(profile)


@internal_router.get("/me")
async def internal_entitlements(
    p: Principal = Depends(get_current_user),
    s: AsyncSession = Depends(get_session),
):
    profile = await profile_for(p, s)
    await s.commit()
    return entitlement_response(profile)


@router.get(
    "/subscriptions",
    response_model=dict[str, list[SubscriptionResponse]],
)
async def subscriptions(
    p: Principal = Depends(get_current_user),
    s: AsyncSession = Depends(get_session),
):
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
    await require_admin_profile(p, s)

    profile = await s.get(UserProfile, user_id)

    if profile is None:
        raise HTTPException(
            status_code=404,
            detail="Profile not found",
        )

    data = payload.model_dump(exclude_unset=True)

    if "plan" in data and data["plan"] not in {"free", "starter", "pro"}:
        raise HTTPException(
            status_code=422,
            detail="Invalid plan",
        )

    for key, value in data.items():
        setattr(profile, key, value)

    await s.commit()
    await s.refresh(profile)

    return profile
