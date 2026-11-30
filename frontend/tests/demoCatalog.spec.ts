import { afterEach, describe, expect, it, vi } from 'vitest'

import { demoAssetUrl, loadDemoManifest, loadDemoResult } from '@/demo/catalog'
import { isDemoMode } from '@/demo/config'

const MANIFEST = {
  schema_version: 1,
  generated_at: '2026-11-29T05:15:23+00:00',
  model: {
    id: 'gadaseg-t10-r800',
    version: '2026-11-29 v3.9 冻结版',
    sha256: '4f42dd591377217801631fd0e4b46d3258c961c07cf294c21edb183337d49722',
    sha256_prefix: '4f42dd591377',
  },
  source: {
    file: 'frontend/public/optical/concrete-specimen.webp',
    sha256: 'b1500fe2c0043a26fb86af0f96e30f040d93788c43619a38f41edf87244250bb',
    license: '用户确认可公开展示',
  },
  conf: 0.25,
  device: 'cpu',
  note: '预先计算的结果',
  samples: [
    {
      id: 'sample-01',
      title: '样例 01',
      description: '全幅',
      image: 'sample-01.png',
      thumbnail: 'thumbs/sample-01.webp',
      result: 'sample-01.json',
      width: 1280,
      height: 720,
      instance_count: 3,
    },
  ],
}

const RESULT = {
  schema_version: '1.0',
  model_id: 'gadaseg-t10-r800',
  model_version: 't10-r800',
  model_sha256_prefix: '4f42dd591377',
  device: 'cpu',
  image: { width: 1280, height: 720 },
  conf: 0.25,
  iou: 0.7,
  max_det: 300,
  instances: [],
  timings_ms: { total: 1 },
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status })
}

describe('静态演示清单', () => {
  afterEach(() => {
    vi.unstubAllEnvs()
    vi.unstubAllGlobals()
  })

  it('演示模式默认关闭，只有显式 true 才开启', () => {
    expect(isDemoMode()).toBe(false)
    vi.stubEnv('VITE_DEMO_MODE', 'false')
    expect(isDemoMode()).toBe(false)
    vi.stubEnv('VITE_DEMO_MODE', 'true')
    expect(isDemoMode()).toBe(true)
  })

  it('读取清单并拼接 /demo/ 静态地址', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(MANIFEST)))
    const manifest = await loadDemoManifest()
    expect(manifest.samples).toHaveLength(1)
    expect(manifest.samples[0]?.thumbnail).toBe('thumbs/sample-01.webp')
    expect(manifest.model.sha256_prefix).toBe('4f42dd591377')
    expect(demoAssetUrl('sample-01.png')).toBe('/demo/sample-01.png')
    expect(demoAssetUrl('manifest.json')).toBe('/demo/manifest.json')
  })

  it('清单字段缺失时报稳定错误码', async () => {
    const broken = { ...MANIFEST, samples: [{ id: 'x' }] }
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(broken)))
    await expect(loadDemoManifest()).rejects.toMatchObject({ code: 'DEMO_MANIFEST_INVALID' })
  })

  it('清单请求失败时不伪造样例', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({}, 404)))
    await expect(loadDemoManifest()).rejects.toMatchObject({
      code: 'DEMO_MANIFEST_UNAVAILABLE',
      status: 404,
    })
  })

  it('读取预计算结果并校验最小契约', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse(RESULT)))
    const response = await loadDemoResult(MANIFEST.samples[0] as never)
    expect(response.image).toEqual({ width: 1280, height: 720 })
    expect(response.instances).toEqual([])
  })

  it('结果结构损坏时报稳定错误码', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(jsonResponse({ schema_version: '1.0' })))
    await expect(loadDemoResult(MANIFEST.samples[0] as never)).rejects.toMatchObject({
      code: 'DEMO_RESULT_INVALID',
    })
  })
})
