"""提供 FastAPI 应用工厂，操作员认证未配置时拒绝受保护请求。"""

import os
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from xunzheng_inference.errors import IntegrationError
from xunzheng_inference.logging_config import configure_logging, emit
from xunzheng_inference.settings import Settings

from .training import TrainingPlan, TrainingRequest, TrainingService


def create_app(
    service: TrainingService | None = None,
    token: str | None = None,
    projects: frozenset[str] | None = None,
) -> FastAPI:
    """创建仅处理 API 的应用；此处不调度训练或推理。"""
    service = service or TrainingService(Path("var/training"))
    if token is None:
        token = os.environ.get("XUNZHENG_API_TOKEN")
    if projects is None:
        configured_projects = os.environ.get("XUNZHENG_PROJECTS", "").split(",")
        projects = frozenset(filter(None, map(str.strip, configured_projects)))
    app = FastAPI(title="桥智巡后端基础接口", version="0.1.0", lifespan=lifespan)
    app.state.training = service
    app.state.token = token
    app.state.projects = projects
    install_errors(app)
    app.include_router(router)
    return app


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """启动时初始化运行日志，不加载模型框架。"""
    logger = configure_logging(Settings(root=app.state.training.root.parent))
    handlers = logger.handlers[:]
    try:
        yield
    finally:
        for handler in handlers:
            handler.close()
            if handler in logger.handlers:
                logger.removeHandler(handler)


def authorize(request: Request, authorization: Annotated[str | None, Header()] = None) -> None:
    """校验操作员令牌；未配置凭证时禁用受保护接口。"""
    token = request.app.state.token
    if not token:
        raise HTTPException(503, "AUTH_NOT_CONFIGURED")
    supplied = authorization or ""
    if not secrets.compare_digest(supplied.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "UNAUTHORIZED", headers={"WWW-Authenticate": "Bearer"})


def project_service(
    project_id: str, request: Request, _: Annotated[None, Depends(authorize)]
) -> TrainingService:
    """解析模型或数据集标识前，先校验项目访问范围。"""
    if project_id not in request.app.state.projects:
        raise HTTPException(403, "PROJECT_FORBIDDEN")
    return request.app.state.training


ServiceDep = Annotated[TrainingService, Depends(project_service)]
router = APIRouter(prefix="/api/v1")


@router.get("/health")
def health() -> dict[str, str]:
    """报告进程存活状态，不代表未配置的云服务已经就绪。"""
    return {"status": "ok", "stage": "foundation", "training_dispatch": "not_configured"}


@router.get("/projects/{project_id}/training-recipes")
def recipes(project_id: str, service: ServiceDep) -> list[dict[str, str]]:
    """仅列出当前项目获授权的配方，不暴露内部路径。"""
    available_recipes = []
    for recipe in service.recipes.values():
        if project_id not in recipe.projects:
            continue
        available_recipes.append(
            {
                "recipe_id": recipe.recipe_id,
                "model_id": recipe.model_id,
                "model_version": recipe.model_version,
            }
        )
    return available_recipes


@router.post("/projects/{project_id}/training-plans/validate")
def validate_training(project_id: str, body: TrainingRequest, service: ServiceDep) -> TrainingPlan:
    """校验待交接的训练计划，不表示训练任务已入队。"""
    return service.plan(project_id, body)


def install_errors(app: FastAPI) -> None:
    """注册安全的校验与业务错误处理，并由服务端生成请求标识。"""

    @app.middleware("http")
    async def trace(request: Request, call_next: Any) -> Any:
        """追踪响应，不记录请求体、URL 或认证头。"""
        request.state.request_id = uuid4().hex
        started = perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            emit(
                "stage_failed",
                trace_id=request.state.request_id,
                stage="http",
                error_code=type(exc).__name__,
            )
            response = JSONResponse(
                status_code=500,
                content={"error_code": "INTERNAL_ERROR", "request_id": request.state.request_id},
            )
        response.headers["X-Request-ID"] = request.state.request_id
        emit(
            "stage_finished",
            trace_id=request.state.request_id,
            stage="http",
            error_code=f"HTTP_{response.status_code}",
            duration_ms=(perf_counter() - started) * 1000,
        )
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        """保留鉴权响应头，并使用统一错误体。"""
        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content={
                "error_code": exc.detail if isinstance(exc, HTTPException)
                else {404: "ROUTE_NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(
                    exc.status_code, f"HTTP_{exc.status_code}"
                ),
                "request_id": request.state.request_id,
            },
        )

    @app.exception_handler(IntegrationError)
    async def domain_error(request: Request, exc: IntegrationError) -> JSONResponse:
        """使用稳定业务错误码隐藏内部异常详情。"""
        return JSONResponse(
            status_code={"RECIPE_NOT_FOUND": 404, "DATASET_NOT_FOUND": 404,
                         "RECIPE_VERSION_CHANGED": 409}.get(exc.code, 500),
            content={"error_code": exc.code, "request_id": request.state.request_id},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """校验错误不回显提交的秘密或非法请求内容。"""
        return JSONResponse(
            status_code=422,
            content={"error_code": "REQUEST_INVALID", "request_id": request.state.request_id},
        )
