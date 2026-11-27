"""只读配置检查与显式运行时诊断，不提供示例推理端点。"""

import argparse
import json
from pathlib import Path

from pydantic import TypeAdapter

from .contracts import Manifest
from .errors import IntegrationError
from .settings import Settings


def main() -> int:
    """校验配置，或探测明确指定的计算设备。"""
    parser = argparse.ArgumentParser(description="桥智巡模型接入检查")
    parser.add_argument("command", choices=["check", "models", "device"])
    parser.add_argument("--settings", type=Path, default=Path("configs/settings.json"))
    parser.add_argument("--models", type=Path, default=Path("configs/models.json"))
    parser.add_argument("--device", default="cpu")
    args = parser.parse_args()
    try:
        if args.command == "device":
            from .adapters.pytorch import require_torch, resolve_device

            torch = require_torch()
            device = resolve_device(args.device)
            try:
                value = (torch.ones(1, device=device) + 1).item()
            except RuntimeError as exc:
                raise IntegrationError("DEVICE_PROBE_FAILED") from exc
            result: object = {
                "device": str(device),
                "torch": str(torch.__version__),
                "probe": value,
                "cuda_runtime": torch.version.cuda,
            }
        else:
            Settings.model_validate_json(args.settings.read_text(encoding="utf-8"))
            models = TypeAdapter(list[Manifest]).validate_json(
                args.models.read_text(encoding="utf-8"),
            )
            keys = [(model.model_id, model.model_version) for model in models]
            if len(keys) != len(set(keys)):
                raise IntegrationError("MODEL_VERSION_CONFLICT")
            result = [m.model_dump(mode="json") for m in models]
            if args.command == "check":
                result = {"configuration": "valid", "model_count": len(models)}
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        if isinstance(exc, IntegrationError):
            code = exc.code
        else:
            code = "CONFIGURATION_INVALID"
        print(json.dumps({"error_code": code}))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
