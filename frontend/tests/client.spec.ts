import { beforeEach, describe, expect, it, vi } from 'vitest'

import { describeStatus, readOperatorToken, requestJson, resolveBaseUrl,
  writeOperatorToken } from '@/api/client'
import { ApiError } from '@/api/errors'

/** 构造一个最小 Response，避免测试依赖真实网络。 */
function jsonResponse(body: unknown, init: ResponseInit = {}): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
}

describe('凭证存储', () => {
  beforeEach(() => {
    sessionStorage.clear()
  })

  it('写入后可以读回令牌', () => {
    writeOperatorToken('token-a')
    expect(readOperatorToken()).toBe('token-a')
  })

  it('写入 null 清除令牌', () => {
    writeOperatorToken('token-a')
    writeOperatorToken(null)
    expect(readOperatorToken()).toBeNull()
  })
})

describe('resolveBaseUrl', () => {
  it('去掉末尾斜杠，便于拼接路径', () => {
    expect(resolveBaseUrl()).toBe('')
  })
})

describe('requestJson', () => {
  beforeEach(() => {
    sessionStorage.clear()
    vi.unstubAllGlobals()
  })

  it('携带 Bearer 令牌并返回解析后的 JSON', async () => {
    writeOperatorToken('secret-token')
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ status: 'ok' }))
    vi.stubGlobal('fetch', fetchMock)

    const result = await requestJson<{ status: string }>({ method: 'GET', path: '/api/v1/health' })

    expect(result).toEqual({ status: 'ok' })
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer secret-token')
  })

  it('未设置令牌时不发送 Authorization 头', async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({}))
    vi.stubGlobal('fetch', fetchMock)

    await requestJson({ method: 'GET', path: '/api/v1/health' })

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit]
    expect((init.headers as Record<string, string>).Authorization).toBeUndefined()
  })

  it('网络失败映射为 NETWORK_UNAVAILABLE', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('failed')))

    await expect(requestJson({ method: 'GET', path: '/api/v1/health' })).rejects.toMatchObject({
      code: 'NETWORK_UNAVAILABLE',
    })
  })

  it('HTTP 错误保留后端错误码与追踪 ID', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        jsonResponse(
          { error_code: 'PROJECT_FORBIDDEN', request_id: 'req-1' },
          { status: 403, headers: { 'X-Request-ID': 'req-1' } },
        ),
      ),
    )

    const error = await requestJson({ method: 'GET', path: '/api/v1/projects/x/assets' }).catch(
      (caught: unknown) => caught,
    )

    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).code).toBe('PROJECT_FORBIDDEN')
    expect((error as ApiError).status).toBe(403)
    expect((error as ApiError).requestId).toBe('req-1')
  })

  it('响应不是合法 JSON 时映射为 RESPONSE_INVALID', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('<html>', { status: 200 })),
    )

    await expect(requestJson({ method: 'GET', path: '/api/v1/health' })).rejects.toMatchObject({
      code: 'RESPONSE_INVALID',
    })
  })
})

describe('describeStatus', () => {
  it('为常见状态码给出可操作的中文说明', () => {
    expect(describeStatus(401)).toContain('令牌')
    expect(describeStatus(403)).toContain('无权')
    expect(describeStatus(503)).toContain('暂不可用')
    expect(describeStatus(418)).toContain('418')
  })
})
