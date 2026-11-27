"""由服务端控制训练配方；HTTP 仅接收标识，不接收可执行代码。"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from pydantic import Field, TypeAdapter

from xunzheng_inference.contracts import StrictContract, TrainingConfig
from xunzheng_inference.contracts.models import Device, Identifier
from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.training.steps import TrainingAdapter


class TrainingRequest(StrictContract):
    """公开训练参数；数据集与模型代码由操作员注册。"""

    recipe_id: Identifier
    dataset_id: Identifier
    device: Device = "cpu"
    epochs: int = Field(default=1, ge=1, le=100)
    batch_size: int = Field(default=1, ge=1, le=256)
    learning_rate: float = Field(default=0.001, gt=0, le=1)
    seed: int = Field(default=42, ge=0)


class TrainingPlan(StrictContract):
    """经过校验的不可变交接计划，不表示任务已受理或入队。"""

    run_id: Identifier
    project_id: Identifier
    request: TrainingRequest
    model_id: Identifier
    model_version: Identifier


@dataclass(frozen=True)
class Recipe:
    """将获批准的模型与数据集工厂绑定到项目范围。"""

    recipe_id: str
    model_id: str
    model_version: str
    projects: frozenset[str]
    datasets: frozenset[str]
    adapter_factory: Callable[[], TrainingAdapter]
    batches: Callable[[str, str, TrainingConfig], Iterable[Any]]


class TrainingService:
    """校验并解析训练配置，不在 API 请求中加载模型。"""

    def __init__(self, root: Path, recipes: tuple[Recipe, ...] = ()) -> None:
        """保留配方登记顺序，并拒绝重复标识。"""
        self.root = root.resolve()
        registered_recipes = {}
        for recipe in recipes:
            identifiers = [recipe.recipe_id, recipe.model_id, recipe.model_version,
                           *recipe.projects, *recipe.datasets]
            for identifier in identifiers:
                TypeAdapter(Identifier).validate_python(identifier)
            registered_recipes[recipe.recipe_id] = recipe
        self.recipes = registered_recipes
        if len(self.recipes) != len(recipes):
            raise ValueError("duplicate recipe")

    def recipe(self, project: str, request: TrainingRequest) -> Recipe:
        """在每个边界重新校验项目、配方与数据集范围。"""
        recipe = self.recipes.get(request.recipe_id)
        if recipe is None or project not in recipe.projects:
            raise IntegrationError("RECIPE_NOT_FOUND")
        if request.dataset_id not in recipe.datasets:
            raise IntegrationError("DATASET_NOT_FOUND")
        return recipe

    def plan(self, project: str, request: TrainingRequest) -> TrainingPlan:
        """返回经过校验的交接计划，不启动计算任务。"""
        recipe = self.recipe(project, request)
        return TrainingPlan(
            run_id=uuid4().hex,
            project_id=project,
            request=request,
            model_id=recipe.model_id,
            model_version=recipe.model_version,
        )

    def config(self, plan: TrainingPlan) -> TrainingConfig:
        """仅根据可信服务端配置生成文件系统路径。"""
        recipe = self.recipe(plan.project_id, plan.request)
        if (recipe.model_id, recipe.model_version) != (plan.model_id, plan.model_version):
            raise IntegrationError("RECIPE_VERSION_CHANGED")
        values = plan.request.model_dump(exclude={"recipe_id", "dataset_id"})
        return TrainingConfig(
            **values,
            run_id=plan.run_id,
            model_id=plan.model_id,
            model_version=plan.model_version,
            output_dir=self.root / plan.project_id,
        )
