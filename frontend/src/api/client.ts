import { ApiError } from './errors'
import type { ApiErrorBody } from './types'

/** 访问令牌的 sessionStorage 存储键；浏览器会话结束不等于服务端撤销令牌。 */
const TOKEN_KEY = 'xunzheng.operator-token'

/** 读取当前会话令牌；未登录时为 `null`。 */
export function readOperatorToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

/** 写入令牌；传 `null` 表示退出。 */
export function writeOperatorToken(token: string | null): void {
  if (token && !/^[\x21-\x7e]+$/.test(token)) {
    throw new ApiError('CREDENTIALS_INVALID', '令牌只能包含可打印的 ASCII 字符且不能包含空格')
  }
  try {
    if (token) sessionStorage.setItem(TOKEN_KEY, token)
    else sessionStorage.removeItem(TOKEN_KEY)
  } catch {
    throw new ApiError('STORAGE_UNAVAILABLE', '会话存储不可用，请允许本网站使用会话存储')
  }
}

/** 解析 `VITE_API_BASE_URL`；留空表示同源，开发期由 Vite 代理转发。 */
export function resolveBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL ?? ''
  return configured.replace(/\/+$/, '')
}

/** 请求参数。 */
export interface RequestOptions {
  readonly method: 'GET' | 'POST'
  readonly path: string
  readonly body?: unknown
  /** 原始二进制请求体；与 `body` 二选一，用于图片上传。 */
  readonly rawBody?: Blob
  /** `rawBody` 的媒体类型，写入 Content-Type。 */
  readonly contentType?: string
  /** 公开接口关闭鉴权，避免无效凭证影响健康检查。 */
  readonly authenticated?: boolean
  /** 可选取消信号，由调用方控制请求生命周期。 */
  readonly signal?: AbortSignal
}

/**
 * 调用后端并返回已解析的 JSON。
 *
 * 失败时统一抛出 `ApiError`：网络不可达、HTTP 状态异常、响应不是合法 JSON
 * 都映射到稳定错误码，界面只依赖错误码而不是异常文本。
 */
export async function requestJson<T>(options: RequestOptions): Promise<T> {
  const token = readOperatorToken()
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.rawBody !== undefined) {
    headers['Content-Type'] = options.contentType ?? 'application/octet-stream'
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
  }
  if (token && options.authenticated !== false) {
    if (!/^[\x21-\x7e]+$/.test(token)) {
      throw new ApiError('CREDENTIALS_INVALID', '令牌字符无效，请重新填写操作员令牌')
    }
    headers.Authorization = `Bearer ${token}`
  }

  let response: Response
  try {
    response = await fetch(`${resolveBaseUrl()}${options.path}`, {
      method: options.method,
      headers,
      body:
        options.rawBody ??
        (options.body === undefined ? undefined : JSON.stringify(options.body)),
      signal: options.signal ?? null,
      credentials: 'same-origin',
    })
  } catch (error) {
    if (options.signal?.aborted || isAbortError(error)) throw new DOMException('请求已取消', 'AbortError')
    throw new ApiError('NETWORK_UNAVAILABLE', '无法连接后端服务，请确认服务已启动')
  }

  const requestId = response.headers.get('X-Request-ID')
  if (!response.ok) {
    const body = await readErrorBody(response, options.signal)
    const code = body.error_code ?? `HTTP_${response.status}`
    throw new ApiError(body.error_code ?? `HTTP_${response.status}`,
      describeError(code, response.status), response.status, body.request_id ?? requestId)
  }

  if (response.status === 204) return undefined as T
  try {
    return (await response.json()) as T
  } catch (error) {
    if (options.signal?.aborted || isAbortError(error)) throw new DOMException('请求已取消', 'AbortError')
    throw new ApiError('RESPONSE_INVALID', '后端响应不是合法 JSON', response.status, requestId)
  }
}

/** 尽力读取错误体；解析失败不影响原始状态码。 */
async function readErrorBody(response: Response, signal?: AbortSignal): Promise<ApiErrorBody> {
  try {
    const body: unknown = await response.json()
    if (body === null || typeof body !== 'object' || Array.isArray(body)) return {}
    const fields = body as Record<string, unknown>
    return {
      error_code: typeof fields.error_code === 'string' ? fields.error_code : undefined,
      request_id: typeof fields.request_id === 'string' ? fields.request_id : undefined,
    }
  } catch (error) {
    if (signal?.aborted || isAbortError(error)) throw new DOMException('请求已取消', 'AbortError')
    return {}
  }
}

/** 跨浏览器识别取消错误，不依赖异常来自同一DOM实例。 */
function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === 'AbortError'
}

/** 优先按后端稳定错误码给出提示，未知错误回退HTTP状态。 */
export function describeError(code: string, status: number): string {
  const messages: Record<string, string> = {
    AUTH_NOT_CONFIGURED: '后端尚未配置操作员令牌，受保护接口已关闭',
    UNAUTHORIZED: '操作员令牌无效或已过期',
    PROJECT_FORBIDDEN: '当前令牌无权访问该项目',
    RECIPE_NOT_FOUND: '当前项目的训练配方不存在',
    DATASET_NOT_FOUND: '当前配方的数据集不存在',
    RECIPE_VERSION_CHANGED: '配方版本已变化，请重新校验计划',
    IMAGE_TYPE_UNSUPPORTED: '仅支持 JPEG 或 PNG 图片',
    IMAGE_TOO_LARGE: '图片超过 10 MiB 上限',
    IMAGE_PIXELS_EXCEEDED: '图片像素超过 4000 万上限',
    IMAGE_INVALID: '图片无法解码或已损坏',
    MODEL_UNAVAILABLE: '服务端未找到推理模型，请检查部署',
    WEIGHTS_HASH_MISMATCH: '模型校验失败，已拒绝加载',
    MODEL_SHAPE_INVALID: '模型输入输出形状与约定不符',
    MODEL_LOAD_FAILED: '模型加载失败',
    DEVICE_UNAVAILABLE: '请求的计算设备不可用',
    DEVICE_INVALID: '计算设备标识无效',
    ONNXRUNTIME_NOT_INSTALLED: '服务端缺少 onnxruntime 运行时',
    NUMPY_NOT_INSTALLED: '服务端缺少 numpy 运行时',
    OPENCV_NOT_INSTALLED: '服务端缺少 OpenCV 运行时',
    MODEL_NOT_READY: '推理模型尚未就绪',
    INFERENCE_PARAMETER_INVALID: '推理参数超出允许范围',
    INFERENCE_FAILED: '推理执行失败，请使用请求追踪 ID 排查',
    ROUTE_NOT_FOUND: '后端未提供该接口，请核对服务版本',
    METHOD_NOT_ALLOWED: '后端不支持该请求方法',
    INTERNAL_ERROR: '后端处理失败，请使用请求追踪 ID 排查',
  }
  return Object.hasOwn(messages, code) ? messages[code] : describeStatus(status)
}

/** 把后端状态码翻译成面向用户的中文说明。 */
export function describeStatus(status: number): string {
  switch (status) {
    case 401:
      return '操作员令牌无效或已过期'
    case 403:
      return '当前令牌无权访问该项目'
    case 404:
      return '接口或资源不存在'
    case 413:
      return '上传内容超过大小上限'
    case 415:
      return '上传内容类型不受支持'
    case 422:
      return '请求参数未通过校验'
    case 503:
      return '后端服务暂不可用，请稍后重试'
    default:
      return `后端返回异常状态 ${status}`
  }
}
