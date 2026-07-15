from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class EpisodeStatus(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    READY_FOR_RENDER = "ready_for_render"


@dataclass(frozen=True)
class PlatformProfile:
    platform: str
    target_duration_sec: int
    aspect_ratio: str


@dataclass
class NovelChapter:
    id: str
    chapter_number: int
    title: str
    content: str
    summary: str = ""


@dataclass(frozen=True)
class EpisodeSuggestion:
    """来自小说分析⑥维度的单集改编建议。"""

    episode_number: int
    title: str
    source_chapter_range: tuple[int, int] | None = None
    hook: str = ""


@dataclass
class Episode:
    id: str
    project_id: str
    episode_number: int
    title: str
    synopsis: str
    source_chapter_range: tuple[int, int] | None = None
    status: EpisodeStatus = EpisodeStatus.PLANNED
    storyboard_id: str | None = None
    final_video_id: str | None = None

    def mark_planned(self) -> None:
        self.status = EpisodeStatus.PLANNED

    def attach_storyboard(self, storyboard_id: str) -> None:
        self.storyboard_id = storyboard_id

    def mark_ready_for_render(self) -> None:
        self.status = EpisodeStatus.READY_FOR_RENDER


@dataclass
class Project:
    id: str
    title: str
    genre: str
    synopsis: str
    target_platform: PlatformProfile
    total_episodes: int
    status: ProjectStatus = ProjectStatus.DRAFT
    novel_id: str | None = None
    novel_chapters: list[NovelChapter] | None = None
    episodes: list[Episode] | None = None
    created_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.novel_chapters is None:
            self.novel_chapters = []
        if self.episodes is None:
            self.episodes = []
        if self.created_at is None:
            self.created_at = datetime.now(UTC)

    @classmethod
    def create(
        cls,
        title: str,
        genre: str,
        synopsis: str,
        target_platform: PlatformProfile,
        total_episodes: int,
        novel_id: str | None = None,
    ) -> "Project":
        return cls(
            id=str(uuid4()),
            title=title,
            genre=genre,
            synopsis=synopsis,
            target_platform=target_platform,
            total_episodes=total_episodes,
            novel_id=novel_id,
        )

    def import_source_novel(
        self,
        chapter_number: int,
        title: str,
        content: str,
        summary: str = "",
    ) -> NovelChapter:
        chapter = NovelChapter(
            id=str(uuid4()),
            chapter_number=chapter_number,
            title=title,
            content=content,
            summary=summary,
        )
        self.novel_chapters.append(chapter)
        return chapter

    def plan_episodes(self, episode_specs: list[tuple[int, str, str]]) -> list[Episode]:
        seen_numbers = {episode.episode_number for episode in self.episodes}
        new_numbers = [episode_number for episode_number, _, _ in episode_specs]
        if len(new_numbers) != len(set(new_numbers)):
            raise ValueError("Episode number must be unique within a project")
        if seen_numbers.intersection(new_numbers):
            raise ValueError("Episode number must be unique within a project")

        planned = [
            Episode(
                id=str(uuid4()),
                project_id=self.id,
                episode_number=episode_number,
                title=title,
                synopsis=synopsis,
            )
            for episode_number, title, synopsis in episode_specs
        ]
        self.episodes.extend(planned)
        return planned

    def plan_episodes_from_suggestions(
        self, suggestions: list["EpisodeSuggestion"]
    ) -> list[Episode]:
        """按小说分析⑥改编分集建议批量生成剧集，携带取材章节范围。"""
        seen_numbers = {episode.episode_number for episode in self.episodes}
        new_numbers = [s.episode_number for s in suggestions]
        if len(new_numbers) != len(set(new_numbers)):
            raise ValueError("Episode number must be unique within a project")
        if seen_numbers.intersection(new_numbers):
            raise ValueError("Episode number must be unique within a project")

        planned = [self._episode_from_suggestion(s) for s in suggestions]
        self.episodes.extend(planned)
        return planned

    def replace_episodes_from_suggestions(
        self, suggestions: list["EpisodeSuggestion"]
    ) -> list[Episode]:
        """清空现有剧集，按改编分集建议整体重建（用于按目标集数重新规划）。

        与 ``plan_episodes_from_suggestions`` 的差异：先丢弃全部既有剧集再重建，
        因此不会与旧集号冲突。集号需在建议内部唯一。
        """
        new_numbers = [s.episode_number for s in suggestions]
        if len(new_numbers) != len(set(new_numbers)):
            raise ValueError("Episode number must be unique within a project")

        rebuilt = [self._episode_from_suggestion(s) for s in suggestions]
        self.episodes = rebuilt
        return rebuilt

    def _episode_from_suggestion(self, s: "EpisodeSuggestion") -> Episode:
        return Episode(
            id=str(uuid4()),
            project_id=self.id,
            episode_number=s.episode_number,
            title=s.title,
            synopsis=s.hook,
            source_chapter_range=s.source_chapter_range,
        )

    def activate_episode(self, episode_id: str) -> Episode:
        episode = self._find_episode(episode_id)
        episode.status = EpisodeStatus.ACTIVE
        self.status = ProjectStatus.ACTIVE
        return episode

    def archive(self) -> None:
        self.status = ProjectStatus.ARCHIVED

    def ensure_can_start_workflow(self) -> None:
        if self.status == ProjectStatus.ARCHIVED:
            raise ValueError("Archived project cannot start a new workflow run")

    def _find_episode(self, episode_id: str) -> Episode:
        for episode in self.episodes:
            if episode.id == episode_id:
                return episode
        raise ValueError("Episode not found")
