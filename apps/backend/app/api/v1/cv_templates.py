"""FastAPI endpoints for CV Template Preferences and Photo Upload (PR W)."""
from __future__ import annotations

import logging
from typing import Optional
from jose import jwt, JWTError
from supabase import Client

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, Response
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, field_validator

from app.core.config import Settings, get_settings
from app.core.deps import get_supabase, get_current_user_id, security_optional
from app.schemas.cv_sections import CVSections
from app.services.cv_template_renderer import (
    VALID_TEMPLATE_IDS,
    render_cv_html,
    render_cv_pdf,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["CV Templates"])

# Photo upload constraints: 5 MB ceiling, accepted image formats
_MAX_PHOTO_BYTES = 5 * 1024 * 1024
_ACCEPTED_PHOTO_CONTENT_TYPES = frozenset({
    "image/jpeg", "image/jpg", "image/png", "image/webp",
})

# static templates list
TEMPLATES_METADATA = [
    {
        "id": "classic",
        "display_name": "Classic",
        "preview_url": "/templates/previews/classic.svg",
        "accent_color": "#1f2937",
    },
    {
        "id": "modern",
        "display_name": "Modern",
        "preview_url": "/templates/previews/modern.svg",
        "accent_color": "#0f6bff",
    },
    {
        "id": "compact",
        "display_name": "Compact",
        "preview_url": "/templates/previews/compact.svg",
        "accent_color": "#111827",
    },
    {
        "id": "executive",
        "display_name": "Executive",
        "preview_url": "/templates/previews/executive.svg",
        "accent_color": "#1e3a8a",
    },
    {
        "id": "creative",
        "display_name": "Creative",
        "preview_url": "/templates/previews/creative.svg",
        "accent_color": "#14b8a6",
    },
]


class CvTemplateMetaResponse(BaseModel):
    id: str
    display_name: str
    preview_url: str
    accent_color: str


class CvPreferencesResponse(BaseModel):
    cv_template_preference: str
    cv_show_photo: bool
    has_photo: bool
    photo_url: Optional[str] = None


class CvPreferencesUpdate(BaseModel):
    cv_template_preference: Optional[str] = None
    cv_show_photo: Optional[bool] = None

    @field_validator("cv_template_preference")
    @classmethod
    def validate_preference(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_TEMPLATE_IDS:
            raise ValueError(f"Template must be one of: {VALID_TEMPLATE_IDS}")
        return v


class PhotoUploadResponse(BaseModel):
    success: bool
    storage_path: str


def _get_user_id_from_credentials(
    auth_credentials: Optional[HTTPAuthorizationCredentials],
    token_param: Optional[str],
    settings: Settings,
) -> str:
    """Helper to authenticate user via Header or Query token."""
    token_str = None
    if auth_credentials:
        token_str = auth_credentials.credentials
    elif token_param:
        token_str = token_param

    if not token_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token required.",
        )

    try:
        payload = jwt.decode(
            token_str,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing subject.",
            )
        return user_id
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        ) from exc


async def _generate_cv_photo_signed_url(supabase: Client, path: str) -> Optional[str]:
    """Generate a 5-minute signed URL for rendering photo."""
    if not path:
        return None
    try:
        res = supabase.storage.from_("cv-photos").create_signed_url(path, 300)
        if isinstance(res, dict):
            return res.get("signedURL") or res.get("signed_url")
        return None
    except Exception as exc:
        logger.warning("signed URL generation failed for photo %s", path, exc_info=True)
        return None


@router.get("/cv/templates", response_model=list[CvTemplateMetaResponse])
def get_templates() -> list[dict]:
    """Get static list of available CV templates (no auth required)."""
    return TEMPLATES_METADATA


@router.get("/me/cv-preferences", response_model=CvPreferencesResponse)
async def get_cv_preferences(
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Read CV style preference, photo visibility toggle, and has_photo status."""
    res = (
        supabase.table("users")
        .select("cv_template_preference, cv_show_photo, cv_photo_storage_path")
        .eq("id", current_user_id)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    user = res.data[0]
    path = user.get("cv_photo_storage_path")
    photo_url = await _generate_cv_photo_signed_url(supabase, path) if path else None
    return {
        "cv_template_preference": user.get("cv_template_preference") or "classic",
        "cv_show_photo": user.get("cv_show_photo") or False,
        "has_photo": bool(path),
        "photo_url": photo_url,
    }


@router.patch("/me/cv-preferences", response_model=CvPreferencesResponse)
async def update_cv_preferences(
    payload: CvPreferencesUpdate,
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Update CV template preference or photo visibility toggle."""
    update_data = {}
    if payload.cv_template_preference is not None:
        update_data["cv_template_preference"] = payload.cv_template_preference
    if payload.cv_show_photo is not None:
        update_data["cv_show_photo"] = payload.cv_show_photo

    if not update_data:
        # No updates, fetch current state
        return await get_cv_preferences(current_user_id, supabase)

    res = (
        supabase.table("users")
        .update(update_data)
        .eq("id", current_user_id)
        .select("cv_template_preference, cv_show_photo, cv_photo_storage_path")
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
    user = res.data[0]
    path = user.get("cv_photo_storage_path")
    photo_url = await _generate_cv_photo_signed_url(supabase, path) if path else None
    return {
        "cv_template_preference": user.get("cv_template_preference") or "classic",
        "cv_show_photo": user.get("cv_show_photo") or False,
        "has_photo": bool(path),
        "photo_url": photo_url,
    }


@router.post("/me/cv/photo", response_model=PhotoUploadResponse)
async def upload_cv_photo(
    file: UploadFile = File(...),
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> dict:
    """Upload or replace user profile photo for CV templates."""
    # Check mime type
    if file.content_type not in _ACCEPTED_PHOTO_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Photo must be one of: {sorted(_ACCEPTED_PHOTO_CONTENT_TYPES)}",
        )

    # Read bytes to check file size
    photo_bytes = await file.read()
    if len(photo_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Empty photo upload.")
    if len(photo_bytes) > _MAX_PHOTO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Photo exceeds {_MAX_PHOTO_BYTES // (1024 * 1024)} MB limit.",
        )

    # Extract extension
    ext_by_type = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }
    ext = ext_by_type.get(file.content_type or "", "bin")
    storage_path = f"users/{current_user_id}/photo.{ext}"

    # Get current user record to clean up any old photo path (avoid orphans)
    user_res = (
        supabase.table("users")
        .select("cv_photo_storage_path")
        .eq("id", current_user_id)
        .limit(1)
        .execute()
    )
    old_path = user_res.data[0].get("cv_photo_storage_path") if user_res.data else None

    # Clean up old file if it matches a different path or always clean up to overwrite
    if old_path:
        try:
            supabase.storage.from_("cv-photos").remove([old_path])
        except Exception as e:
            logger.warning("old cv photo cleanup failed (%s): %s", old_path, e)
    else:
        # Remove target path just in case
        try:
            supabase.storage.from_("cv-photos").remove([storage_path])
        except Exception as e:
            logger.warning("cv photo pre-upload cleanup failed (%s): %s", storage_path, e)

    # Upload photo
    try:
        await run_in_threadpool(
            supabase.storage.from_("cv-photos").upload,
            storage_path,
            photo_bytes,
            {"content-type": file.content_type or "application/octet-stream", "upsert": "true"},
        )
    except Exception as exc:
        logger.exception("Photo storage upload failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not upload photo to storage. Please try again.",
        ) from exc

    # Save storage path in database
    try:
        supabase.table("users").update({"cv_photo_storage_path": storage_path}).eq("id", current_user_id).execute()
    except Exception as exc:
        # Roll back storage upload on db failure
        try:
            supabase.storage.from_("cv-photos").remove([storage_path])
        except Exception as e:
            logger.warning("cv photo rollback removal failed (%s): %s", storage_path, e)
        logger.exception("users.cv_photo_storage_path database update failed user=%s", current_user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not save photo to user profile.",
        ) from exc

    return {"success": True, "storage_path": storage_path}


@router.delete("/me/cv/photo", response_class=Response, status_code=204)
def delete_cv_photo(
    current_user_id: str = Depends(get_current_user_id),
    supabase: Client = Depends(get_supabase),
) -> Response:
    """Remove CV profile photo from user settings and storage."""
    user_res = (
        supabase.table("users")
        .select("cv_photo_storage_path")
        .eq("id", current_user_id)
        .limit(1)
        .execute()
    )
    if user_res.data:
        path = user_res.data[0].get("cv_photo_storage_path")
        if path:
            try:
                supabase.storage.from_("cv-photos").remove([path])
            except Exception as e:
                logger.warning("Failed to delete photo from storage path=%s err=%s", path, e)

    supabase.table("users").update({"cv_photo_storage_path": None}).eq("id", current_user_id).execute()
    return Response(status_code=204)


@router.get("/cv/generations/{generation_id}/preview-html", response_class=HTMLResponse)
async def get_preview_html(
    generation_id: str,
    template_id: Optional[str] = None,
    show_photo: Optional[bool] = None,
    token: Optional[str] = None,
    auth_credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    supabase: Client = Depends(get_supabase),
    settings: Settings = Depends(get_settings),
) -> HTMLResponse:
    """Render and return the compiled CV HTML page (auth-gated to owner)."""
    # Authenticate via Header or Query token
    owner_user_id = _get_user_id_from_credentials(auth_credentials, token, settings)

    # Fetch CV generation row
    gen_res = (
        supabase.table("cv_generations")
        .select("id, user_id, job_title, metadata")
        .eq("id", generation_id)
        .limit(1)
        .execute()
    )
    if not gen_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV generation not found.")
    row = gen_res.data[0]

    # Gate access to owner
    if row["user_id"] != owner_user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    # Validate structured sections
    raw_meta = row.get("metadata") or {}
    sections = None
    if isinstance(raw_meta, dict) and raw_meta.get("sections"):
        try:
            sections = CVSections.model_validate(raw_meta["sections"])
        except Exception as exc:
            logger.warning("Generation %s has malformed sections metadata: %s", generation_id, exc)

    if not sections:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CV generation does not contain structured sections. Please re-generate your CV.",
        )

    # Fetch user details (name, email, phone, location, preferences)
    user_res = (
        supabase.table("users")
        .select("full_name, email, phone, location, cv_template_preference, cv_show_photo, cv_photo_storage_path")
        .eq("id", owner_user_id)
        .limit(1)
        .execute()
    )
    if not user_res.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User profile not found.")
    user = user_res.data[0]

    # Fetch user skills from user_skills table
    skills_res = (
        supabase.table("user_skills")
        .select("skills(name)")
        .eq("user_id", owner_user_id)
        .execute()
    )
    skills = [
        s["skills"]["name"]
        for s in (skills_res.data or [])
        if isinstance(s, dict) and s.get("skills") and isinstance(s["skills"], dict) and s["skills"].get("name")
    ]

    # Resolve preferences (default from db if query params absent)
    effective_template_id = template_id or user.get("cv_template_preference") or "classic"
    if effective_template_id not in VALID_TEMPLATE_IDS:
        effective_template_id = "classic"

    effective_show_photo = show_photo if show_photo is not None else user.get("cv_show_photo", False)

    # Generate photo signed URL if applicable
    photo_url = None
    if effective_show_photo and user.get("cv_photo_storage_path"):
        photo_url = await _generate_cv_photo_signed_url(supabase, user["cv_photo_storage_path"])

    # Build contact line
    bits = [user.get("phone"), user.get("email"), user.get("location")]
    contact_line = " · ".join(b.strip() for b in bits if b and b.strip())

    try:
        html_content = render_cv_html(
            sections,
            template_id=effective_template_id,
            full_name=user.get("full_name") or "",
            contact_line=contact_line,
            show_photo=effective_show_photo,
            photo_url=photo_url,
            job_title=row.get("job_title") or "",
            skills=skills,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    return HTMLResponse(content=html_content)


@router.get("/cv/generations/{generation_id}/preview-pdf")
async def get_preview_pdf(
    generation_id: str,
    template_id: Optional[str] = None,
    show_photo: Optional[bool] = None,
    token: Optional[str] = None,
    auth_credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_optional),
    supabase: Client = Depends(get_supabase),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Compile and return the CV as an A4 PDF (auth-gated to owner)."""
    # Fetch the rendered HTML content first
    html_response = await get_preview_html(
        generation_id=generation_id,
        template_id=template_id,
        show_photo=show_photo,
        token=token,
        auth_credentials=auth_credentials,
        supabase=supabase,
        settings=settings,
    )

    try:
        # Convert HTML string to PDF bytes using WeasyPrint
        pdf_bytes = render_cv_pdf(html=html_response.body.decode("utf-8"))
    except Exception as exc:
        logger.exception("PDF compilation failed for generation=%s", generation_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate PDF document.",
        ) from exc

    # Return PDF response
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="cv-preview-{generation_id}.pdf"'
        },
    )
