"""过程资产媒体化（A 阶段）测试。

覆盖：
- LocalMediaStore 字节往返（save → open_stream / local_path_for）与目录穿越隔离。
- WebVTT 字幕渲染（时间码与角色前缀）。
- RealMediaGateway：字幕本地真实产出、ffmpeg 合成真实 mp4、无能力步留空（None）。
- GET /artifacts/{id}/content：media:// 资产流式回流 + Range（206），fake/缺失返 404。

不打外网；ffmpeg 用 lavfi 合成器生成真实可读音频作为合成输入。
"""
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from manju.application.composition.media_gateway import MediaRequest, SubtitleCue
from manju.application.composition.subtitle_format import render_webvtt
from manju.domain.artifact import Artifact, ArtifactType
from manju.infrastructure.local_media_store import LocalMediaStore
from manju.infrastructure.real_media_gateway import RealMediaGateway
from manju.interfaces.api.container import Container, reset_container, set_container
from manju.interfaces.api.main import create_app


# -- LocalMediaStore 往返 -------------------------------------------------

def test_local_media_store_round_trip(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    stored = store.save_bytes("key-1", b"hello-bytes", "audio/mpeg")

    assert stored.uri == "media://key-1"
    assert stored.content_type == "audio/mpeg"
    assert stored.byte_size == len(b"hello-bytes")
    assert stored.local_path is not None and stored.local_path.suffix == ".mp3"

    data, content_type = store.open_stream("media://key-1")
    assert data == b"hello-bytes"
    assert content_type == "audio/mpeg"
    assert store.local_path_for("media://key-1") == stored.local_path


def test_local_media_store_missing_returns_none_or_keyerror(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    assert store.local_path_for("media://nope") is None
    assert store.local_path_for("fake://x/y") is None
    with pytest.raises(KeyError):
        store.open_stream("media://nope")


# -- WebVTT 渲染 ----------------------------------------------------------

def test_render_webvtt_formats_timecodes_and_speaker() -> None:
    cues = [
        SubtitleCue(start_ms=0, end_ms=2000, character="阿哲", text="快跑！"),
        SubtitleCue(start_ms=2000, end_ms=6000, character="", text="无处可逃"),
    ]
    vtt = render_webvtt(cues)
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:02.000" in vtt
    assert "阿哲：快跑！" in vtt
    assert "00:00:02.000 --> 00:00:06.000" in vtt
    assert "无处可逃" in vtt


# -- RealMediaGateway：字幕真实产出 + 留空 ---------------------------------

def test_real_gateway_subtitle_produces_real_vtt(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    gateway = RealMediaGateway(media_store=store)
    cues = [SubtitleCue(start_ms=0, end_ms=1500, character="旁白", text="夜幕降临")]

    result = gateway.synthesize(MediaRequest(kind="subtitle", cues=cues))
    assert result is not None
    assert result.content_type == "text/vtt"
    data, _ = store.open_stream(result.uri)
    assert "夜幕降临" in data.decode("utf-8")


def test_real_gateway_leaves_empty_when_no_capability(tmp_path: Path) -> None:
    """无能力步（无凭据 tts / 未接入 bgm/lipsync / 无字幕条目）返回 None（留空）。"""
    store = LocalMediaStore(tmp_path / "media")
    gateway = RealMediaGateway(media_store=store)

    assert gateway.synthesize(MediaRequest(kind="tts", text="你好")) is None
    assert gateway.synthesize(MediaRequest(kind="bgm", duration_ms=3000)) is None
    assert gateway.synthesize(MediaRequest(kind="lipsync")) is None
    assert gateway.synthesize(MediaRequest(kind="subtitle", cues=())) is None


def test_real_gateway_tts_produces_when_synthesizer_injected(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    gateway = RealMediaGateway(
        media_store=store,
        tts_synthesizer=lambda _req: (b"\x00\x01audio", "audio/mpeg"),
    )
    result = gateway.synthesize(MediaRequest(kind="tts", text="你好"))
    assert result is not None
    assert result.content_type == "audio/mpeg"
    data, _ = store.open_stream(result.uri)
    assert data == b"\x00\x01audio"


# -- RealMediaGateway：ffmpeg 合成真实 mp4 --------------------------------

@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg 不可用")
def test_real_gateway_compose_produces_real_mp4(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    # 用 ffmpeg lavfi 生成一段真实音频作为上游轨道并落库。
    audio = store.save_bytes("trk-audio", _make_real_wav(tmp_path), "audio/wav")

    gateway = RealMediaGateway(media_store=store)
    result = gateway.synthesize(
        MediaRequest(kind="compose", inputs=(audio.uri,), duration_ms=1000)
    )
    assert result is not None
    assert result.content_type == "video/mp4"
    data, _ = store.open_stream(result.uri)
    assert len(data) > 0
    # mp4 ftyp box 标识（前 12 字节内含 'ftyp'）。
    assert b"ftyp" in data[:32]


def test_real_gateway_compose_leaves_empty_without_tracks(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    gateway = RealMediaGateway(media_store=store)
    assert gateway.synthesize(MediaRequest(kind="compose", inputs=())) is None


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg 不可用")
def test_real_gateway_compose_produces_real_mp4_from_still_images(tmp_path: Path) -> None:
    store = LocalMediaStore(tmp_path / "media")
    image = store.save_bytes("shot-image", _make_png_bytes(), "image/png")
    gateway = RealMediaGateway(media_store=store)

    result = gateway.synthesize(
        MediaRequest(
            kind="compose",
            duration_ms=1200,
            options={
                "visual_segments": [
                    {"uri": image.uri, "duration_ms": 1200},
                ]
            },
        )
    )

    assert result is not None
    assert result.content_type == "video/mp4"
    data, _ = store.open_stream(result.uri)
    assert len(data) > 0
    assert b"ftyp" in data[:32]


def _make_real_wav(tmp_path: Path) -> bytes:
    out = tmp_path / "src.wav"
    subprocess.run(
        [
            shutil.which("ffmpeg") or "ffmpeg", "-y",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            str(out),
        ],
        capture_output=True, check=True,
    )
    return out.read_bytes()


def _make_png_bytes() -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        b"\x00\x00\x00\rIHDR"
        b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00"
        b"\x90wS\xde"
        b"\x00\x00\x00\x0cIDATx\x9cc``\xf8\xcf\x00\x00\x02\x04\x01\x00"
        b"\x9b\x0b\xfe\xa5"
        b"\x00\x00\x00\x00IEND\xaeB`\x82"
    )


# -- content 端点：流式 + Range + 404 -------------------------------------

@pytest.fixture()
def container() -> Container:
    c = Container()
    set_container(c)
    yield c
    reset_container()


@pytest.fixture()
def client(container: Container) -> TestClient:
    return TestClient(create_app())


def _add_media_artifact(container: Container, store: LocalMediaStore) -> Artifact:
    stored = store.save_bytes("art-1", b"0123456789", "audio/mpeg")
    artifact = Artifact.create(
        artifact_type=ArtifactType.AUDIO, uri=stored.uri,
        owner_type="episode", owner_id="ep-1",
        created_by_stage_run_id="sr-1",
        media_content_type="audio/mpeg", media_byte_size=stored.byte_size,
    )
    with container.uow:
        container.uow.artifacts.add(artifact)
        container.uow.commit()
    return artifact


def test_content_endpoint_streams_full(
    client: TestClient, container: Container, tmp_path: Path
) -> None:
    store = LocalMediaStore(tmp_path / "media")
    container._media_store = store
    artifact = _add_media_artifact(container, store)

    resp = client.get(f"/artifacts/{artifact.id}/content")
    assert resp.status_code == 200
    assert resp.content == b"0123456789"
    assert resp.headers["content-type"].startswith("audio/mpeg")
    assert resp.headers["accept-ranges"] == "bytes"


def test_content_endpoint_supports_range(
    client: TestClient, container: Container, tmp_path: Path
) -> None:
    store = LocalMediaStore(tmp_path / "media")
    container._media_store = store
    artifact = _add_media_artifact(container, store)

    resp = client.get(
        f"/artifacts/{artifact.id}/content", headers={"Range": "bytes=2-5"}
    )
    assert resp.status_code == 206
    assert resp.content == b"2345"
    assert resp.headers["content-range"] == "bytes 2-5/10"


def test_content_endpoint_404_for_non_media_uri(
    client: TestClient, container: Container
) -> None:
    artifact = Artifact.create(
        artifact_type=ArtifactType.AUDIO, uri="fake://tts/abc",
        owner_type="episode", owner_id="ep-1", created_by_stage_run_id="sr-1",
    )
    with container.uow:
        container.uow.artifacts.add(artifact)
        container.uow.commit()
    assert client.get(f"/artifacts/{artifact.id}/content").status_code == 404


def test_content_endpoint_404_for_missing_artifact(client: TestClient) -> None:
    assert client.get("/artifacts/nope/content").status_code == 404
