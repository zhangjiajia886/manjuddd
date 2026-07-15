import pytest

from manju.domain.project import PlatformProfile, Project, ProjectStatus


def build_project() -> Project:
    return Project.create(
        title="测试漫剧",
        genre="玄幻",
        synopsis="少年觉醒隐藏血脉。",
        target_platform=PlatformProfile(
            platform="douyin",
            target_duration_sec=60,
            aspect_ratio="9:16",
        ),
        total_episodes=12,
    )


def test_project_can_be_created() -> None:
    project = build_project()

    assert project.title == "测试漫剧"
    assert project.status == ProjectStatus.DRAFT
    assert project.episodes == []


def test_project_can_import_novel_chapter() -> None:
    project = build_project()

    chapter = project.import_source_novel(
        chapter_number=1,
        title="觉醒",
        content="主角在雨夜觉醒。",
    )

    assert chapter.chapter_number == 1
    assert project.novel_chapters == [chapter]


def test_episode_number_must_be_unique() -> None:
    project = build_project()
    project.plan_episodes([(1, "第一集", "觉醒")])

    with pytest.raises(ValueError, match="Episode number must be unique"):
        project.plan_episodes([(1, "重复第一集", "重复")])


def test_archived_project_cannot_start_new_workflow() -> None:
    project = build_project()
    project.archive()

    with pytest.raises(ValueError, match="Archived project cannot start"):
        project.ensure_can_start_workflow()
