/** 已实现接口的类型化封装；与 `capabilities.ts` 中的 `implemented` 项一一对应。 */

import { requestJson } from './client'
import type { HealthResponse, TrainingPlan, TrainingRecipe, TrainingRequest } from './types'

/** 读取进程存活状态；不声明数据库、缓存或对象存储已就绪。 */
export function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>({ method: 'GET', path: '/api/v1/health', signal,
    authenticated: false })
}

/** 列出项目获授权的训练配方；项目不在白名单时后端返回 403。 */
export function fetchTrainingRecipes(projectId: string,
                                     signal?: AbortSignal): Promise<TrainingRecipe[]> {
  const path = `/api/v1/projects/${encodeURIComponent(projectId)}/training-recipes`
  return requestJson<TrainingRecipe[]>({ method: 'GET', path, signal })
}

/** 校验训练计划；返回计划不代表任务已入队或已开始训练。 */
export function validateTrainingPlan(projectId: string, body: TrainingRequest,
                                     signal?: AbortSignal): Promise<TrainingPlan> {
  const path = `/api/v1/projects/${encodeURIComponent(projectId)}/training-plans/validate`
  return requestJson<TrainingPlan>({ method: 'POST', path, body, signal })
}
