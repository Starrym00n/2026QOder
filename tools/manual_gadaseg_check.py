"""手动核对脚本：用真实 ONNX 对样图推理并输出叠加图，不进入 CI。

用法（在仓库根目录）：
    python tools/manual_gadaseg_check.py var/sample-1.png var/sample-2.png var/sample-3.png

脚本会先核对权重 SHA-256，再逐张输出 `<名称>-overlay.png` 与 `<名称>.json`。
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: E402

from xunzheng_inference.adapters.onnx_seg import YoloSegOnnxAdapter  # noqa: E402
from xunzheng_inference.gadaseg import (  # noqa: E402
    CLASSES,
    MAX_DET,
    NMS_IOU,
    WEIGHTS_SHA256,
    build_manifest,
)

COLORS = {
    0: (217, 72, 30),
    1: (180, 83, 9),
    2: (124, 58, 237),
    3: (14, 116, 144),
    4: (31, 122, 92),
    5: (161, 98, 7),
    6: (190, 18, 60),
    7: (75, 85, 99),
    8: (29, 78, 216),
    9: (8, 145, 178),
}


def sha256(path: Path) -> str:
    """流式计算权重摘要，避免整文件读入内存。"""
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def label_font(size: int) -> ImageFont.ImageFont:
    """优先使用带字号的默认字体，旧版 Pillow 回退到内置位图字体。"""
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def render(image: Image.Image, prediction) -> Image.Image:
    """把掩膜与框绘制到原图副本，掩膜半透明、框与标签不透明。"""
    base = ImageOps.exif_transpose(image).convert("RGBA")
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    for item in prediction.instances:
        color = COLORS.get(item.detection.class_id, (138, 140, 146))
        tinted = Image.new("RGBA", item.mask.size, (*color, 88))
        layer.paste(tinted, item.offset, item.mask)
    composed = Image.alpha_composite(base, layer)
    draw = ImageDraw.Draw(composed)
    font = label_font(max(14, round(base.width / 60)))
    for item in prediction.instances:
        color = COLORS.get(item.detection.class_id, (138, 140, 146))
        x1, y1, x2, y2 = item.detection.bbox
        draw.rectangle((x1, y1, x2, y2), outline=(*color, 255), width=3)
        name = CLASSES.get(item.detection.class_id, str(item.detection.class_id))
        label = f"{name} {item.detection.score:.3f}"
        text_box = draw.textbbox((0, 0), label, font=font)
        width = text_box[2] - text_box[0] + 8
        height = text_box[3] - text_box[1] + 6
        left = min(max(0.0, x1), max(0.0, base.width - width))
        top = min(max(0.0, y1 - height), max(0.0, base.height - height))
        draw.rectangle((left, top, left + width, top + height), fill=(*color, 235))
        draw.text((left + 4, top + 2), label, fill=(249, 248, 244, 255), font=font)
    return composed.convert("RGB")


def main() -> int:
    """校验权重后逐图推理，写出叠加图与不含掩膜字节的摘要。"""
    parser = argparse.ArgumentParser(description="GadaSeg-R@800 真实模型手动核对")
    parser.add_argument("images", nargs="+", type=Path, help="样图路径（建议 3 张）")
    parser.add_argument("--model", type=Path, default=ROOT / "models/gadaseg-t10-r800.onnx")
    parser.add_argument("--out", type=Path, default=ROOT / "var/manual-check")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()

    if not args.model.is_file():
        print(f"模型不存在：{args.model}", file=sys.stderr)
        return 2
    actual = sha256(args.model)
    if actual != WEIGHTS_SHA256:
        print(f"SHA-256 不匹配：{actual}", file=sys.stderr)
        return 2
    if not 0.001 <= args.conf <= 1.0:
        print("conf 必须在 0.001–1.0 之间", file=sys.stderr)
        return 2

    adapter = YoloSegOnnxAdapter()
    adapter.load(build_manifest("manual-check"), args.model, args.device)
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        for path in args.images:
            with Image.open(path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
            prediction = adapter.predict_instances(image, args.conf, NMS_IOU, MAX_DET)
            target = args.out / f"{path.stem}-overlay.png"
            render(image, prediction).save(target, format="PNG")
            summary = {
                "image": path.name,
                "width": image.width,
                "height": image.height,
                "conf": args.conf,
                "iou": NMS_IOU,
                "max_det": MAX_DET,
                "timings_ms": prediction.timings_ms,
                "instances": [
                    {
                        "class_id": item.detection.class_id,
                        "class_name": CLASSES.get(item.detection.class_id, "unknown"),
                        "score": round(item.detection.score, 6),
                        "bbox": [round(value, 3) for value in item.detection.bbox],
                        "mask_offset": list(item.offset),
                        "mask_size": list(item.mask.size),
                    }
                    for item in prediction.instances
                ],
            }
            (args.out / f"{path.stem}.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(f"{path.name}: {len(prediction.instances)} 个实例 -> {target}")
    finally:
        adapter.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())