"""使用调用方持有的模型与优化器执行 FP32 训练和验证单步。"""

import math
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Protocol

from ..adapters.pytorch import require_torch, resolve_device
from ..contracts import TrainingConfig
from ..errors import IntegrationError
from ..logging_config import emit


class TrainingAdapter(Protocol):
    """负责特定任务的批次设备迁移与标量损失计算。"""

    def build_model(self, config: TrainingConfig) -> Any:
        """构建新的可训练实例，与推理缓存相互独立。"""
        ...

    def loss(self, model: Any, batch: Any, device: Any) -> Any:
        """迁移训练批次并计算可微分的标量损失。"""
        ...

    def validation_loss(self, model: Any, batch: Any, device: Any) -> Any:
        """迁移显式提供的验证批次，并计算其损失。"""
        ...


@dataclass(frozen=True)
class StepResult:
    """返回脱离计算图的标量指标，不保留计算图。"""

    loss: float
    duration_ms: float


def _check_device(model: Any, device: Any) -> None:
    """参数和缓冲区都必须位于指定设备，浮点张量必须保持 FP32。"""
    torch = require_torch()
    for tensor in [*model.parameters(), *model.buffers()]:
        wrong_dtype = tensor.is_floating_point() and tensor.dtype != torch.float32
        if tensor.device != device or wrong_dtype:
            raise IntegrationError("TRAINING_DEVICE_OR_DTYPE_MISMATCH")


def _scalar(loss: Any) -> float:
    """在反向传播前拒绝非标量或非有限损失。"""
    torch = require_torch()
    if not isinstance(loss, torch.Tensor) or loss.ndim != 0:
        raise IntegrationError("LOSS_INVALID")
    value = float(loss.detach().item())
    if not math.isfinite(value):
        raise IntegrationError("LOSS_NONFINITE")
    return value


def _check_optimizer(model: Any, optimizer: Any) -> None:
    """避免优化器更新其他模型或遗漏本模型的可训练参数。"""
    expected = set()
    for parameter in model.parameters():
        if parameter.requires_grad:
            expected.add(id(parameter))
    supplied = set()
    for group in optimizer.param_groups:
        for parameter in group["params"]:
            supplied.add(id(parameter))
    if not expected or expected != supplied:
        raise IntegrationError("OPTIMIZER_MODEL_MISMATCH")


def _check_gradients(model: Any) -> None:
    """更新前确认存在梯度，并逐项检查有限值。"""
    torch = require_torch()
    gradients = []
    for parameter in model.parameters():
        if parameter.grad is not None:
            gradients.append(parameter.grad)
    if not gradients:
        raise IntegrationError("GRADIENT_INVALID")
    for gradient in gradients:
        if not torch.isfinite(gradient).all().item():
            raise IntegrationError("GRADIENT_INVALID")


def _sync(device: Any) -> None:
    """CUDA 执行异步，计时边界需等待设备完成。"""
    if device.type == "cuda":
        require_torch().cuda.synchronize(device)


def train_step(
    model: Any,
    optimizer: Any,
    adapter: TrainingAdapter,
    batch: Any,
    config: TrainingConfig,
    *,
    epoch: int,
    step: int,
) -> StepResult:
    """更新调用方持有的模型一次，不构建或划分数据集。"""
    device = resolve_device(config.device)
    _check_device(model, device)
    _check_optimizer(model, optimizer)
    model.train()
    optimizer.zero_grad(set_to_none=True)
    _sync(device)
    started = perf_counter()
    try:
        loss = adapter.loss(model, batch, device)
        value = _scalar(loss)
        loss.backward()
        _check_gradients(model)
        optimizer.step()
        _sync(device)
    except Exception as exc:
        optimizer.zero_grad(set_to_none=True)
        emit(
            "train_step_failed",
            run_id=config.run_id,
            epoch=epoch,
            step=step,
            error_code=exc.code if isinstance(exc, IntegrationError) else "TRAIN_STEP_FAILED",
        )
        raise
    result = StepResult(value, (perf_counter() - started) * 1000)
    emit(
        "train_step",
        run_id=config.run_id,
        device=str(device),
        epoch=epoch,
        step=step,
        loss=value,
        learning_rate=float(optimizer.param_groups[0]["lr"]),
        duration_ms=result.duration_ms,
    )
    return result


def validation_step(
    model: Any,
    adapter: TrainingAdapter,
    batch: Any,
    config: TrainingConfig,
    *,
    epoch: int,
    step: int,
) -> StepResult:
    """无梯度验证，并恢复每个模块原先的模式。"""
    torch = require_torch()
    device = resolve_device(config.device)
    _check_device(model, device)
    modes = [(module, module.training) for module in model.modules()]
    _sync(device)
    started = perf_counter()
    try:
        model.eval()
        with torch.inference_mode():
            value = _scalar(adapter.validation_loss(model, batch, device))
        _sync(device)
    except Exception as exc:
        emit(
            "validation_step_failed",
            run_id=config.run_id,
            epoch=epoch,
            step=step,
            error_code=exc.code if isinstance(exc, IntegrationError) else "VALIDATION_STEP_FAILED",
        )
        raise
    finally:
        for module, training in modes:
            module.training = training
    result = StepResult(value, (perf_counter() - started) * 1000)
    emit(
        "validation_step",
        run_id=config.run_id,
        device=str(device),
        epoch=epoch,
        step=step,
        loss=value,
        duration_ms=result.duration_ms,
    )
    return result
