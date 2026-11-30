<script setup lang="ts">
import { computed, ref, watch } from 'vue'

import type { InferenceResponse } from '@/api/types'
import ImageMeasureCanvas from '@/components/quantify/ImageMeasureCanvas.vue'
import QuantifyResults from '@/components/quantify/QuantifyResults.vue'
import ScenarioForm from '@/components/quantify/ScenarioForm.vue'
import { useQuantifyGeometry } from '@/composables/useQuantifyGeometry'
import {
  MAX_ANGLE_ERROR_DEG,
  MIN_MEASURABLE_WIDTH_PX,
  SCENARIO_DEFINITIONS,
  SCENARIO_PRESETS,
  defaultScenarioState,
  downloadTextFile,
  lineLength,
  parseScenarioJson,
  scaleRange,
  serializeScenario,
  type ParamKey,
  type PixelRect,
  type ScaleLine,
  type ScenarioId,
  type ScenarioParams,
  type ScenarioState,
} from '@/lib/quantify'

/**
 * 量化估算面板：把识别掩膜转换为像素几何量，再按用户选择的情景参数
 * 换算为物理估算值。所有物理量均为参数化估算，不是实测值。
 */
const props = defineProps<{
  result: InferenceResponse | null
  imageUrl: string | null
}>()

const state = ref<ScenarioState>(defaultScenarioState())
const scaleLine = ref<ScaleLine | null>(null)
const roiEnabled = ref(false)
const roi = ref<PixelRect | null>(null)
const importErrors = ref<string[]>([])
const { geometry, pending, error: geometryError, compute, clear } = useQuantifyGeometry()

const definition = computed(() => SCENARIO_DEFINITIONS[state.value.scenario])
const fieldErrors = computed<Record<string, string>>(() => {
  const errors: Record<string, string> = {}
  for (const field of definition.value.fields) {
    const value = (state.value.params as unknown as Record<string, unknown>)[field.key]
    if (typeof value !== 'number' || !Number.isFinite(value)) {
      errors[field.key] = `请输入数字（单位 ${field.unit}）`
    } else if (
      value === 0 &&
      state.value.scenario === 'scale' &&
      (field.key === 'realLengthMm' || field.key === 'pixelLengthPx')
    ) {
      // 0 表示尚未填写参照物比例尺，由页面提示引导，不按范围错误处理。
      continue
    } else if (value < field.min || value > field.max) {
      errors[field.key] = `应在 ${field.min}–${field.max} ${field.unit} 之间，当前 ${value}`
    }
  }
  if (
    !Number.isFinite(state.value.angleErrorDeg) ||
    state.value.angleErrorDeg < 0 ||
    state.value.angleErrorDeg > MAX_ANGLE_ERROR_DEG
  ) {
    errors.angleErrorDeg = `角度误差应在 0–${MAX_ANGLE_ERROR_DEG}° 之间`
  }
  return errors
})
const paramsValid = computed(() => Object.keys(fieldErrors.value).length === 0)
const range = computed(() =>
  paramsValid.value
    ? scaleRange(state.value.scenario, state.value.params, state.value.angleErrorDeg)
    : null,
)
const roiFields = computed<PixelRect>(() => roi.value ?? { x: 0, y: 0, width: 0, height: 0 })

function paramsObject(): Record<string, number> {
  return { ...(state.value.params as unknown as Record<string, number>) }
}

function selectScenario(id: ScenarioId): void {
  const preset = SCENARIO_PRESETS.find((item) => item.scenario === id)
  state.value = {
    scenario: id,
    params: preset ? preset.params : ({} as ScenarioParams),
    angleErrorDeg: state.value.angleErrorDeg,
    presetId: preset?.id ?? null,
  }
  scaleLine.value = null
  importErrors.value = []
}

function selectPreset(id: string): void {
  const preset = SCENARIO_PRESETS.find((item) => item.id === id)
  if (!preset) return
  state.value = {
    scenario: preset.scenario,
    params: preset.params,
    angleErrorDeg: state.value.angleErrorDeg,
    presetId: preset.id,
  }
  if ('pixelLengthPx' in preset.params && preset.params.pixelLengthPx === 0) {
    scaleLine.value = null
  }
}

function changeParam(key: ParamKey, value: number): void {
  state.value = {
    ...state.value,
    params: { ...paramsObject(), [key]: value } as unknown as ScenarioParams,
    presetId: null,
  }
  if (key === 'pixelLengthPx') scaleLine.value = null
}

function changeAngle(value: number): void {
  state.value = { ...state.value, angleErrorDeg: value, presetId: null }
}

function updateScaleLine(next: ScaleLine): void {
  scaleLine.value = next
  const pixels = Math.max(1, Math.round(lineLength(next)))
  state.value = {
    ...state.value,
    params: { ...paramsObject(), pixelLengthPx: pixels } as unknown as ScenarioParams,
    presetId: null,
  }
}

function clearScaleLine(): void {
  scaleLine.value = null
  state.value = {
    ...state.value,
    params: { ...paramsObject(), pixelLengthPx: 0 } as unknown as ScenarioParams,
    presetId: null,
  }
}

function updateRoi(next: PixelRect): void {
  roi.value = next
}

function updateRoiField(key: keyof PixelRect, event: Event): void {
  const value = Math.round(Number((event.target as HTMLInputElement).value))
  roi.value = { ...roiFields.value, [key]: Number.isFinite(value) ? value : 0 }
}

function handleExport(): void {
  downloadTextFile(
    'quantify-scenario.json',
    serializeScenario(state.value),
    'application/json;charset=utf-8',
  )
}

async function handleImport(file: File): Promise<void> {
  importErrors.value = []
  if (file.size > 256 * 1024) {
    importErrors.value = ['参数文件超过 256 KiB，请检查是否选错文件']
    return
  }
  let text: string
  try {
    text = await file.text()
  } catch {
    importErrors.value = ['无法读取文件内容']
    return
  }
  const parsed = parseScenarioJson(text)
  if (!parsed.ok) {
    importErrors.value = [...parsed.errors]
    return
  }
  state.value = parsed.state
  scaleLine.value = null
}

function requestGeometry(): void {
  const result = props.result
  if (!result) {
    clear()
    return
  }
  compute({
    width: result.image.width,
    height: result.image.height,
    instances: result.instances.map((item) => ({
      class_id: item.class_id,
      class_name: item.class_name,
      mask: { data: item.mask.data, x: item.mask.x, y: item.mask.y },
    })),
    roi:
      roiEnabled.value && roi.value
        ? { x: roi.value.x, y: roi.value.y, width: roi.value.width, height: roi.value.height }
        : null,
  })
}

watch(
  () => props.result,
  () => {
    scaleLine.value = null
    roiEnabled.value = false
    roi.value = null
    importErrors.value = []
    requestGeometry()
  },
  { immediate: true },
)

watch([roi, roiEnabled], requestGeometry)
</script>

<template>
  <article class="instrument-surface panel quantify-panel" data-test="quantify-panel">
    <div class="panel-head">
      <h2>量化估算</h2>
      <span class="mono panel-api">参数化估算</span>
    </div>

    <div class="panel-body">
      <p class="estimate-banner" role="note">
        所有物理量均为按输入参数推算的<strong>估算值，不是实测值</strong>。
      </p>

      <div v-if="!result" class="empty-note" data-test="quantify-no-result">
        识别完成后，在此用每个实例的掩膜计算像素几何量，并按所选情景换算物理估算。
      </div>

      <div v-else class="quantify-layout">
        <div class="scenario-row">
          <ScenarioForm
            :state="state"
            :field-errors="fieldErrors"
            :import-errors="importErrors"
            @scenario-change="selectScenario"
            @preset-change="selectPreset"
            @param-change="changeParam"
            @angle-change="changeAngle"
            @import-file="handleImport"
            @export="handleExport"
          />
        </div>

        <div class="measure-col">
          <section v-if="state.scenario === 'scale'" class="measure-block">
            <div class="block-head">
              <h3>图上线段比例尺</h3>
              <button v-if="scaleLine" class="text-button" type="button" @click="clearScaleLine">
                清除线段
              </button>
            </div>
            <ImageMeasureCanvas
              v-if="imageUrl"
              :image-url="imageUrl"
              :image-size="result.image"
              mode="line"
              :line="scaleLine"
              label="比例尺线段"
              @update:line="updateScaleLine"
            />
            <p v-else class="hint">当前没有原图预览，无法拖线；可直接在上方填写像素长度。</p>
            <p class="hint">
              拖线会写入像素长度；手动修改像素长度会清除线段。真实长度在上方“参照物真实长度”中填写。
            </p>
          </section>

        </div>

        <div class="output">
          <div v-if="pending" class="pending" role="status">正在计算像素几何量…</div>
          <div v-else-if="geometryError" class="error-strip" role="alert">
            <span class="error-hazard" aria-hidden="true" />
            <p class="error-text">{{ geometryError }}</p>
          </div>
          <QuantifyResults
            v-else-if="geometry"
            :geometry="geometry"
            :state="state"
            :range="range"
            :image-size="result.image"
            :min-width-px="MIN_MEASURABLE_WIDTH_PX"
          />

          <section class="roi-block">
            <label class="check">
              <input v-model="roiEnabled" data-test="roi-toggle" type="checkbox" name="quantify-roi" />
              <span>用框选 ROI 作为面积占比分母</span>
            </label>
            <template v-if="roiEnabled">
              <ImageMeasureCanvas
                v-if="imageUrl"
                :image-url="imageUrl"
                :image-size="result.image"
                mode="roi"
                :roi="roi"
                label="面积统计 ROI"
                @update:roi="updateRoi"
              />
              <div class="roi-fields">
                <label v-for="field in [
                  { key: 'x', label: 'x' },
                  { key: 'y', label: 'y' },
                  { key: 'width', label: '宽' },
                  { key: 'height', label: '高' },
                ]" :key="field.key" class="field">
                  <span class="field-label">{{ field.label }}（px）</span>
                  <input
                    class="field-input mono"
                    type="number"
                    :name="`roi-${field.key}`"
                    inputmode="numeric"
                    autocomplete="off"
                    min="0"
                    :value="roiFields[field.key as keyof PixelRect]"
                    @change="updateRoiField(field.key as keyof PixelRect, $event)"
                  />
                </label>
              </div>
              <p class="hint">
                未框选或宽高为 0 时按整图计算；ROI 超出图像范围会被裁剪到图像内。
              </p>
            </template>
          </section>
        </div>
      </div>
    </div>
  </article>
</template>

<style scoped>
.panel {
  overflow: hidden;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.panel-head {
  padding: 13px 18px 11px;
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  border-bottom: 1px solid var(--hairline);
}

.panel-head h2 {
  font-size: 14.5px;
  font-weight: 600;
}

.panel-api {
  font-size: 10.5px;
  color: var(--ink-secondary);
  padding: 2px 6px;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
}

.panel-body {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.estimate-banner {
  padding: 9px 11px;
  border: 1px solid var(--signal-orange-border);
  border-left: 3px solid var(--signal-orange);
  border-radius: var(--radius-xs);
  background: var(--signal-orange-soft);
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--ink-primary);
}

.quantify-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr);
  grid-template-areas:
    'scenario scenario'
    'measure output';
  gap: 16px;
  align-items: start;
}

.scenario-row {
  grid-area: scenario;
  padding-bottom: 2px;
  border-bottom: 1px solid var(--hairline);
}

.measure-col {
  grid-area: measure;
  display: flex;
  flex-direction: column;
  gap: 13px;
  min-width: 0;
}

.output {
  grid-area: output;
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
}

.measure-block,
.roi-block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.measure-block {
  padding-top: 0;
}

.roi-block {
  padding-top: 11px;
  border-top: 1px solid var(--hairline);
}

.block-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.block-head h3,
.roi-block > .check {
  font-size: 12px;
  font-weight: 600;
}

.text-button {
  border: none;
  background: transparent;
  color: var(--signal-orange);
  font: inherit;
  font-size: 10.5px;
  cursor: pointer;
}

.text-button:hover {
  text-decoration: underline;
}

.text-button:focus-visible {
  outline: 2px solid var(--signal-orange);
  outline-offset: 2px;
}

.check {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--ink-primary);
  cursor: pointer;
}

.check input {
  width: 15px;
  height: 15px;
  accent-color: var(--ink-primary);
}

.roi-fields {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 7px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.field-label {
  font-size: 10px;
  color: var(--ink-muted);
}

.field-input {
  height: 30px;
  padding: 0 7px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-primary);
  font: inherit;
  font-size: 11px;
  outline: none;
}

.field-input:focus {
  border-color: var(--ink-primary);
  background: var(--bg-surface);
}

.field-input:focus-visible {
  outline: 2px solid var(--signal-orange);
  outline-offset: 1px;
}

.field-input {
  font-variant-numeric: tabular-nums;
}

.hint {
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ink-muted);
}

.output {
  min-width: 0;
}

.pending {
  padding: 12px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  font-size: 11.5px;
  color: var(--ink-secondary);
}

.empty-note {
  padding: 18px 12px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-secondary);
  font-size: 12px;
  text-align: center;
}

.error-strip {
  display: flex;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  overflow: hidden;
}

.error-hazard {
  width: 5px;
  flex-shrink: 0;
  background: repeating-linear-gradient(
    -45deg,
    var(--signal-orange),
    var(--signal-orange) 4px,
    rgba(217, 72, 30, 0.24) 4px,
    rgba(217, 72, 30, 0.24) 8px
  );
}

.error-text {
  padding: 9px 12px;
  font-size: 12px;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}

@media (max-width: 1100px) {
  .quantify-layout {
    grid-template-columns: 1fr;
    grid-template-areas:
      'scenario'
      'measure'
      'output';
  }
}

@media (max-width: 520px) {
  .roi-fields {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
