import { describe, expect, it } from 'vitest'

import {
  DEFAULT_ANGLE_ERROR_DEG,
  MIN_MEASURABLE_WIDTH_PX,
  SCENARIO_DEFINITIONS,
  SCENARIO_IDS,
  SCENARIO_PRESETS,
  defaultScenarioState,
  estimateAreaPx,
  estimateLengthPx,
  estimateRatio,
  mmPerPixel,
  parseScenarioJson,
  scaleRange,
  serializeScenario,
  type ScenarioState,
} from '@/lib/quantify'

const TOLERANCE = 1e-6

describe('设备情景公式', () => {
  it('相机、无人机、爬壁与参照物比例尺', () => {
    expect(
      mmPerPixel('camera', { distanceMm: 300, pixelSizeMm: 0.0014, focalMm: 4.7 }),
    ).toBeCloseTo(0.0893617, 6)
    expect(
      mmPerPixel('drone', { surfaceDistanceMm: 5000, pixelSizeMm: 0.0024, focalMm: 8.4 }),
    ).toBeCloseTo(1.4285714, 6)
    expect(
      mmPerPixel('climber', { distanceMm: 400, pixelSizeMm: 0.003, focalMm: 6 }),
    ).toBeCloseTo(0.2, 6)
    expect(mmPerPixel('scale', { realLengthMm: 100, pixelLengthPx: 200 })).toBeCloseTo(0.5, 6)
    expect(mmPerPixel('scale', { realLengthMm: 0, pixelLengthPx: 0 })).toBeNull()
  })

  it('机械臂倾角修正与 ±5° 误差区间', () => {
    const params = { distanceMm: 500, pixelSizeMm: 0.0024, focalMm: 8, tiltDeg: 20 }
    const nominal = mmPerPixel('arm', params) as number
    expect(nominal).toBeCloseTo(0.1596266, 6)

    const range = scaleRange('arm', params, 5)
    expect(range).not.toBeNull()
    expect(range?.nominal).toBeCloseTo(nominal, 6)
    expect(range?.low).toBeCloseTo(0.15 / Math.cos((15 * Math.PI) / 180), 6)
    expect(range?.high).toBeCloseTo(0.15 / Math.cos((25 * Math.PI) / 180), 6)
    expect((range?.low ?? 0) < (range?.high ?? 0)).toBe(true)

    const exact = scaleRange('arm', params, 0)
    expect(exact?.low).toBeCloseTo(nominal, 6)
    expect(exact?.high).toBeCloseTo(nominal, 6)
  })

  it('长度、面积与占比按边界 ±1 px 传播', () => {
    const length = estimateLengthPx(100, { nominal: 0.1, low: 0.09, high: 0.11 })
    expect(length?.nominal).toBeCloseTo(10, TOLERANCE)
    expect(length?.low).toBeCloseTo(8.91, TOLERANCE)
    expect(length?.high).toBeCloseTo(11.11, TOLERANCE)

    const area = estimateAreaPx(1000, 100, { nominal: 0.5, low: 0.45, high: 0.55 })
    expect(area?.nominal).toBeCloseTo(250, TOLERANCE)
    expect(area?.low).toBeCloseTo(182.25, TOLERANCE)
    expect(area?.high).toBeCloseTo(332.75, TOLERANCE)

    const ratio = estimateRatio(
      estimateAreaPx(100, 10, { nominal: 0.5, low: 0.45, high: 0.55 })!,
      1000,
      { nominal: 0.5, low: 0.45, high: 0.55 },
    )
    expect(ratio?.nominal).toBeCloseTo(0.1, TOLERANCE)
    expect(ratio?.low).toBeCloseTo(18.225 / 302.5, TOLERANCE)
    expect(ratio?.high).toBeCloseTo(33.275 / 202.5, TOLERANCE)
  })
})

describe('情景预设与默认值', () => {
  it('每个情景至少有一组示例参数，设备预设尺度为正', () => {
    for (const id of SCENARIO_IDS) {
      expect(SCENARIO_DEFINITIONS[id].label.length).toBeGreaterThan(0)
      expect(SCENARIO_PRESETS.some((preset) => preset.scenario === id)).toBe(true)
    }
    for (const preset of SCENARIO_PRESETS) {
      if (preset.scenario === 'scale') continue
      expect(mmPerPixel(preset.scenario, preset.params) ?? 0).toBeGreaterThan(0)
    }
  })

  it('默认情景为参照物比例尺，未输入前不给出 mm/px', () => {
    const state = defaultScenarioState()
    expect(state.scenario).toBe('scale')
    expect(mmPerPixel(state.scenario, state.params)).toBeNull()
    expect(DEFAULT_ANGLE_ERROR_DEG).toBe(5)
    expect(MIN_MEASURABLE_WIDTH_PX).toBe(2)
  })
})

describe('参数导入导出', () => {
  const state: ScenarioState = {
    scenario: 'arm',
    params: { distanceMm: 500, pixelSizeMm: 0.0024, focalMm: 8, tiltDeg: 20 },
    angleErrorDeg: 5,
    presetId: 'arm-close',
  }

  it('导出后可原样导入', () => {
    const text = serializeScenario(state)
    const parsed = parseScenarioJson(text)
    expect(parsed.ok).toBe(true)
    if (!parsed.ok) return
    expect(parsed.state).toEqual(state)
  })

  it('拒绝未知字段、越界值、错误类型与未知情景', () => {
    const cases = [
      { ...state, params: { ...state.params, extra: 1 } },
      { ...state, scenario: 'satellite' },
      { ...state, params: { ...state.params, pixelSizeMm: 0.00001 } },
      { ...state, params: { ...state.params, focalMm: '8' } },
      { ...state, angle_error_deg: 60 },
      { ...state, schema_version: 2 },
    ]
    for (const value of cases) {
      const result = parseScenarioJson(JSON.stringify(value))
      expect(result.ok).toBe(false)
      if (!result.ok) expect(result.errors.length).toBeGreaterThan(0)
    }
    expect(parseScenarioJson('{').ok).toBe(false)
  })

  it('非法值不会被静默改写', () => {
    const body = {
      schema_version: 1,
      scenario: 'camera',
      preset_id: null,
      angle_error_deg: 5,
      params: { distanceMm: 300, pixelSizeMm: 0.00001, focalMm: 4.7 },
    }
    const result = parseScenarioJson(JSON.stringify(body))
    expect(result.ok).toBe(false)
    if (!result.ok) {
      expect(result.errors.some((error) => error.includes('pixelSizeMm'))).toBe(true)
    }
  })
})
