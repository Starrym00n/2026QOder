# 2026QOder

本仓库用于参加 2026 Qoder 高校创造力大赛，与华为 ICT 参赛项目独立维护。

## 来源说明

以下内容由 ICT 项目（`LanHua01/HuaWei_ICT`，提交 `fa3973b`，2026-11-27）导出，属于**参赛前已有基础**，并非本次比赛期间新做：

- `src/`：推理契约、适配器与 FastAPI 后端
- `frontend/`：Vue 3 + TypeScript 前端
- `configs/`：无凭证的模型与服务配置（训练配置未导出）
- `tests/`：仅保留与上述代码对应的测试
- `third_party/`：第三方代码片段及其许可证原文

模型侧截至 v3.8 收尾及已完成的基线对比，不导出训练脚本、数据、权重或检查点。
本次比赛期间的新增与包装由 Qoder 完成，过程记录另行补充。

## 运行与测试

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[backend,torch,dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

前端在 `frontend/` 内执行 `npm ci`、`npm test`、`npm run build`。
