/** 稳定的前端错误码；与后端错误码区分前缀，便于定位来源。 */
export type ClientErrorCode =
  | 'NETWORK_UNAVAILABLE'
  | 'ENDPOINT_NOT_IMPLEMENTED'
  | 'CREDENTIALS_MISSING'
  | 'RESPONSE_INVALID'
  | 'CREDENTIALS_INVALID'
  | 'STORAGE_UNAVAILABLE'

/**
 * 携带稳定错误码的请求失败。
 *
 * `code` 用于界面分支与测试断言；`status` 仅在响应到达时存在。
 */
export class ApiError extends Error {
  readonly code: string
  readonly status: number | null
  readonly requestId: string | null

  constructor(code: string, message: string, status: number | null = null,
              requestId: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.requestId = requestId
  }

  /** 判断任意异常是否为已知错误码，供界面选择提示文案。 */
  is(code: string): boolean {
    return this.code === code
  }
}

/** 把未知异常收敛为 `Error`，避免界面直接渲染对象。 */
export function toMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const trace = error.requestId ? `；请求追踪 ID：${error.requestId}` : ''
    return `${error.message}（${error.code}）${trace}`
  }
  if (error instanceof Error) return error.message
  return '未知错误'
}
