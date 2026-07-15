"""Character 只读列表端点（§12 角色一致性上下文）。

后台角色管理：跨项目展示所有角色，支持按 project_id 过滤。
角色仓储仅持久化态 UoW 提供（内存态无 characters 仓储），此时返回空列表，
这是两种后端接口的能力差异，而非兜底掩盖错误。
"""
from fastapi import APIRouter, Depends, HTTPException, status

from manju.domain.character import Character
from manju.interfaces.api.container import Container, get_container
from manju.interfaces.schemas.api_models import CharacterResponse

router = APIRouter(tags=["characters"])


def _present_character(character: Character) -> CharacterResponse:
    return CharacterResponse(
        id=character.id,
        project_id=character.project_id,
        name=character.name,
        role=str(character.role),
        visual_identity_status=str(character.visual_identity_status),
        has_profile=character.profile is not None,
        has_visual_bible=character.has_visual_bible,
        has_voice_profile=character.voice_profile is not None,
        reference_asset_count=len(character.reference_assets),
        costume_count=len(character.costumes),
    )


@router.get("/characters", response_model=list[CharacterResponse])
def list_characters(
    project_id: str | None = None,
    container: Container = Depends(get_container),
) -> list[CharacterResponse]:
    characters_repo = getattr(container.uow, "characters", None)
    if characters_repo is None:
        return []
    if project_id:
        characters = characters_repo.list_for_project(project_id)
    else:
        characters = characters_repo.list_all()
    return [_present_character(c) for c in characters]


@router.get("/characters/{character_id}", response_model=CharacterResponse)
def get_character(
    character_id: str,
    container: Container = Depends(get_container),
) -> CharacterResponse:
    characters_repo = getattr(container.uow, "characters", None)
    character = characters_repo.get(character_id) if characters_repo else None
    if character is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="character not found"
        )
    return _present_character(character)
