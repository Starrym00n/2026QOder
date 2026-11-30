<script setup lang="ts">
import { computed } from 'vue'

import {
  MAX_ANGLE_ERROR_DEG,
  SCENARIO_DEFINITIONS,
  SCENARIO_IDS,
  SCENARIO_PRESETS,
  type ParamKey,
  type ScenarioField,
  type ScenarioId,
  type ScenarioState,
} from '@/lib/quantify'

/**
 * 尺度情景与参数表单：只做输入与校验提示，取值与导入导出由面板协调。
 */
const props = defineProps<{
  state: ScenarioState
  fieldErrors: Readonly<Record<string, string>>
  importErrors: readonly string[]
}>()

const emit = defineEmits<{
  'scenario-change': [id: ScenarioId]
  'preset-change': [id: string]
  'param-change': [key: ParamKey, value: number]
  'angle-change': [value: number]
  'import-file': [file: File]
  export: []
}>()

const definition = computed(() => SCENARIO_DEFINITIONS[props.state.scenario])
const presets = computed(() =>
  SCENARIO_PRESETS.filter((preset) => preset.scenario === props.state.scenario),
)
const scenarioOptions = SCENARIO_IDS.map((id) => SCENARIO_DEFINITIONS[id])

function valueOf(key: ParamKey): number {
  const value = (props.state.params as unknown as Record<string, unknown>)[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function handleScenario(event: Event): void {
  emit('scenario-change', (event.target as HTMLSelectElement).value as ScenarioId)
}

function handlePreset(event: Event): void {
  emit('preset-change', (event.target as HTMLSelectElement).value)
}

function handleParam(field: ScenarioField, event: Event): void {
  emit('param-change', field.key, Number((event.target as HTMLInputElement).value))
}

function handleAngle(event: Event): void {
  emit('angle-change', Number((event.target as HTMLInputElement).value))
}

function handleFile(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) emit('import-file', file)
  input.value = ''
}
</script>

<template>
  <section class="scenario" aria-labelledby="scenarioTitle">
    <div class="scenario-head">
      <h3 id="scenarioTitle">尺度情景</h3>
      <span class="mono scenario-label">{{ definition.label }}</span>
    </div>

    <label class="field">
      <span class="field-label">情景</span>
      <select class="field-input" name="scenario" autocomplete="off" :value="state.scenario" @change="handleScenario">
        <option v-for="item in scenarioOptions" :key="item.id" :value="item.id">
          {{ item.label }}
        </option>
      </select>
    </label>

    <label v-if="presets.length" class="field">
      <span class="field-label">示例参数</span>
      <select class="field-input" name="scenario-preset" autocomplete="off" :value="state.presetId ?? ''" @change="handlePreset">
        <option value="">自定义参数</option>
        <option v-for="preset in presets" :key="preset.id" :value="preset.id">
          {{ preset.label }}
        </option>
      </select>
    </label>

    <p class="formula mono">{{ definition.formula }}</p>
    <p class="scenario-summary">{{ definition.summary }}</p>

    <div class="field-grid">
      <label v-for="field in definition.fields" :key="field.key" class="field">
        <span class="field-label">
          {{ field.label }}（{{ field.unit }}）
        </span>
        <input
          class="field-input mono"
          type="number"
          inputmode="decimal"
          :name="field.key"
          autocomplete="off"
          :value="valueOf(field.key)"
          :min="field.min"
          :max="field.max"
          :step="field.step"
          :aria-invalid="Boolean(fieldErrors[field.key])"
          :aria-describedby="fieldErrors[field.key] ? `error-${field.key}` : undefined"
          @input="handleParam(field, $event)"
        />
        <span v-if="fieldErrors[field.key]" :id="`error-${field.key}`" class="field-error" role="alert">
          {{ fieldErrors[field.key] }}
        </span>
      </label>
    </div>

    <label class="field angle-field">
      <span class="field-label">角度误差 ±（°）</span>
      <input
        class="field-input mono"
        type="number"
        name="angle-error"
        inputmode="numeric"
        autocomplete="off"
        :value="state.angleErrorDeg"
        min="0"
        :max="MAX_ANGLE_ERROR_DEG"
        step="1"
        :aria-invalid="Boolean(fieldErrors.angleErrorDeg)"
        aria-describedby="error-angleErrorDeg"
        @input="handleAngle"
      />
      <span v-if="fieldErrors.angleErrorDeg" id="error-angleErrorDeg" class="field-error" role="alert">
        {{ fieldErrors.angleErrorDeg }}
      </span>
      <span v-else class="field-hint">默认 ±5°，只作用于机械臂倾角的尺度区间。</span>
    </label>

    <p v-if="state.scenario === 'scale'" class="scenario-hint" data-test="scale-hint">
      演示样例的真实尺度未知。请沿已知长度的参照物拖线或填写像素长度，并输入真实长度；未完成前不给出物理估算。
    </p>
    <p v-else-if="state.scenario === 'drone'" class="scenario-hint">
      H 是相机到受检表面的距离，不是飞行高度或相对起飞点的高度。
    </p>
    <p v-else-if="state.scenario === 'arm'" class="scenario-hint">
      倾角按局部正射近似处理，倾角越大、表面起伏越大，误差越明显。
    </p>

    <div class="actions">
      <button class="btn-secondary btn-sm" type="button" @click="emit('export')">
        导出参数 JSON
      </button>
      <label class="btn-secondary btn-sm file-button">
        导入参数 JSON
        <input
          data-test="scenario-import"
          class="file-input"
          type="file"
          name="scenario-json"
          accept="application/json,.json"
          @change="handleFile"
        />
      </label>
    </div>

    <div v-if="importErrors.length" class="import-errors" role="alert" data-test="import-errors">
      <p class="import-title">导入未生效，请修正以下问题：</p>
      <ul>
        <li v-for="(item, index) in importErrors" :key="index">{{ item }}</li>
      </ul>
    </div>
  </section>
</template>

<style scoped>
.scenario {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.scenario-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.scenario-head h3 {
  font-size: 12.5px;
  font-weight: 600;
}

.scenario-label {
  font-size: 10px;
  color: var(--ink-muted);
}

.field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.field-label {
  font-size: 11px;
  font-weight: 500;
  color: var(--ink-secondary);
}

.field-input {
  height: 34px;
  padding: 0 9px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-primary);
  font: inherit;
  font-size: 12px;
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

.field-input[aria-invalid='true'] {
  border-color: var(--signal-orange);
}

.field-error {
  font-size: 10.5px;
  line-height: 1.4;
  color: var(--signal-orange);
}

.field-hint {
  font-size: 10.5px;
  line-height: 1.4;
  color: var(--ink-muted);
}

.formula {
  padding: 7px 9px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-recessed);
  font-size: 11px;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}

.scenario-summary,
.scenario-hint {
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.scenario-hint {
  padding: 7px 9px;
  border-left: 2px solid var(--signal-orange);
  background: var(--signal-orange-soft);
}

.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
}

.angle-field {
  max-width: 180px;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}

.btn-sm {
  min-height: 30px;
  padding: 0 10px;
  font-size: 11px;
}

.file-button {
  position: relative;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
}

.file-input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}

.import-errors {
  padding: 8px 10px;
  border: 1px solid var(--signal-orange-border);
  border-radius: var(--radius-xs);
  background: var(--signal-orange-soft);
  font-size: 10.5px;
  line-height: 1.5;
}

.import-title {
  font-weight: 600;
  color: var(--ink-primary);
}

.import-errors ul {
  margin: 4px 0 0;
  padding-left: 16px;
  color: var(--ink-primary);
}

@media (max-width: 520px) {
  .field-grid {
    grid-template-columns: 1fr;
  }
}

/* 桌面宽度：情景与关键参数压成一行，把纵向空间让给比例尺与结果 */
@media (min-width: 1101px) {
  .scenario {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.5fr) minmax(180px, 0.8fr);
    gap: 10px 16px;
    align-items: start;
  }

  .scenario-head {
    grid-column: 1 / -1;
  }

  .field-grid {
    grid-column: 3;
  }

  .angle-field {
    grid-column: 4;
    max-width: none;
  }

  .formula {
    grid-column: 1 / 3;
  }

  /* 桌面紧凑行不再重复长说明，尺度提示单独占一行 */
  .scenario-summary {
    display: none;
  }

  .scenario-hint {
    grid-column: 1 / -1;
  }

  .actions {
    grid-column: 3 / 5;
    justify-content: flex-end;
    align-self: center;
  }

  .import-errors {
    grid-column: 1 / -1;
  }
}
</style>
