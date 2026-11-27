"""单图实例分割推理：上传边界校验、串行执行与安全响应。

HTTP 层只接收原始 JPEG/PNG 字节，模型路径与类别表均由可信代码固定。
执行由调用方放入线程池，避免阻塞事件循环；同一进程复用 ONNX 会话。
"""

import base64
import io
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any, Literal, cast
from uuid import uuid4

from fastapi import HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from xunzheng_inference.adapters.base import MaskInstance, SegmentationAdapter
from xunzheng_inference.adapters.onnx_seg import YoloSegOnnxAdapter
from xunzheng_inference.contracts import Request as RunRequest
from xunzheng_inference.contracts import StrictContract
from xunzheng_inference.contracts.models import Device, Identifier
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.gadaseg import (
    ADAPTER_ID,
    CLASSES,
    MAX_DET,
    MAX_IMAGE_PIXELS,
    MIN_DISPLAY_CONF,
    MODEL_ID,
    MODEL_VERSION,
    NMS_IOU,
    WEIGHTS_SHA256,
    build_manifest,
)
from xunzheng_inference.registry import Registry
from xunzheng_inference.storage import LocalStorage

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png"})


class Payload(BaseModel):
    """嵌套响应结构：拒绝未知字段与非法数值，不重复携带版本号。"""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


class MaskPayload(Payload):
    """裁剪到外接框的 LA PNG；背景 alpha=0，前景 alpha=255。"""

    encoding: Literal["png-base64"] = "png-base64"
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    data: str = Field(min_length=1)


class InstancePayload(Payload):
    """单个实例的类别、置信度、原图坐标框与掩膜。"""

    class_id: int = Field(ge=0)
    class_name: str = Field(min_length=1)
    score: float = Field(ge=0, le=1)
    bbox: tuple[float, float, float, float]
    mask: MaskPayload


class InferenceImage(Payload):
    """标准方向原图的像素尺寸。"""

    width: int = Field(gt=0)
    height: int = Field(gt=0)


class InferenceResponse(StrictContract):
    """同步单图推理结果；耗时为本机单次实测，不构成基准。"""

    model_id: Identifier
    model_version: Identifier
    model_sha256_prefix: str = Field(pattern=r"^[a-f0-9]{12}$")
    device: Device
    image: InferenceImage
    conf: float = Field(ge=MIN_DISPLAY_CONF, le=1)
    iou: float = Field(gt=0, lt=1)
    max_det: int = Field(ge=1)
    instances: list[InstancePayload] = Field(default_factory=list)
    timings_ms: dict[str, float] = Field(default_factory=dict)


def encode_mask_png(mask: Image.Image) -> str:
    """把二值掩膜编码为带透明通道的 LA PNG（base64）。

    前景为白色且 alpha=255，背景 alpha=0；前端直接按 alpha 上色，
    接口契约本身即可表达“哪些像素属于实例”，不依赖亮度约定。
    """
    binary = mask.convert("L").point(lambda value: 255 if value >= 128 else 0)
    layered = Image.merge("LA", (binary, binary))
    buffer = io.BytesIO()
    layered.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("ascii")


class InferenceWorker:
    """持有受控模型与会话；调用方必须在线程池中执行 `infer`。"""

    def __init__(self, root: Path, model_path: Path) -> None:
        """仅登记可信工厂；模型文件在首次请求时才校验并加载。"""
        self.root = root.resolve()
        self.model_path = model_path.resolve()
        self.storage = LocalStorage(self.root)
        self.registry = Registry(self.storage)
        self.registry.register_instance_adapter(ADAPTER_ID, YoloSegOnnxAdapter)
        self._lock = Lock()
        self._weights_id: str | None = None

    def warmup(self) -> None:
        """在应用启动时创建默认 CPU 会话，失败则阻止服务启动。"""
        with self._lock:
            self._acquire("cpu")

    def infer(self, image: Image.Image, conf: float, device: str) -> InferenceResponse:
        """串行执行一次推理，并把实例掩膜编码为 base64 PNG。"""
        if not MIN_DISPLAY_CONF <= conf <= 1:
            raise IntegrationError("INFERENCE_PARAMETER_INVALID")
        try:
            TypeAdapter(Device).validate_python(device)
        except ValueError as exc:
            raise IntegrationError("DEVICE_INVALID") from exc
        with self._lock:
            adapter = self._acquire(device)
            started = perf_counter()
            prediction = cast(SegmentationAdapter, adapter).predict_instances(
                image, conf, NMS_IOU, MAX_DET
            )
            timings = dict(prediction.timings_ms)
            timings["total"] = (perf_counter() - started) * 1000
            return self._response(image, prediction.instances, conf, device, timings)

    def _acquire(self, device: str) -> Any:
        """首次请求注册权重，之后按设备复用注册表中的会话。"""
        if self._weights_id is None:
            if not self.model_path.is_file():
                raise IntegrationError("MODEL_UNAVAILABLE")
            self._weights_id = self.storage.register(self.model_path, "weights")
        manifest = build_manifest(self._weights_id)
        self.registry.register_model(manifest)
        request = RunRequest(
            task_id=uuid4().hex,
            attempt_id=uuid4().hex,
            generation=1,
            trace_id=uuid4().hex,
            file_id=self._weights_id,
            model_id=MODEL_ID,
            model_version=MODEL_VERSION,
            task_type="instance_segmentation",
            device=device,
        )
        return self.registry.acquire(request, self.registry.manifest(request))

    def _response(
        self,
        image: Image.Image,
        instances: list[MaskInstance],
        conf: float,
        device: str,
        timings: dict[str, float],
    ) -> InferenceResponse:
        """把 PIL 掩膜编码为 base64，并保留原图坐标与偏移。"""
        payloads: list[InstancePayload] = []
        for item in instances:
            detection = item.detection
            class_name = CLASSES.get(detection.class_id)
            if class_name is None:
                raise IntegrationError("RESULT_CLASS_INVALID")
            x1, y1, x2, y2 = (round(float(value), 3) for value in detection.bbox)
            payloads.append(
                InstancePayload(
                    class_id=detection.class_id,
                    class_name=class_name,
                    score=round(float(detection.score), 6),
                    bbox=(x1, y1, x2, y2),
                    mask=MaskPayload(
                        x=item.offset[0],
                        y=item.offset[1],
                        width=item.mask.width,
                        height=item.mask.height,
                        data=encode_mask_png(item.mask),
                    ),
                )
            )
        return InferenceResponse(
            model_id=MODEL_ID,
            model_version=MODEL_VERSION,
            model_sha256_prefix=WEIGHTS_SHA256[:12],
            device=device,
            image=InferenceImage(width=image.width, height=image.height),
            conf=conf,
            iou=NMS_IOU,
            max_det=MAX_DET,
            instances=payloads,
            timings_ms={key: round(value, 3) for key, value in timings.items()},
        )

    def close(self) -> None:
        """释放已加载会话，不删除受控权重副本。"""
        self.registry.close()


def media_type(value: str | None) -> str:
    """忽略参数部分后返回小写媒体类型。"""
    return (value or "").split(";", 1)[0].strip().lower()


async def read_image_body(request: Any, limit: int = MAX_IMAGE_BYTES) -> bytes:
    """分块读取原始请求体；超过上限立即拒绝，避免整包驻留内存。"""
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > limit:
                raise HTTPException(413, "IMAGE_TOO_LARGE")
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise HTTPException(413, "IMAGE_TOO_LARGE")
        chunks.append(chunk)
    if total == 0:
        raise HTTPException(422, "IMAGE_INVALID")
    return b"".join(chunks)


def decode_upload(data: bytes, max_pixels: int = MAX_IMAGE_PIXELS) -> Image.Image:
    """限制格式与像素总量，并按 EXIF 方向转正后转为 RGB。"""
    if not data:
        raise IntegrationError("IMAGE_INVALID")
    if len(data) > MAX_IMAGE_BYTES:
        raise IntegrationError("IMAGE_TOO_LARGE")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in {"JPEG", "PNG"}:
                raise IntegrationError("IMAGE_TYPE_UNSUPPORTED")
            if image.width * image.height > max_pixels:
                raise IntegrationError("IMAGE_PIXELS_EXCEEDED")
            image.load()
            return ImageOps.exif_transpose(image).convert("RGB")
    except IntegrationError:
        raise
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise IntegrationError("IMAGE_INVALID") from exc