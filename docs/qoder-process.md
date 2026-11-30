# Qoder 开发过程记录

本文件只记录在 Qoder 中实际发生的比赛期操作，用于天池作品帖“怎么用 Qoder 做出来的”。赛前已有基础见 `README.md` 的来源说明。

## 2026-11-27：接入 GadaSeg-R@800 单图推理闭环

### 需求

- 接入 T10 最佳模型 GadaSeg-R@800（YOLO11n-seg，十类实例分割，ONNX opset 17）。
- 打通“上传/选择图片 → 推理 → 掩膜与框叠加显示”的最小闭环。
- 不新增训练；权重只在 SHA-256 核对后使用。

### 先核对的事实

- 实际 ONNX 签名：输入 `images` `[1, 3, 800, 800]` float32；输出 `output0` `[1, 46, 13125]`、`output1` `[1, 32, 200, 200]`。46 = 4 框 + 10 类 + 32 掩膜系数；13125 = 100² + 50² + 25²。
- 类别分数已过 sigmoid；模型元数据为 Ultralytics 8.4.115、task=segment、stride=32。
- 权重 SHA-256：`69bd6bb5e321d0820e2a83bb9ff476c3923d505dd31a60618e006103c1872dbc`。
- 验证环境：`D:\2026Gadagada\.venv`，Python 3.11.7，onnxruntime 1.32.0（CPU）。

### 对话要点

- 先读 `AGENTS.md` 与 `.qoder/rules/contest.md`，确认复用 ICT 环境、不擅自安装依赖、不提交权重。
- 第一次检查发现 `onnxruntime` 装在全局 Python 而不是 ICT venv，按规则停止并说明，未自行安装或改用全局解释器。
- 运行时就绪后先读取真实输入/输出签名并汇报，再写适配器；未凭记忆猜测 shape。
- 明确采用原始请求体上传，避免引入 `python-multipart`；掩膜格式选择 PNG 并说明理由。

### 改动文件

- 推理：`src/xunzheng_inference/adapters/base.py`、`adapters/onnx_seg.py`、`registry.py`、`gadaseg.py`
- 后端：`src/xunzheng_backend/inference.py`、`app.py`
- 前端：`src/api/{client,endpoints,types,capabilities}.ts`、`src/router/routes.ts`、`src/layouts/AppShell.vue`、`src/lib/inferenceOverlay.ts`、`src/components/RecognitionOverlay.vue`、`src/views/RecognitionView.vue`
- 测试：`tests/test_onnx_seg.py`、`tests/test_inference_api.py`、`frontend/tests/{RecognitionView,recognitionOverlay}.spec.ts`、`frontend/tests/capabilities.spec.ts`
- 工具与文档：`tools/manual_gadaseg_check.py`、`README.md`、`docs/qoder-process.md`
- 依赖声明：`pyproject.toml` 的 `onnx` 可选组、`requirements-backend.lock`

### 关键决策

1. **掩膜用 PNG 而不是多边形**：实例掩膜可能包含孔洞和细裂缝，多边形近似会失真；裁剪到外接框后的 1-bit PNG 体积小，前端按偏移直接绘制。
2. **原始请求体上传**：接口接收 `image/jpeg`、`image/png` 字节，避免引入 `python-multipart`；服务端限制 10 MiB / 4000 万像素。
3. **注册表最小扩展**：新增 `register_instance_adapter`，只有显式登记为实例分割的适配器允许 `instance_segmentation` 与 `letterbox`；既有检测/语义分割约束不变。
4. **独立执行路径**：推理 Worker 由 HTTP 线程池调用，内部加锁串行执行；ONNX 会话按设备缓存，SHA 校验在加载前完成。
5. **不展示 test 集**：页面只展示给定的 T10 valid 口径与本次请求实测耗时。

### 代码变更

| 提交 | 内容 |
| --- | --- |
| `ea6ae13` | `feat(inference)`：ONNX 适配器、letterbox/逐类 NMS/掩膜还原、`gadaseg` 受控注册、注册表实例分割能力、9 个离线测试 |
| `5e468d5` | `feat(backend)`：`POST /projects/{project_id}/inference`、原始请求体读取、格式/大小/像素校验、线程池执行、13 个接口边界测试 |
| `d036f6b` | `feat(frontend)`：病害识别页、Canvas 掩膜/框叠加、类别筛选、API 类型与能力登记、7 个前端测试 |
| 本次文档提交 | 手动核对脚本、README 许可与口径、本记录 |

### 验证结果

后端（在仓库根目录，使用 ICT 环境）：

```powershell
$env:PYTHONPATH = "$PWD\src"
$py = "D:\2026Gadagada\.venv\Scripts\python.exe"
& $py -m pytest -q -rs -p no:cacheprovider
& $py -m ruff check --no-cache src tests
& $py -m mypy src
```

- `pytest`：63 passed，4 skipped（跳过项均为无 CUDA 的 GPU 用例）。
- `ruff`：All checks passed。
- `mypy`：Success: no issues found in 23 source files。

前端（临时链接 ICT `node_modules`，结束后删除链接与 `dist`）：

```powershell
npm run typecheck
npm test
npm run build
```

- `vue-tsc`：通过。
- `vitest`：16 个测试文件、81 个测试全部通过。
- `vite build`：成功；仅有既有的 OverviewView 大 chunk 提示。

真实模型接口烟测（本机 CPU，样图 `frontend/public/optical/concrete-specimen.webp` 转 PNG）：

- 首次请求：HTTP 200，模型加载约 346 ms，推理 `preprocess 17.4 / forward 51.6 / postprocess 20.9 / total 90.3 ms`。
- 第二次请求：HTTP 200，会话复用，`preprocess 18.9 / forward 53.0 / postprocess 4.9 / total 77.1 ms`。
- 3 个实例，掩膜为 `1` 模式裁剪 PNG，偏移与原图坐标一致。

浏览器实测（Qoder 内置浏览器，视口 822×772）：

- 设置会话后进入 `/recognition`，上传 2.943 MiB PNG。
- `POST /api/v1/projects/demo/inference?conf=0.25&device=cpu` 返回 200。
- 页面显示 3 个实例、掩膜着色与框标签；关闭“掩膜”后图像恢复原色且框保留；控制台无报错。
- 受内置浏览器不能调整视口限制，桌面宽屏布局未做可视化验证；移动断点已实测。

手动核对脚本：

```powershell
$env:PYTHONPATH = "$PWD\src"
& $py tools/manual_gadaseg_check.py var/ui-specimen.png
```

- 输出 `var/manual-check/ui-specimen-overlay.png` 与 `ui-specimen.json`。
- 因仓库内只有 1 张可公开使用的真实样图，未完成“3 张样图”人工核对；脚本支持一次传入多张。

### 未完成 / 待确认

- Qoder Sites 是否支持 Python 后端仍未核实；当前推理接口为本地可运行能力，公网部署方案待实测。
- 仅 1 张真实样图完成手动画像核对，未凑齐 3 张。
- 页面“CPU 耗时”是单次请求实测，不是基准；GPU 延迟沿用给定的 RTX 4090 口径。
- 既有问题（非本次引入）：`ManualView` 引用的 `/manual/*.png` 截图不在仓库；`pyproject.toml` 的 `testpaths` 含不存在的 `tools/dataset/tests`（当前 pytest 不受影响）。

## 2026-11-27：用 Ultralytics 参照输出校准适配器（第一步）

### 需求与数据

- 参照文件：`tests/reference/gadaseg_t10_r800_ultralytics.json`，只读。
- 5 张 640×640 验证图，共 59 个实例；图片由 `GADASEG_REF_IMAGES` 指向本地目录，不复制进仓库。
- **参照数据只有 `mask_area_px`，没有掩膜像素**，所以本次只能验证掩膜面积，验证不了掩膜形状。
- 配对口径：同类别 + 框 IoU ≥ 0.5 贪心；比较实例数、类别、score（≤0.01）、bbox（各坐标 ≤2 px）、掩膜面积（相对差 ≤3%）。

### 初始差异（未改实现前）

| 指标 | 结果 |
| --- | --- |
| 实例数 | ours 58 / ref 59，漏掉 1 个 class 0（score 0.3773） |
| score | 最大差 0.0319 |
| bbox | 最大坐标差 6.25 px（2 个实例超 2 px） |
| mask_area | 25/59 超 3%，最大相对差 17.62% |

逐图：10/10、5/6、30/30、6/6、7/7。

### 原因定位

1. **预处理插值不一致**：原实现用 Pillow `BILINEAR`，Ultralytics `LetterBox` 用 `cv2.resize(INTER_LINEAR)`。改用 OpenCV 后，59/59 的 score 与 bbox 与参照完全一致，漏检实例也恢复；确认差异来自插值，而不是 NMS 逻辑。
2. **掩膜处理顺序不一致**：原实现先在 200×200 上阈值、再裁剪、再用最近邻放大，面积系统性偏小。Ultralytics `retina_masks` 走 `process_mask_native`：先按 `scale_masks` 去 letterbox 填充并双线性上采样到原图，再 `logits > 0` 二值化，最后 `crop_mask`。改为同一顺序后面积一致。
3. **裁框取整**：`crop_mask` 从 `ceil(x1)` 开始、到 `ceil(x2)` 结束；原实现用 `floor(x1)`，多包含一行/列，仍有 5 个实例超 3%。改为 `ceil` 后全部通过。

### 修复与结果

- `src/xunzheng_inference/adapters/onnx_seg.py`：`letterbox_image` 改用 cv2；新增 `_upsample_mask`（`scale_masks` 语义）；掩膜裁框改用 `ceil`。
- `src/xunzheng_backend/app.py`：新增 `OPENCV_NOT_INSTALLED` → 503。
- `pyproject.toml`：`onnx` 可选组加入 `opencv-python-headless`。
- 新增 `tests/test_gadaseg_reference.py`：未设置环境变量或缺模型时 skip；设置后校验模型/图片 SHA，并输出逐实例差异表。

最终：**59/59 配对**，score 最大差 **0.000005**，bbox 最大差 **0.005 px**，掩膜面积最大相对差 **0.00%**。参照数据未修改。

### 验证命令与输出

```powershell
$env:PYTHONPATH = "$PWD\src"
$env:GADASEG_REF_IMAGES = "D:\Dataset\ICT\10类\concret(dst3975)\images\valid"
& $py -m pytest -q -s -p no:cacheprovider tests/test_gadaseg_reference.py
```

- 5 张图逐张 `ours=ref`，`pairs=10/6/30/6/7`；`6 passed`。
- 不设置 `GADASEG_REF_IMAGES` 时：`1 passed, 5 skipped`（跳过原因：未设置图片目录，不加载真实权重）。

### 未完成 / 待确认

- 参照缺少掩膜像素，无法逐像素验证掩膜形状；如需要，用户可重新生成带掩膜的参照数据。
- 本次只覆盖 640×640 方形图；非方形图的 letterbox 去填充逻辑已按 `scale_masks` 语义实现，但尚未有参照数据验证。

## 2026-11-27：推理接口补齐 SHA 与启动预热（第二步）

### 需求

- 响应增加模型 SHA-256 前 12 位。
- ONNX 会话改为应用启动时创建一次；CPU 为默认设备，指定设备不可用直接报错。
- 测试继续使用打桩会话，不加载真实权重。

### 改动

- `src/xunzheng_backend/inference.py`：响应新增 `model_sha256_prefix`；`InferenceWorker.warmup()` 在启动时加载默认 CPU 会话并注册权重。
- `src/xunzheng_backend/app.py`：lifespan 启动阶段调用 `warmup()`，失败则阻止启动；关闭阶段释放会话。
- `tests/fixtures/inference.py`：新增 `StubInference`，供不涉及推理的既有测试注入。
- `tests/test_backend.py`、`tests/test_audit_regressions.py`：所有进入 lifespan 的测试改用 `StubInference`，避免加载真实权重。
- `tests/test_inference_api.py`：打桩会话增加 `warmup`，断言启动已预热、响应含 SHA 前缀。
- `frontend/src/api/types.ts`：同步 `model_sha256_prefix` 字段。

### 验证

- 后端 `pytest`：64 passed，9 skipped（5 个参照用例因未设图片目录跳过，4 个 CUDA 用例跳过）。
- `ruff`：All checks passed；`mypy`：23 个源文件无问题。
- 前端 `vue-tsc`、`vitest`（81 个测试）、`vite build` 均通过。
- 说明：启动预热只针对默认 CPU；显式请求其他设备时由注册表按设备再创建一次会话。

## 2026-11-27：页面指标改为读取数据文件（第三步）

### 需求

- 病害识别页面的指标只能来自 `assets/gadaseg/metrics.json`，并标明：
  - “T10 valid 247 张，实验室口径，非现场验收”；
  - “6.76 ms 为 RTX 4090 上的分段和”。
- CPU 与浏览器延迟没有实测，页面不得展示。
- 补组件测试：上传状态、错误展示、阈值过滤、坐标换算。

### 改动

- `frontend/src/views/RecognitionView.vue`：
  - 直接导入 `assets/gadaseg/metrics.json`，均值、3 seed 单值、valid 张数、分段耗时、参数量、GFLOPs、SHA 前缀均从文件读取。
  - 删除“本次请求实测（CPU）”耗时块及对应样式，页面不再出现 CPU/浏览器延迟。
  - 保留固定提示“置信度不是结构安全概率，结果需人工复核”。
- `frontend/src/api/client.ts`：补充 `OPENCV_NOT_INSTALLED` 的前端错误文案。
- `frontend/tests/RecognitionView.spec.ts`：断言指标来自 JSON；新增“修改阈值后旧结果失效”用例；断言页面不出现“本次请求实测”。
- `README.md`：说明页面指标来源与不展示 CPU 延迟。

### 验证

- `vue-tsc`：通过。
- `vitest`：16 个文件、82 个测试通过（RecognitionView 5 个）。
- `vite build`：通过；仅有既有的大 chunk 提示。
- 浏览器实测（822×772）：指标卡显示 `Mask AP50 88.86%`、3 seed `88.80 / 89.85 / 87.94`、`T10 valid 247 张，实验室口径，非现场验收`、`6.76 ms 为 NVIDIA GeForce RTX 4090 上的分段和`；页面不存在“本次请求实测”；刷新后控制台无报错。
- 启动日志确认模型在 `Application startup complete` 之前加载完成（`model_loaded`）。

### 未完成 / 待确认

- 桌面宽屏布局仍受内置浏览器 822px 视口限制，未做可视化验证。
- 页面显示的 3 seed 单值为 ONNX 评价；指标文件 note 中的 PyTorch 均值为 88.86（87.94—89.86），页面未混用两个范围。

## 2026-11-27：修复掩膜被画成实心矩形（问题 1）

### 根因确认

- 后端内部掩膜为 mode `1`，响应直接保存为 1-bit PNG；该格式没有透明通道，背景是不透明黑色。
- 前端用 `globalCompositeOperation='source-in'` 按 alpha 上色，于是整个外接框都被填色。
- 用真实浏览器请求确认：修复前首个掩膜 152×287，透明像素为 0。

### 选型

采用 **A：后端输出 LA PNG**。理由是接口契约本身直接表达“哪些像素属于实例”，不依赖前端把亮度猜成透明度；内部仍保留 mode `1` 作为面积与参照对比口径。

### 改动

- `src/xunzheng_backend/inference.py`：新增 `encode_mask_png()`，把二值掩膜合成为 L+alpha 的 LA PNG（前景 255、背景 0），响应掩膜统一经此编码。
- `frontend/src/lib/inferenceOverlay.ts`：新增纯函数 `maskTint(classId, alpha, opacity)`；`RecognitionOverlay` 用它与 `source-in` 合成着色。
- `frontend/src/api/types.ts`、`README.md`：同步 LA/透明度契约说明。
- 测试：`tests/test_inference_api.py` 断言返回 PNG 为 LA、背景 alpha=0、前景 alpha=255、前景数等于原面积；`frontend/tests/recognitionOverlay.spec.ts` 断言 `maskTint` 的背景/前景/未知类别输出。

### 验证

- 后端 `pytest`：65 passed，9 skipped；参照测试 `6 passed`（59/59，score/bbox/面积均通过）。
- `ruff`、`mypy` 通过；前端 `vue-tsc`、`vitest` 83 passed、`vite build` 通过。
- 浏览器真实接口：第 1 个实例掩膜 219×294，alpha=255 为 37,975 像素、alpha=0 为 26,411、无半透明像素；37,975 与参照 `mask_area_px` 一致。

## 2026-11-27：修复缺模型或启动目录导致后端不可用（问题 2）

### 根因确认

- `create_app` 用相对路径 `models/gadaseg-t10-r800.onnx`，依赖启动目录；从其他目录启动会找不到模型。
- lifespan 中 `warmup()` 抛错会阻止整个应用启动，健康检查与训练接口一起不可用。
- `create_app` 文档注释仍写着“不在启动时加载模型”，与实际行为矛盾。

### 改动

- `src/xunzheng_backend/app.py`：新增 `PROJECT_ROOT` 与 `resolve_model_path()`；默认模型路径相对仓库根目录解析，可用 `XUNZHENG_MODEL_PATH` 覆盖（相对值仍基于仓库根目录）。
- 默认推理存储根也改为仓库根目录下的 `var/inference`，不依赖启动目录。
- lifespan：预热失败只记录 `stage_failed` / `stage=inference_warmup` / 稳定 `error_code`，不含路径；服务继续启动，推理接口仍按原映射返回 503。
- 修正 `create_app` 与 lifespan 文档注释。
- `README.md`：说明路径解析、环境变量与预热失败行为。
- 测试：新增缺模型启动、cwd 无关路径、环境变量覆盖三个用例。

### 验证

- 后端 `pytest`：68 passed，9 skipped；参照测试 `6 passed`（59/59）。
- `ruff`、`mypy` 通过；前端 `vue-tsc`、`vitest` 83 passed、`vite build` 通过。
- 缺模型测试：应用启动成功，`/health` 返回 200，推理返回 503 `MODEL_UNAVAILABLE`，日志含稳定错误码且不含临时路径。
- 从 `D:\2026QOder\var` 启动真实服务：`/health` 200，`POST /api/v1/projects/demo/inference` 200，确认不再依赖启动目录。

## 2026-11-27：修复大图/低阈值长时间占锁（问题 3）

### 根因确认

- `_upsample_mask` 对每个实例都先把 200×200 原型放大到原图分辨率再裁剪；4000 万像素时单张 float32 掩膜约 160 MB，最多 300 次。
- 接口允许 `conf=0.001`，评测口径会产生大量低分候选进入 Python 逐类 NMS；这些步骤都在 Worker 的全局锁内。
- 实测旧实现：6000×6000、30 实例（平均框 1728×1548），**1171.9 ms / 峰值 258.2 MB**；13,125 候选的 NMS **390.3 ms**。

### 改动

- `onnx_seg.py`：新增 `_mask_content_bounds()`，把去 letterbox 填充的区域算一次；`_upsample_mask()` 改为用 `cv2.warpAffine` 只在外接框目标网格内双线性采样，再 `logits > 0`。坐标映射与“整图 resize 后裁框”一致，输出缓冲按框大小分配。
- `gadaseg.py`：具名常量 `MIN_DISPLAY_CONF = 0.05`（低于此值噪声显著、候选与 NMS 时间激增；评测 0.001 仅离线使用）与 `MAX_IMAGE_PIXELS = 40_000_000`（覆盖常见桥检照片并限制解码/掩膜内存）。
- `xunzheng_backend`：接口与 Worker 都拒绝低于 0.05 的 conf；像素上限改用 `gadaseg.MAX_IMAGE_PIXELS`。
- 前端：阈值输入 `min=0.05`，提示说明评测 0.001 不对外开放；新增输入下限测试。

### 基准（6000×6000，30 实例，平均框 1728×1548）

| 版本 | 耗时 | 进程峰值工作集 | 说明 |
| --- | --- | --- | --- |
| 修改前（整图上采样） | 1171.9 ms | 258.2 MB | 每实例 6000×6000 float32 |
| 修改后（ROI 上采样） | 138.7 ms | 107.6 MB | 只分配框大小缓冲 |
| 进程基线 | — | 40.2 MB | 仅解释器与依赖 |

- 耗时约 **8.4×** 降低，峰值约 **2.4×** 降低。

### 结果一致性

- 参照 640×640 五图 59 实例：**59/59 通过**，score 最大差 0.000005、bbox 0.005 px、掩膜面积 **0.00%**。
- 6000×6000 线性 logits：27/14,392 像素差（IoU 0.998，面积差 0.19%），来自 `resize` 与 `warpAffine` 的固定点插值边界。
- 6000×6000 噪声 logits：44,797/3,727,204 像素差（IoU 0.988，面积差 0.011%）；参照阈值未放宽。

### 验证

- 后端 `pytest`：**71 passed，9 skipped**；参照测试 **6 passed**。
- `ruff`、`mypy` 通过；前端 `vue-tsc`、`vitest` **84 passed**、`vite build` 通过。
- NMS 未改算法；13,125 候选实测约 390 ms，conf 下限用于限制低分候选暴露。

### 未完成 / 待确认

- 全画幅框仍会分配接近整图大小的掩膜；这是“结果不变”前提下的下界。
- CUDA 未实测；NMS 仍是 Python 逐类实现，未做 C++/向量化替换。

## 2026-11-29：浏览器复核掩膜修复（第一步）

### 环境

- 后端：`XUNZHENG_API_TOKEN` 与 `XUNZHENG_PROJECTS=demo` 使用本地测试值，CPU 推理。
- 前端：`npm run dev`（5173），临时链接 ICT 的 `node_modules`；核对结束后停止两个服务并删除链接。
- 两张 T10 valid 图（640×640）：`-2023-04-03-154007_jpg.rf.a9ca…`（参照 31 实例）与 `-2023-03-29-154414_jpg.rf.4bb2…`（参照 10 实例）。

### 观察结果

- 31 实例图：页面显示 31 个实例，与参照实例数一致；隐藏外接框后可见 pipe、steel-joint、water stain 的掩膜沿实际形状着色，不再整框填色。
- 掩膜数据：在同一浏览器内调用该图推理接口，前 8 个实例的前景 alpha 面积 / 外接框面积 = 0.447–0.894，alpha 仅 0/255、无半透明，确认掩膜不是实心矩形。
- 显示切换：关闭“掩膜”后只剩框与标签；关闭“外接框”后只剩形状掩膜；标签位于框左上角，位置符合预期。
- 阈值：conf 从 0.25 调到 0.5 后旧结果被清空；重新识别实例数由 31 降为 24，符合阈值过滤。随后恢复 0.25。
- 10 实例图：页面显示 10 个实例，与参照一致；首个 pipe score 0.975、框 453,368,640,640，与参照 0.97534 / 453.01,368,640,640 一致。
- 控制台无应用报错；唯一警告来自核对脚本自身的 `getImageData` 未设 `willReadFrequently`，与应用无关。

### 截图（`var/` 不入库）

- `var/manual-check/step1-31-instances-overlay.png`
- `var/manual-check/step1-mask-off-boxes-on.png`
- `var/manual-check/step1-mask-on-boxes-off.png`
- `var/manual-check/step1-10-instances-overlay.png`

### 结论

- 掩膜按实际形状着色、框与标签位置正确、掩膜/外接框切换与阈值调整均正常；未发现需要修改的问题。

## 2026-11-29：参照测试增加逐像素掩膜 IoU（第二步）

### 改动

- `tests/test_gadaseg_reference.py`：新增 `decode_rle`（COCO 未压缩 RLE，列优先、从 0 游程开始，严格校验游程总长）、`full_mask`（把按框裁剪的掩膜按偏移贴回整图）、`mask_iou`；配对规则不变（同类别、框 IoU ≥ 0.5、贪心），新增每个配对实例掩膜 IoU ≥ 0.99 的断言，差异表新增“mask IoU”列；不引入 pycocotools。
- 新增 4 个不依赖权重的测试：固定游程图案、编码往返、非法游程拒绝、参照 RLE 解码面积与 `mask_area_px` 一致。

### 验证

- 解码器自检：5 张图 64 个实例，解码面积与参照 `mask_area_px` 全部一致（0 不符）。
- 真实对比（`GADASEG_REF_IMAGES` 指向 T10 valid）：`10 passed`（5 个逐图对比 + 5 个解码器/数据测试），64/64 配对。
- 每张图最小掩膜 IoU：10 实例图 **1.000000**、8 实例图 **1.000000**、31 实例图 **1.000000**、7 实例图 **1.000000**、8 实例图 **1.000000**。
- score 最大差 0.000005，bbox 最大差 0.005 px，掩膜面积最大相对差 0.00%。
- 全量后端：75 passed，9 skipped；`ruff`、`mypy` 通过。未放宽阈值，未修改参照数据。

## 2026-11-29：识别页指标区拆分并展示冻结后 test（第三步）

### 改动

- 新增 `frontend/src/components/MetricsPanel.vue`：指标只读 `assets/gadaseg/metrics.json`。
  - valid 改为“最佳单模型 s43”与“3 seed 均值”两列并列，并注明 ONNX 评价、同权重 PyTorch FP32 口径与“不跨模型/seed 挑单项”。
  - 新增“冻结后一次性 test”：Mask AP50、M2、弱类 M1，以及相对原配置的 M2 +2.10、弱类 M1 +9.39。
  - `test_once.required_caveats` 四条说明逐条完整展示，不使用折叠控件。
  - 延迟显示 7.04 ms 与 RTX 4090 分段和口径；规模、opset、SHA、许可均从文件读取。
- `frontend/src/views/RecognitionView.vue`：移除内嵌指标计算、模板与样式，改用 `<MetricsPanel>`；行数 856 → 740。
- `frontend/tests/MetricsPanel.spec.ts`：4 个用例覆盖 valid 并列、test 指标与 delta、四条 caveat 完整可读、延迟/规模与 metrics.json 一致。
- `README.md`：展示口径同步为 valid s43/3 seed、冻结后 test 与全部说明、7.04 ms 分段和。

### 验证

- `vue-tsc` 通过；`vitest` 17 个文件、88 个测试通过（新增 4 个）；`vite build` 通过，仅既有 OverviewView 大 chunk 提示。
- 浏览器实测（822×772）：面板显示 valid s43 89.85 / 63.14 / 49.56，3 seed 均值 88.86（88.80 / 89.85 / 87.94），test 87.95 / 60.77 / 39.19，delta +2.10 / +9.39，四条展示说明全部可见，延迟 7.04 ms 与 RTX 4090 分段和说明；控制台无报错。
- 截图 `var/manual-check/step3-metrics-panel.png`（不入库）。
- 后端未改，提交前复跑：75 passed，9 skipped；`ruff`、`mypy` 通过；参照测试 10 passed（64/64，min_mask_iou=1.000000）。

## 2026-11-29：Qoder Sites 能力实测与静态演示部署（第四步）

### 需求

- 在 2026-11-30 18:00 前把病害识别演示部署到 Qoder Sites，评委通过公网链接直接打开。
- 本轮允许部署；不改模型、参照数据、`metrics.json`；新增依赖须先询问。

### 第 0 步：Sites 能力实测

依据官方文档 `docs.qoder.cn` 与内置 `qoder.sites` 技能说明，并以实际发布验证：

| 项 | 实测结论 |
| --- | --- |
| ① 运行时 | 静态文件 + 可选 Deno Edge Functions（`functions/app/index.ts`）；**不能运行 Python/FastAPI**。 |
| ② 大小 | 本地打包器：50 MiB/文件、450 MiB Web 原始内容、50 MiB 部署产物、1 万文件/目录；本次 `dist` 5.6 MB、43 文件。11.7 MB 模型未上传（静态站没有 Python 运行时）。 |
| ③ 环境变量/密钥 | 支持应用 Secret（Sites 设置录入，值不可读回），仅 Edge Functions 读取；静态模式不使用。 |
| ④ 公网 | `update_access_policy` mode=public + `confirmPublic=true`；匿名 curl 返回 200，无需人工审批。 |
| ⑤ SPA 回退 | 首次以 `spa=true` 发布后，`/recognition` 刷新仍 404；改用 hash 路由（`/#/recognition`）后刷新正常。 |
| ⑥ 构建 | 平台不执行构建命令；本地 `npm run build` 后上传 `frontend/dist`。 |

发布通道：当前会话未挂载 Sites MCP；新建 Qoder 会话后获得 `plugin:sites:qoder_sites` 工具（`get_context`/`prepare_site`/`publish_site` 等），由该会话执行发布。

### 路线选择

选择 **路线 B（静态演示 + 预计算样例）**。理由：Sites 不支持 Python 后端；模型 11.7 MB 虽在大小限制内，但没有 Python/ONNX 运行时；截止时间优先保证“打开即用”。浏览器端 `onnxruntime-web` 需新增依赖并移植预处理/后处理，本轮不做，列为后续。

### 改动

- `scripts/generate_demo_samples.py`：核对 `metrics.json` 的模型 SHA-256；用 FastAPI TestClient 在进程内调用真实推理接口；对已确认样图做 3 个确定性裁切；把接口返回的 JSON **原样**写入 `frontend/public/demo/`；`manifest.json` 记录模型 SHA-256、生成时间、样图许可与样例清单。
- `frontend/src/demo/{config,catalog}.ts`：构建时开关（默认关闭）、清单/结果读取与边界校验。
- `RecognitionView.vue`：演示模式选择样例、载入预计算 JSON，复用叠加、类别筛选、实例表与指标；在线路径不变。
- `AppShell.vue` / `App.vue`：演示横幅、只读导航（仅识别页）、隐藏缺图的操作文档入口、无需令牌、页脚（AGPL-3.0、源码仓库、`metrics.json` 口径）。
- `router/index.ts`：演示构建使用 hash 路由；其他业务路由回到识别页。
- `MetricsPanel.vue`：演示时标注“预计算模型”。
- 测试：新增 `demoCatalog` 6 个、`RecognitionViewDemo` 3 个、路由 1 个；原有用例保留。

### 验证

- 后端：75 passed，9 skipped（5 个参照测试因未设 `GADASEG_REF_IMAGES` 跳过，4 个 CUDA 用例跳过）；`ruff`、`mypy` 通过；`ruff check scripts` 通过。
- 前端：`vue-tsc` 通过；`vitest` 19 文件 98 passed；`VITE_DEMO_MODE=true vite build` 通过，`dist` 5.6 MB、43 文件、无 source map。
- 本地 Chrome CDP（1440/390）：无横向溢出；样例切换、载入、掩膜开关正常；截图 `var/manual-check/local-demo-*.png`。
- 安全扫描：`dist` 无本机绝对路径、无 AK/SK/私钥/Bearer 长串、无权重；`XUNZHENG_API_TOKEN`/`XUNZHENG_PROJECTS` 仅为连接页/操作文档文案；`password`/`secret` 仅为输入框 type/class。报告 `var/manual-check/security-scan-dist.txt`。

### 部署

- 站点：<https://bridge-inspection-demo-a2pe572vj8t.qoder.zone/>
- 站点 ID：projectId `01a225c1-7e4b-75ae-8820-d04140daf99d`；siteId `01a225c1-7e4e-7a9d-9c7c-06fc1464419f`。
- 首次发布 actionId `9b8f36ec-0f2d-4dd7-a574-296c55f2234c`；hash 路由更新 actionId `98668ee0-1cc1-49e2-84aa-c8bc95b972cb`；隐藏操作文档入口更新 actionId `f3b6e1d0-75e0-4a0f-bc22-9605da676f5e`；三次均 `publication_completed`、`published=true`，访问模式 `public`。
- 平台设置：静态站点，无 Functions/数据库/Secret；`webDirectory=dist`；`spa=true`；hash 路由兜底。
- 线上核对：根路径 200，引用 `assets/index-t1AsqWx4.js`；该 JS 与本地 SHA-256 一致；`/demo/manifest.json` 200。

### 公网检查

- 电脑：1440×900 Chrome，首页、识别页、指标面板、hash 深链刷新均正常；截图 `var/manual-check/deploy-desktop.png`。
- 手机：390×844 CDP 模拟无横向溢出；用户用手机流量（关闭 Wi-Fi）打开确认正常；截图 `var/manual-check/deploy-mobile.png`。
- 首屏图片 1.65 MB，5 秒截图曾出现未加载完；12 秒后完整。图片加载完成后组件 `@load` 会重绘，未改代码。

### 未完成 / 待确认

- 浏览器端 `onnxruntime-web` 实时推理未做（需新增依赖并移植预处理/后处理），列为后续。
- 11.7 MB 单文件上限未单独构造测试；静态站不使用模型文件。
- 演示样例为已确认的墙面试块照片，模型输出以大面积 `repair` 为主；页面已注明框面积不代表病害面积、结果需人工复核。
- Qoder Sites 首次发布深链 404 已通过 hash 路由解决；若后续要 clean URL，需平台确认支持 SPA 回退后改回 history 路由。

## 2026-11-30：病害识别页参数化量化估算

本轮按 Qoder 技能约束阅读了 `.qoder/skills/vue-best-practices/SKILL.md`（含 reactivity、sfc、component-data-flow、composables 四个引用）、`.qoder/skills/frontend-design/SKILL.md` 与 `.qoder/skills/web-design-guidelines/SKILL.md`。只做软件展示，不接入真实设备，不新增 npm 依赖，不改后端、接口契约、`assets/gadaseg/metrics.json`、`tests/reference/`、`models/`。

### 第零步：拆分识别页（`18cf684`）

- 新增 `DemoSamplePicker.vue` 与 `ImageUploader.vue`，把演示样例选择区、上传区从 `RecognitionView.vue` 拆出；页面只保留状态协调。
- 行为与测试不变：`RecognitionView` 939 → 775 行；`vue-tsc` 通过，`vitest` 98 passed，`vite build` 通过。

### 第一步：像素几何量（`3484747`、`cead5a8`）

`frontend/src/lib/quantify/`：

- `mask.ts`：自行解析 base64 PNG 的 IHDR/IDAT/IEND，使用浏览器/Node 原生 `DecompressionStream('deflate')` 解压，支持 8 位 LA/RGBA、非隔行；按 alpha ≥ 128 判定前景。按 x/y 偏移贴回整图；同类实例先并集再统计，重叠像素只计一次；ROI 只保留矩形内像素。
- `geometry.ts`：
  - Zhang-Suen 细化；骨架总长取骨架图的**最小生成森林**长度（先正交边，再对角边 √2），避免交叉点把对角捷径重复计入；
  - 最长主路径取**像素最多的连通分量**，用两次 Dijkstra（8 邻域，对角 √2）求图直径；多块不连通掩膜不再产生 Infinity；
  - 最大宽度 = 2 × 精确欧氏距离变换（Felzenszwalb）最大内切半径，页面注明为近似口径；
  - 平均宽度 = 面积 / 骨架总长；方向为前景像素 PCA 长轴，归一到 [0, 180)。
- 阈值与常量：`DEFAULT_MIN_WIDTH_PX = 2`、`MIN_MEASURABLE_WIDTH_PX = 2`、`DEFAULT_ANGLE_ERROR_DEG = 5`。
- 类别规则（`classes.ts`）：crack 输出长度/最大宽度/平均宽度；exposed bar 与 fall-block/repair/stains/water stain 输出面积与占比，exposed bar 额外输出可见长度；pipe/steel-joint/seam 为构件类、不做病害量化；mark 归入“其他/待确认”，原因均在界面显示。

合成图误差（`tests/quantifyGeometry.spec.ts`，断言阈值写在测试中）：

| 合成图 | 期望 | 实测 | 误差/说明 |
| --- | --- | --- | --- |
| 40×3 水平线 | 面积 120、骨架 39、平均宽 3、最大宽 3、方向 0° | 面积 120、骨架 36、平均宽 3.33、最大宽 4、方向 0° | 端点被细化吃掉约 3 px（−7.7%）；宽度 +1 px；面积精确 |
| 45° 单像素线 | 骨架 39√2≈55.154、方向 45° | 55.154、45° | 长度误差 < 0.01 px；平均宽 0.73 px，低于 2 px 阈值 |
| 分叉 T 形 | 骨架 60、主路径 40 | 骨架 60、主路径 40 | 与解析值一致 |
| 40×20 带 10×10 空洞 | 面积 700、周长 160 | 700、160 | 精确 |
| 空掩膜 / 单像素线 | 零值 / 宽度不可测 | 零值 / 宽度不可测 | 门槛 2 px 生效 |

测试断言允许的误差：水平线骨架 35–40、平均宽 2.8–3.6、最大宽 3–5；斜线长度 ±2 px、方向 44–46°；分叉骨架 58–62、主路径 39–41 px。

### 第二步：设备情景与参数（`33747f2`）

`scenarios.ts` 集中定义情景、公式、字段范围、预设与导入导出：

| 情景 | 公式 | 示例预设 | 示例 mm/px |
| --- | --- | --- | --- |
| 手持/固定相机 | D·p/f | 手机近拍 0.3 m；固定相机 1 m | 0.0894；0.2875 |
| 机械臂近拍 | (D·p/f)/cosθ | 0.5 m、20° 倾角 | 0.1596（±5° 区间 0.1555–0.1655；±10° 为 0.1523–0.1732） |
| 无人机 | H·p/f | 5 m 近距；30 m 普查 | 1.4286；8.5714 |
| 爬壁/地面机器人 | D·p/f | 贴壁 0.4 m | 0.2000 |
| 参照物比例尺 | 真实长度/像素长度 | 自定义；示例 100 mm | 未填像素长度前不给出 |

- 所有预设均标注“示例参数，不对应具体设备型号”；无人机界面提示 H 是相机到受检表面的距离，不是飞行高度。
- 导入 JSON 校验 `schema_version`、情景、字段名、单位（字段名直接含 mm/px/°）、取值范围与角度误差 0–45°；不合法时逐项提示且不修改原状态。导出含 `schema_version`、情景、预设 ID、角度误差与参数。
- 误差区间：长度/面积按边界 ±1 px 传播；机械臂额外按倾角 ±误差传播；面积占比对分子分母同时换算并截断到 [0, 100%]。

### 第三步：展示（`6447ff3`，后续清理 `fix(frontend)`）

- 新增 `QuantifyPanel.vue`、`ScenarioForm.vue`、`ImageMeasureCanvas.vue`、`QuantifyResults.vue`；`RecognitionView.vue` 只引入面板并传 `result`/`imageUrl`，没有量化逻辑。
- 参照物比例尺支持在图上拖线（SVG 指针事件）并自动写入像素长度，也可手动输入像素长度；ROI 支持拖框或输入 x/y/宽/高。两者都有数字输入作为键盘替代。
- 结果按类别并列像素量（面积、骨架总长、主路径、平均/最大宽、方向）与物理估算（mm、mm²、%），附误差区间、分母口径、规则原因；未设比例尺时仍显示像素面积占比；宽度 <2 px 时只报告长度与面积并写明阈值。
- 预设对比表列出各情景 mm/px 与 2 px 对应物理宽度，说明近拍/普查各自适合的量级；CSV 导出含情景、参数 JSON、角度误差、mm/px、类别、规则、指标、估算值、上下限、单位、面积分母与估算说明。
- 像素几何在 `geometry.worker.ts` 中计算；无 Worker 的测试环境退回主线程。每次请求独立 Worker，过期请求按序号丢弃。
- 未检出裂缝时显示“本图未检出裂缝，长度与宽度估算不适用；面状类的面积估算照常显示”。

### 浏览器验证

用本机 Chrome 无头模式，经 CDP 在 1440 px 与 390 px 宽度实际操作（内置浏览器此时不可见）：

- 参照物比例尺：拖线 563.0 px + 真实长度 1000 mm → 1.78 mm/px；repair 面积 2,870,514.15 mm²（2,849,824.43–2,891,203.87），占比 98.73%（98.01–99.44%）。
- 情景切换：手机近拍 0.089 mm/px，无人机 30 m 8.57 mm/px，机械臂 0.5 m/20° 0.160 mm/px（±10° 区间 0.152–0.173）。
- ROI：400×300 = 120,000 px，分母切换为 ROI，占比 100%（98.83–100%）。
- 导入：越界 `pixelSizeMm=0.00001` 被拒绝并提示范围；合法相机参数导入后 0.288 mm/px、工作距离 1000 mm。
- CSV：点击“导出 CSV”成功下载，表头含情景、参数 JSON、mm/px、类别、规则、指标、上下限、单位、面积分母与估算说明。
- 切换样例 02/03 后结果随预计算 JSON 更新；样例 03 同时显示 repair 与 water stain，仍未检出裂缝并显示空状态。
- 控制台/未处理 Promise 异常：最终为 0。移动端 390 px 下结果表溢出为 0（已改为卡片式布局）。
- 截图（`var/` 不入库）：`quantify-desktop-scale.png`、`quantify-desktop-camera.png`、`quantify-desktop-roi.png`、`quantify-mobile-scale.png`。

### 返工记录

- 主路径曾为 `∞`：多块同类掩膜形成不连通骨架，Dijkstra 把不可达节点当最远点；改为最大连通分量后修复，并补测试（`cead5a8`）。
- ROI 传给 Worker 时是 Vue 响应式代理，触发 `DataCloneError`；改为传普通对象。
- 面积占比曾把 mm² 除以像素分母，量纲错误；改为分子分母都换算成物理面积，并将占比截断到 100%。
- 移动端 720 px 最小宽度表格被横向截断；改为 640 px 以下卡片式表格。
- CSV 锚点未挂到 DOM 且立即 revoke URL，下载不稳定；改为挂载后点击并延迟撤销。

### 验证结果

- `npm run typecheck`：通过。
- `npm test`：25 个文件、132 个测试通过（新增掩膜解码、几何、情景、结果视图与面板测试）。
- `npm run build`：通过；`VITE_DEMO_MODE=true npm run build`：通过；仅有既有 OverviewView 大 chunk 提示。
- `dist` 扫描：未发现 `local-test-token`、本机路径、`2026Gadagada` 或 `127.0.0.1:8000`。
- 后端未改，复跑 `pytest` 75 passed / 9 skipped；`ruff`、`mypy` 通过。
- 按 web-design-guidelines 自查：补表单 `name`/`autocomplete`、`:focus-visible`、图片宽高、数字等宽；拖拽均有数字输入替代，错误有 `role="alert"`，空状态与异步状态有说明。

### 演示样例与未完成

- **演示站暂无裂缝样例**；未伪造掩膜、未伪造识别结果、未新增样例。裂缝算法正确性由合成图测试证明，演示样例无裂缝时显示空状态。
- 本轮未重新发布 Qoder Sites；`VITE_DEMO_MODE=true` 构建已通过，等待确认后再发布并用手机流量复查公网链接。
- Worker 大图耗时未做基准；最长主路径取最大连通分量，多个同等大小裂缝时只报告其中最大一块；宽度为距离变换近似，不等同规范测点宽度。

## 2026-11-30：重新发布 Qoder Sites（量化面板上线）

- 构建：`VITE_DEMO_MODE=true npm run build` 通过（`vue-tsc` 无错误，25 文件 132 测试通过）；入口 `assets/index-C1Wylk33.js`。
- 发布：复用既有 Site（projectId `01a225c1-7e4b-75ae-8820-d04140daf99d`，siteId `01a225c1-7e4e-7a9d-9c7c-06fc1464419f`），actionId `5f4d634a-09b2-4272-8532-5efdeecbe5ae`，`webDirectory=dist`、`spa=true`；`get_publish_status` 返回 `published=true`、`readiness=publication_completed`，公网地址不变。
- 验证：发布前公网为旧构建（`index-DoMla0GV.js`，页面无“量化”字样）；发布后公网加载 `index-C1Wylk33.js`，页面含“量化估算”“比例尺”内容，桌面/手机宽度抽查正常。
- 此前“本轮未重新发布 Qoder Sites”一项至此关闭。

## 2026-11-30：演示站暗房美化（识别页与叠加视图）

### 设计方向

演示站统一为 /setup 登录页的深色暗房语言：炭黑摄影底、磨砂玻璃卡片、发丝白边、朱红信号点、衬线展示标题；面向巡检场景，叠加视图是唯一主角，结果一眼看懂，不新起风格。

读取并遵循的技能：`.qoder/skills/frontend-design/SKILL.md`、`.qoder/skills/web-design-guidelines/SKILL.md`、`.qoder/skills/vue-best-practices/SKILL.md`。

### 改动点

- **设计令牌**：把登录页写死的底色、玻璃面板、发丝边、阴影、模糊与动效时长提炼为 `tokens.css` 的 `--darkroom-*` / `--motion-*`；`AppShell` 在演示模式加 `.shell-darkroom`，映射语义色阶。深色只作用于静态演示；在线模式保留原浅色仪器外观，避免影响本地联调与既有测试口径。
- **演示外壳**：侧栏、顶栏、演示横幅、页脚、Toast 统一暗房表面；品牌标记改为描边，避免白底图标在深色下消失。
- **首屏层级**：PageHeader 标题使用登录页同款衬线体；安全提示与演示说明并排；左侧输入卡、右侧放大后的叠加视图；样例在 600–1100 px 横排，减少首屏滚动。
- **叠加视图工具条**：图例、掩膜/外接框开关、阈值输入合并为一条控制栏；类别筛选从实例表迁入图例，实例表保持只读。
- **面板质感**：输入卡、叠加视图、量化估算、实例表、模型口径统一为磨砂玻璃卡片；手机宽度关闭 `backdrop-filter` 以控性能。
- **可读性**：正文、次要、弱化文字与橙/翡翠强调色在深色底均 ≥ 4.5:1；“展示说明”四条提升到 12 px/1.6，完整展示。
- **标签避让**：新增纯函数 `layoutBoxLabels`，标签依次尝试框上方、框内、框下方与逐格错开，收在容器内；画布先描边再统一贴标签，避免互相覆盖。
- **入场动效**：复用 `useGsapScope`，输入卡、叠加视图、量化面板、底部两卡依次出现；减弱动态时不动画且内容保持可见；卸载时由作用域统一 revert。

### 类别配色与对比度自查

- 十类配色明度上调：`#ff6b45 / #f5a524 / #c084fc / #22d3ee / #34d399 / #facc15 / #fb7185 / #9aa7b8 / #60a5fa / #a3e635`，对深色面板最低对比 6.42:1；最近色对 exposed bar ↔ repair 的 RGB 距离 42.1，且有文字标签作第二编码。
- 正文 `#f8fafc` / 面板 `#12161e`：17.31:1；次要 `#cbd5e1`：12.20:1；弱化 `#94a3b8`：7.07:1；橙色强调 `#ff6b45`：6.42:1；翡翠 `#34d399`：9.42:1；主按钮深字/亮底 18.47:1。全部达标（≥ 4.5:1）。

### 截图（`var/manual-check/`，不入库）

- 改前：`beautify-before-1440.png`、`beautify-before-768.png`、`beautify-before-390.png`、`beautify-before-bottom-1440.png`
- 改后：`beautify-after-1440.png`、`beautify-after-768.png`、`beautify-after-390.png`、`beautify-after-bottom-1440.png`
- 交互：`beautify-masks-1440.png`（掩膜开）、`beautify-sample2-1440.png`（切换样例）、`beautify-quantify-1440.png`、`beautify-drag-1440.png`（比例尺拖线 639.5 px + 100 mm → 0.156 mm/px）
- 其他：`beautify-light-1440.png`（在线浅色模式）、`beautify-reduced-1440.png`（减弱动态）、`beautify-public-390.png` / `beautify-public-1440.png`（公网）
- 自查输出：`contrast-audit.txt`

### 验证结果

- `npm run typecheck`：通过。
- `npm test`：26 个文件、136 项通过（原 132 + 新增 4 项标签避让测试）。
- `npm run build`、`VITE_DEMO_MODE=true npm run build`：均通过；仅有既有 OverviewView 大 chunk 提示。
- 浏览器（无头 Chrome CDP）：1440/768/390 均无横向溢出；切换样例、掩膜/外接框开关、键盘 Space 切换、阈值锁定、量化面板拖线与估算更新、指标面板完整显示均正常；控制台报错 0。
- 减弱动态：入口 `opacity=1`、`transform=none`，内容不会停留在隐藏状态。
- `dist` 扫描：无本机路径、AK/SK、私钥或长 Bearer 串；`XUNZHENG_*` 仅为 UI 文案。

### 发布

- `VITE_DEMO_MODE=true` 构建入口 `assets/index-G3x390os.js`，44 个文件、5.6 MB。
- 复用既有 Site（projectId `01a225c1-7e4b-75ae-8820-d04140daf99d`，siteId `01a225c1-7e4e-7a9d-9c7c-06fc1464419f`），actionId `136b3df5-2def-41a0-a292-bb51a801d634`；`get_publish_status` 返回 `published=true`、`readiness=publication_completed`，公网地址不变。
- 公网验证：入口 hash 为 `index-G3x390os.js`；无头浏览器在 1440/390 宽度加载 `/#/recognition`，暗房界面与预计算结果正常，无横向溢出。
- 未完成：无法从本机模拟手机流量，手机蜂窝网络复测需用户执行；样例许可与指标口径未改。

### 提交

- `96019c1` style(frontend): 统一暗房设计令牌
- `f118cd6` fix(frontend): 外接框标签避让
- `ff55396` style(frontend): 识别页暗房布局与入场动效

## 2026-11-30：识别页可读性修复（样例重生成阻塞、版式重排）

### 第一部分：重新生成演示样例（未执行，阻塞）

- `var/demo-input/` **不存在**。按任务要求停止样例生成，未使用 T10 数据集、网络图片或旧墙面试块替代，未修改 `frontend/public/demo/` 下任何样例、manifest 或掩膜。
- 因此“裂缝被识别成 repair、面积占比 98.73%”的可信度问题仍在；本轮不伪造新样例，也不调阈值美化结果。
- 现有样例实例统计（未变化，供追查）：sample-01 1280×720，repair 3 个（最高 0.946）；sample-02 1100×800，repair 3 个（最高 0.921）；sample-03 900×700，repair 2 个（最高 0.873）、water stain 1 个（最高 0.339）。三张均未检出 crack。
- 原计划的 WebP 缩略图、来源/许可日期/模型 SHA 清单更新均未执行；待提供照片后重跑 `scripts/generate_demo_samples.py`（conf 0.25）并补缩略图。

### 第二部分：排版修复

1. **量化两栏失衡**：情景/参数压成顶部一行，下方左为比例尺画布、右为估算结果；左右高度接近。
2. **结果表横向滚动**：改为每类一张结果卡片，像素量 / 物理估算 / 口径三区并排，长说明放卡片底部；桌面与手机均无横向滚动。
3. **比例尺画布留白**：画布按图片原始宽高比设置 `aspect-ratio`，宽度铺满容器、高度跟随图片，不再固定矮框导致上下大片空白。
4. **演示导航**：演示模式收起左侧工位轨，品牌与“预计算演示 · STATIC”状态移入顶部栏，主内容获得整宽。
5. **吸附遮挡**：工作区文章/标题设置 `scroll-margin-top`，锚点滚动避开吸附顶栏；实测跳到量化面板时标题完整可见。
6. **最大宽度**：去掉侧栏后内容区放宽到 1440 px，左右内边距一致（桌面 28 px），不再出现单侧空洞。
7. **重复信息**：演示横幅只保留“结果为冻结模型预计算；在线识别需本地启动后端”；顶栏只保留状态；页面说明只保留“样例图已确认可公开展示”；量化估算只保留一句“估算值，不是实测值”；安全提示保留。
8. **等待文案**：“等待比例尺”三行说明改为“设置比例尺后显示。”。

### 验证

- `vue-tsc` 通过；`vitest` 26 文件 **137 通过**（新增结果卡片布局测试）；常规与 `VITE_DEMO_MODE=true` 构建通过。
- 无头 Chrome CDP：1440/768/390 无横向溢出；载入样例、掩膜/外接框切换、比例尺拖线（641.8 px + 100 mm → 0.156 mm/px）与 CSV 导出可用；控制台报错 0。
- 截图（`var/manual-check/`，不入库）：`fix-layout-first-1440/768/390.png`、`fix-layout-quantify-1440/768/390.png`、`fix-layout-drag-1440.png`；对比改前 `beautify-after-1440/768/390.png`、`beautify-quantify-1440.png`。
- 对比度沿用上一轮审计：正文 17.31:1、弱化 7.07:1、橙/翡翠 6.42/9.42:1；键盘焦点、图片 alt、按钮名称未变。

### 发布

- `VITE_DEMO_MODE=true` 构建入口 `assets/index-CZdMqfn6.js`；actionId `4066b597-eb76-4c7d-be52-32a92ae6c0a2`。
- 发布结果：`published=true`、`readiness=publication_completed`，公网入口 `index-CZdMqfn6.js`，原链接不变；手机流量复测仍待用户执行。

### 补充：demo-input 接入后重新生成样例（2026-11-30）

`var/demo-input/` 随后由用户放入 3 张已确认可公开展示的 640×640 照片。用 `scripts/generate_demo_samples.py`（已改为目录模式）经进程内 FastAPI/ONNX 真实推理，conf 0.25、device cpu，逐图原样保存响应并生成 WebP 缩略图；未裁切、未手改掩膜、未筛选或调阈值。

| 样例 | 来源（var/demo-input） | 实例统计（最高置信度） | 说明 |
| --- | --- | --- | --- |
| sample-01 裂缝特写 | `-2023-04-11-110517_jpg.rf.fbf7ccd092d389b9dfe61da755bf710a.jpg` | crack 2（0.632） | 检出 crack 2 个（最高 0.632）。 |
| sample-02 预埋件与裂缝 | `-2023-04-11-111648_jpg.rf.5646737b9ef21a9a33b2622727083f28.jpg` | steel-joint 1（0.954）；crack 2（0.745） | 检出 steel-joint 1 个（最高 0.954）；crack 2 个（最高 0.745）。 |
| sample-03 接缝与破损区 | `-2023-04-11-113138_jpg.rf.7a9cf59e0238302b955ef25e40bcd8ac.jpg` | seam 1（0.945）；fall-block 1（0.907） | 检出 seam 1 个（最高 0.945）；fall-block 1 个（最高 0.907）。 |

- manifest：`generated_at=2026-11-30T09:37:21+00:00`，模型 `gadaseg-t10-r800` SHA-256 `4f42dd59…9722`，`conf=0.25`，`device=cpu`；每张图记录 `source_file`、`license`、`license_confirmed_at=2026-11-30` 与 `thumbnail`。
- 缩略图：`frontend/public/demo/thumbs/sample-0{1,2,3}.webp`，长边 480 px，仅样例卡片使用；叠加与量化仍读原图。
- 前端：`DemoSample` 增加可选 `thumbnail`，样例卡优先使用缩略图；缺失时回退原图。
- 验证：`vue-tsc` 通过；`vitest` 26 文件 137 通过；`VITE_DEMO_MODE=true npm run build` 通过；1440/768/390 无横向溢出；三张样例均可载入，掩膜与外接框与图对齐；比例尺拖线 320.1 px + 100 mm → 0.313 mm/px；CSV 按钮点击正常；控制台报错 0。
- 截图（`var/manual-check/`，不入库）：`fix-samples-1440/768/390.png`、`fix-samples-sample2-1440.png`、`fix-samples-sample3-1440.png`、`fix-samples-masks-1440.png`、`fix-samples-drag-1440.png`。
- 发布：actionId `65f14045-b8ee-4572-a9c7-c398be31555a`，入口 `assets/index-GX2bPjBS.js`。
- 发布结果：`published=true`、`readiness=publication_completed`，入口 hash 与构建一致（`index-GX2bPjBS.js`），公网原链接不变；手机蜂窝流量复测待用户执行。

## 2026-11-30：识别页再收紧（去顶栏编号与空白优化）

- 顶栏：演示模式删除“04 /”工位编号与斜杠，只保留品牌、页面名与预计算状态；移除重复的演示横幅，状态只在顶栏出现。
- 首屏：安全提示与许可说明并入左栏，与样例卡同一列；减少页面间距与标题底边距。
- 叠加区：高度固定为 560 px（平板 420、手机 300），不再被图片比例拉成近千像素正方形；类别图例移到右侧栏，宽屏填满空位，窄屏转为画布上方横排。
- 量化估算：桌面隐藏重复的情景长说明，情景/参数压成紧凑行；ROI 控件移到结果列，平衡左右高度。
- 底部：实例清单横跨整行，模型口径改为三栏并排，去掉高瘦右栏造成的大片空白。
- 验证：`vue-tsc` 通过；`vitest` 26 文件 137 通过；常规与 `VITE_DEMO_MODE=true` 构建通过；1440/768/390 无横向溢出；公网入口 `index-BlHElzN_.js`。
- 截图（`var/manual-check/`，不入库）：`beautify-optimize-before-1440.png`、`beautify-optimize-after3-1440.png`、`beautify-optimize-v2-1440.png`、`beautify-optimize-v2-768.png`、`beautify-optimize-v2-390.png`、`beautify-optimize-public-390.png`。
- 发布：actionId `01feacb9-24c4-46e6-b095-58ff5f8d4f19`，`published=true`、`readiness=publication_completed`。
