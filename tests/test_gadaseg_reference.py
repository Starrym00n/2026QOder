"""与 Ultralytics 官方后处理参照输出对齐的校准测试。

参照 JSON 只提供 bbox、score、类别与 mask_area_px，没有掩膜像素，
因此这里只能验证掩膜面积，不能验证掩膜形状。图片不复制进仓库，
由环境变量 `GADASEG_REF_IMAGES` 指向本地目录。
"""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image, ImageOps

from xunzheng_inference.adapters.onnx_seg import YoloSegOnnxAdapter
from xunzheng_inference.gadaseg import (
    DEFAULT_CONF,
    MAX_DET,
    NMS_IOU,
    build_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_PATH = ROOT / "tests/reference/gadaseg_t10_r800_ultralytics.json"
MODEL_PATH = ROOT / "models/gadaseg-t10-r800.onnx"
REFERENCE: dict[str, Any] = json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))

SCORE_TOLERANCE = 0.01
BBOX_TOLERANCE = 2.0
AREA_TOLERANCE = 0.03
PAIR_IOU = 0.5


def sha256(path: Path) -> str:
    """流式计算文件摘要，不把图片整体读入内存。"""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def box_iou(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    """计算两个 xyxy 框的交并比。"""
    x1 = max(left[0], right[0])
    y1 = max(left[1], right[1])
    x2 = min(left[2], right[2])
    y2 = min(left[3], right[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = (
        max(0.0, left[2] - left[0]) * max(0.0, left[3] - left[1])
        + max(0.0, right[2] - right[0]) * max(0.0, right[3] - right[1])
        - intersection
    )
    return intersection / union if union > 0 else 0.0


@pytest.fixture(scope="module")
def adapter() -> Any:
    """只在显式提供图片目录且模型存在时加载真实权重。"""
    directory = os.environ.get("GADASEG_REF_IMAGES")
    if not directory:
        pytest.skip("未设置 GADASEG_REF_IMAGES，跳过真实权重参照对比")
    if not MODEL_PATH.is_file():
        pytest.skip(f"模型文件不存在：{MODEL_PATH}")
    assert sha256(MODEL_PATH) == REFERENCE["model_sha256"], "模型 SHA-256 与参照不一致"
    instance = YoloSegOnnxAdapter()
    instance.load(build_manifest("reference-check"), MODEL_PATH, "cpu")
    yield instance
    instance.close()


@pytest.fixture(scope="module")
def images_dir(adapter: Any) -> Path:
    """返回已通过跳过条件检查的参照图片目录。"""
    return Path(os.environ["GADASEG_REF_IMAGES"])


def _pair(ours: list[dict[str, Any]], refs: list[dict[str, Any]]) -> tuple[
    list[tuple[int, int, float]], list[int], list[int]
]:
    """同类别内按框 IoU 从高到低贪心配对，阈值 0.5。"""
    used: set[int] = set()
    pairs: list[tuple[int, int, float]] = []
    for ours_index in sorted(range(len(ours)), key=lambda item: -ours[item]["score"]):
        best = (0.0, None)
        for refs_index, reference in enumerate(refs):
            if refs_index in used or reference["class_id"] != ours[ours_index]["class_id"]:
                continue
            value = box_iou(ours[ours_index]["bbox"], reference["bbox"])
            if value >= PAIR_IOU and value > best[0]:
                best = (value, refs_index)
        if best[1] is not None:
            used.add(best[1])
            pairs.append((ours_index, best[1], best[0]))
    unmatched_ours = [
        index for index in range(len(ours)) if index not in {item[0] for item in pairs}
    ]
    unmatched_refs = [index for index in range(len(refs)) if index not in used]
    return pairs, unmatched_ours, unmatched_refs


@pytest.mark.parametrize(
    "entry", REFERENCE["images"], ids=[item["image"][:24] for item in REFERENCE["images"]]
)
def test_matches_ultralytics_reference(
    adapter: Any, images_dir: Path, entry: dict[str, Any]
) -> None:
    """逐图比较实例数、类别、分数、框与掩膜面积。"""
    path = images_dir / entry["image"]
    assert path.is_file(), f"参照图片缺失：{path}"
    assert sha256(path) == entry["image_sha256"], f"图片 SHA-256 不一致：{path}"
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")

    prediction = adapter.predict_instances(image, DEFAULT_CONF, NMS_IOU, MAX_DET)
    ours = [
        {
            "class_id": item.detection.class_id,
            "score": float(item.detection.score),
            "bbox": tuple(float(value) for value in item.detection.bbox),
            "area": int(np.count_nonzero(np.asarray(item.mask))),
        }
        for item in prediction.instances
    ]
    refs = [
        {
            "class_id": item["class_id"],
            "score": float(item["score"]),
            "bbox": tuple(float(value) for value in item["bbox_xyxy"]),
            "area": int(item["mask_area_px"]),
        }
        for item in entry["instances"]
    ]
    pairs, unmatched_ours, unmatched_refs = _pair(ours, refs)

    rows: list[str] = []
    max_score = max_bbox = max_area = 0.0
    for ours_index in unmatched_ours:
        item = ours[ours_index]
        rows.append(
            f"{entry['image']} | 未配对 ours | cls={item['class_id']} "
            f"score={item['score']:.4f} bbox={item['bbox']} area={item['area']}"
        )
    for refs_index in unmatched_refs:
        item = refs[refs_index]
        rows.append(
            f"{entry['image']} | 未配对 ref | cls={item['class_id']} "
            f"score={item['score']:.4f} bbox={item['bbox']} area={item['area']}"
        )
    for ours_index, refs_index, _ in pairs:
        left = ours[ours_index]
        right = refs[refs_index]
        score_delta = abs(left["score"] - right["score"])
        bbox_delta = max(abs(a - b) for a, b in zip(left["bbox"], right["bbox"]))
        area_delta = abs(left["area"] - right["area"]) / max(right["area"], 1)
        max_score = max(max_score, score_delta)
        max_bbox = max(max_bbox, bbox_delta)
        max_area = max(max_area, area_delta)
        if (
            score_delta > SCORE_TOLERANCE
            or bbox_delta > BBOX_TOLERANCE
            or area_delta > AREA_TOLERANCE
        ):
            rows.append(
                f"{entry['image']} | cls={left['class_id']} | "
                f"score {left['score']:.4f}/{right['score']:.4f} (d={score_delta:.4f}) | "
                f"bbox dmax={bbox_delta:.2f}px | "
                f"area {left['area']}/{right['area']} (rel={area_delta:.2%})"
            )
    if len(ours) != len(refs) and not unmatched_ours and not unmatched_refs:
        rows.append(f"{entry['image']} | 实例数 ours={len(ours)} ref={len(refs)}")
    print(
        f"{entry['image']}: ours={len(ours)} ref={len(refs)} pairs={len(pairs)} "
        f"max_score={max_score:.6f} max_bbox={max_bbox:.3f}px max_area={max_area:.2%}"
    )
    if rows:
        pytest.fail(
            "参照差异（阈值：score<=0.01, bbox<=2px, area<=3%）\n" + "\n".join(rows)
        )


def test_reference_dataset_size() -> None:
    """防止参照数据被替换后仍静默通过。"""
    assert len(REFERENCE["images"]) == 5
    # v3.9 冻结部署 R800-s43 参照：5 张图 64 个实例
    assert sum(len(item["instances"]) for item in REFERENCE["images"]) == 64