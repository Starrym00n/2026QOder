"""用于独立推理与训练的版本化 JSON 契约。"""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")]
Device = Annotated[str, Field(pattern=r"^(cpu|cuda(:[0-9]+)?)$")]
Task = Literal["detection", "semantic_segmentation", "instance_segmentation"]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class StrictContract(BaseModel):
    """拒绝未知字段、非有限数值及不支持的契约版本。"""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    schema_version: Literal["1.0"] = "1.0"


class Manifest(StrictContract):
    """描述通过显式注册确定的不可变模型版本。"""

    model_id: Identifier
    model_version: Identifier
    adapter_id: Identifier
    task_type: Task
    weights_file_id: Identifier
    weights_hash: Digest
    class_map_version: Identifier
    classes: dict[int, str] = Field(min_length=1)
    background_id: int | None = None
    ignore_id: int | None = None
    transform_version: Identifier
    preprocessing: dict[str, str | int | float | bool]
    output_config: dict[str, str | int | float | bool]
    code_revision: str = Field(min_length=1)
    dependencies: dict[str, str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_labels(self) -> "Manifest":
        """确保标签标识可由无符号 16 位类别 PNG 表示。"""
        ids = [*self.classes, self.background_id, self.ignore_id]
        for label_id in ids:
            if label_id is None:
                continue
            if not 0 <= label_id <= 65535:
                raise ValueError("invalid class ID")
        if self.background_id is not None and self.background_id not in self.classes:
            raise ValueError("background must be in class map")
        if self.ignore_id in self.classes:
            raise ValueError("ignore ID must not be a class")
        return self


class Request(StrictContract):
    """标识一次执行，不接受任意文件系统路径。"""

    task_id: Identifier
    attempt_id: Identifier
    generation: int = Field(ge=1)
    trace_id: Identifier
    file_id: Identifier
    model_id: Identifier
    model_version: Identifier
    task_type: Task
    device: Device = "cpu"


class Detection(StrictContract):
    """表示原图像素坐标系下的半开区间检测框。"""

    class_id: int = Field(ge=0)
    score: float = Field(ge=0, le=1)
    bbox: tuple[float, float, float, float]


class Result(StrictContract):
    """公开标准结果与稳定产物引用，不暴露张量。"""

    task_id: Identifier
    attempt_id: Identifier
    generation: int = Field(ge=1)
    task_type: Task
    model_version: Identifier
    weights_hash: Digest
    class_map_version: Identifier
    transform_version: Identifier
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    detections: list[Detection] = Field(default_factory=list)
    mask_file_id: str | None = None
    encoding: Literal["class_png"] | None = None
    timings_ms: dict[str, float] = Field(default_factory=dict)


class TrainingConfig(StrictContract):
    """配置 FP32 单设备训练，不自动划分数据。"""

    run_id: Identifier
    device: Device = "cpu"
    seed: int = Field(default=42, ge=0)
    epochs: int = Field(default=1, gt=0)
    batch_size: int = Field(default=1, gt=0)
    learning_rate: float = Field(default=0.001, gt=0)
    output_dir: Path = Path("var/training")
    resume_checkpoint: Path | None = None
    model_id: Identifier
    model_version: Identifier
    precision: Literal["fp32"] = "fp32"
