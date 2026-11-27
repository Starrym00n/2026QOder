"""串行执行推理，校验后原子发布产物。"""

import os
import shutil
import tempfile
from pathlib import Path
from threading import Lock
from time import perf_counter

from PIL import Image

from .adapters.base import Prediction
from .contracts import Manifest, Request, Result
from .errors import IntegrationError
from .logging_config import emit
from .registry import Registry
from .storage import atomic_json


def validate_prediction(prediction: Prediction, manifest: Manifest, image: Image.Image) -> None:
    """发布成功产物前，拒绝格式或内容非法的任务输出。"""
    if manifest.task_type == "detection":
        if prediction.mask is not None:
            raise IntegrationError("RESULT_INVALID")
        for item in prediction.detections:
            x1, y1, x2, y2 = item.bbox
            if item.class_id not in manifest.classes:
                raise IntegrationError("RESULT_CLASS_INVALID")
            if not (0 <= x1 < x2 <= image.width and 0 <= y1 < y2 <= image.height):
                raise IntegrationError("RESULT_BOX_INVALID")
        return

    mask = prediction.mask
    if prediction.detections or mask is None or mask.size != image.size:
        raise IntegrationError("RESULT_MASK_INVALID")
    if mask.mode not in {"L", "I;16", "I"}:
        raise IntegrationError("RESULT_MASK_INVALID")
    valid = set(manifest.classes) | {manifest.ignore_id}
    colors = mask.getcolors(maxcolors=len(valid) + 1)
    if colors is None:
        raise IntegrationError("RESULT_CLASS_INVALID")
    for _, label in colors:
        if label not in valid:
            raise IntegrationError("RESULT_CLASS_INVALID")


class InferenceRunner:
    """每次执行一个请求；调度与租约由后续 Worker 机制负责。"""

    def __init__(self, registry: Registry) -> None:
        """每个执行器串行使用自己持有的注册表。"""
        self.registry = registry
        self._lock = Lock()

    def run(self, request: Request) -> Result:
        """生成经过校验的产物；失败时返回稳定错误且不留下成功标记。"""
        context = request.model_dump(
            include={
                "task_id",
                "attempt_id",
                "generation",
                "trace_id",
                "model_id",
                "model_version",
            }
        )
        emit("execution_started", **context, device=request.device)
        try:
            with self._lock:
                result = self._execute(request, context)
        except Exception as exc:
            if isinstance(exc, IntegrationError):
                code = exc.code
            else:
                code = "EXECUTION_FAILED"
            emit("execution_failed", **context, error_code=code)
            if isinstance(exc, IntegrationError):
                raise
            raise IntegrationError(code) from exc
        emit("execution_finished", **context, device=request.device)
        return result

    def _execute(self, request: Request, context: dict[str, object]) -> Result:
        """按文件读取、模型获取、预测校验和原子发布顺序执行。"""
        started = perf_counter()
        manifest = self.registry.manifest(request)
        destination = self.registry.storage.execution_path(request)
        if destination.exists():
            raise IntegrationError("ARTIFACT_CONFLICT")
        image = self.registry.storage.read_image(request.file_id)
        read_ms = (perf_counter() - started) * 1000
        loaded = perf_counter()
        adapter = self.registry.acquire(request, manifest)
        load_ms = (perf_counter() - loaded) * 1000
        predicted = perf_counter()
        prediction = adapter.predict(image)
        predict_ms = (perf_counter() - predicted) * 1000
        validate_prediction(prediction, manifest, image)
        timings = {**prediction.timings_ms, "read": read_ms, "load": load_ms, "predict": predict_ms}
        for stage, duration in timings.items():
            emit("stage_finished", **context, stage=stage, duration_ms=duration)
        result = Result(
            task_id=request.task_id,
            attempt_id=request.attempt_id,
            generation=request.generation,
            task_type=request.task_type,
            model_version=manifest.model_version,
            weights_hash=manifest.weights_hash,
            class_map_version=manifest.class_map_version,
            transform_version=manifest.transform_version,
            image_width=image.width,
            image_height=image.height,
            detections=prediction.detections,
            timings_ms=timings,
        )
        published = perf_counter()
        result = self._publish(destination, result, prediction)
        emit(
            "stage_finished",
            **context,
            stage="publish",
            duration_ms=(perf_counter() - published) * 1000,
        )
        return result

    def _publish(self, destination: Path, result: Result, prediction: Prediction) -> Result:
        """仅在全部文件写入成功后发布目录，失败时清理临时产物。"""
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=".pending-", dir=destination.parent))
        try:
            if prediction.mask is not None:
                prediction.mask.save(temporary / "mask.png", format="PNG")
                mask_id = (destination / "mask.png").relative_to(self.registry.storage.root)
                result = result.model_copy(
                    update={
                        "mask_file_id": mask_id.as_posix(),
                        "encoding": "class_png",
                    }
                )
            atomic_json(temporary / "result.json", result.model_dump(mode="json"))
            if destination.exists():
                raise IntegrationError("ARTIFACT_CONFLICT")
            try:
                os.rename(temporary, destination)
            except OSError as exc:
                if destination.exists():
                    raise IntegrationError("ARTIFACT_CONFLICT") from exc
                raise
            return result
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
