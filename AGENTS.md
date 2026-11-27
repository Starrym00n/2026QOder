# AGENTS.md

本仓库用于参加 2026 Qoder 高校创造力大赛（天池赛题 532536），与华为 ICT 参赛项目独立维护。比赛专属约束见 `.qoder/rules/contest.md`，两者冲突时以 rules 为准。

## 1. 工作约定

- 中文沟通、中文注释与文档；技术标识符、字段名、错误码和来源 URL 保留原文。
- 先思考再写码，先验证再交付；正确性优先，朴素可读优先。
- 动手前一句话复述需求，列出不超过 10 条的方案；有实质歧义先问，不猜。
- 最小改动，遵循已有风格；不顺手重构，未经批准不更换技术栈、不新增重量级依赖。
- 一次一个逻辑变更。公共函数写中文文档注释；函数约 40 行、文件约 400 行作为参考。
- 不编造 API、库名、版本或性能数据；不确定先查官方文档，仍未确认就明确说明。
- 不用桩代码、假数据或合成结果冒充功能完成。
- 改编外部代码标注 `# 改编自: <URL>` 并核对许可证（MIT/Apache 可用，GPL/AGPL 须说明影响）。

## 2. 目录职责

| 路径 | 职责 |
| --- | --- |
| `src/xunzheng_inference/` | 模型与推理契约、适配器、训练基础步骤 |
| `src/xunzheng_backend/` | FastAPI 后端 |
| `frontend/` | Vue 3 + TypeScript + Vite + Pinia 前端 |
| `configs/` | 无凭证配置 |
| `tests/` | 后端测试；`tests/fixtures/` 仅限测试，不作为业务模型 |
| `third_party/` | 第三方代码片段及许可证原文，不改动 |

`src/`、`frontend/`、`configs/`、`tests/`、`third_party/` 来自 ICT 项目提交 `fa3973b`，属于赛前已有基础。新增内容优先放在新目录或新文件中，便于区分。

## 3. 后端与模型约束

- 模型通过可信代码显式注册；请求只传受控 ID，不接受任意路径、URL 或代码。
- 明确选择 CPU/CUDA，设备不可用时报错，不静默降级。
- 推理使用评估模式和无梯度上下文；框、掩膜还原到 EXIF 标准方向的原图坐标。
- 框面积不是病害面积，置信度不是结构安全概率；页面文案不得给出自动安全结论。
- 展示指标须注明口径（v3.8 valid 集、实验室 GPU），不等同于现场验收。

## 4. 前端约束

- Composition API 与 `<script setup lang="ts">`；依赖变更同步 `package-lock.json`。
- 新增接口须同步前后端类型、错误处理和测试。
- 当前没有 `lint` 脚本，不要声称已运行 lint。

## 5. 验证命令

首次验证前在仓库根目录建立独立虚拟环境（Python 3.11；`.venv/` 已被 Git 忽略，不提交）：

```powershell
python --version   # 须为 3.11 及以上（pyproject 要求 >=3.11）
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[backend,torch,dev]"
```

`.venv` 不存在时先执行上述步骤，不要改用全局 Python 或跳过验证。

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests
.\.venv\Scripts\python.exe -m mypy src
```

```powershell
Push-Location frontend
npm ci
npm run typecheck
npm test
npm run build
Pop-Location
```

跳过项（如无 CUDA）和失败项如实报告，不改写为通过。

## 6. 安全与提交

- 不提交凭证、`.env`、SSH 密钥、权重、检查点、原始数据、`node_modules/`、`dist/`。
- 外部输入在边界校验；禁止拼接 SQL/Shell；文件访问限制在受控根目录。
- 破坏性命令执行前说明影响。
- 提交遵循 Conventional Commits：`type(scope): 摘要`，一次提交一个逻辑变更。
