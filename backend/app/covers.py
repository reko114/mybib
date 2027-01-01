from __future__ import annotations

from pathlib import Path

from fastapi import UploadFile

from .config import Settings

MAX_COVER_BYTES = 5 * 1024 * 1024
SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
)


class CoverError(Exception):
    pass


class CoverTooLargeError(CoverError):
    pass


class UnsupportedCoverError(CoverError):
    pass


def covers_dir(settings: Settings) -> Path:
    directory = settings.data_dir / "covers"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def detect_image_extension(data: bytes) -> str | None:
    for signature, extension in SIGNATURES:
        if data.startswith(signature):
            return extension
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def content_type_for(filename: str) -> str:
    extension = Path(filename).suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(extension, "application/octet-stream")


async def read_valid_cover(upload: UploadFile) -> tuple[bytes, str]:
    data = await upload.read(MAX_COVER_BYTES + 1)
    if len(data) > MAX_COVER_BYTES:
        raise CoverTooLargeError("Cover too large (max 5 MB)")
    extension = detect_image_extension(data)
    if extension is None:
        raise UnsupportedCoverError("Unsupported image format (use JPEG, PNG, WebP or GIF)")
    return data, extension


def delete_cover_file(settings: Settings, filename: str | None) -> None:
    if not filename:
        return
    path = covers_dir(settings) / Path(filename).name
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass
