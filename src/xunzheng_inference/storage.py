"""本地文件标识，以及原子发布、发布后不可变的执行目录。"""

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Literal
from uuid import uuid4

from PIL import Image, ImageOps
from pydantic import Field, TypeAdapter

from .contracts import Request, StrictContract
from .contracts.models import Digest, Identifier
from .errors import IntegrationError


def digest(path: Path) -> str:
    """流式计算 SHA-256，避免将大型权重整体读入内存。"""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def atomic_json(path: Path, value: object) -> None:
    """原子替换 JSON 文件；失败时清理临时文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class FileRecord(StrictContract):
    """持久化一个受控输入文件或权重引用。"""

    file_id: Identifier
    kind: Literal["inputs", "weights"]
    relative_path: str = Field(min_length=1)
    sha256: Digest


class LocalStorage:
    """管理可信本地导入，不承担面向用户的上传授权。"""

    def __init__(self, root: Path) -> None:
        """固定受控根目录，后续路径都相对于此处校验。"""
        self.root = root.resolve()

    def register(self, source: Path, kind: Literal["inputs", "weights"]) -> str:
        """将可信调用方提供的文件复制到自动生成的不可变标识下。"""
        file_id = uuid4().hex
        target = self._contained(Path(kind) / file_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with source.open("rb") as incoming, target.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            record = FileRecord(
                file_id=file_id,
                kind=kind,
                relative_path=f"{kind}/{file_id}",
                sha256=digest(target),
            )
            atomic_json(self.root / "files" / f"{file_id}.json", record.model_dump())
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return file_id

    def resolve(self, file_id: str, kind: Literal["inputs", "weights"]) -> Path:
        """校验标识、路径范围、预期类型及实际文件摘要。"""
        TypeAdapter(Identifier).validate_python(file_id)
        record_path = self._contained(Path("files") / f"{file_id}.json")
        try:
            record = FileRecord.model_validate_json(record_path.read_text(encoding="utf-8"))
            path = self._contained(Path(record.relative_path))
            if record.file_id != file_id or record.kind != kind:
                raise IntegrationError("FILE_REFERENCE_INVALID")
            if not path.is_relative_to((self.root / kind).resolve()):
                raise IntegrationError("FILE_PATH_INVALID")
            if digest(path) != record.sha256:
                raise IntegrationError("FILE_HASH_MISMATCH")
            return path
        except (OSError, ValueError) as exc:
            raise IntegrationError("FILE_UNAVAILABLE") from exc

    def read_image(self, file_id: str) -> Image.Image:
        """在图像解压炸弹限制下解码，统一 EXIF 方向与 RGB 通道。"""
        path = self.resolve(file_id, "inputs")
        try:
            with Image.open(path) as image:
                image.load()
                return ImageOps.exif_transpose(image).convert("RGB")
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise IntegrationError("IMAGE_INVALID") from exc

    def execution_path(self, request: Request) -> Path:
        """返回运行根目录下按执行代次与尝试标识隔离的目录。"""
        return self._contained(
            Path("artifacts") / request.task_id / str(request.generation) / request.attempt_id
        )

    def _contained(self, relative: Path) -> Path:
        """解析链接后的路径也必须位于运行根目录内。"""
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise IntegrationError("FILE_PATH_INVALID")
        return path
