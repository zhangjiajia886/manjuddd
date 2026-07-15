"""媒体存储 Port——合成产物字节的落地与回取抽象。

合成链路把真实媒体字节交给 MediaStore 落地，得到内部可解析 URI（``media://{key}``）；
文件服务端点据 URI 回取字节流给前端播放/下载。本 Port 屏蔽本地磁盘 / 对象存储差异，
业务层零感知具体后端。
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

MEDIA_URI_SCHEME = "media"


@dataclass(frozen=True)
class StoredMedia:
    """已落地媒体的句柄：内部 URI、本地路径（若可用）与媒体元数据。"""

    uri: str
    content_type: str
    byte_size: int
    local_path: Path | None = None


class MediaStore(Protocol):
    """媒体存储 Port。"""

    def save_bytes(self, key: str, data: bytes, content_type: str) -> StoredMedia:
        """以 key（通常为 artifact_id）落地字节，返回 ``media://{key}`` 句柄。"""
        ...

    def open_stream(self, uri: str) -> tuple[bytes, str]:
        """据内部 URI 回取（字节, content_type）；不存在则抛 KeyError。"""
        ...

    def local_path_for(self, uri: str) -> Path | None:
        """据内部 URI 取本地落地路径（供 ffmpeg 等读取）；无本地路径返回 None。"""
        ...

    def remove(self, uri: str) -> None:
        """据内部 URI 删除已落地的媒体（硬删除）；不存在时静默返回（幂等）。"""
        ...


def parse_media_key(uri: str) -> str | None:
    """从 ``media://{key}`` 解析出 key；非 media URI 返回 None。"""
    prefix = f"{MEDIA_URI_SCHEME}://"
    if not uri.startswith(prefix):
        return None
    return uri[len(prefix):]
