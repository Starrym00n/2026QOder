import { ApiError } from '@/api/errors'
import type { InferenceResponse } from '@/api/types'

/**
 * 静态演示清单与预计算结果的读取。
 *
 * 清单和 JSON 由 `scripts/generate_demo_samples.py` 用真实后端生成；
 * 浏览器只读取 `public/demo/` 下的静态文件，不访问后端。外部 JSON
 * 在边界做最小结构校验，避免清单损坏时界面出现半截数据。
 */

/** 单个演示样例；`result` 为接口原始响应文件名。 */
export interface DemoSample {
  readonly id: string
  readonly title: string
  readonly description: string
  readonly image: string
  /** 仅样例卡片使用的 WebP 缩略图；缺失时回退到原图。 */
  readonly thumbnail?: string
  readonly result: string
  readonly width: number
  readonly height: number
  readonly instance_count: number
}

/** 演示清单；模型 SHA 与生成时间用于页面标注。 */
export interface DemoManifest {
  readonly schema_version: 1
  readonly generated_at: string
  readonly model: {
    readonly id: string
    readonly version: string
    readonly sha256: string
    readonly sha256_prefix: string
  }
  readonly source: {
    readonly file: string
    readonly sha256: string
    readonly license: string
  }
  readonly conf: number
  readonly device: string
  readonly note: string
  readonly samples: readonly DemoSample[]
}

/** 拼接 `/demo/` 下的静态文件地址，兼容非根部署路径。 */
export function demoAssetUrl(file: string): string {
  const base = import.meta.env.BASE_URL.endsWith('/')
    ? import.meta.env.BASE_URL
    : `${import.meta.env.BASE_URL}/`
  return `${base}demo/${file}`
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function readString(source: Record<string, unknown>, key: string): string {
  const value = source[key]
  if (typeof value !== 'string' || value.length === 0) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示清单字段缺失，请重新生成样例')
  }
  return value
}

function readSample(value: unknown): DemoSample {
  if (!isRecord(value)) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示样例条目格式不正确')
  }
  const width = value.width
  const height = value.height
  const count = value.instance_count
  if (
    typeof width !== 'number' ||
    typeof height !== 'number' ||
    typeof count !== 'number' ||
    width <= 0 ||
    height <= 0
  ) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示样例尺寸缺失')
  }
  const thumbnail = value.thumbnail
  const sample: DemoSample = {
    id: readString(value, 'id'),
    title: readString(value, 'title'),
    description: readString(value, 'description'),
    image: readString(value, 'image'),
    result: readString(value, 'result'),
    width,
    height,
    instance_count: count,
  }
  if (typeof thumbnail === 'string' && thumbnail.length > 0) {
    return { ...sample, thumbnail }
  }
  return sample
}

/** 读取并校验演示清单；失败抛出稳定错误码。 */
export async function loadDemoManifest(signal?: AbortSignal): Promise<DemoManifest> {
  let response: Response
  try {
    response = await fetch(demoAssetUrl('manifest.json'), { signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError('DEMO_MANIFEST_UNAVAILABLE', '演示清单加载失败，请检查网络后刷新')
  }
  if (!response.ok) {
    throw new ApiError(
      'DEMO_MANIFEST_UNAVAILABLE',
      '演示清单不存在，请先运行 scripts/generate_demo_samples.py',
      response.status,
    )
  }
  const body: unknown = await response.json()
  if (!isRecord(body) || body.schema_version !== 1) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示清单版本不受支持')
  }
  if (!isRecord(body.model) || !isRecord(body.source) || !Array.isArray(body.samples)) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示清单结构不正确')
  }
  const samples = body.samples.map(readSample)
  if (samples.length === 0) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示清单没有样例')
  }
  const conf = body.conf
  if (typeof conf !== 'number' || conf < 0.05 || conf > 1) {
    throw new ApiError('DEMO_MANIFEST_INVALID', '演示清单置信度无效')
  }
  return {
    schema_version: 1,
    generated_at: readString(body, 'generated_at'),
    model: {
      id: readString(body.model, 'id'),
      version: readString(body.model, 'version'),
      sha256: readString(body.model, 'sha256'),
      sha256_prefix: readString(body.model, 'sha256_prefix'),
    },
    source: {
      file: readString(body.source, 'file'),
      sha256: readString(body.source, 'sha256'),
      license: readString(body.source, 'license'),
    },
    conf,
    device: readString(body, 'device'),
    note: readString(body, 'note'),
    samples,
  }
}

/** 读取单个样例的预计算响应，并校验最小契约。 */
export async function loadDemoResult(
  sample: DemoSample,
  signal?: AbortSignal,
): Promise<InferenceResponse> {
  let response: Response
  try {
    response = await fetch(demoAssetUrl(sample.result), { signal })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError('DEMO_RESULT_UNAVAILABLE', '演示结果加载失败，请检查网络后重试')
  }
  if (!response.ok) {
    throw new ApiError('DEMO_RESULT_UNAVAILABLE', '演示结果文件缺失', response.status)
  }
  const body: unknown = await response.json()
  if (
    !isRecord(body) ||
    body.schema_version !== '1.0' ||
    !Array.isArray(body.instances) ||
    !isRecord(body.image) ||
    typeof body.image.width !== 'number' ||
    typeof body.image.height !== 'number'
  ) {
    throw new ApiError('DEMO_RESULT_INVALID', '演示结果结构不正确')
  }
  return body as unknown as InferenceResponse
}
