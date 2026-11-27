/**
 * 前端关注接口的静态实现状态登记，包含现有接口与部分规格草案项。
 *
 * 后端目前实现了健康检查、训练配方列表、训练计划校验和单图推理四项。其余接口在
 * 设计稿里存在但代码尚未落地，前端必须显示“未实现”，不能返回空数组或
 * 示例数据让页面看起来已经工作。
 */

/** 单个接口的实现状态。 */
export type EndpointStatus = 'implemented' | 'pending'

/** 接口登记项。 */
export interface EndpointRecord {
  /** 稳定的接口标识，用于界面与测试引用。 */
  readonly id: string
  readonly method: 'GET' | 'POST'
  readonly path: string
  readonly summary: string
  readonly status: EndpointStatus
  /** 未实现时说明所属实施阶段，避免用户误以为功能故障。 */
  readonly stage?: string
}

/** 全部登记接口；先列已实现能力，再列待实现业务，不是完整规格副本。 */
export const ENDPOINTS: readonly EndpointRecord[] = [
  {
    id: 'health',
    method: 'GET',
    path: '/api/v1/health',
    summary: '进程存活状态',
    status: 'implemented',
  },
  {
    id: 'training-recipes',
    method: 'GET',
    path: '/api/v1/projects/{project_id}/training-recipes',
    summary: '项目获授权的训练配方',
    status: 'implemented',
  },
  {
    id: 'training-plan-validate',
    method: 'POST',
    path: '/api/v1/projects/{project_id}/training-plans/validate',
    summary: '校验训练计划',
    status: 'implemented',
  },
  {
    id: 'inference',
    method: 'POST',
    path: '/api/v1/projects/{project_id}/inference',
    summary: '单图病害实例分割',
    status: 'implemented',
  },
  {
    id: 'projects',
    method: 'GET',
    path: '/api/v1/projects',
    summary: '查询授权项目',
    status: 'pending',
    stage: '数据模型与文件链路',
  },
  {
    id: 'assets',
    method: 'GET',
    path: '/api/v1/projects/{project_id}/assets',
    summary: '资产查询与登记',
    status: 'pending',
    stage: '数据模型与文件链路',
  },
  {
    id: 'files',
    method: 'POST',
    path: '/api/v1/projects/{project_id}/files',
    summary: '批量上传与质量检查',
    status: 'pending',
    stage: '数据模型与文件链路',
  },
  {
    id: 'captures',
    method: 'POST',
    path: '/api/v1/projects/{project_id}/captures',
    summary: '登记采集信息',
    status: 'pending',
    stage: '数据模型与文件链路',
  },
  {
    id: 'inference-tasks',
    method: 'POST',
    path: '/api/v1/projects/{project_id}/inference-tasks',
    summary: '创建推理任务',
    status: 'pending',
    stage: '可靠任务机制',
  },
  {
    id: 'inference-task-list',
    method: 'GET',
    path: '/api/v1/projects/{project_id}/inference-tasks',
    summary: '分页查询推理任务',
    status: 'pending',
    stage: '可靠任务机制',
  },
  {
    id: 'inference-task-detail',
    method: 'GET',
    path: '/api/v1/inference-tasks/{task_id}',
    summary: '任务详情与结果引用',
    status: 'pending',
    stage: '可靠任务机制',
  },
  {
    id: 'prediction',
    method: 'GET',
    path: '/api/v1/inference-tasks/{task_id}/prediction',
    summary: '查询有效预测',
    status: 'pending',
    stage: '复核及报告后端',
  },
  {
    id: 'reviews',
    method: 'POST',
    path: '/api/v1/predictions/{prediction_id}/reviews',
    summary: '提交审核或掩膜修订',
    status: 'pending',
    stage: '复核及报告后端',
  },
  {
    id: 'reports',
    method: 'POST',
    path: '/api/v1/projects/{project_id}/reports',
    summary: '固定证据版本并生成报告',
    status: 'pending',
    stage: '复核及报告后端',
  },
]

/** 查找静态登记项；未登记返回 undefined，本函数不拦截网络请求。 */
export function findEndpoint(id: string): EndpointRecord | undefined {
  return ENDPOINTS.find((endpoint) => endpoint.id === id)
}

/** 判断接口是否被登记为已实现；不进行服务端实时探测。 */
export function isImplemented(id: string): boolean {
  return findEndpoint(id)?.status === 'implemented'
}
