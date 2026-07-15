"""本地文件系统媒体存储——MediaStore 的本地实现。

把合成产物字节写入 ``{root}/{key}.{ext}``，并旁写 ``{key}.json`` 记录 content_type，
据此实现按内部 URI（``media://{key}``）回取字节与本地路径。预留对象存储（OSS/S3）实现位。

约束：key 由系统生成（artifact_id，UUID），不含用户输入；回取仅按 key 定位，
不接受任意路径参数，避免目录穿越。
"""
import json
import mimetypes
from pathlib import Path

from manju.application.composition.media_store import (
    MEDIA_URI_SCHEME,
    StoredMedia,
    parse_media_key,
)

# content_type → 扩展名兜底映射（mimetypes 不识别时使用）。
_EXT_BY_CONTENT_TYPE = {
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "video/mp4": ".mp4",
    "text/vtt": ".vtt",
    "application/x-subrip": ".srt",
}


def _ext_for(content_type: str) -> str:
    return (
        _EXT_BY_CONTENT_TYPE.get(content_type)
        or mimetypes.guess_extension(content_type)
        or ".bin"
    )


class LocalMediaStore:
    """本地磁盘媒体存储。"""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)

    def save_bytes(self, key: str, data: bytes, content_type: str) -> StoredMedia:
        if not key:
            raise ValueError("MediaStore.save_bytes requires a non-empty key")
        ext = _ext_for(content_type)
        path = self._root / f"{key}{ext}"
        path.write_bytes(data)
        (self._root / f"{key}.json").write_text(
            json.dumps({"content_type": content_type, "ext": ext}),
            encoding="utf-8",
        )
        return StoredMedia(
            uri=f"{MEDIA_URI_SCHEME}://{key}",
            content_type=content_type,
            byte_size=len(data),
            local_path=path,
        )

    def open_stream(self, uri: str) -> tuple[bytes, str]:
        path, content_type = self._resolve(uri)
        return path.read_bytes(), content_type

    def local_path_for(self, uri: str) -> Path | None:
        try:
            path, _ = self._resolve(uri)
        except KeyError:
            return None
        return path

    def remove(self, uri: str) -> None:
        key = parse_media_key(uri)
        if not key:
            return
        meta_path = self._root / f"{key}.json"
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            (self._root / f"{key}{meta['ext']}").unlink(missing_ok=True)
            meta_path.unlink(missing_ok=True)

    def _resolve(self, uri: str) -> tuple[Path, str]:
        key = parse_media_key(uri)
        if not key:
            raise KeyError(uri)
        meta_path = self._root / f"{key}.json"
        if not meta_path.exists():
            raise KeyError(uri)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        path = self._root / f"{key}{meta['ext']}"
        if not path.exists():
            raise KeyError(uri)
        return path, str(meta["content_type"])
