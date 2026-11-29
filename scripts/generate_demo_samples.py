"""生成静态演示用的预计算样例结果。

用当前冻结的 R800-s43 后端对已确认可公开展示的样图推理，把接口返回的
JSON 原样写入 `frontend/public/demo/`，并生成 `manifest.json` 记录模型
SHA-256、生成时间与样例清单。脚本不依赖正在运行的服务，使用 FastAPI
TestClient 在进程内启动应用；令牌为本次运行随机生成，不写入任何文件。

用法（仓库根目录，复用 ICT 验证环境）：

    PowerShell:
        $env:PYTHONPATH = "$PWD\src"
        & "D:\2026Gadagada\.venv\Scripts\python.exe" scripts/generate_demo_samples.py

    Bash:
        PYTHONPATH=src /d/2026Gadagada/.venv/Scripts/python.exe scripts/generate_demo_samples.py

样例图默认为 `frontend/public/optical/concrete-specimen.webp`，用户已确认
可公开展示；脚本只对它做确定性裁切，不引入其他图片。
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from xunzheng_backend.app import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = PROJECT_ROOT / "frontend/public/optical/concrete-specimen.webp"
DEFAULT_OUTPUT = PROJECT_ROOT / "frontend/public/demo"
DEFAULT_METRICS = PROJECT_ROOT / "assets/gadaseg/metrics.json"
DEFAULT_MODEL = PROJECT_ROOT / "models/gadaseg-t10-r800.onnx"
MAX_WIDTH = 1280
DEMO_PROJECT_ID = "demo"

# 同一张已确认照片的全图与局部裁切；坐标基于原图 1920×1080。
SAMPLES: tuple[dict[str, object], ...] = (
    {
        "id": "sample-01",
        "title": "样例 01 · 全幅墙面",
        "description": "全幅下的混凝土墙面，保留整体上下文。",
        "box": (0, 0, 1920, 1080),
    },
    {
        "id": "sample-02",
        "title": "样例 02 · 中央区段",
        "description": "裁切中央区段，观察主裂缝附近的实例。",
        "box": (400, 100, 1500, 900),
    },
    {
        "id": "sample-03",
        "title": "样例 03 · 近景放大",
        "description": "近景裁切，观察细部实例与低置信度检出。",
        "box": (250, 300, 1150, 1000),
    },
)


def sha256_file(path: Path) -> str:
    """分块计算文件 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_model(model_path: Path, metrics_path: Path) -> dict[str, object]:
    """核对权重 SHA-256 与 metrics.json 一致，返回模型元数据。"""
    if not model_path.is_file():
        raise SystemExit(f"模型文件不存在：{model_path}")
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    expected = metrics["model"]["sha256"]
    actual = sha256_file(model_path)
    if actual != expected:
        raise SystemExit(
            f"模型 SHA-256 不匹配：期望 {expected}，实际 {actual}；拒绝生成演示结果"
        )
    return {
        "id": metrics["model"]["id"],
        "version": metrics["version"],
        "sha256": actual,
        "sha256_prefix": actual[:12],
    }


def crop_and_encode(image: Image.Image, box: tuple[int, int, int, int]) -> bytes:
    """按确定坐标裁切，宽度超过 MAX_WIDTH 时等比缩放，返回 PNG 字节。"""
    cropped = image.crop(box)
    if cropped.width > MAX_WIDTH:
        height = round(cropped.height * MAX_WIDTH / cropped.width)
        cropped = cropped.resize((MAX_WIDTH, height), Image.LANCZOS)
    buffer = io.BytesIO()
    cropped.save(buffer, format="PNG")
    return buffer.getvalue()


def main() -> int:
    """生成样例图片、原始响应 JSON 与清单。"""
    parser = argparse.ArgumentParser(description="生成静态演示样例结果")
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--conf", type=float, default=0.25)
    args = parser.parse_args()

    if not args.source.is_file():
        raise SystemExit(f"样例图不存在：{args.source}")
    model = verify_model(args.model, args.metrics)

    output: Path = args.output
    output.mkdir(parents=True, exist_ok=True)
    source_image = Image.open(args.source).convert("RGB")
    token = secrets.token_urlsafe(24)
    app = create_app(token=token, projects=frozenset({DEMO_PROJECT_ID}))
    entries: list[dict[str, object]] = []

    with TestClient(app) as client:
        for sample in SAMPLES:
            sample_id = str(sample["id"])
            png = crop_and_encode(source_image, sample["box"])  # type: ignore[arg-type]
            image_path = output / f"{sample_id}.png"
            image_path.write_bytes(png)
            response = client.post(
                f"/api/v1/projects/{DEMO_PROJECT_ID}/inference"
                f"?conf={args.conf}&device=cpu",
                content=png,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "image/png",
                },
            )
            if response.status_code != 200:
                raise SystemExit(
                    f"{sample_id} 推理失败：HTTP {response.status_code} {response.text[:300]}"
                )
            result_path = output / f"{sample_id}.json"
            result_path.write_bytes(response.content)
            body = response.json()
            entries.append(
                {
                    "id": sample_id,
                    "title": sample["title"],
                    "description": sample["description"],
                    "image": image_path.name,
                    "result": result_path.name,
                    "width": body["image"]["width"],
                    "height": body["image"]["height"],
                    "instance_count": len(body["instances"]),
                }
            )
            print(
                f"{sample_id}: {body['image']['width']}x{body['image']['height']} "
                f"{len(body['instances'])} 实例，JSON {len(response.content)} 字节"
            )

    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": model,
        "source": {
            "file": args.source.resolve().relative_to(PROJECT_ROOT).as_posix(),
            "sha256": sha256_file(args.source),
            "license": "用户于 2026-11-29 确认可公开展示",
        },
        "conf": args.conf,
        "device": "cpu",
        "note": "预先计算的结果；在线识别需在本地启动 FastAPI 后端。",
        "samples": entries,
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"已写入 {output}；模型 {model['id']} SHA-256 {model['sha256_prefix']}；"
        f"生成时间 {manifest['generated_at']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
