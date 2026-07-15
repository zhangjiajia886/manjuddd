import pytest

from manju.domain.prompt_asset import (
    PromptAsset,
    PromptAssetStatus,
    PromptKind,
    PromptScore,
    PromptTargetRef,
    PromptTemplateRef,
)


def _make_asset(**overrides) -> PromptAsset:
    kwargs = dict(
        project_id="proj-1",
        target_ref=PromptTargetRef(kind=PromptKind.CHARACTER, target_id="char-1"),
        template_ref=PromptTemplateRef(template_id="character_prompt", version=1),
        rendered_text="a cultivator in white robe, 3D masterpiece",
        filled_values={"gender": "female"},
        negative_text="lowres, bad anatomy",
        style_tags=("3d", "xianxia"),
    )
    kwargs.update(overrides)
    return PromptAsset.create_from_template(**kwargs)


def test_create_from_template_sets_first_version() -> None:
    asset = _make_asset()

    assert asset.version == 1
    assert asset.kind == PromptKind.CHARACTER
    assert asset.status == PromptAssetStatus.DRAFT
    assert asset.logical_id
    assert asset.edited_by_human is False


def test_target_ref_kind_must_match_asset_kind() -> None:
    with pytest.raises(ValueError, match="kind must match"):
        PromptAsset(
            id="a",
            project_id="p",
            logical_id="l",
            kind=PromptKind.SCENE,
            target_ref=PromptTargetRef(kind=PromptKind.CHARACTER, target_id="c"),
            template_ref=PromptTemplateRef(template_id="t", version=1),
            rendered_text="x",
        )


def test_empty_rendered_text_raises() -> None:
    with pytest.raises(ValueError, match="rendered_text is required"):
        _make_asset(rendered_text="")


def test_revise_increments_version_and_keeps_logical_id() -> None:
    asset = _make_asset()

    revised = asset.revise(rendered_text="a cultivator riding a flying sword")

    assert revised.version == 2
    assert revised.logical_id == asset.logical_id
    assert revised.id != asset.id
    assert revised.edited_by_human is True
    assert revised.rendered_text == "a cultivator riding a flying sword"
    # 原实体不被修改（不覆盖旧记录）
    assert asset.version == 1
    assert asset.rendered_text == "a cultivator in white robe, 3D masterpiece"


def test_revise_drops_score_and_resets_status() -> None:
    asset = _make_asset()
    asset.attach_score(PromptScore(total=90))
    asset.mark_reviewed()

    revised = asset.revise(negative_text="new negatives")

    assert revised.score is None
    assert revised.status == PromptAssetStatus.DRAFT
    assert revised.rendered_text == asset.rendered_text  # 未改正文则沿用


def test_locked_asset_cannot_be_revised() -> None:
    asset = _make_asset()
    asset.lock()

    assert asset.is_locked
    with pytest.raises(ValueError, match="Locked PromptAsset"):
        asset.revise(rendered_text="x")


def test_unlock_restores_editability() -> None:
    asset = _make_asset()
    asset.lock()
    asset.unlock()

    revised = asset.revise(rendered_text="editable again")
    assert revised.version == 2


def test_rerender_from_template_updates_template_ref() -> None:
    asset = _make_asset()
    new_ref = PromptTemplateRef(template_id="character_prompt", version=2)

    rerendered = asset.rerender_from_template(
        template_ref=new_ref,
        rendered_text="rendered by v2 template",
    )

    assert rerendered.version == 2
    assert rerendered.template_ref == new_ref
    assert rerendered.edited_by_human is False


def test_attach_score_does_not_change_version() -> None:
    asset = _make_asset()
    asset.attach_score(PromptScore(total=75, dimensions={"structure": 80}, advice="加细节"))

    assert asset.version == 1
    assert asset.score is not None
    assert asset.score.total == 75


def test_prompt_score_total_out_of_range_raises() -> None:
    with pytest.raises(ValueError, match="within"):
        PromptScore(total=101)


def test_template_ref_version_must_be_positive() -> None:
    with pytest.raises(ValueError, match="version must be >= 1"):
        PromptTemplateRef(template_id="t", version=0)


def test_target_ref_requires_target_id() -> None:
    with pytest.raises(ValueError, match="target_id is required"):
        PromptTargetRef(kind=PromptKind.SCENE, target_id="")
