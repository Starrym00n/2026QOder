# Qoder 对话日志

### 2026-11-27 22:37 参照输出校准、推理接口与病害识别页

- 用户原文：

> 【背景】
> 仓库已有 ONNX 适配器（src/xunzheng_inference/adapters/onnx_seg.py、gadaseg.py，提交 ea6ae13）。新增了两份只读数据，内容不得修改：
> - tests/reference/gadaseg_t10_r800_ultralytics.json：用 Ultralytics 8.4.115 官方的预处理和后处理，对同一个 ONNX 跑出的推理结果。参数为 CPU、imgsz 800、conf 0.25、iou 0.7、retina_masks、掩膜阈值 0.5。共 5 张图、59 个实例。
> - assets/gadaseg/metrics.json：页面上展示用的指标，带出处。
> 继续遵守 AGENTS.md 和 .qoder/rules/contest.md，验证一律复用 ICT 环境。
>
> 【第一步：用参照输出校准适配器（先做这一步，通过后再往下）】
> 1. 新增 tests/test_gadaseg_reference.py：
>    - 图片从环境变量 GADASEG_REF_IMAGES 指定的目录读取，按文件名匹配，并先核对 image_sha256。
>    - 变量未设置或模型文件不存在时，用 pytest.skip 跳过，并写明原因。不得把图片复制进仓库。
> 2. 对每张图：
>    - 两边实例按类别分组，再按掩膜 IoU 贪心配对；
>    - 比较实例数、类别、score（差 ≤ 0.01）、bbox（各坐标差 ≤ 2 px）、掩膜面积（相对差 ≤ 3%）。
>    - 不符合时输出逐实例的差异表，不要为了通过而放宽阈值。
> 3. 如果有差异，先查清原因再改代码，可能的原因包括：letterbox 取整与填充、类别 NMS、掩膜上采样与裁剪顺序、阈值。原因和修改写进 docs/qoder-process.md。
> 4. 参照图都是 640×640，推理时会放大到 800，请确认缩放逻辑没问题。
> 本地运行方式：$env:GADASEG_REF_IMAGES="D:\Dataset\ICT\10类\concret(dst3975)\images\valid"
>
> 【第二步：推理接口】
> - POST /projects/{project_id}/inference。请求体直接放原始图片字节，Content-Type 为 image/jpeg 或 image/png，不引入 python-multipart。
> - 要校验 Content-Type、字节数上限和像素上限，并统一 EXIF 方向。沿用现有的令牌和项目权限校验。错误码保持稳定，错误信息里不暴露路径和堆栈。
> - 返回内容：model_id、模型 SHA 前 12 位、图片宽高，以及每个实例的 class_id、class_name、score、bbox（原图坐标）和掩膜。掩膜格式二选一（多边形或无损 PNG 的 base64），并说明选择理由。
> - 模型会话只在启动时创建一次，加载时校验 SHA 和输入输出 shape。CPU 是默认设备，指定的设备不可用时直接报错。
> - 测试用合成小模型或打桩会话，覆盖参数校验、权限、坐标还原和错误码，不加载真实权重。
>
> 【第三步：前端「病害识别」页面】
> - 上传图片后显示原图，叠加掩膜和框：按类别配色，可切换显示，可调置信度阈值（默认 0.25）。另附一张实例表格。
> - 同步 API 类型、错误映射和能力登记。叠加坐标复用 frontend/src/lib/ 里已有的坐标换算工具。
> - 页面上的指标只能从 assets/gadaseg/metrics.json 读取，并标明口径：
>   - 「T10 valid 247 张，实验室口径，非现场验收」；
>   - 「6.76 ms 为 RTX 4090 上的分段和」。
>   CPU 和浏览器的延迟没有实测，不要写。
> - 固定显示提示：「置信度不是结构安全概率，结果需人工复核」。
> - 补组件测试：上传状态、错误展示、阈值过滤、坐标换算。
>
> 【约束】
> - 每一步单独提交（Conventional Commits）。每步结束都运行 AGENTS.md 第 5 节的全部验证，如实报告通过、跳过和失败的项。
> - 不修改 tests/reference/ 和 assets/gadaseg/ 下的数据，不往 ICT 环境里装任何东西，不做 Qoder Sites 部署。
> - docs/qoder-process.md 里记下每一步的需求、关键对话、diff 摘要和测试输出。
>
> 【交付】
> 逐步给出：改动文件、运行命令、实际测试输出、跳过项及原因、未完成项。第一步的参照对比结果单独列表。

- 模式：Agent
- 执行摘要：先核对参照 JSON 结构，发现它只有 `mask_area_px`、没有掩膜像素；按用户随后确认的“同类别 + 框 IoU ≥ 0.5”配对。初始对比 58/59、25 个面积超差；定位到 Pillow 与 `cv2.INTER_LINEAR` 的 letterbox 差异，以及“先阈值后缩放/floor 裁框”的掩膜差异。改用 cv2、`scale_masks` 语义与 `ceil` 裁框后 59/59 通过。随后补齐响应 SHA 前缀、启动预热会话，并把页面指标改为读取 metrics.json、移除未实测 CPU 耗时。
- 改动文件：`src/xunzheng_inference/adapters/onnx_seg.py`、`src/xunzheng_backend/app.py`、`src/xunzheng_backend/inference.py`、`tests/test_gadaseg_reference.py`、`tests/fixtures/inference.py`、`tests/test_backend.py`、`tests/test_audit_regressions.py`、`tests/test_inference_api.py`、`frontend/src/views/RecognitionView.vue`、`frontend/src/api/{client,types}.ts`、`frontend/tests/RecognitionView.spec.ts`、`pyproject.toml`、`README.md`、`docs/qoder-process.md`
- 运行命令与结果：后端 `pytest` 64 passed / 9 skipped；`ruff` 通过；`mypy` 23 个文件通过；设置 `GADASEG_REF_IMAGES` 后参照测试 6 passed（5 图 59 实例全部通过）。前端 `vue-tsc` 通过；`vitest` 82 passed / 16 文件；`vite build` 通过。浏览器 822×772 实测上传与推理成功，指标卡正确，无“本次请求实测”，控制台无错误。
- 提交：`03daf60`、`e2d97f1`、`6775009`
- 未完成/待确认：参照无掩膜像素，只能验证面积；非方形图无参照数据；桌面宽屏布局未可视化验证；Qoder Sites 未部署。

### 2026-11-27 22:44 确认配对口径与参照限制

- 用户原文：

> 同意，按"同类别 + 框 IoU 贪心配对"来做，配对时要求框 IoU ≥ 0.5。比较项仍是：实例数、类别、score（差 ≤ 0.01）、bbox（各坐标差 ≤ 2 px）、mask_area_px（相对差 ≤ 3%）。
> - 先做探索性对比，输出逐实例的差异表：哪些没配上、哪些超出阈值，各自偏差多少。确认差异来源之前不要改实现。
> - 把参照数据缺少掩膜像素这一点写进 docs/qoder-process.md，说明这次对比只能验证掩膜面积，验证不了掩膜形状。
> - tests/reference/ 下的文件不要改。如果需要逐像素对比，告诉我，我来重新生成参照数据。

- 模式：Agent
- 执行摘要：按 IoU 0.5 重跑探索性对比并输出差异表；确认差异来自预处理插值与掩膜上采样顺序，再把原因、修复与限制写入过程文档。未修改 `tests/reference/` 与 `assets/gadaseg/`。
- 改动文件：见上一条
- 运行命令与结果：见上一条
- 提交：`03daf60`、`e2d97f1`、`6775009`
- 未完成/待确认：如需掩膜形状逐像素校验，需要用户重新生成带掩膜的参照数据。