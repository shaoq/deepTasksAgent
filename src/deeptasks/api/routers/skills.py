"""API routes for skill management."""

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/skills", tags=["skills"])


def _get_service(request: Request):
    from deeptasks.core.skill_service import SkillService

    return SkillService(request.app.state.db)


def _get_skill_dirs(request: Request) -> list[str]:
    """Return configured skill directories from app state or default."""
    return getattr(request.app.state, "skill_dirs", [])


@router.get("/")
async def list_skills(request: Request) -> list[dict]:
    """List all registered skills with metadata."""
    svc = _get_service(request)
    return await svc.list_skills()


@router.get("/{skill_id}")
async def get_skill(request: Request, skill_id: str) -> dict:
    """Inspect a specific skill's metadata and instructions."""
    svc = _get_service(request)
    skill = await svc.get_skill(skill_id)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    return skill


@router.post("/reload")
async def reload_skills(request: Request) -> list[dict]:
    """Reload skills from configured directories."""
    svc = _get_service(request)
    directories = _get_skill_dirs(request)
    return await svc.reload_skills(directories)
