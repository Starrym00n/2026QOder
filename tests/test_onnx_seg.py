"""ONNX 实例分割后处理与设备选择的离线测试，不加载真实权重。"""

from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from PIL import Image

from xunzheng_inference.adapters.onnx_seg import (
    LetterboxMeta,
    YoloSegOnnxAdapter,
    _mask_content_bounds,
    _upsample_mask,
    decode_predictions,
    letterbox_image,
    nms_per_class,
    unletterbox_boxes,
    validate_signature,
)
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.gadaseg import CLASSES, build_manifest

CLASS_COUNT = len(CLASSES)


def _row(class_id: int, score: float, box: list[float], coefficient: float = 10.0) -> np.ndarray:
    """构造一行 YOLO11-seg 输出：框、单类分数与首个掩膜系数。"""
    row = np.zeros(4 + CLASS_COUNT + 32, dtype=np.float32)
    row[:4] = box
    row[4 + class_id] = score
    row[4 + CLASS_COUNT] = coefficient
    return row


def _outputs(rows: list[np.ndarray], size: int = 800) -> tuple[np.ndarray, np.ndarray]:
    """把候选行堆叠为双输出，并让首个原型通道恒为正。"""
    output0 = np.stack(rows, axis=1)[None]
    output1 = np.zeros((1, 32, size // 4, size // 4), dtype=np.float32)
    output1[0, 0] = 1.0
    return output0, output1


def test_letterbox_keeps_aspect_and_centers_padding():
    image = Image.new("RGB", (1600, 800), "white")
    letterboxed = letterbox_image(image, 800, 114)
    assert letterboxed.tensor.shape == (1, 3, 800, 800)
    assert letterboxed.meta.ratio == pytest.approx(0.5)
    assert letterboxed.meta.pad_left == 0
    assert letterboxed.meta.pad_top == 200
    assert letterboxed.tensor[0, 0, 0, 0] == pytest.approx(114 / 255)


def test_unletterbox_restores_original_coordinates():
    meta = LetterboxMeta(ratio=0.5, pad_left=0, pad_top=200, size=800)
    boxes = np.array([[0.0, 200.0, 800.0, 600.0]], dtype=np.float32)
    restored = unletterbox_boxes(boxes, meta, 1600, 800)
    assert restored[0].tolist() == pytest.approx([0.0, 0.0, 1600.0, 800.0])


def test_nms_is_class_aware_and_thresholded():
    boxes = np.array(
        [[0, 0, 10, 10], [1, 1, 11, 11], [50, 50, 60, 60]], dtype=np.float32
    )
    scores = np.array([0.9, 0.8, 0.7], dtype=np.float32)
    classes = np.array([0, 0, 1])
    # 前两框 IoU 约 0.68，阈值 0.6 时合并；第三框类别不同，始终保留。
    assert nms_per_class(boxes, scores, classes, 0.6) == [0, 2]


def test_decode_returns_cropped_lossless_mask_in_original_coordinates():
    rows = [
        _row(0, 0.9, [400, 400, 200, 200]),
        _row(0, 0.8, [400, 400, 200, 200]),
        _row(1, 0.7, [410, 410, 200, 200]),
    ]
    output0, output1 = _outputs(rows)
    meta = LetterboxMeta(ratio=1.0, pad_left=0, pad_top=0, size=800)
    instances = decode_predictions(
        output0, output1, meta, (800, 800), CLASS_COUNT, 0.25, 0.7, 300
    )
    assert [item.detection.class_id for item in instances] == [0, 1]
    first = instances[0]
    assert first.detection.bbox == pytest.approx((300.0, 300.0, 500.0, 500.0))
    assert first.offset == (300, 300)
    assert first.mask.size == (200, 200)
    assert first.mask.mode == "1"
    assert first.mask.getpixel((0, 0)) == 255


def test_decode_reverses_letterbox_for_box_and_mask():
    rows = [_row(0, 0.9, [400, 400, 400, 200])]
    output0, output1 = _outputs(rows)
    meta = LetterboxMeta(ratio=0.5, pad_left=0, pad_top=200, size=800)
    instances = decode_predictions(
        output0, output1, meta, (1600, 800), CLASS_COUNT, 0.25, 0.7, 300
    )
    assert len(instances) == 1
    assert instances[0].detection.bbox == pytest.approx((400.0, 200.0, 1200.0, 600.0))
    assert instances[0].offset == (400, 200)
    assert instances[0].mask.size == (800, 400)


def test_decode_filters_by_confidence_and_caps_detections():
    rows = [_row(index % CLASS_COUNT, 0.3 + index * 0.01, [50 + index, 50, 20, 20])
            for index in range(5)]
    output0, output1 = _outputs(rows)
    meta = LetterboxMeta(ratio=1.0, pad_left=0, pad_top=0, size=800)
    high = decode_predictions(output0, output1, meta, (800, 800), CLASS_COUNT, 0.25, 0.7, 2)
    assert len(high) == 2
    low = decode_predictions(output0, output1, meta, (800, 800), CLASS_COUNT, 0.99, 0.7, 300)
    assert low == []


def test_region_upsample_matches_full_resize_on_linear_logits():
    """线性 logits 下 ROI 与整图结果只允许固定点插值的边界级差异。"""
    size = 6000
    yy, xx = np.mgrid[0:200, 0:200]
    logits = (xx + yy - 150).astype(np.float32)
    bounds = _mask_content_bounds(200, 200, size, size)
    content = logits[bounds[0] : bounds[1], bounds[2] : bounds[3]]
    full = cv2.resize(content, (size, size), interpolation=cv2.INTER_LINEAR) > 0
    box = (500, 600, 2500, 2200)
    region = _upsample_mask(logits, bounds, (size, size), box)
    reference = full[box[1] : box[3], box[0] : box[2]]
    intersection = np.count_nonzero(reference & region)
    union = np.count_nonzero(reference | region)
    assert intersection / union >= 0.998
    assert abs(int(region.sum()) - int(reference.sum())) / max(int(reference.sum()), 1) <= 0.002


def test_region_upsample_keeps_area_and_shape_on_large_noise():
    """6000×6000 噪声下 ROI 与整图结果仅有边界级差异。"""
    size = 6000
    rng = np.random.default_rng(7)
    logits = rng.normal(0, 1, (200, 200)).astype(np.float32)
    bounds = _mask_content_bounds(200, 200, size, size)
    content = logits[bounds[0] : bounds[1], bounds[2] : bounds[3]]
    full = cv2.resize(content, (size, size), interpolation=cv2.INTER_LINEAR) > 0
    box = (300, 400, 3300, 2900)
    region = _upsample_mask(logits, bounds, (size, size), box)
    reference = full[box[1] : box[3], box[0] : box[2]]
    intersection = np.count_nonzero(reference & region)
    union = np.count_nonzero(reference | region)
    assert union > 0
    assert intersection / union >= 0.98
    assert abs(int(region.sum()) - int(reference.sum())) / max(int(reference.sum()), 1) <= 0.001


def test_signature_mismatch_is_rejected():
    source = [SimpleNamespace(shape=[1, 3, 800, 800], type="tensor(float)")]
    outputs = [
        SimpleNamespace(shape=[1, 46, 13125], type="tensor(float)"),
        SimpleNamespace(shape=[1, 32, 200, 200], type="tensor(float)"),
    ]
    validate_signature(source, outputs, CLASS_COUNT, 800)
    with pytest.raises(IntegrationError, match="MODEL_SHAPE_INVALID"):
        validate_signature(source, outputs, CLASS_COUNT, 640)
    with pytest.raises(IntegrationError, match="MODEL_SHAPE_INVALID"):
        validate_signature(source, outputs[:1], CLASS_COUNT, 800)


def test_adapter_rejects_invalid_device_before_loading_weights():
    adapter = YoloSegOnnxAdapter()
    with pytest.raises(IntegrationError, match="DEVICE_INVALID"):
        adapter.load(build_manifest("weights"), Path("missing.onnx"), "tpu")


def test_adapter_rejects_cuda_when_provider_is_absent():
    ort = pytest.importorskip("onnxruntime")
    if "CUDAExecutionProvider" in ort.get_available_providers():
        pytest.skip("CUDA provider available; unavailable path not exercised")
    adapter = YoloSegOnnxAdapter()
    with pytest.raises(IntegrationError, match="DEVICE_UNAVAILABLE"):
        adapter.load(build_manifest("weights"), Path("missing.onnx"), "cuda:0")