<script setup lang="ts">
import { computed } from 'vue'

import {
  SCENARIO_DEFINITIONS,
  SCENARIO_PRESETS,
  buildCsv,
  downloadTextFile,
  estimateAreaPx,
  areaRatio,
  estimateLengthPx,
  estimateRatio,
  scaleRange,
  type ClassGeometryResult,
  type QuantifyResult,
  type ScenarioState,
  type ScaleRange,
} from '@/lib/quantify'

/** 估算结果：像素量与物理估算并列，附误差区间、口径和 CSV 导出。 */
const props = defineProps<{
  geometry: QuantifyResult
  state: ScenarioState
  range: ScaleRange | null
  imageSize: { width: number; height: number }
  minWidthPx: number
}>()

interface EstimateItem {
  readonly label: string
  readonly value: ScaleRange
  readonly unit: string
  readonly digits: number
}

interface ClassRow {
  readonly key: string
  readonly name: string
  readonly count: number
  readonly ruleLabel: string
  readonly pixelLines: readonly string[]
  readonly estimates: readonly EstimateItem[]
  readonly caliber: string
  readonly reason: string | null
  readonly awaitingScale: boolean
  readonly widthNote: string | null
}

const definition = computed(() => SCENARIO_DEFINITIONS[props.state.scenario])
const denominatorText = computed(() => {
  const roi = props.geometry.roi
  if (props.geometry.roiUsed && roi) {
    return `ROI ${roi.width}×${roi.height}（${integer(roi.width * roi.height)} px）`
  }
  return `整图 ${props.imageSize.width}×${props.imageSize.height}（${integer(props.geometry.denominatorAreaPx)} px）`
})
const scaleText = computed(() => {
  if (!props.range) return '未设定'
  return `${scale(props.range.nominal)} mm/px（${scale(props.range.low)}–${scale(props.range.high)}）`
})
const angleNote = computed(() =>
  props.state.scenario === 'arm' ? `；倾角误差 ±${props.state.angleErrorDeg}°` : '',
)
const hasCrack = computed(() =>
  props.geometry.classes.some((item) => item.class_id === 0 && item.geometry.areaPx > 0),
)
const hasAnyMask = computed(() =>
  props.geometry.classes.some((item) => item.geometry.areaPx > 0),
)

function integer(value: number): string {
  return value.toLocaleString('zh-CN', { maximumFractionDigits: 0 })
}

function decimal(value: number, digits = 2): string {
  return value.toLocaleString('zh-CN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })
}

function scale(value: number): string {
  const digits = value < 0.01 ? 4 : value < 1 ? 3 : 2
  return decimal(value, digits)
}

function intervalText(item: EstimateItem): string {
  return `${decimal(item.value.low, item.digits)}–${decimal(item.value.high, item.digits)} ${item.unit}`
}

function pixelLines(item: ClassGeometryResult): string[] {
  if (item.rule.metrics.length === 0) return []
  const g = item.geometry
  return [
    `面积 ${integer(g.areaPx)} px`,
    `骨架总长 ${decimal(g.skeletonLengthPx, 1)} px`,
    `主路径 ${decimal(g.longestPathPx, 1)} px`,
    `平均宽 ${g.meanWidthPx === null ? '—' : decimal(g.meanWidthPx, 2)} px`,
    `最大宽 ${g.maxWidthPx === null ? '—' : decimal(g.maxWidthPx, 2)} px`,
    `方向 ${g.orientationDeg === null ? '—' : decimal(g.orientationDeg, 1)}°`,
  ]
}

function buildEstimates(
  item: ClassGeometryResult,
  range: ScaleRange | null,
): { estimates: EstimateItem[]; widthNote: string | null } {
  const g = item.geometry
  if (g.areaPx === 0 || item.rule.metrics.length === 0) {
    return { estimates: [], widthNote: null }
  }
  if (!range) {
    const estimates: EstimateItem[] = []
    if (item.rule.metrics.includes('areaRatio')) {
      const ratio = areaRatio(g.areaPx, props.geometry.denominatorAreaPx)
      if (ratio !== null) {
        estimates.push({
          label: '面积占比（像素）',
          value: { nominal: ratio * 100, low: ratio * 100, high: ratio * 100 },
          unit: '%',
          digits: 2,
        })
      }
    }
    return { estimates, widthNote: null }
  }
  const estimates: EstimateItem[] = []
  let widthNote: string | null = null
  if (item.rule.metrics.includes('length') || item.rule.metrics.includes('visibleLength')) {
    const length = estimateLengthPx(g.longestPathPx, range)
    if (length) {
      estimates.push({
        label: item.rule.metrics.includes('visibleLength') ? '可见长度' : '主路径长度',
        value: length,
        unit: 'mm',
        digits: 2,
      })
    }
  }
  if (item.rule.metrics.includes('maxWidth') || item.rule.metrics.includes('meanWidth')) {
    if (g.widthMeasurable && g.maxWidthPx !== null && g.meanWidthPx !== null) {
      const maxWidth = estimateLengthPx(g.maxWidthPx, range)
      const meanWidth = estimateLengthPx(g.meanWidthPx, range)
      if (maxWidth) estimates.push({ label: '最大宽度', value: maxWidth, unit: 'mm', digits: 2 })
      if (meanWidth) estimates.push({ label: '平均宽度', value: meanWidth, unit: 'mm', digits: 2 })
    } else {
      widthNote = `当前尺度不足以量测宽度：最小可测宽度 ${props.minWidthPx} px，实测平均宽 ${
        g.meanWidthPx === null ? '—' : decimal(g.meanWidthPx, 2)
      } px；只报告长度与面积。`
    }
  }
  if (item.rule.metrics.includes('area') || widthNote) {
    const area = estimateAreaPx(g.areaPx, g.perimeterPx, range)
    if (area) {
      estimates.push({
        label: widthNote ? '面积（宽度不可测时的补充）' : '面积',
        value: area,
        unit: 'mm²',
        digits: 2,
      })
      if (item.rule.metrics.includes('areaRatio')) {
        const ratio = estimateRatio(area, props.geometry.denominatorAreaPx, range)
        if (ratio) {
          estimates.push({
            label: '面积占比',
            value: {
              nominal: ratio.nominal * 100,
              low: ratio.low * 100,
              high: ratio.high * 100,
            },
            unit: '%',
            digits: 2,
          })
        }
      }
    }
  }
  return { estimates, widthNote }
}

const rows = computed<ClassRow[]>(() =>
  props.geometry.classes.map((item) => {
    const hasPhysicalRule = item.rule.metrics.length > 0
    const { estimates, widthNote } = buildEstimates(item, props.range)
    return {
      key: String(item.class_id),
      name: item.class_name,
      count: item.instance_count,
      ruleLabel: item.rule.label,
      pixelLines: pixelLines(item),
      estimates,
      caliber: `面积分母：${denominatorText.value}；边界 ±1 px${angleNote.value}；宽度为距离变换直径近似，方向为 PCA 长轴。`,
      reason: item.rule.reason,
      awaitingScale: hasPhysicalRule && props.range === null && item.geometry.areaPx > 0,
      widthNote,
    }
  }),
)

const comparison = computed(() => {
  const entries = SCENARIO_PRESETS.filter((preset) => preset.scenario !== 'scale').map(
    (preset) => {
      const range = scaleRange(preset.scenario, preset.params, props.state.angleErrorDeg)
      return {
        id: preset.id,
        label: preset.label,
        scenario: SCENARIO_DEFINITIONS[preset.scenario].label,
        mmPerPixel: range?.nominal ?? null,
        twoPixelMm: range ? range.nominal * props.minWidthPx : null,
      }
    },
  )
  if (props.state.scenario === 'scale' && props.range) {
    entries.unshift({
      id: 'current-scale',
      label: '当前参照物比例尺',
      scenario: '参照物比例尺',
      mmPerPixel: props.range.nominal,
      twoPixelMm: props.range.nominal * props.minWidthPx,
    })
  }
  return entries
})

const crackWidth = computed(() => {
  const crack = props.geometry.classes.find((item) => item.class_id === 0)
  if (!crack || crack.geometry.areaPx === 0) return null
  return {
    mean: crack.geometry.meanWidthPx,
    measurable: crack.geometry.widthMeasurable,
  }
})

function exportCsv(): void {
  const header = [
    '情景',
    '参数 JSON',
    '角度误差(°)',
    'mm/px',
    '类别',
    '规则',
    '指标',
    '估算值',
    '下限',
    '上限',
    '单位',
    '面积占比分母',
    '估算说明',
  ]
  const dataRows: (string | number | null)[][] = [header]
  const params = JSON.stringify(props.state.params)
  for (const row of rows.value) {
    if (row.reason) {
      dataRows.push([
        definition.value.label,
        params,
        props.state.angleErrorDeg,
        props.range?.nominal ?? '',
        row.name,
        row.ruleLabel,
        '不量化',
        '',
        '',
        '',
        '',
        denominatorText.value,
        row.reason,
      ])
      continue
    }
    if (row.estimates.length === 0) {
      dataRows.push([
        definition.value.label,
        params,
        props.state.angleErrorDeg,
        props.range?.nominal ?? '',
        row.name,
        row.ruleLabel,
        row.awaitingScale ? '等待比例尺' : '无指标',
        '',
        '',
        '',
        '',
        denominatorText.value,
        row.widthNote ?? '参数化估算，非实测值',
      ])
      continue
    }
    for (const item of row.estimates) {
      dataRows.push([
        definition.value.label,
        params,
        props.state.angleErrorDeg,
        props.range?.nominal ?? '',
        row.name,
        row.ruleLabel,
        item.label,
        item.value.nominal,
        item.value.low,
        item.value.high,
        item.unit,
        denominatorText.value,
        `${row.caliber}${row.widthNote ? ` ${row.widthNote}` : ''} 参数化估算，非实测值。`,
      ])
    }
  }
  downloadTextFile('quantify-estimates.csv', buildCsv(dataRows), 'text/csv;charset=utf-8')
}
</script>

<template>
  <section class="results" aria-labelledby="quantifyResultsTitle" data-test="quantify-results">
    <div class="results-head">
      <h3 id="quantifyResultsTitle">估算结果</h3>
      <button class="btn-secondary btn-sm" type="button" @click="exportCsv">
        导出 CSV
      </button>
    </div>

    <dl class="summary">
      <div>
        <dt>情景</dt>
        <dd>{{ definition.label }}</dd>
      </div>
      <div>
        <dt>mm/px</dt>
        <dd>{{ scaleText }}</dd>
      </div>
      <div>
        <dt>面积占比分母</dt>
        <dd>{{ denominatorText }}</dd>
      </div>
    </dl>

    <p class="caveat">
      误差区间按边界 ±1 px{{ angleNote }}推算；平均宽 = 面积 / 骨架总长；最大宽为距离变换直径近似，与规范测点宽度不同。
    </p>

    <div v-if="!hasAnyMask" class="empty" data-test="quantify-empty-mask">
      当前结果没有可用掩膜，无法计算像素几何量。
    </div>
    <div v-else-if="!hasCrack" class="empty crack-empty" data-test="crack-empty">
      本图未检出裂缝，长度与宽度估算不适用；面状类的面积估算照常显示。
    </div>

    <div v-if="rows.length" class="result-cards">
      <article v-for="row in rows" :key="row.key" class="result-card">
        <header class="card-head">
          <strong>{{ row.name }}</strong>
          <span class="class-meta">{{ row.count }} 个实例 · {{ row.ruleLabel }}</span>
        </header>

        <div class="card-grid">
          <section class="card-section">
            <h4>像素量</h4>
            <span v-for="line in row.pixelLines" :key="line" class="pixel-line mono">
              {{ line }}
            </span>
            <span v-if="row.reason" class="reason">{{ row.reason }}</span>
          </section>

          <section class="card-section">
            <h4>物理估算</h4>
            <p v-if="row.awaitingScale" class="awaiting">设置比例尺后显示。</p>
            <p v-else-if="row.estimates.length === 0 && !row.reason" class="awaiting">
              该类别不输出物理估算。
            </p>
            <div v-for="item in row.estimates" :key="item.label" class="estimate-line">
              <span class="estimate-label">{{ item.label }}</span>
              <strong class="mono">
                {{ decimal(item.value.nominal, item.digits) }} {{ item.unit }}
              </strong>
              <span class="interval mono">{{ intervalText(item) }}</span>
            </div>
          </section>

          <section class="card-section caliber-section">
            <h4>口径</h4>
            <p class="caliber">{{ row.caliber }}</p>
          </section>
        </div>

        <p v-if="row.widthNote" class="width-note">{{ row.widthNote }}</p>
      </article>
    </div>

    <details class="comparison">
      <summary>预设情景尺度对比</summary>
      <div class="comparison-body">
        <table class="comparison-table">
          <thead>
            <tr>
              <th scope="col">预设</th>
              <th scope="col">情景</th>
              <th scope="col">mm/px</th>
              <th scope="col">{{ minWidthPx }} px 对应宽度</th>
              <th scope="col">本图裂缝宽度</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in comparison" :key="item.id">
              <td>{{ item.label }}</td>
              <td>{{ item.scenario }}</td>
              <td class="mono">{{ item.mmPerPixel === null ? '未设定' : scale(item.mmPerPixel) }}</td>
              <td class="mono">
                {{ item.twoPixelMm === null ? '—' : `${decimal(item.twoPixelMm, 2)} mm` }}
              </td>
              <td>
                <template v-if="crackWidth">
                  {{ crackWidth.mean === null ? '—' : `${decimal(crackWidth.mean, 2)} px` }}
                  （{{ crackWidth.measurable ? '可测' : '不可测' }}）
                </template>
                <template v-else>未检出裂缝</template>
              </td>
            </tr>
          </tbody>
        </table>
        <p class="comparison-note">
          宽度可测性只取决于像素宽度（阈值 {{ minWidthPx }} px），与情景无关；情景改变的是每个像素对应的物理尺寸。
          近拍情景的 {{ minWidthPx }} px 对应宽度更小，适合观察细部；普查情景适合大范围面状病害定位，不能据此判断细裂纹宽度。
        </p>
      </div>
    </details>
  </section>
</template>

<style scoped>
.results {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.results-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.results-head h3 {
  font-size: 12.5px;
  font-weight: 600;
}

.btn-sm {
  min-height: 28px;
  padding: 0 10px;
  font-size: 11px;
}

/* 每个类别一张卡片：桌面并排三区，窄屏纵向堆叠，不产生横向滚动 */
.result-cards {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.result-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid var(--hairline);
  border-radius: 5px;
  background: var(--bg-surface);
}

.card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 10px;
  padding-bottom: 6px;
  border-bottom: 1px solid var(--hairline);
}

.card-head strong {
  font-size: 12.5px;
  color: var(--ink-primary);
}

.card-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.85fr) minmax(0, 1.15fr) minmax(0, 1fr);
  gap: 10px 14px;
}

.card-section {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.card-section h4 {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.05em;
  color: var(--ink-muted);
  text-transform: uppercase;
}

.card-section .pixel-line {
  white-space: normal;
}

.card-section .caliber {
  min-width: 0;
}

@media (max-width: 900px) {
  .card-grid {
    grid-template-columns: 1fr;
  }
}

.summary {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
}

.summary > div {
  padding: 7px 9px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
}

.summary dt {
  font-size: 10px;
  color: var(--ink-muted);
}

.summary dd {
  margin: 2px 0 0;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
  font-variant-numeric: tabular-nums;
}

.caveat {
  padding: 7px 9px;
  border-left: 2px solid var(--signal-orange);
  background: var(--signal-orange-soft);
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ink-primary);
}

.empty {
  padding: 10px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.crack-empty {
  border-left: 2px solid var(--signal-orange);
  background: var(--signal-orange-soft);
  color: var(--ink-primary);
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
}

.result-table {
  width: 100%;
  min-width: 720px;
  border-collapse: collapse;
  font-size: 10.5px;
}

.result-table th {
  padding: 7px 9px;
  border-bottom: 1px solid var(--hairline);
  text-align: left;
  font-size: 10px;
  font-weight: 600;
  color: var(--ink-muted);
  white-space: nowrap;
}

.result-table td {
  padding: 8px 9px;
  border-bottom: 1px solid var(--hairline);
  vertical-align: top;
}

.result-table tr:last-child td {
  border-bottom: none;
}

.class-cell strong {
  display: block;
  font-size: 11.5px;
  color: var(--ink-primary);
}

.class-meta {
  display: block;
  margin-top: 2px;
  color: var(--ink-muted);
}

.pixel-cell {
  min-width: 180px;
}

.pixel-line {
  display: block;
  font-size: 10px;
  line-height: 1.6;
  color: var(--ink-secondary);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.estimate-cell {
  min-width: 200px;
}

.estimate-line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 1px 8px;
  padding: 4px 0;
  border-bottom: 1px dashed var(--hairline);
}

.estimate-line:last-child {
  border-bottom: none;
}

.estimate-label {
  font-size: 10.5px;
  color: var(--ink-secondary);
}

.estimate-line strong {
  font-size: 11px;
  color: var(--ink-primary);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.interval {
  grid-column: 1 / -1;
  font-size: 9.5px;
  color: var(--ink-muted);
}

.awaiting,
.width-note {
  margin: 0;
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.width-note {
  margin-top: 5px;
  padding: 5px 7px;
  border-left: 2px solid var(--signal-orange);
  background: var(--signal-orange-soft);
  color: var(--ink-primary);
}

.reason {
  display: block;
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.caliber {
  min-width: 200px;
  font-size: 10px;
  line-height: 1.5;
  color: var(--ink-muted);
}

.comparison {
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
}

.comparison summary {
  padding: 8px 10px;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-secondary);
  cursor: pointer;
}

.comparison-body {
  padding: 0 10px 10px;
}

.comparison-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 10px;
}

.comparison-table th {
  padding: 5px 6px;
  border-bottom: 1px solid var(--hairline);
  text-align: left;
  font-weight: 600;
  color: var(--ink-muted);
}

.comparison-table td {
  padding: 5px 6px;
  border-bottom: 1px solid var(--hairline);
  color: var(--ink-secondary);
}

.comparison-table tr:last-child td {
  border-bottom: none;
}

.comparison-note {
  margin: 7px 0 0;
  font-size: 10px;
  line-height: 1.5;
  color: var(--ink-muted);
}

@media (max-width: 640px) {
  .summary {
    grid-template-columns: 1fr;
  }

  .result-table {
    min-width: 0;
  }

  .result-table thead {
    display: none;
  }

  .result-table,
  .result-table tbody,
  .result-table tr,
  .result-table td {
    display: block;
    width: 100%;
  }

  .result-table tr {
    padding: 7px 0;
    border-bottom: 1px solid var(--hairline);
  }

  .result-table tr:last-child {
    border-bottom: none;
  }

  .result-table td {
    padding: 4px 9px;
    border-bottom: none;
  }

  .result-table td::before {
    content: attr(data-label);
    display: block;
    margin-bottom: 2px;
    font-size: 9.5px;
    font-weight: 600;
    color: var(--ink-muted);
  }

  .pixel-cell,
  .estimate-cell,
  .caliber {
    min-width: 0;
  }

  .pixel-line {
    white-space: normal;
  }

  .comparison-table {
    display: block;
    overflow-x: auto;
    white-space: nowrap;
  }
}
</style>
