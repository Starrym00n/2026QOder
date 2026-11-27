"""YOLO11-seg ONNX 适配器：letterbox 预处理、逐类 NMS 与掩膜还原。

模型契约（gadaseg-t10-r800）：输入 1×3×800×800 RGB（/255），输出
`output0` 为 [1, 4+类别数+32, N]，`output1` 为 [1, 32, 200, 200] 原型掩膜。
本模块不做 EXIF 转正，调用方必须传入标准方向的原图。
"""

import importlib
import re
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

from PIL import Image

from ..contracts import Detection, Manifest
from ..errors import IntegrationError
from .base import MaskInstance, Prediction

_DEVICE_PATTERN = re.compile(r"cuda(?::([0-9]+))?")


def require_onnxruntime() -> Any:
    """延迟导入 onnxruntime，保持基础包不依赖推理运行时。"""
    try:
        return importlib.import_module("onnxruntime")
    except ImportError as exc:
        raise IntegrationError("ONNXRUNTIME_NOT_INSTALLED") from exc


def require_numpy() -> Any:
    """延迟导入 numpy，错误码与 onnxruntime 缺失区分开。"""
    try:
        return importlib.import_module("numpy")
    except ImportError as exc:
        raise IntegrationError("NUMPY_NOT_INSTALLED") from exc


def require_opencv() -> Any:
    """延迟导入 OpenCV；letterbox 与掩膜上采样必须与 Ultralytics 一致。"""
    try:
        return importlib.import_module("cv2")
    except ImportError as exc:
        raise IntegrationError("OPENCV_NOT_INSTALLED") from exc


@dataclass(frozen=True)
class LetterboxMeta:
    """记录 letterbox 的缩放比例与左上填充，用于坐标反算。"""

    ratio: float
    pad_left: int
    pad_top: int
    size: int


@dataclass(frozen=True)
class Letterboxed:
    """预处理后的张量与对应的几何参数。"""

    tensor: Any
    meta: LetterboxMeta


def letterbox_image(image: Image.Image, size: int, pad: int) -> Letterboxed:
    """按 Ultralytics LetterBox 语义缩放填充，返回 NCHW FP32 张量。"""
    np = require_numpy()
    cv2 = require_opencv()
    if image.width <= 0 or image.height <= 0 or size <= 0 or not 0 <= pad <= 255:
        raise IntegrationError("IMAGE_INVALID")
    source = np.asarray(image.convert("RGB"))
    ratio = min(size / source.shape[1], size / source.shape[0])
    new_width = max(1, int(round(source.shape[1] * ratio)))
    new_height = max(1, int(round(source.shape[0] * ratio)))
    pad_left = int(round((size - new_width) / 2 - 0.1))
    pad_top = int(round((size - new_height) / 2 - 0.1))
    canvas = np.full((size, size, 3), pad, dtype=np.uint8)
    canvas[pad_top : pad_top + new_height, pad_left : pad_left + new_width] = cv2.resize(
        source, (new_width, new_height), interpolation=cv2.INTER_LINEAR
    )
    array = canvas.astype(np.float32) / 255.0
    tensor = np.ascontiguousarray(array.transpose(2, 0, 1)[None])
    return Letterboxed(
        tensor=tensor,
        meta=LetterboxMeta(ratio=ratio, pad_left=pad_left, pad_top=pad_top, size=size),
    )


def unletterbox_boxes(
    boxes: Any, meta: LetterboxMeta, width: int, height: int
) -> Any:
    """把 800 空间的外接框还原到原图坐标，并裁剪到图像范围内。"""
    np = require_numpy()
    restored = np.empty_like(boxes, dtype=np.float32)
    restored[:, 0] = (boxes[:, 0] - meta.pad_left) / meta.ratio
    restored[:, 1] = (boxes[:, 1] - meta.pad_top) / meta.ratio
    restored[:, 2] = (boxes[:, 2] - meta.pad_left) / meta.ratio
    restored[:, 3] = (boxes[:, 3] - meta.pad_top) / meta.ratio
    restored[:, [0, 2]] = np.clip(restored[:, [0, 2]], 0, width)
    restored[:, [1, 3]] = np.clip(restored[:, [1, 3]], 0, height)
    return restored


def nms_per_class(
    boxes: Any, scores: Any, class_ids: Any, iou_threshold: float
) -> list[int]:
    """按类别执行贪心 NMS，返回保留候选在原数组中的下标。"""
    np = require_numpy()
    keep: list[int] = []
    for class_id in np.unique(class_ids):
        candidates = np.where(class_ids == class_id)[0]
        candidates = candidates[np.argsort(-scores[candidates])]
        while candidates.size:
            current = int(candidates[0])
            keep.append(current)
            if candidates.size == 1:
                break
            rest = candidates[1:]
            keep_mask = _iou(boxes[current], boxes[rest]) <= iou_threshold
            candidates = rest[keep_mask]
    return keep


def _iou(box: Any, boxes: Any) -> Any:
    """计算单个框与一组框的交并比。"""
    np = require_numpy()
    x1 = np.maximum(box[0], boxes[:, 0])
    y1 = np.maximum(box[1], boxes[:, 1])
    x2 = np.minimum(box[2], boxes[:, 2])
    y2 = np.minimum(box[3], boxes[:, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area = max(0.0, float(box[2] - box[0])) * max(0.0, float(box[3] - box[1]))
    others = np.clip(boxes[:, 2] - boxes[:, 0], 0, None) * np.clip(
        boxes[:, 3] - boxes[:, 1], 0, None
    )
    union = area + others - inter
    return np.divide(inter, union, out=np.zeros_like(inter), where=union > 0)


def validate_signature(inputs: Any, outputs: Any, class_count: int, size: int) -> None:
    """加载后固定输入输出签名，避免运行期才发现模型不匹配。"""
    if len(inputs) != 1 or len(outputs) != 2:
        raise IntegrationError("MODEL_SHAPE_INVALID")
    source = inputs[0]
    if list(source.shape) != [1, 3, size, size] or source.type != "tensor(float)":
        raise IntegrationError("MODEL_SHAPE_INVALID")
    boxes, prototypes = outputs
    expected_channels = 4 + class_count + 32
    if list(boxes.shape)[:2] != [1, expected_channels] or len(boxes.shape) != 3:
        raise IntegrationError("MODEL_SHAPE_INVALID")
    grid = size // 4
    if list(prototypes.shape) != [1, 32, grid, grid]:
        raise IntegrationError("MODEL_SHAPE_INVALID")


def decode_predictions(
    output0: Any,
    output1: Any,
    meta: LetterboxMeta,
    image_size: tuple[int, int],
    class_count: int,
    conf: float,
    iou: float,
    max_det: int,
) -> list[MaskInstance]:
    """解码 YOLO11-seg 双输出，返回原图坐标下的实例与裁剪掩膜。"""
    np = require_numpy()
    width, height = image_size
    if not (0 < conf <= 1 and 0 < iou < 1 and max_det >= 1):
        raise IntegrationError("INFERENCE_PARAMETER_INVALID")
    expected_channels = 4 + class_count + 32
    if (
        output0.ndim != 3
        or output0.shape[0] != 1
        or output0.shape[1] != expected_channels
        or output1.ndim != 4
        or output1.shape[0] != 1
        or output1.shape[1] != 32
    ):
        raise IntegrationError("MODEL_SHAPE_INVALID")

    rows = output0[0].T
    class_scores = rows[:, 4 : 4 + class_count]
    scores = class_scores.max(axis=1)
    class_ids = class_scores.argmax(axis=1)
    candidates = np.where(np.isfinite(scores) & (scores >= conf))[0]
    if candidates.size == 0:
        return []

    boxes = _xywh_to_xyxy(rows[candidates, :4])
    boxes[:, [0, 2]] = np.clip(boxes[:, [0, 2]], 0, meta.size)
    boxes[:, [1, 3]] = np.clip(boxes[:, [1, 3]], 0, meta.size)
    widths = boxes[:, 2] - boxes[:, 0]
    heights = boxes[:, 3] - boxes[:, 1]
    valid = (widths > 0) & (heights > 0)
    candidates = candidates[valid]
    boxes = boxes[valid]
    scores = scores[candidates]
    class_ids = class_ids[candidates]
    if candidates.size == 0:
        return []

    keep = nms_per_class(boxes, scores, class_ids, iou)
    keep = sorted(keep, key=lambda index: float(scores[index]), reverse=True)[:max_det]
    boxes = boxes[keep]
    scores = scores[keep]
    class_ids = class_ids[keep]
    coefficients = rows[candidates[keep], 4 + class_count :]
    restored = unletterbox_boxes(boxes, meta, width, height)

    prototypes = output1[0].reshape(32, -1)
    logits = coefficients @ prototypes
    masks = logits.reshape(-1, output1.shape[2], output1.shape[3])
    bounds = _mask_content_bounds(output1.shape[2], output1.shape[3], width, height)
    instances: list[MaskInstance] = []
    for index in range(len(keep)):
        x1 = max(0, int(np.ceil(restored[index, 0])))
        y1 = max(0, int(np.ceil(restored[index, 1])))
        x2 = min(width, int(np.ceil(restored[index, 2])))
        y2 = min(height, int(np.ceil(restored[index, 3])))
        if x2 <= x1 or y2 <= y1:
            continue
        binary = _upsample_mask(
            masks[index], bounds, (width, height), (x1, y1, x2, y2)
        )
        if not binary.any():
            continue
        mask_image = Image.fromarray((binary.astype(np.uint8) * 255)).convert(
            "1", dither=Image.Dither.NONE
        )
        instances.append(
            MaskInstance(
                detection=Detection(
                    class_id=int(class_ids[index]),
                    score=min(max(float(scores[index]), 0.0), 1.0),
                    bbox=(
                        float(restored[index, 0]),
                        float(restored[index, 1]),
                        float(restored[index, 2]),
                        float(restored[index, 3]),
                    ),
                ),
                mask=mask_image,
                offset=(x1, y1),
            )
        )
    return instances


def _mask_content_bounds(
    proto_height: int, proto_width: int, width: int, height: int
) -> tuple[int, int, int, int]:
    """按 Ultralytics `scale_masks` 语义去掉 letterbox 填充，返回内容区域。"""
    gain = min(proto_height / height, proto_width / width)
    pad_width = proto_width - round(width * gain)
    pad_height = proto_height - round(height * gain)
    top = round(pad_height / 2 - 0.1)
    left = round(pad_width / 2 - 0.1)
    bottom = proto_height - round(pad_height / 2 + 0.1)
    right = proto_width - round(pad_width / 2 + 0.1)
    return top, bottom, left, right


def _upsample_mask(
    logits: Any,
    bounds: tuple[int, int, int, int],
    image_size: tuple[int, int],
    box: tuple[int, int, int, int],
) -> Any:
    """只在外接框内按全局双线性网格还原掩膜。

    目标框对应原图上采样后的子网格；用仿射变换只采样该区域，
    与“整图 resize 后裁框”共用同一坐标映射，但输出缓冲按框大小分配。
    阈值仍是 logits > 0（等价 sigmoid > 0.5）。
    """
    cv2 = require_opencv()
    np = require_numpy()
    top, bottom, left, right = bounds
    content = logits[top:bottom, left:right]
    width, height = image_size
    x1, y1, x2, y2 = box
    box_width, box_height = x2 - x1, y2 - y1
    if content.size == 0 or box_width <= 0 or box_height <= 0:
        raise IntegrationError("IMAGE_INVALID")
    scale_x = content.shape[1] / width
    scale_y = content.shape[0] / height
    matrix = np.array(
        [
            [scale_x, 0, (x1 + 0.5) * scale_x - 0.5],
            [0, scale_y, (y1 + 0.5) * scale_y - 0.5],
        ],
        dtype=np.float32,
    )
    resized = cv2.warpAffine(
        content,
        matrix,
        (box_width, box_height),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return resized > 0


def _xywh_to_xyxy(boxes: Any) -> Any:
    """把中心点宽高框转换为左上右下框。"""
    np = require_numpy()
    converted = np.empty_like(boxes, dtype=np.float32)
    converted[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
    converted[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
    converted[:, 2] = boxes[:, 0] + boxes[:, 2] / 2
    converted[:, 3] = boxes[:, 1] + boxes[:, 3] / 2
    return converted


class YoloSegOnnxAdapter:
    """加载固定签名的 YOLO11-seg ONNX 会话并解释双输出。"""

    def __init__(self) -> None:
        """会话在 `load` 后持有；构造本身不触碰模型文件。"""
        self.session: Any = None
        self.manifest: Manifest | None = None
        self.input_name = ""
        self.size = 0
        self.pad = 0
        self.device = "cpu"
        self.conf = 0.25
        self.iou = 0.7
        self.max_det = 300

    def load(self, manifest: Manifest, weights: Path, device: str) -> None:
        """校验设备与模型签名后建立会话；失败不保留半成品。"""
        if manifest.task_type != "instance_segmentation":
            raise IntegrationError("MODEL_TASK_MISMATCH")
        ort = require_onnxruntime()
        providers = self._providers(ort, device)
        size = int(manifest.preprocessing.get("size", 0))
        pad = int(manifest.preprocessing.get("pad", 0))
        if size <= 0 or size % 32 != 0 or not 0 <= pad <= 255:
            raise IntegrationError("MODEL_SHAPE_INVALID")
        try:
            session = ort.InferenceSession(
                str(weights), providers=providers, sess_options=ort.SessionOptions()
            )
        except Exception as exc:
            raise IntegrationError("MODEL_LOAD_FAILED") from exc
        validate_signature(session.get_inputs(), session.get_outputs(), len(manifest.classes), size)
        self.session = session
        self.input_name = session.get_inputs()[0].name
        self.manifest = manifest.model_copy(deep=True)
        self.size = size
        self.pad = pad
        self.device = device
        self.conf = float(manifest.output_config.get("conf", 0.25))
        self.iou = float(manifest.output_config.get("iou", 0.7))
        self.max_det = int(manifest.output_config.get("max_det", 300))

    def predict(self, image: Image.Image) -> Prediction:
        """使用清单登记的默认阈值执行推理。"""
        return self.predict_instances(image, self.conf, self.iou, self.max_det)

    def predict_instances(
        self, image: Image.Image, conf: float, iou: float, max_det: int
    ) -> Prediction:
        """执行预处理、前向与后处理，并记录各阶段耗时。"""
        if self.session is None or self.manifest is None:
            raise IntegrationError("MODEL_NOT_READY")
        if image.width <= 0 or image.height <= 0:
            raise IntegrationError("IMAGE_INVALID")
        timings: dict[str, float] = {}
        started = perf_counter()
        letterboxed = letterbox_image(image, self.size, self.pad)
        timings["preprocess"] = (perf_counter() - started) * 1000
        started = perf_counter()
        try:
            output0, output1 = self.session.run(None, {self.input_name: letterboxed.tensor})
        except Exception as exc:
            raise IntegrationError("INFERENCE_FAILED") from exc
        timings["forward"] = (perf_counter() - started) * 1000
        started = perf_counter()
        instances = decode_predictions(
            output0,
            output1,
            letterboxed.meta,
            (image.width, image.height),
            len(self.manifest.classes),
            conf,
            iou,
            max_det,
        )
        timings["postprocess"] = (perf_counter() - started) * 1000
        return Prediction(instances=instances, timings_ms=timings)

    def close(self) -> None:
        """释放会话引用，等待运行时回收原生内存。"""
        self.session = None
        self.manifest = None
        self.input_name = ""

    @staticmethod
    def _providers(ort: Any, device: str) -> list[Any]:
        """显式选择执行提供程序，CUDA 不可用时报错而不回退 CPU。"""
        if device == "cpu":
            return ["CPUExecutionProvider"]
        match = _DEVICE_PATTERN.fullmatch(device)
        if match is None:
            raise IntegrationError("DEVICE_INVALID")
        index = int(match.group(1) or 0)
        if "CUDAExecutionProvider" not in ort.get_available_providers():
            raise IntegrationError("DEVICE_UNAVAILABLE")
        return [("CUDAExecutionProvider", {"device_id": index})]