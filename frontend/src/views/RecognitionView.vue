<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { recognizeImage } from '@/api/endpoints'
import { toMessage } from '@/api/errors'
import type { InferenceInstance, InferenceResponse } from '@/api/types'
import MetricsPanel from '@/components/MetricsPanel.vue'
import PageHeader from '@/components/PageHeader.vue'
import RecognitionOverlay from '@/components/RecognitionOverlay.vue'
import { demoAssetUrl, loadDemoManifest, loadDemoResult } from '@/demo/catalog'
import type { DemoManifest, DemoSample } from '@/demo/catalog'
import { isDemoMode } from '@/demo/config'
import { classColor } from '@/lib/inferenceOverlay'
import { useSessionStore } from '@/stores/session'

/**
 * 单图病害识别：上传 → 同步推理 → 掩膜与框叠加 → 实例表。
 *
 * 页面不提供自动安全结论；阈值变化会使旧结果失效，避免用不同口径比较。
 * 静态演示模式（构建时开启）改为选择预计算样例并读取 `public/demo/` 的
 * 接口原始 JSON；除数据来源外，叠加、筛选、表格与指标面板保持一致。
 */
const MAX_BYTES = 10 * 1024 * 1024
const ACCEPTED_TYPES = ['image/jpeg', 'image/jpg', 'image/png']

const demo = isDemoMode()
const session = useSessionStore()
const file = shallowRef<File | null>(null)
const contentType = shallowRef('')
const previewUrl = shallowRef<string | null>(null)
const fileError = shallowRef<string | null>(null)
const result = shallowRef<InferenceResponse | null>(null)
const requestError = shallowRef<string | null>(null)
const submitting = shallowRef(false)
const conf = ref(0.25)
const hiddenClasses = ref<number[]>([])
const showMasks = ref(!demo)
const showBoxes = ref(true)
const demoManifest = shallowRef<DemoManifest | null>(null)
const demoSample = shallowRef<DemoSample | null>(null)
let controller: AbortController | null = null

const MIN_CONF = 0.05
const confValid = computed(
  () => Number.isFinite(conf.value) && conf.value >= MIN_CONF && conf.value <= 1,
)
const fileSize = computed(() => {
  const bytes = file.value?.size ?? 0
  if (bytes <= 0) return ''
  return bytes >= 1024 * 1024
    ? `${(bytes / (1024 * 1024)).toFixed(3)} MiB`
    : `${Math.max(1, Math.round(bytes / 1024))} KiB`
})
const visibleInstances = computed(() =>
  (result.value?.instances ?? []).filter((item) => !hiddenClasses.value.includes(item.class_id)),
)
const classSummary = computed(() => {
  const summary = new Map<number, { id: number; name: string; count: number; color: string }>()
  for (const item of result.value?.instances ?? []) {
    const entry = summary.get(item.class_id) ?? {
      id: item.class_id,
      name: item.class_name,
      count: 0,
      color: classColor(item.class_id),
    }
    entry.count += 1
    summary.set(item.class_id, entry)
  }
  return [...summary.values()].sort((left, right) => left.id - right.id)
})
const submitLabel = computed(() => {
  if (demo) return submitting.value ? '载入中…' : '载入演示结果'
  return submitting.value ? '推理中…' : '开始识别'
})
/** 按 MIME 或扩展名判定上传类型；服务端仍会二次校验内容。 */
function mediaTypeOf(candidate: File): string {
  if (candidate.type === 'image/jpg') return 'image/jpeg'
  if (ACCEPTED_TYPES.includes(candidate.type)) return candidate.type
  const name = candidate.name.toLowerCase()
  if (name.endsWith('.png')) return 'image/png'
  if (name.endsWith('.jpg') || name.endsWith('.jpeg')) return 'image/jpeg'
  return ''
}

function releasePreview(): void {
  if (previewUrl.value && typeof URL.revokeObjectURL === 'function') {
    URL.revokeObjectURL(previewUrl.value)
  }
  previewUrl.value = null
}

/** 选择新文件时立即作废旧结果与预览，避免展示上一张图的结论。 */
function selectFile(next: File | null): void {
  controller?.abort()
  controller = null
  submitting.value = false
  result.value = null
  requestError.value = null
  fileError.value = null
  releasePreview()
  file.value = null
  if (!next) return
  const media = mediaTypeOf(next)
  if (!media) {
    fileError.value = '仅支持 JPEG 或 PNG 图片'
    return
  }
  if (next.size > MAX_BYTES) {
    fileError.value = '图片超过 10 MiB 上限'
    return
  }
  file.value = next
  contentType.value = media
  previewUrl.value = typeof URL.createObjectURL === 'function' ? URL.createObjectURL(next) : null
}

function handleInput(event: Event): void {
  const target = event.target as HTMLInputElement
  selectFile(target.files?.[0] ?? null)
  target.value = ''
}

function handleDrop(event: DragEvent): void {
  selectFile(event.dataTransfer?.files?.[0] ?? null)
}

function toggleClass(classId: number): void {
  hiddenClasses.value = hiddenClasses.value.includes(classId)
    ? hiddenClasses.value.filter((item) => item !== classId)
    : [...hiddenClasses.value, classId]
}

function isVisible(classId: number): boolean {
  return !hiddenClasses.value.includes(classId)
}

function formatBox(instance: InferenceInstance): string {
  return instance.bbox.map((value) => Math.round(value)).join(', ')
}

function formatMask(instance: InferenceInstance): string {
  return `${instance.mask.width}×${instance.mask.height} @ ${instance.mask.x},${instance.mask.y}`
}

/** 选择演示样例；清空旧结果，等待用户点击载入。 */
function selectDemo(sample: DemoSample): void {
  controller?.abort()
  controller = null
  submitting.value = false
  result.value = null
  requestError.value = null
  fileError.value = null
  hiddenClasses.value = []
  demoSample.value = sample
  releasePreview()
  previewUrl.value = demoAssetUrl(sample.image)
}

/** 读取当前样例的预计算 JSON，并复用在线结果的展示路径。 */
async function submitDemo(): Promise<void> {
  const sample = demoSample.value
  if (!sample || !demoManifest.value) return
  controller?.abort()
  const active = new AbortController()
  controller = active
  submitting.value = true
  requestError.value = null
  result.value = null
  try {
    const response = await loadDemoResult(sample, active.signal)
    if (active.signal.aborted) return
    result.value = response
    hiddenClasses.value = []
  } catch (error) {
    if (!active.signal.aborted) requestError.value = toMessage(error)
  } finally {
    if (controller === active) submitting.value = false
  }
}

/** 首次进入演示模式时载入清单，并直接展示第一个样例。 */
async function initDemo(): Promise<void> {
  submitting.value = true
  requestError.value = null
  try {
    const manifest = await loadDemoManifest()
    demoManifest.value = manifest
    conf.value = manifest.conf
    const first = manifest.samples[0]
    if (!first) return
    demoSample.value = first
    previewUrl.value = demoAssetUrl(first.image)
    result.value = await loadDemoResult(first)
  } catch (error) {
    requestError.value = toMessage(error)
  } finally {
    submitting.value = false
  }
}


async function submit(): Promise<void> {
  if (demo) {
    await submitDemo()
    return
  }
  const current = file.value
  if (!current || submitting.value || !confValid.value) return
  controller?.abort()
  const active = new AbortController()
  controller = active
  submitting.value = true
  requestError.value = null
  result.value = null
  try {
    const response = await recognizeImage(session.projectId, current, {
      conf: conf.value,
      device: 'cpu',
      contentType: contentType.value,
      signal: active.signal,
    })
    if (active.signal.aborted) return
    result.value = response
    hiddenClasses.value = []
  } catch (error) {
    if (!active.signal.aborted) requestError.value = toMessage(error)
  } finally {
    if (controller === active) submitting.value = false
  }
}

watch(conf, () => {
  if (demo) return
  if (!result.value && !submitting.value) return
  controller?.abort()
  controller = null
  submitting.value = false
  result.value = null
  requestError.value = null
})

onMounted(() => {
  if (demo) void initDemo()
})

onBeforeUnmount(() => {
  controller?.abort()
  controller = null
  releasePreview()
})
</script>

<template>
  <section class="recognition-page">
    <PageHeader
      title="病害识别"
      :summary="
        demo
          ? '选择已确认可公开展示的样图，查看 R800-s43 预先计算的实例框、裁剪掩膜与指标；仅作辅助检视，不给出安全结论。'
          : '上传单张桥检图片，使用 GadaSeg-R@800 返回实例框与裁剪掩膜；仅作辅助检视，不给出安全结论。'
      "
    />

    <p v-if="demo" class="demo-note" data-test="demo-note" role="note">
      演示使用预先计算的结果；在线识别需本地启动后端。样例图已确认可公开展示。
    </p>

    <p class="safety-note" role="note">
      置信度不是结构安全概率，结果需人工复核；框面积不代表病害面积。
    </p>

    <div class="recognition-grid">
      <!-- 左栏：影像输入与阈值控制 -->
      <article class="instrument-surface panel">
        <div class="panel-head">
          <h2>{{ demo ? '演示样例' : '影像输入' }}</h2>
          <span class="mono panel-api">{{ demo ? 'precomputed json' : 'POST /inference' }}</span>
        </div>

        <div class="panel-body">
          <div v-if="demo" class="sample-list" data-test="demo-samples">
            <button
              v-for="sample in demoManifest?.samples ?? []"
              :key="sample.id"
              class="sample-card"
              type="button"
              :class="{ 'is-active': demoSample?.id === sample.id }"
              :aria-pressed="demoSample?.id === sample.id"
              @click="selectDemo(sample)"
            >
              <img class="sample-thumb" :src="demoAssetUrl(sample.image)" :alt="sample.title" />
              <span class="sample-title">{{ sample.title }}</span>
              <span class="sample-desc">{{ sample.description }}</span>
              <span class="mono sample-meta">
                {{ sample.width }}×{{ sample.height }} · {{ sample.instance_count }} 实例
              </span>
            </button>
            <p v-if="!demoManifest && submitting" class="hint">正在载入演示清单…</p>
          </div>

          <label
            v-if="!demo"
            class="dropzone"
            :class="{ 'has-file': file, 'has-error': fileError }"
            @dragover.prevent
            @drop.prevent="handleDrop"
          >
            <input
              data-test="image-input"
              class="file-input"
              type="file"
              accept="image/jpeg,image/png"
              @change="handleInput"
            />
            <span class="drop-mark" aria-hidden="true">＋</span>
            <span class="drop-title">{{ file ? file.name : '拖入或选择一张图片' }}</span>
            <span class="drop-meta">
              {{ file ? fileSize : 'JPEG / PNG，单张不超过 10 MiB' }}
            </span>
          </label>

          <p v-if="fileError" class="field-error" role="alert">{{ fileError }}</p>

          <div class="controls">
            <label class="field">
              <span>置信度阈值</span>
              <input
                v-model.number="conf"
                data-test="conf-input"
                type="number"
                min="0.05"
                max="1"
                step="0.01"
                :disabled="demo"
              />
            </label>

            <div class="toggle-group" role="group" aria-label="叠加显示">
              <button
                class="toggle-btn"
                type="button"
                :aria-pressed="showMasks"
                @click="showMasks = !showMasks"
              >
                掩膜
              </button>
              <button
                class="toggle-btn"
                type="button"
                :aria-pressed="showBoxes"
                @click="showBoxes = !showBoxes"
              >
                外接框
              </button>
            </div>
          </div>

          <p class="hint">
            <template v-if="demo">
              演示结果按 conf={{ conf }} 预先计算，阈值输入在演示模式中锁定；在线识别可调整阈值。
              演示默认显示外接框，打开“掩膜”可查看模型输出的掩膜区域。
            </template>
            <template v-else>
              展示默认 conf 0.25；接口下限 0.05。评测口径 0.001 仅用于离线评价，不对外开放。修改阈值会清空旧结果。
            </template>
          </p>

          <button
            class="btn-primary submit-btn"
            data-test="recognize-submit"
            type="button"
            :disabled="demo ? !demoSample || submitting : !file || submitting || !confValid"
            @click="submit"
          >
            {{ submitLabel }}
          </button>

          <div v-if="requestError" class="error-strip" role="alert">
            <span class="error-hazard" aria-hidden="true" />
            <p class="error-text">{{ requestError }}</p>
          </div>
        </div>
      </article>

      <!-- 右栏：原图与掩膜叠加 -->
      <article class="instrument-surface panel view-panel">
        <div class="panel-head">
          <h2>叠加视图</h2>
          <span v-if="result" class="mono panel-api">
            {{ result.instances.length }} 个实例 · {{ result.image.width }}×{{ result.image.height }}
          </span>
        </div>

        <div class="view-body">
          <RecognitionOverlay
            v-if="result && previewUrl"
            :image-url="previewUrl"
            :image-size="result.image"
            :instances="visibleInstances"
            :show-masks="showMasks"
            :show-boxes="showBoxes"
          />
          <div v-else class="placeholder">
            <span class="placeholder-mark" aria-hidden="true">◫</span>
            <p v-if="demo">
              {{ submitting ? '正在载入样例结果…' : '选择样例并载入后，在此显示掩膜与框。' }}
            </p>
            <p v-else>{{ submitting ? '正在执行推理…' : '上传图片并识别后，在此显示掩膜与框。' }}</p>
            <p class="placeholder-sub">
              {{ demo ? '演示结果来自预计算 JSON；显示缩放不改变坐标。' : '原图坐标由后端还原，显示缩放不改变检测结果。' }}
            </p>
          </div>
        </div>
      </article>
    </div>

    <div class="lower-grid">
      <!-- 实例清单 -->
      <article class="instrument-surface panel">
        <div class="panel-head">
          <h2>实例清单</h2>
          <span class="mono panel-api">mask · png</span>
        </div>

        <div class="panel-body">
          <div v-if="classSummary.length" class="class-chips" aria-label="类别筛选">
            <button
              v-for="item in classSummary"
              :key="item.id"
              class="class-chip"
              data-test="class-chip"
              type="button"
              :class="{ 'is-off': !isVisible(item.id) }"
              :aria-pressed="isVisible(item.id)"
              @click="toggleClass(item.id)"
            >
              <span class="chip-dot" :style="{ background: item.color }" />
              <span>{{ item.name }}</span>
              <span class="mono chip-count">{{ item.count }}</span>
            </button>
          </div>

          <div v-if="!result" class="empty-note">尚未执行识别。</div>
          <div v-else-if="result.instances.length === 0" class="empty-note">
            未检出超过当前阈值的实例。
          </div>
          <div v-else-if="visibleInstances.length === 0" class="empty-note">
            已隐藏全部类别，可在上方重新开启。
          </div>
          <div v-else class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th scope="col">#</th>
                  <th scope="col">类别</th>
                  <th scope="col">置信度</th>
                  <th scope="col">外接框 (x1, y1, x2, y2)</th>
                  <th scope="col">掩膜 (宽×高 @ x,y)</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(item, index) in visibleInstances"
                  :key="`${item.class_id}-${index}`"
                  data-test="instance-row"
                >
                  <td class="mono">{{ String(index + 1).padStart(2, '0') }}</td>
                  <td>
                    <span class="row-class">
                      <span class="chip-dot" :style="{ background: classColor(item.class_id) }" />
                      {{ item.class_name }}
                    </span>
                  </td>
                  <td class="mono">{{ item.score.toFixed(3) }}</td>
                  <td class="mono">{{ formatBox(item) }}</td>
                  <td class="mono">{{ formatMask(item) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </article>

      <!-- 模型口径与许可 -->
      <MetricsPanel :loaded-sha="result?.model_sha256_prefix ?? null" :demo-mode="demo" />
    </div>
  </section>
</template>

<style scoped>
.recognition-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.safety-note {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid var(--signal-orange-border);
  border-left: 3px solid var(--signal-orange);
  border-radius: var(--radius-xs);
  background: var(--signal-orange-soft);
  color: var(--ink-primary);
  font-size: 12px;
  line-height: 1.5;
}

.demo-note {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 12px;
  border: 1px solid var(--signal-jade-border);
  border-left: 3px solid var(--signal-jade);
  border-radius: var(--radius-xs);
  background: var(--signal-jade-soft);
  color: var(--ink-primary);
  font-size: 12px;
  line-height: 1.5;
}

.sample-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.sample-card {
  display: grid;
  grid-template-columns: 76px minmax(0, 1fr);
  grid-template-areas:
    'thumb title'
    'thumb desc'
    'thumb meta';
  gap: 2px 10px;
  align-items: center;
  padding: 8px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  font: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background-color 0.15s ease;
}

.sample-card:hover {
  border-color: var(--ink-primary);
  background: #ffffff;
}

.sample-card.is-active {
  border-color: var(--ink-primary);
  background: #ffffff;
  box-shadow: inset 0 0 0 1px var(--ink-primary);
}

.sample-thumb {
  grid-area: thumb;
  width: 76px;
  height: 56px;
  object-fit: cover;
  border-radius: var(--radius-xs);
  background: var(--bg-recessed);
}

.sample-title {
  grid-area: title;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-primary);
}

.sample-desc {
  grid-area: desc;
  font-size: 11px;
  line-height: 1.45;
  color: var(--ink-secondary);
}

.sample-meta {
  grid-area: meta;
  font-size: 10.5px;
  color: var(--ink-muted);
}

.recognition-grid {
  display: grid;
  grid-template-columns: minmax(300px, 0.82fr) minmax(0, 1.5fr);
  gap: 16px;
  align-items: stretch;
}

.lower-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(300px, 0.9fr);
  gap: 16px;
  align-items: stretch;
}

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
  flex: 1;
}

.dropzone {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  min-height: 132px;
  padding: 18px;
  border: 1px dashed var(--hairline-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  cursor: pointer;
  text-align: center;
  transition:
    border-color 0.16s ease,
    background-color 0.16s ease;
}

.dropzone:hover,
.dropzone.has-file {
  border-color: var(--ink-primary);
  background: #ffffff;
}

.dropzone.has-error {
  border-color: var(--signal-orange);
  background: var(--signal-orange-soft);
}

.file-input {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  opacity: 0;
  cursor: pointer;
}

.drop-mark {
  font-size: 20px;
  line-height: 1;
  color: var(--signal-orange);
}

.drop-title {
  font-size: 13px;
  font-weight: 550;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}

.drop-meta {
  font-size: 11.5px;
  color: var(--ink-muted);
}

.field-error {
  font-size: 12px;
  color: var(--signal-orange);
}

.controls {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  flex: 1;
}

.field span {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-secondary);
}

.field input {
  width: 100%;
  height: 36px;
  padding: 0 11px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-primary);
  font: inherit;
  font-size: 13px;
  outline: none;
}

.field input:focus {
  border-color: var(--ink-primary);
  background: #ffffff;
}

.toggle-group {
  display: inline-flex;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  overflow: hidden;
  background: var(--bg-surface);
}

.toggle-btn {
  height: 36px;
  padding: 0 12px;
  border: none;
  border-right: 1px solid var(--hairline);
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.toggle-btn:last-child {
  border-right: none;
}

.toggle-btn[aria-pressed='true'] {
  background: var(--ink-primary);
  color: #f9f8f4;
}

.hint {
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ink-muted);
}

.submit-btn {
  width: 100%;
  min-height: 38px;
}

.submit-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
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

.view-body {
  flex: 1;
  height: clamp(320px, 52vh, 600px);
  min-height: 320px;
  display: flex;
}

.view-body > * {
  flex: 1;
}

.placeholder {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 26px;
  text-align: center;
  background: var(--bg-recessed);
  color: var(--ink-secondary);
  font-size: 12.5px;
}

.placeholder-mark {
  font-size: 24px;
  color: var(--ink-faint);
}

.placeholder-sub {
  font-size: 11.5px;
  color: var(--ink-muted);
}

.class-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.class-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 26px;
  padding: 0 9px;
  border: 1px solid var(--hairline-strong);
  border-radius: 999px;
  background: var(--bg-surface);
  color: var(--ink-primary);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
}

.class-chip.is-off {
  opacity: 0.42;
  text-decoration: line-through;
}

.chip-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
  flex-shrink: 0;
}

.chip-count {
  font-size: 10.5px;
  color: var(--ink-muted);
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
}

.row-class {
  display: inline-flex;
  align-items: center;
  gap: 6px;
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

@media (max-width: 1100px) {
  .recognition-grid,
  .lower-grid {
    grid-template-columns: 1fr;
  }

  .view-body {
    height: clamp(300px, 46vh, 520px);
  }
}

@media (max-width: 600px) {
  .controls {
    flex-direction: column;
    align-items: stretch;
  }

  .toggle-group {
    display: grid;
    grid-template-columns: 1fr 1fr;
  }

  .toggle-btn {
    border-right: 1px solid var(--hairline);
  }
}
</style>