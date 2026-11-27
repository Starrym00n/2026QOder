"""显式配置文件系统与日志。"""

from pathlib import Path
from typing import Literal

from pydantic import Field

from .contracts import StrictContract


class Settings(StrictContract):
    """将运行文件与源码、版本化配置分开存放。"""

    root: Path = Path("var")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_max_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    log_backups: int = Field(default=5, ge=1)
