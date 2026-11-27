"""可信 Worker 入口；HTTP 请求处理函数不得调用。"""

from dataclasses import asdict
from typing import Any

from xunzheng_inference.adapters.pytorch import require_torch, resolve_device
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.logging_config import emit
from xunzheng_inference.storage import atomic_json
from xunzheng_inference.training.checkpoints import save_checkpoint, seed_training
from xunzheng_inference.training.steps import train_step, validation_step

from .training import TrainingPlan, TrainingService


class TrainingWorker:
    """在专用的单任务 Worker 进程中执行获批准的配方。"""

    def __init__(self, service: TrainingService) -> None:
        """持有已注册配方的服务，不在构造时运行模型。"""
        self.service = service

    def execute(self, plan: TrainingPlan) -> dict[str, Any]:
        """执行真实训练，并保存隔离的本地执行记录。"""
        config = self.service.config(plan)
        device = resolve_device(config.device)
        directory = config.output_dir / config.run_id
        try:
            directory.mkdir(parents=True, exist_ok=False)
        except FileExistsError as exc:
            raise IntegrationError("TRAINING_RUN_CONFLICT") from exc
        try:
            result = self._train(plan, device)
            atomic_json(directory / "result.json", result)
            return result
        except (Exception, KeyboardInterrupt) as exc:
            if isinstance(exc, IntegrationError):
                code = exc.code
            elif isinstance(exc, KeyboardInterrupt):
                code = "TRAINING_INTERRUPTED"
            else:
                code = "TRAINING_EXECUTION_FAILED"
            emit("training_failed", run_id=plan.run_id, error_code=code)
            try:
                atomic_json(directory / "failure.json", {"run_id": plan.run_id, "error_code": code})
            except OSError:
                emit("stage_failed", run_id=plan.run_id, stage="failure_record",
                     error_code="FAILURE_RECORD_WRITE_FAILED")
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise IntegrationError(code) from exc

    def _train(self, plan: TrainingPlan, device: Any) -> dict[str, Any]:
        """保持训练、验证和检查点的顺序，不在 HTTP 生命周期内执行。"""
        config = self.service.config(plan)
        recipe = self.service.recipe(plan.project_id, plan.request)
        seed_training(config)
        torch = require_torch()
        adapter = recipe.adapter_factory()
        model = adapter.build_model(config).to(device=device, dtype=torch.float32)
        parameters = [parameter for parameter in model.parameters() if parameter.requires_grad]
        if not parameters:
            raise IntegrationError("TRAINING_PARAMETERS_EMPTY")
        optimizer = torch.optim.Adam(parameters, lr=config.learning_rate)
        step = 0
        metrics = []
        for epoch in range(config.epochs):
            for phase in ("train", "validation"):
                count = 0
                for batch in recipe.batches(plan.request.dataset_id, phase, config):
                    if phase == "train":
                        metric = train_step(
                            model, optimizer, adapter, batch, config, epoch=epoch, step=step
                        )
                        step += 1
                    else:
                        metric = validation_step(
                            model, adapter, batch, config, epoch=epoch, step=step
                        )
                    metrics.append({"epoch": epoch, "phase": phase, **asdict(metric)})
                    count += 1
                if count == 0:
                    raise IntegrationError("DATASET_SPLIT_EMPTY")
            save_checkpoint(model, optimizer, config, epoch=epoch + 1, step=step)
        return {
            "schema_version": "1.0",
            "run_id": plan.run_id,
            "status": "succeeded",
            "steps": step,
            "metrics": metrics,
            "checkpoint": "latest.pt",
        }
