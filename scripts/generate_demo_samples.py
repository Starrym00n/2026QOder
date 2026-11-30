"""生成静态演示用的预计算样例结果。

用当前冻结的 R800-s43 后端对用户确认可公开展示的照片推理，把接口返回的
JSON 原样写入 `frontend/public/demo/`，并生成 `manifest.json` 记录每张图的
来源、许可确认日期、模型 SHA-256、生成时间与实例统计。

脚本不依赖正在运行的服务，使用 FastAPI TestClient 在进程内启动应用；
令牌为本次运行随机生成，不写入任何文件。源图只复制，不裁切、不修改。

用法（仓库根目录，复用 ICT 验证环境）：

    PowerShell:
        $env:PYTHONPATH = "$PWD\src"
        & "D:\2026Gadagada\.venv\Scripts\python.exe" scripts/generate_demo_samples.py

    Bash:
        PYTHONPATH=src /d/2026Gadagada/.venv/Scripts/python.exe scripts/generate_demo_samples.py

默认从 `var/demo-input/` 读取照片；该目录不入库，照片由用户确认可公开展示。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from xunzheng_backend.app import create_app

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE_DIR = PROJECT_ROOT / "var/demo-input"
DEFAULT_OUTPUT = PROJECT_ROOT / "frontend/public/demo"
DEFAULT_METRICS = PROJECT_ROOT / "assets/gadaseg/metrics.json"
DEFAULT_MODEL = PROJECT_ROOT / "models/gadaseg-t10-r800.onnx"
DEMO_PROJECT_ID = "demo"
LICENSE_TEXT = "用户于 2026-11-30 确认可公开展示"
LICENSE_DATE = "2026-11-30"
THUMB_LONG_EDGE = 480

# 照片内容来自人工查看，仅用于标题；实例说明一律由真实推理结果生成。
TITLE_HINTS: tuple[tuple[str, str], ...] = (
    ("110517", "样例 01 · 裂缝特写"),
    ("111648", "样例 02 · 预埋件与裂缝"),
    ("113138", "样例 03 · 接缝与破损区"),
)

SUPPORTED_SUFFIXES = {".jpg", ".jpeg", ".png"}


def sha256_file(path: Path) -> str:
    """分块计算文件 SHA-256。"""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_sources(paths: list[Path]) -> str:
    """按文件名与内容合并计算来源集合的 SHA-256。"""
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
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


def summarize_instances(instances: list[dict[str, object]]) -> str:
    """按类别汇总实例数与最高置信度，生成如实说明。"""
    summary: dict[str, dict[str, float]] = {}
    for instance in instances:
        name = str(instance["class_name"])
        score = float(instance["score"])
        entry = summary.setdefault(name, {"count": 0.0, "max": 0.0})
        entry["count"] += 1
        entry["max"] = max(entry["max"], score)
    if not summary:
        return "未检出超过阈值的实例。"
    parts = [
        f"{name} {int(value['count'])} 个（最高 {value['max']:.3f}）"
        for name, value in summary.items()
    ]
    return "检出 " + "；".join(parts) + "。"


def title_for(path: Path, index: int) -> str:
    """按文件名片段取人工确认的标题，未匹配时回退到序号。"""
    for fragment, title in TITLE_HINTS:
        if fragment in path.name:
            return title
    return f"样例 {index:02d} · 现场照片"


def write_thumbnail(source: Path, target: Path) -> None:
    """生成最长边约 480 px 的 WebP 缩略图，只用于样例卡片。"""
    with Image.open(source) as image:
        thumb = image.convert("RGB")
        thumb.thumbnail((THUMB_LONG_EDGE, THUMB_LONG_EDGE), Image.LANCZOS)
        target.parent.mkdir(parents=True, exist_ok=True)
        thumb.save(target, format="WEBP", quality=78, method=6)


def main() -> int:
    """生成样例图片、原始响应 JSON、缩略图与清单。"""
    parser = argparse.ArgumentParser(description="生成静态演示样例结果")
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_SOURCE_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--metrics", type=Path, default=DEFAULT_METRICS)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--conf", type=float, default=0.25)
    args = parser.parse_args()

    source_dir: Path = args.source_dir
    if not source_dir.is_dir():
        raise SystemExit(f"样例目录不存在：{source_dir}（该目录不入库，需先放入照片）")
    sources = sorted(
        path for path in source_dir.iterdir() if path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    if not sources:
        raise SystemExit(f"样例目录为空：{source_dir}")

    model = verify_model(args.model, args.metrics)
    output: Path = args.output
    output.mkdir(parents=True, exist_ok=True)
    thumb_dir = output / "thumbs"
    thumb_dir.mkdir(parents=True, exist_ok=True)
    for stale in output.glob("sample-*"):
        if stale.is_file():
            stale.unlink()
    for stale in thumb_dir.glob("*.webp"):
        stale.unlink()

    token = secrets.token_urlsafe(24)
    app = create_app(token=token, projects=frozenset({DEMO_PROJECT_ID}))
    entries: list[dict[str, object]] = []

    with TestClient(app) as client:
        for index, source in enumerate(sources, start=1):
            sample_id = f"sample-{index:02d}"
            suffix = ".png" if source.suffix.lower() == ".png" else ".jpg"
            mime = "image/png" if suffix == ".png" else "image/jpeg"
            image_path = output / f"{sample_id}{suffix}"
            image_path.write_bytes(source.read_bytes())
            thumbnail_name = f"{sample_id}.webp"
            write_thumbnail(source, thumb_dir / thumbnail_name)

            response = client.post(
                f"/api/v1/projects/{DEMO_PROJECT_ID}/inference"
                f"?conf={args.conf}&device=cpu",
                content=source.read_bytes(),
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": mime,
                },
            )
            if response.status_code != 200:
                raise SystemExit(
                    f"{sample_id} 推理失败：HTTP {response.status_code} {response.text[:300]}"
                )
            body = response.json()
            result_path = output / f"{sample_id}.json"
            result_path.write_bytes(response.content)
            description = summarize_instances(body["instances"])
            entries.append(
                {
                    "id": sample_id,
                    "title": title_for(source, index),
                    "description": description,
                    "image": image_path.name,
                    "thumbnail": f"thumbs/{thumbnail_name}",
                    "result": result_path.name,
                    "width": body["image"]["width"],
                    "height": body["image"]["height"],
                    "instance_count": len(body["instances"]),
                    "source_file": f"var/demo-input/{source.name}",
                    "license": LICENSE_TEXT,
                    "license_confirmed_at": LICENSE_DATE,
                }
            )
            print(f"{sample_id}: {source.name} -> {body['image']} {len(body['instances'])} 实例")
            print(f"  {description}")

    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": model,
        "source": {
            "file": "var/demo-input（用户提供，不入库）",
            "sha256": sha256_sources(sources),
            "license": LICENSE_TEXT,
            "license_confirmed_at": LICENSE_DATE,
            "count": len(sources),
        },
        "conf": args.conf,
        "device": "cpu",
        "note": (
            "预先计算的结果；在线识别需在本地启动 FastAPI 后端。"
            "样例图由用户确认可公开展示。"
        ),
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
