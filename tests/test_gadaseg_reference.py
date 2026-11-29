"""与 Ultralytics 官方后处理参照输出对齐的校准测试。

参照 JSON 提供 bbox、score、类别、mask_area_px 与 COCO 未压缩 RLE 掩膜；
这里逐实例还原整图掩膜并计算逐像素 IoU，验证形状而不只是面积。
图片不复制进仓库，由环境变量 `GADASEG_REF_IMAGES` 指向本地目录。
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
MASK_IOU = 0.99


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


def decode_rle(rle: dict[str, Any]) -> np.ndarray:
    """把 COCO 未压缩 RLE 解码为 shape=(h, w) 的布尔掩膜。

    `counts` 为 0/1 交替游程，从 0 游程开始，按列优先（Fortran 顺序）
    展开；游程总长必须等于 h×w，否则视为参照数据损坏。
    """
    height, width = (int(value) for value in rle["size"])
    total = height * width
    flat = np.zeros(total, dtype=bool)
    position = 0
    foreground = False
    for count in rle["counts"]:
        if not isinstance(count, int) or count < 0:
            raise ValueError("RLE counts 必须为非负整数")
        if position + count > total:
            raise ValueError("RLE counts 超出掩膜尺寸")
        if foreground:
            flat[position : position + count] = True
        position += count
        foreground = not foreground
    if position != total:
        raise ValueError("RLE counts 总长与掩膜尺寸不符")
    return flat.reshape((height, width), order="F")


def full_mask(
    mask: np.ndarray, offset: tuple[int, int], width: int, height: int
) -> np.ndarray:
    """把按外接框裁剪的掩膜按原图偏移贴回整图，未覆盖区域为 False。"""
    canvas = np.zeros((height, width), dtype=bool)
    x, y = offset
    canvas[y : y + mask.shape[0], x : x + mask.shape[1]] = mask
    return canvas


def mask_iou(left: np.ndarray, right: np.ndarray) -> float:
    """计算两张整图布尔掩膜的逐像素交并比；两者均为空时记为 1。"""
    union = int(np.count_nonzero(left | right))
    if union == 0:
        return 1.0
    return int(np.count_nonzero(left & right)) / union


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
            "mask": np.asarray(item.mask, dtype=bool),
            "offset": item.offset,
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
    ref_masks = [decode_rle(item["mask_rle"]) for item in entry["instances"]]
    for reference_mask in ref_masks:
        assert reference_mask.shape == (image.height, image.width), (
            f"参照掩膜尺寸与原图不一致：{entry['image']}"
        )
    ours_masks = [
        full_mask(item["mask"], item["offset"], image.width, image.height)
        for item in ours
    ]
    pairs, unmatched_ours, unmatched_refs = _pair(ours, refs)

    rows: list[str] = []
    max_score = max_bbox = max_area = 0.0
    min_mask = 1.0
    for ours_index in unmatched_ours:
        item = ours[ours_index]
        rows.append(
            f"{entry['image']} | 未配对 ours | cls={item['class_id']} "
            f"score={item['score']:.4f} bbox={item['bbox']} area={item['area']} | "
            "mask IoU -"
        )
    for refs_index in unmatched_refs:
        item = refs[refs_index]
        rows.append(
            f"{entry['image']} | 未配对 ref | cls={item['class_id']} "
            f"score={item['score']:.4f} bbox={item['bbox']} area={item['area']} | "
            "mask IoU -"
        )
    for ours_index, refs_index, _ in pairs:
        left = ours[ours_index]
        right = refs[refs_index]
        score_delta = abs(left["score"] - right["score"])
        bbox_delta = max(abs(a - b) for a, b in zip(left["bbox"], right["bbox"]))
        area_delta = abs(left["area"] - right["area"]) / max(right["area"], 1)
        intersection = mask_iou(ours_masks[ours_index], ref_masks[refs_index])
        max_score = max(max_score, score_delta)
        max_bbox = max(max_bbox, bbox_delta)
        max_area = max(max_area, area_delta)
        min_mask = min(min_mask, intersection)
        if (
            score_delta > SCORE_TOLERANCE
            or bbox_delta > BBOX_TOLERANCE
            or area_delta > AREA_TOLERANCE
            or intersection < MASK_IOU
        ):
            rows.append(
                f"{entry['image']} | cls={left['class_id']} | "
                f"score {left['score']:.4f}/{right['score']:.4f} (d={score_delta:.4f}) | "
                f"bbox dmax={bbox_delta:.2f}px | "
                f"area {left['area']}/{right['area']} (rel={area_delta:.2%}) | "
                f"mask IoU {intersection:.6f}"
            )
    if len(ours) != len(refs) and not unmatched_ours and not unmatched_refs:
        rows.append(
            f"{entry['image']} | 实例数 ours={len(ours)} ref={len(refs)} | mask IoU -"
        )
    print(
        f"{entry['image']}: ours={len(ours)} ref={len(refs)} pairs={len(pairs)} "
        f"max_score={max_score:.6f} max_bbox={max_bbox:.3f}px max_area={max_area:.2%} "
        f"min_mask_iou={min_mask:.6f}"
    )
    if rows:
        pytest.fail(
            "参照差异（阈值：score<=0.01, bbox<=2px, area<=3%, mask IoU>=0.99）\n"
            + "\n".join(rows)
        )


def _encode_rle(mask: np.ndarray) -> dict[str, Any]:
    """测试用最小编码器：按列优先生成从 0 游程开始的 counts。"""
    counts: list[int] = []
    foreground = False
    run = 0
    for value in mask.reshape(-1, order="F"):
        bit = bool(value)
        if bit == foreground:
            run += 1
        else:
            counts.append(run)
            foreground = bit
            run = 1
    counts.append(run)
    return {"size": [int(mask.shape[0]), int(mask.shape[1])], "counts": counts}


def test_decode_rle_column_major_pattern() -> None:
    """固定游程按列优先展开，并从 0 游程开始。"""
    expected = np.array(
        [
            [True, False, False, True],
            [False, True, False, True],
            [False, False, True, False],
        ]
    )
    rle = {"size": [3, 4], "counts": [0, 1, 3, 1, 3, 3, 1]}
    assert np.array_equal(decode_rle(rle), expected)


def test_decode_rle_roundtrip() -> None:
    """不规则掩膜编码后应能逐像素还原。"""
    rows, columns = np.indices((7, 5))
    mask = (rows * 3 + columns * 2) % 5 < 2
    assert np.array_equal(decode_rle(_encode_rle(mask)), mask)


def test_decode_rle_rejects_invalid_counts() -> None:
    """游程为负、溢出或总长不符时拒绝解码。"""
    with pytest.raises(ValueError):
        decode_rle({"size": [3, 4], "counts": [0, 1]})
    with pytest.raises(ValueError):
        decode_rle({"size": [3, 4], "counts": [0, 100]})
    with pytest.raises(ValueError):
        decode_rle({"size": [3, 4], "counts": [0, -1, 13]})


def test_reference_mask_rle_matches_area() -> None:
    """解码面积必须与参照 mask_area_px 一致，防止 RLE 解码错位。"""
    for entry in REFERENCE["images"]:
        for item in entry["instances"]:
            decoded = decode_rle(item["mask_rle"])
            assert decoded.shape == tuple(item["mask_rle"]["size"])
            assert int(np.count_nonzero(decoded)) == item["mask_area_px"], entry["image"]


def test_reference_dataset_size() -> None:
    """防止参照数据被替换后仍静默通过。"""
    assert len(REFERENCE["images"]) == 5
    # v3.9 冻结部署 R800-s43 参照：5 张图 64 个实例
    assert sum(len(item["instances"]) for item in REFERENCE["images"]) == 64