import pytest

from manju.domain.scene import SceneAsset


def test_create_scene_asset() -> None:
    scene = SceneAsset.create(
        project_id="proj-1",
        name="地下生化实验室",
        description="空旷、生锈管道、微水泥地面",
    )

    assert scene.id
    assert scene.project_id == "proj-1"
    assert scene.name == "地下生化实验室"
    assert scene.prompt_asset_id is None
    assert scene.image_artifact_id is None
    assert scene.created_at is not None


def test_scene_requires_name() -> None:
    with pytest.raises(ValueError, match="name is required"):
        SceneAsset.create(project_id="proj-1", name="")


def test_scene_requires_project_id() -> None:
    with pytest.raises(ValueError, match="project_id is required"):
        SceneAsset.create(project_id="", name="场景")


def test_attach_prompt_and_image() -> None:
    scene = SceneAsset.create(project_id="p", name="场景")

    scene.attach_prompt("prompt-logical-1")
    scene.attach_image("artifact-1")

    assert scene.prompt_asset_id == "prompt-logical-1"
    assert scene.image_artifact_id == "artifact-1"


def test_attach_prompt_rejects_empty() -> None:
    scene = SceneAsset.create(project_id="p", name="场景")
    with pytest.raises(ValueError, match="prompt_asset_id is required"):
        scene.attach_prompt("")


def test_attach_image_rejects_empty() -> None:
    scene = SceneAsset.create(project_id="p", name="场景")
    with pytest.raises(ValueError, match="image_artifact_id is required"):
        scene.attach_image("")
