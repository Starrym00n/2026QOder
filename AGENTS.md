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

本仓库**不单独建环境**，验证一律复用本机 ICT 项目（`D:\2026Gadagada`）的已有环境：

- 不在本仓库执行 `python -m venv`、`pip install` 或 `npm ci`，不改用全局 Python。
- 不向 ICT 环境安装、升级或卸载任何依赖；缺少依赖时停止并告知用户。
- 不修改 ICT 项目的任何文件。

后端（在本仓库根目录执行）：

```powershell
$env:PYTHONPATH = "$PWD\src"
$py = "D:\2026Gadagada\.venv\Scripts\python.exe"
& $py -m pytest -q -rs -p no:cacheprovider
& $py -m ruff check --no-cache src tests
& $py -m mypy src
```

前端（两边 `package-lock.json` 须一致，否则停止并告知用户）。临时链接 ICT 的 `node_modules`，结束后删除链接和 `dist`：

```powershell
Push-Location frontend
New-Item -ItemType Junction -Path node_modules -Target D:\2026Gadagada\frontend\node_modules | Out-Null
try {
    npm run typecheck
    npm test
    npm run build
} finally {
    (Get-Item node_modules).Delete()   # 只删除链接，不删除 ICT 的依赖
    if (Test-Path dist) { Remove-Item -Recurse -Force dist }
    Pop-Location
}
```

删除链接只能用上面的 `.Delete()`，不要对 `node_modules` 使用 `Remove-Item -Recurse`，否则可能删掉 ICT 的依赖。

跳过项（如无 CUDA）和失败项如实报告，不改写为通过。

## 6. 安全与提交

- 不提交凭证、`.env`、SSH 密钥、权重、检查点、原始数据、`node_modules/`、`dist/`。
- 外部输入在边界校验；禁止拼接 SQL/Shell；文件访问限制在受控根目录。
- 破坏性命令执行前说明影响。
- 提交遵循 Conventional Commits：`type(scope): 摘要`，一次提交一个逻辑变更。
