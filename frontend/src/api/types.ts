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

/** 客户端读取的可选错误字段；部分后端鉴权错误另使用 detail。 */
export interface ApiErrorBody {
  readonly error_code?: string
  readonly request_id?: string
}
