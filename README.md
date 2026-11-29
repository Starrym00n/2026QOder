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
本次比赛期间新增的单图推理闭环、前端页面与手动核对脚本由 Qoder 完成，过程记录见 `docs/qoder-process.md`。

## 公网演示（Qoder Sites）

- 链接：<https://bridge-inspection-demo-a2pe572vj8t.qoder.zone/>
- 演示为**静态站点**：`VITE_DEMO_MODE=true` 构建，识别页读取 `frontend/public/demo/` 中由冻结模型 R800-s43 预先计算的真实接口响应；页面明确标注“演示使用预先计算的结果；在线识别需本地启动后端”。
- 演示构建使用 hash 路由（`/#/recognition`），刷新子页面不依赖静态托管平台的 SPA 回退。
- 样例图为 `frontend/public/optical/concrete-specimen.webp`，已由用户确认可公开展示；结果由 `scripts/generate_demo_samples.py` 生成，清单记录模型 SHA-256 与生成时间。
- Qoder Sites 仅支持静态文件与 Deno Edge Functions，不能运行本仓库的 Python/FastAPI 后端；平台能力实测见 `docs/qoder-process.md`。

## 运行与测试

验证环境与命令以 `AGENTS.md` 第 5 节为准：复用本机 ICT 项目的虚拟环境，不在本仓库安装依赖。

```powershell
$env:PYTHONPATH = "$PWD\src"
$py = "D:\2026Gadagada\.venv\Scripts\python.exe"
& $py -m pytest -q -rs -p no:cacheprovider
& $py -m ruff check --no-cache src tests
& $py -m mypy src
```

前端在 `frontend/` 内临时链接 ICT 的 `node_modules` 后执行 `npm run typecheck`、`npm test`、`npm run build`。

### 静态演示构建与样例生成

演示默认关闭，本地联调行为不变。生成样例（脚本会核对权重 SHA-256，并用 FastAPI TestClient 在进程内调用真实推理接口）：

```powershell
$env:PYTHONPATH = "$PWD\src"
& $py scripts/generate_demo_samples.py
```

构建演示产物（平台不执行构建命令，需本地构建后上传 `frontend/dist`）：

```powershell
Push-Location frontend
$env:VITE_DEMO_MODE = "true"
npm run build
Pop-Location
```

`frontend/public/demo/manifest.json` 记录模型 SHA-256、生成时间、样例图许可说明与样例清单；页面指标仍统一读取 `assets/gadaseg/metrics.json`。

## 病害识别推理（GadaSeg-R@800）

模型为 YOLO11n-seg 十类实例分割，ONNX opset 17，**权重不入库**。部署时放置于：

```text
models/gadaseg-t10-r800.onnx
SHA-256 4f42dd591377217801631fd0e4b46d3258c961c07cf294c21edb183337d49722（v3.9 冻结部署模型 R800-s43）
```

后端在应用启动时尝试把权重复制到 `var/inference`、校验 SHA-256 并创建唯一的 CPU ONNX 会话。预热失败只写结构化日志（稳定错误码，不含路径），健康检查与训练接口照常启动，推理接口返回 `503`；不会在请求期静默降级。默认模型路径相对仓库根目录解析，可用 `XUNZHENG_MODEL_PATH` 覆盖，不依赖启动时所在目录。运行时需要 CPU 版 `onnxruntime` 与 OpenCV（letterbox 与掩膜上采样使用 `cv2.INTER_LINEAR`，以便与 Ultralytics 参照输出对齐）；两者已在验证环境中安装，本仓库不负责安装。

接口采用原始请求体，不引入 `python-multipart`：

```text
POST /api/v1/projects/{project_id}/inference?conf=0.25&device=cpu
Authorization: Bearer <token>
Content-Type: image/jpeg | image/png
<图片二进制>
```

- 限制：单张 10 MiB、4000 万像素（`MAX_IMAGE_PIXELS`），仅 JPEG/PNG；接口置信度下限 `0.05`（`MIN_DISPLAY_CONF`），评测口径 `0.001` 仅用于离线评价。
- 输出：`model_id`、权重 SHA-256 前 12 位、图片宽高；每个实例的 `class_id`、`class_name`、`score`、原图坐标 `bbox`，以及裁剪到外接框的 **LA 无损 PNG** 掩膜（base64，附带原图像素偏移 `x/y`）。背景 alpha=0、前景 alpha=255。
- 掩膜选择带透明通道的 PNG 而非多边形：保留空洞与像素边界、不做轮廓近似，前端可直接按 alpha 上色而不会把外接框填成实心矩形。
- 推理在事件循环之外的线程池串行执行，ONNX 会话按设备复用；`cuda` 不可用时返回错误，不静默回退 CPU。

手动核对（真实权重、真实样图，不作为 CI）：

```powershell
$env:PYTHONPATH = "$PWD\src"
& $py tools/manual_gadaseg_check.py var/sample-1.png var/sample-2.png var/sample-3.png
```

脚本先核对 SHA-256，再在 `var/manual-check/` 输出叠加图与不含掩膜字节的 JSON 摘要。

### 展示口径

- valid 最佳单模型 s43：Mask AP50 89.85%（ONNX）、M2 63.14%、弱类 M1 49.56%；3 seed 均值 88.86%（单 seed 88.80 / 89.85 / 87.94；T10 valid 247 张）。
- 冻结后一次性 test：Mask AP50 87.95%、M2 60.77%、弱类 M1 39.19%；相对原配置 M2 +2.10、弱类 M1 +9.39。页面同时展示 `test_once.required_caveats` 的全部说明。
- ONNX 延迟：7.04 ms/张（RTX 4090，batch1，P50，分段和 = 预处理+前向+后处理，不含读图）。
- 规模：2.84M 参数、9.6 GFLOPs。
- **实验室口径，非现场验收。**
- 页面指标直接读取 `assets/gadaseg/metrics.json`；CPU 与浏览器延迟未实测，页面不展示。

### 参数化量化估算

识别页新增“量化估算”面板：对每个类别的实例掩膜求并集后计算像素面积、骨架总长、主路径、平均/最大宽度与 PCA 方向，再按所选情景参数换算为物理估算。所有物理量均为参数化估算，不是实测值。

- 情景：手持/固定相机、机械臂近拍、无人机、爬壁/地面机器人、参照物比例尺；默认参照物比例尺，需在图上拖线或填写像素长度并输入真实长度。
- 误差区间按边界 ±1 px 与可调角度误差（默认 ±5°，仅机械臂倾角）推算；平均宽 = 面积 / 骨架总长，最大宽为距离变换直径近似。
- 平均宽小于 2 px 时判定当前尺度不足以量测宽度，只报告长度与面积。
- 演示样例暂无裂缝实例；面板显示“本图未检出裂缝”空状态并照常展示面状类面积估算。未设比例尺时仍显示像素面积占比。裂缝算法由合成图单元测试验证。
- 不新增后端接口或 npm 依赖；大掩膜几何计算在 Web Worker 中执行。

## 许可

- 推理产物由 Ultralytics YOLO11 训练并导出，Ultralytics 采用 **AGPL-3.0**（https://ultralytics.com/license）。公网部署与分发本服务时须遵守该许可；本仓库不包含训练代码与权重。
- `third_party/` 中 CGRSeg 为 Apache-2.0（含 SegFormer NVIDIA 许可例外），timm 为 Apache-2.0，许可证原文见 `third_party/`。