/**
 * 后端契约类型。
 *
 * 仅收录 `src/xunzheng_backend` 当前实际暴露的字段；`spec.md` 第 4、7 章中
 * 尚未实现的实体不在此虚构，避免前端出现与后端不一致的“看起来可用”的类型。
 */

/** `GET /api/v1/health` 的响应。 */
export interface HealthResponse {
  readonly status: string
  /** 当前建设阶段，例如 `foundation`。 */
  readonly stage: string
  /** 训练派发状态，`not_configured` 表示尚未接入可靠任务链路。 */
  readonly training_dispatch: string
}

/** 项目获授权的训练配方；不含权重路径等内部信息。 */
export interface TrainingRecipe {
  readonly recipe_id: string
  readonly model_id: string
  readonly model_version: string
}

/** 前端当前支持的设备选项；仅为后端 Device 契约的子集。 */
export type TrainingDevice = 'cpu' | 'cuda:0'

/** 训练计划校验请求。 */
export interface TrainingRequest {
  readonly schema_version: '1.0'
  readonly recipe_id: string
  readonly dataset_id: string
  readonly device: TrainingDevice
  readonly epochs: number
  readonly batch_size: number
  readonly learning_rate: number
  readonly seed: number
}

/** 已校验的计划；不代表任务已入队或模型已运行。 */
export interface TrainingPlan {
  readonly schema_version: '1.0'
  readonly run_id: string
  readonly project_id: string
  readonly request: TrainingRequest
  readonly model_id: string
  readonly model_version: string
}

/** 裁剪到外接框的 LA PNG；背景 alpha=0、前景 alpha=255，`x/y` 为原图像素偏移。 */
export interface InferenceMask {
  readonly encoding: 'png-base64'
  readonly x: number
  readonly y: number
  readonly width: number
  readonly height: number
  readonly data: string
}

/** 单个病害实例；框为原图坐标，置信度不代表结构安全概率。 */
export interface InferenceInstance {
  readonly class_id: number
  readonly class_name: string
  readonly score: number
  readonly bbox: readonly [number, number, number, number]
  readonly mask: InferenceMask
}

/** `POST /projects/{project_id}/inference` 的响应。 */
export interface InferenceResponse {
  readonly schema_version: '1.0'
  readonly model_id: string
  readonly model_version: string
  /** 权重 SHA-256 前 12 位，便于核对加载的模型。 */
  readonly model_sha256_prefix: string
  readonly device: string
  readonly image: { readonly width: number; readonly height: number }
  readonly conf: number
  readonly iou: number
  readonly max_det: number
  readonly instances: readonly InferenceInstance[]
  readonly timings_ms: Readonly<Record<string, number>>
}

/** 客户端读取的可选错误字段；部分后端鉴权错误另使用 detail。 */
export interface ApiErrorBody {
  readonly error_code?: string
  readonly request_id?: string
}
