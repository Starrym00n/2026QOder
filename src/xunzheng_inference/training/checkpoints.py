"""版本化、受限加载的训练检查点，与推理权重分开管理。"""

import copy
import os
import random
import tempfile
from pathlib import Path
from typing import Any

from .. import __version__
from ..adapters.pytorch import require_torch, resolve_device
from ..contracts import TrainingConfig
from ..errors import IntegrationError
from ..logging_config import emit
from .steps import _check_device, _check_optimizer


def seed_training(config: TrainingConfig) -> None:
    """设置 Python 与 torch 随机种子；算法仍可能具有非确定性。"""
    torch = require_torch()
    import numpy as np

    random.seed(config.seed)
    np.random.seed(config.seed % (2**32))
    torch.manual_seed(config.seed)
    if config.device.startswith("cuda"):
        resolve_device(config.device)
        torch.cuda.manual_seed_all(config.seed)


def _rng_state(device: str) -> dict[str, Any]:
    """按 CPU、CUDA 分别记录随机状态，只有 CUDA 训练才访问显卡。"""
    torch = require_torch()
    import numpy as np

    numpy_state: Any = np.random.get_state()
    state = {
        "python": random.getstate(),
        "cpu": torch.get_rng_state(),
        "cuda": [],
        "numpy": (numpy_state[0], torch.from_numpy(numpy_state[1].astype("int64")),
                  *numpy_state[2:]),
    }
    if device.startswith("cuda"):
        state["cuda"] = torch.cuda.get_rng_state_all()
    return state


def _restore_rng(state: dict[str, Any]) -> None:
    """在模型恢复完成后还原随机状态，保持原来的恢复顺序。"""
    torch = require_torch()
    import numpy as np

    random.setstate(state["python"])
    torch.set_rng_state(state["cpu"].cpu())
    if state["cuda"]:
        torch.cuda.set_rng_state_all([value.cpu() for value in state["cuda"]])
    if "numpy" in state:
        numpy_state = state["numpy"]
        np.random.set_state((numpy_state[0], numpy_state[1].cpu().numpy().astype("uint32"),
                             *numpy_state[2:]))


def _cpu_snapshot(value: Any) -> Any:
    """将回滚状态复制到CPU，避免在GPU上复制整个优化器和模型。"""
    torch = require_torch()
    if isinstance(value, torch.Tensor):
        return value.detach().to("cpu", copy=True)
    if isinstance(value, dict):
        return {key: _cpu_snapshot(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_cpu_snapshot(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_cpu_snapshot(item) for item in value)
    return copy.deepcopy(value)


def _optimizer_name(optimizer: Any) -> str:
    """检查点使用完整类型名区分不兼容的优化器。"""
    optimizer_type = type(optimizer)
    return f"{optimizer_type.__module__}.{optimizer_type.__qualname__}"


def save_checkpoint(
    model: Any,
    optimizer: Any,
    config: TrainingConfig,
    *,
    epoch: int,
    step: int,
    name: str = "latest.pt",
) -> Path:
    """原子保存 FP32 状态、进度、配置与随机生成器状态。"""
    if Path(name).name != name or not name.endswith(".pt") or epoch < 0 or step < 0:
        raise IntegrationError("CHECKPOINT_ARGUMENT_INVALID")
    torch = require_torch()
    _check_device(model, resolve_device(config.device))
    _check_optimizer(model, optimizer)
    directory = config.output_dir.resolve() / config.run_id
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        emit("checkpoint_failed", run_id=config.run_id, error_code="CHECKPOINT_SAVE_FAILED")
        raise IntegrationError("CHECKPOINT_SAVE_FAILED") from exc
    path = directory / name
    payload = {
        "format": "xunzheng-training-1",
        "package_version": __version__,
        "torch_version": str(torch.__version__),
        "config": config.model_dump(mode="json"),
        "model": model.state_dict(),
        "optimizer": optimizer.state_dict(),
        "optimizer_class": _optimizer_name(optimizer),
        "epoch": epoch,
        "step": step,
        "rng": _rng_state(config.device),
    }
    fd, temporary = tempfile.mkstemp(dir=directory, suffix=".tmp")
    os.close(fd)
    try:
        torch.save(payload, temporary)
        os.replace(temporary, path)
    except Exception as exc:
        emit("checkpoint_failed", run_id=config.run_id, error_code="CHECKPOINT_SAVE_FAILED")
        raise IntegrationError("CHECKPOINT_SAVE_FAILED") from exc
    finally:
        Path(temporary).unlink(missing_ok=True)
    emit("checkpoint_saved", run_id=config.run_id, epoch=epoch, step=step)
    return path


def _validate(payload: Any, model: Any, optimizer: Any, config: TrainingConfig) -> None:
    """先校验配置与运行时，再检查张量结构和进度，保持错误优先级。"""
    torch = require_torch()
    if not isinstance(payload, dict) or payload.get("format") != "xunzheng-training-1":
        raise IntegrationError("CHECKPOINT_FORMAT_INVALID")
    previous = TrainingConfig.model_validate(payload["config"])
    excluded = {"output_dir", "resume_checkpoint"}
    if previous.model_dump(exclude=excluded) != config.model_dump(exclude=excluded):
        raise IntegrationError("CHECKPOINT_CONFIG_MISMATCH")
    if payload["torch_version"] != str(torch.__version__):
        raise IntegrationError("CHECKPOINT_RUNTIME_MISMATCH")
    if payload["optimizer_class"] != _optimizer_name(optimizer):
        raise IntegrationError("CHECKPOINT_OPTIMIZER_MISMATCH")
    expected = model.state_dict()
    stored = payload["model"]
    if expected.keys() != stored.keys():
        raise IntegrationError("CHECKPOINT_MODEL_MISMATCH")
    for key in expected:
        if expected[key].shape != stored[key].shape or expected[key].dtype != stored[key].dtype:
            raise IntegrationError("CHECKPOINT_MODEL_MISMATCH")
    for key in ("epoch", "step"):
        if type(payload[key]) is not int or payload[key] < 0:
            raise IntegrationError("CHECKPOINT_PROGRESS_INVALID")


def restore_checkpoint(
    model: Any,
    optimizer: Any,
    config: TrainingConfig,
    path: Path | None = None,
) -> tuple[int, int]:
    """恢复匹配运行时与配置的检查点；加载失败时回滚状态。"""
    torch = require_torch()
    _check_device(model, resolve_device(config.device))
    _check_optimizer(model, optimizer)
    source = path or config.resume_checkpoint
    if source is None:
        raise IntegrationError("CHECKPOINT_PATH_REQUIRED")
    old_model = _cpu_snapshot(model.state_dict())
    old_optimizer = _cpu_snapshot(optimizer.state_dict())
    old_rng = _rng_state(config.device)
    try:
        payload = torch.load(source, map_location="cpu", weights_only=True)
        _validate(payload, model, optimizer, config)
        model.load_state_dict(payload["model"], strict=True)
        optimizer.load_state_dict(payload["optimizer"])
        _restore_rng(payload["rng"])
    except Exception as exc:
        model.load_state_dict(old_model)
        optimizer.load_state_dict(old_optimizer)
        _restore_rng(old_rng)
        if isinstance(exc, IntegrationError):
            code = exc.code
        else:
            code = "CHECKPOINT_RESTORE_FAILED"
        emit("checkpoint_failed", run_id=config.run_id, error_code=code)
        raise IntegrationError(code) from exc
    emit("checkpoint_restored", run_id=config.run_id, epoch=payload["epoch"], step=payload["step"])
    return int(payload["epoch"]), int(payload["step"])
