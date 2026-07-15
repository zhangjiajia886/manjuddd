import pytest

from manju.domain.artifact import Artifact, ArtifactStatus, ArtifactType


def test_artifact_can_be_created() -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://shot-1.png",
        owner_type="shot",
        owner_id="shot-1",
        created_by_step_run_id="step-1",
    )

    assert artifact.artifact_type == ArtifactType.IMAGE
    assert artifact.status == ArtifactStatus.CREATED


def test_artifact_can_be_locked() -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://shot-1.png",
        owner_type="shot",
        owner_id="shot-1",
        created_by_step_run_id="step-1",
    )

    artifact.lock()

    assert artifact.status == ArtifactStatus.LOCKED


def test_locked_artifact_cannot_be_replaced() -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://shot-1.png",
        owner_type="shot",
        owner_id="shot-1",
        created_by_step_run_id="step-1",
    )
    artifact.lock()

    with pytest.raises(ValueError, match="Locked artifact cannot be replaced"):
        artifact.ensure_can_replace()


def test_artifact_must_be_traceable() -> None:
    with pytest.raises(ValueError, match="StageRun or StepRun"):
        Artifact.create(
            artifact_type=ArtifactType.TEXT,
            uri="storage://script.json",
            owner_type="episode",
            owner_id="episode-1",
        )


def test_prompt_lineage_defaults_are_backward_compatible() -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://char-1.png",
        owner_type="character",
        owner_id="char-1",
        created_by_step_run_id="step-1",
    )

    assert artifact.source_prompt_asset_id is None
    assert artifact.prompt_version is None
    assert artifact.stale is False


def test_prompt_lineage_can_be_recorded() -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://char-1.png",
        owner_type="character",
        owner_id="char-1",
        created_by_step_run_id="step-1",
        source_prompt_asset_id="prompt-logical-1",
        prompt_version=3,
    )

    assert artifact.source_prompt_asset_id == "prompt-logical-1"
    assert artifact.prompt_version == 3


def test_mark_stale_and_fresh() -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.IMAGE,
        uri="storage://char-1.png",
        owner_type="character",
        owner_id="char-1",
        created_by_step_run_id="step-1",
    )

    artifact.mark_stale()
    assert artifact.stale is True

    artifact.mark_fresh()
    assert artifact.stale is False
