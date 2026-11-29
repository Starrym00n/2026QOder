"""GadaSeg-R@800 的可信注册信息，请求只能引用受控标识。"""

import importlib.metadata

from .contracts import Manifest

MODEL_ID = "gadaseg-t10-r800"
MODEL_VERSION = "t10-r800-s43"
ADAPTER_ID = "yolo11-seg-onnx"
CLASS_MAP_VERSION = "t10-10class-v1"
# v3.9 冻结部署模型 R800-s43 的 ONNX 摘要
WEIGHTS_SHA256 = "4f42dd591377217801631fd0e4b46d3258c961c07cf294c21edb183337d49722"

CLASSES: dict[int, str] = {
    0: "crack",
    1: "exposed bar",
    2: "fall-block",
    3: "mark",
    4: "pipe",
    5: "repair",
    6: "seam",
    7: "stains",
    8: "steel-joint",
    9: "water stain",
}

INPUT_SIZE = 800
PAD_VALUE = 114
DEFAULT_CONF = 0.25
# 评测口径仅用于离线评价；0.001 会产生大量低分候选，不对外开放。
EVAL_CONF = 0.001
# 展示/接口允许的最低置信度：低于 0.05 的结果噪声显著、展示价值低，
# 并会让候选框与 NMS 时间急剧增加。
MIN_DISPLAY_CONF = 0.05
NMS_IOU = 0.7
MAX_DET = 300
# 单图像素上限：40MP（如 8000×5000）覆盖常见桥检相机照片，
# 同时限制解码与单实例掩膜的内存占用。
MAX_IMAGE_PIXELS = 40_000_000


def build_manifest(weights_file_id: str) -> Manifest:
    """构造不可变清单；权重摘要固定，加载时由注册表重新核对。"""
    return Manifest(
        model_id=MODEL_ID,
        model_version=MODEL_VERSION,
        adapter_id=ADAPTER_ID,
        task_type="instance_segmentation",
        weights_file_id=weights_file_id,
        weights_hash=WEIGHTS_SHA256,
        class_map_version=CLASS_MAP_VERSION,
        classes=CLASSES,
        background_id=None,
        ignore_id=None,
        transform_version="letterbox-800-v1",
        preprocessing={"mode": "letterbox", "size": INPUT_SIZE, "pad": PAD_VALUE},
        output_config={"conf": DEFAULT_CONF, "iou": NMS_IOU, "max_det": MAX_DET},
        code_revision="gadaseg-t10-r800-s43-onnx-v1",
        dependencies={
            "onnxruntime": _onnxruntime_version(),
            "ultralytics": "8.4.115",
        },
    )


def _onnxruntime_version() -> str:
    """读取已安装运行时版本，未安装时保留可诊断的字符串。"""
    try:
        return importlib.metadata.version("onnxruntime")
    except importlib.metadata.PackageNotFoundError:
        return "not-installed"