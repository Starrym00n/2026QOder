/** 设备情景、尺度公式、示例预设与参数导入导出。 */

export const DEFAULT_ANGLE_ERROR_DEG = 5
export const MAX_ANGLE_ERROR_DEG = 45
export const MIN_MEASURABLE_WIDTH_PX = 2

export interface CameraParams {
  readonly distanceMm: number
  readonly pixelSizeMm: number
  readonly focalMm: number
}

export interface ArmParams extends CameraParams {
  readonly tiltDeg: number
}

export interface DroneParams {
  readonly surfaceDistanceMm: number
  readonly pixelSizeMm: number
  readonly focalMm: number
}

export interface ClimberParams extends CameraParams {}

export interface ScaleParams {
  readonly realLengthMm: number
  readonly pixelLengthPx: number
}

export interface ScenarioParamsMap {
  camera: CameraParams
  arm: ArmParams
  drone: DroneParams
  climber: ClimberParams
  scale: ScaleParams
}

export type ScenarioId = keyof ScenarioParamsMap
export type ScenarioParams = ScenarioParamsMap[ScenarioId]
export type ParamKey = keyof CameraParams | keyof DroneParams | keyof ScaleParams | 'tiltDeg'

export interface ScenarioField {
  readonly key: ParamKey
  readonly label: string
  readonly unit: string
  readonly min: number
  readonly max: number
  readonly step: number
}

export interface ScenarioDefinition {
  readonly id: ScenarioId
  readonly label: string
  readonly formula: string
  readonly summary: string
  readonly fields: readonly ScenarioField[]
}

export interface ScenarioPreset {
  readonly id: string
  readonly scenario: ScenarioId
  readonly label: string
  readonly note: string
  readonly params: ScenarioParams
}

export interface ScenarioState {
  readonly scenario: ScenarioId
  readonly params: ScenarioParams
  readonly angleErrorDeg: number
  readonly presetId: string | null
}

export interface ScaleRange {
  readonly nominal: number
  readonly low: number
  readonly high: number
}

export interface ImagePoint {
  readonly x: number
  readonly y: number
}

export interface ScaleLine {
  readonly start: ImagePoint
  readonly end: ImagePoint
}

export function lineLength(line: ScaleLine): number {
  return Math.hypot(line.end.x - line.start.x, line.end.y - line.start.y)
}

const CAMERA_FIELDS: readonly ScenarioField[] = [
  { key: 'distanceMm', label: '工作距离 D', unit: 'mm', min: 10, max: 100_000, step: 10 },
  { key: 'pixelSizeMm', label: '像元尺寸 p', unit: 'mm', min: 0.0001, max: 0.05, step: 0.0001 },
  { key: 'focalMm', label: '焦距 f', unit: 'mm', min: 0.5, max: 500, step: 0.1 },
]

export const SCENARIO_DEFINITIONS: Readonly<Record<ScenarioId, ScenarioDefinition>> = {
  camera: {
    id: 'camera',
    label: '手持或固定相机',
    formula: 'mm/px = D · p / f',
    summary: '按工作距离、像元尺寸与焦距推算正射尺度；不考虑镜头畸变与姿态。',
    fields: CAMERA_FIELDS,
  },
  arm: {
    id: 'arm',
    label: '机械臂近拍',
    formula: 'mm/px = (D · p / f) / cosθ',
    summary: '在相机公式上按倾角 θ 做局部正射修正，倾角越大近似误差越明显。',
    fields: [
      ...CAMERA_FIELDS,
      { key: 'tiltDeg', label: '光轴倾角 θ', unit: '°', min: 0, max: 80, step: 1 },
    ],
  },
  drone: {
    id: 'drone',
    label: '无人机',
    formula: 'GSD = H · p / f',
    summary: 'H 是相机到受检表面的距离，不是飞行高度或相对起飞点高度。',
    fields: [
      {
        key: 'surfaceDistanceMm',
        label: '相机到表面距离 H',
        unit: 'mm',
        min: 100,
        max: 200_000,
        step: 100,
      },
      { key: 'pixelSizeMm', label: '像元尺寸 p', unit: 'mm', min: 0.0001, max: 0.05, step: 0.0001 },
      { key: 'focalMm', label: '焦距 f', unit: 'mm', min: 0.5, max: 500, step: 0.1 },
    ],
  },
  climber: {
    id: 'climber',
    label: '爬壁或地面机器人',
    formula: 'mm/px = D · p / f',
    summary: '把贴壁距离作为工作距离，适用于相机光轴近似垂直表面的情况。',
    fields: [
      { key: 'distanceMm', label: '贴壁距离 D', unit: 'mm', min: 10, max: 50_000, step: 10 },
      { key: 'pixelSizeMm', label: '像元尺寸 p', unit: 'mm', min: 0.0001, max: 0.05, step: 0.0001 },
      { key: 'focalMm', label: '焦距 f', unit: 'mm', min: 0.5, max: 500, step: 0.1 },
    ],
  },
  scale: {
    id: 'scale',
    label: '参照物比例尺',
    formula: 'mm/px = 真实长度 / 像素长度',
    summary: '在图上沿已知长度的参照物拖线，或直接填写像素长度与真实长度。',
    fields: [
      { key: 'realLengthMm', label: '参照物真实长度', unit: 'mm', min: 0.1, max: 100_000, step: 0.1 },
      { key: 'pixelLengthPx', label: '像素长度', unit: 'px', min: 1, max: 100_000, step: 1 },
    ],
  },
}

export const SCENARIO_IDS: readonly ScenarioId[] = ['scale', 'camera', 'arm', 'drone', 'climber']

export const DEFAULT_SCENARIO: ScenarioId = 'scale'

/** 示例参数，仅用于演示公式量级，不对应具体设备型号。 */
export const SCENARIO_PRESETS: readonly ScenarioPreset[] = [
  {
    id: 'scale-custom',
    scenario: 'scale',
    label: '自定义参照物',
    note: '在图上拖线或填写像素长度，并输入参照物真实长度。',
    params: { realLengthMm: 0, pixelLengthPx: 0 },
  },
  {
    id: 'scale-100mm',
    scenario: 'scale',
    label: '示例：100 mm 参照物',
    note: '示例真实长度；像素长度仍需在图上拖线或填写。',
    params: { realLengthMm: 100, pixelLengthPx: 0 },
  },
  {
    id: 'camera-phone-close',
    scenario: 'camera',
    label: '手机近拍 0.3 m',
    note: '示例参数，不对应具体设备型号。',
    params: { distanceMm: 300, pixelSizeMm: 0.0014, focalMm: 4.7 },
  },
  {
    id: 'camera-fixed-1m',
    scenario: 'camera',
    label: '固定相机 1 m',
    note: '示例参数，不对应具体设备型号。',
    params: { distanceMm: 1000, pixelSizeMm: 0.00345, focalMm: 12 },
  },
  {
    id: 'arm-close',
    scenario: 'arm',
    label: '机械臂近拍 0.5 m',
    note: '示例参数，不对应具体设备型号；含 20° 光轴倾角。',
    params: { distanceMm: 500, pixelSizeMm: 0.0024, focalMm: 8, tiltDeg: 20 },
  },
  {
    id: 'drone-low-5m',
    scenario: 'drone',
    label: '无人机 5 m 近距',
    note: '示例参数，不对应具体设备型号；H 为相机到表面距离。',
    params: { surfaceDistanceMm: 5000, pixelSizeMm: 0.0024, focalMm: 8.4 },
  },
  {
    id: 'drone-survey-30m',
    scenario: 'drone',
    label: '无人机 30 m 普查',
    note: '示例参数，不对应具体设备型号；H 为相机到表面距离。',
    params: { surfaceDistanceMm: 30_000, pixelSizeMm: 0.0024, focalMm: 8.4 },
  },
  {
    id: 'climber-wall',
    scenario: 'climber',
    label: '贴壁机器人 0.4 m',
    note: '示例参数，不对应具体设备型号。',
    params: { distanceMm: 400, pixelSizeMm: 0.003, focalMm: 6 },
  },
]

function numeric(params: ScenarioParams, key: ParamKey): number {
  const value = (params as unknown as Record<string, unknown>)[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : Number.NaN
}

function positive(value: number): boolean {
  return Number.isFinite(value) && value > 0
}

/** 按情景计算名义 mm/px；参数缺失、退化或超出物理含义时返回 null。 */
export function mmPerPixel(scenario: ScenarioId, params: ScenarioParams): number | null {
  if (scenario === 'scale') {
    const real = numeric(params, 'realLengthMm')
    const pixels = numeric(params, 'pixelLengthPx')
    if (!positive(real) || !positive(pixels)) return null
    return real / pixels
  }
  const pixelSize = numeric(params, 'pixelSizeMm')
  const focal = numeric(params, 'focalMm')
  if (!positive(pixelSize) || !positive(focal)) return null
  const distance =
    scenario === 'drone' ? numeric(params, 'surfaceDistanceMm') : numeric(params, 'distanceMm')
  if (!positive(distance)) return null
  let ratio = (distance * pixelSize) / focal
  if (scenario === 'arm') {
    const tilt = numeric(params, 'tiltDeg')
    if (!Number.isFinite(tilt) || tilt < 0 || tilt >= 90) return null
    ratio /= Math.cos((tilt * Math.PI) / 180)
  }
  return ratio
}

/**
 * 尺度区间：±1 px 用于长度/面积边界，角度误差只作用于机械臂倾角。
 *
 * 倾角越大 cosθ 越小，尺度越大；因此下限取 θ−误差、上限取 θ+误差。
 */
export function scaleRange(
  scenario: ScenarioId,
  params: ScenarioParams,
  angleErrorDeg = DEFAULT_ANGLE_ERROR_DEG,
): ScaleRange | null {
  const nominal = mmPerPixel(scenario, params)
  if (nominal === null) return null
  if (scenario !== 'arm') return { nominal, low: nominal, high: nominal }
  const tilt = numeric(params, 'tiltDeg')
  const error = Math.max(0, Math.min(MAX_ANGLE_ERROR_DEG, angleErrorDeg))
  const lowAngle = Math.min(89.9, tilt + error)
  const highAngle = Math.max(0, tilt - error)
  const base = nominal * Math.cos((tilt * Math.PI) / 180)
  const lowValue = base / Math.cos((lowAngle * Math.PI) / 180)
  const highValue = base / Math.cos((highAngle * Math.PI) / 180)
  return {
    nominal,
    low: Math.min(lowValue, highValue),
    high: Math.max(lowValue, highValue),
  }
}

export function estimateLengthPx(pixelLength: number, range: ScaleRange): ScaleRange | null {
  if (!(pixelLength >= 1) || !Number.isFinite(pixelLength)) return null
  return {
    nominal: pixelLength * range.nominal,
    low: Math.max(0, pixelLength - 1) * range.low,
    high: (pixelLength + 1) * range.high,
  }
}

export function estimateAreaPx(
  areaPx: number,
  perimeterPx: number,
  range: ScaleRange,
): ScaleRange | null {
  if (!(areaPx >= 1)) return null
  const boundary = Math.max(0, perimeterPx)
  return {
    nominal: areaPx * range.nominal * range.nominal,
    low: Math.max(0, areaPx - boundary) * range.low * range.low,
    high: (areaPx + boundary) * range.high * range.high,
  }
}

/** 面积占比：分子与分母都换算成物理面积，再按尺度区间传播误差。 */
export function estimateRatio(
  area: ScaleRange,
  denominatorAreaPx: number,
  range: ScaleRange,
): ScaleRange | null {
  if (!(denominatorAreaPx > 0)) return null
  const clamp = (value: number) => Math.max(0, Math.min(1, value))
  return {
    nominal: clamp(area.nominal / (denominatorAreaPx * range.nominal * range.nominal)),
    low: clamp(area.low / (denominatorAreaPx * range.high * range.high)),
    high: clamp(area.high / (denominatorAreaPx * range.low * range.low)),
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

export interface ScenarioExport {
  readonly schema_version: 1
  readonly scenario: ScenarioId
  readonly preset_id: string | null
  readonly angle_error_deg: number
  readonly params: ScenarioParams
}

export interface ImportSuccess {
  readonly ok: true
  readonly state: ScenarioState
}

export interface ImportFailure {
  readonly ok: false
  readonly errors: readonly string[]
}

export type ImportResult = ImportSuccess | ImportFailure

function isScenarioId(value: unknown): value is ScenarioId {
  return typeof value === 'string' && value in SCENARIO_DEFINITIONS
}

/** 校验导入 JSON；不合法时返回逐项错误，不修改任何数值。 */
export function parseScenarioJson(text: string): ImportResult {
  let body: unknown
  try {
    body = JSON.parse(text)
  } catch {
    return { ok: false, errors: ['不是合法的 JSON 文件'] }
  }
  const errors: string[] = []
  if (!isRecord(body)) return { ok: false, errors: ['JSON 顶层必须是对象'] }
  if (body.schema_version !== 1) errors.push('schema_version 必须为 1')
  const scenario = body.scenario
  if (!isScenarioId(scenario)) {
    return { ok: false, errors: [...errors, 'scenario 必须是 camera/arm/drone/climber/scale'] }
  }
  const definition = SCENARIO_DEFINITIONS[scenario]
  const params = body.params
  if (!isRecord(params)) {
    return { ok: false, errors: [...errors, 'params 必须是对象'] }
  }
  const allowed = new Set(definition.fields.map((field) => field.key))
  for (const key of Object.keys(params)) {
    if (!allowed.has(key as ParamKey)) errors.push(`params.${key} 不属于 ${scenario} 情景`)
  }
  for (const field of definition.fields) {
    const value = params[field.key]
    if (typeof value !== 'number' || !Number.isFinite(value)) {
      errors.push(`params.${field.key} 必须是数字（单位 ${field.unit}）`)
      continue
    }
    if (value < field.min || value > field.max) {
      errors.push(
        `params.${field.key} 应在 ${field.min}–${field.max} ${field.unit} 之间，收到 ${value}`,
      )
    }
  }
  const angle = body.angle_error_deg
  if (
    typeof angle !== 'number' ||
    !Number.isFinite(angle) ||
    angle < 0 ||
    angle > MAX_ANGLE_ERROR_DEG
  ) {
    errors.push(`angle_error_deg 应在 0–${MAX_ANGLE_ERROR_DEG}° 之间`)
  }
  const presetId = body.preset_id
  if (presetId !== null && typeof presetId !== 'string') {
    errors.push('preset_id 必须是字符串或 null')
  }
  if (errors.length > 0) return { ok: false, errors }
  return {
    ok: true,
    state: {
      scenario,
      params: params as unknown as ScenarioParams,
      angleErrorDeg: angle as number,
      presetId: typeof presetId === 'string' ? presetId : null,
    },
  }
}

/** 导出当前情景参数，字段名直接表达单位（Mm / Px / Deg）。 */
export function serializeScenario(state: ScenarioState): string {
  const payload: ScenarioExport = {
    schema_version: 1,
    scenario: state.scenario,
    preset_id: state.presetId,
    angle_error_deg: state.angleErrorDeg,
    params: state.params,
  }
  return `${JSON.stringify(payload, null, 2)}\n`
}

export function defaultScenarioState(): ScenarioState {
  const preset = SCENARIO_PRESETS[0]
  return {
    scenario: preset.scenario,
    params: preset.params,
    angleErrorDeg: DEFAULT_ANGLE_ERROR_DEG,
    presetId: preset.id,
  }
}
