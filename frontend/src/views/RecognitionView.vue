<script setup lang="ts">
import gsap from 'gsap'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { recognizeImage } from '@/api/endpoints'
import { toMessage } from '@/api/errors'
import type { InferenceResponse } from '@/api/types'
import MetricsPanel from '@/components/MetricsPanel.vue'
import PageHeader from '@/components/PageHeader.vue'
import QuantifyPanel from '@/components/quantify/QuantifyPanel.vue'
import InstanceTable from '@/components/recognition/InstanceTable.vue'
import RecognitionEntry from '@/components/recognition/RecognitionEntry.vue'
import RecognitionViewer from '@/components/recognition/RecognitionViewer.vue'
import { useGsapScope } from '@/composables/useGsapScope'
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
const pageRef = ref<HTMLElement | null>(null)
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
const submitDisabled = computed(() =>
  demo ? !demoSample.value || submitting.value : !file.value || submitting.value || !confValid.value,
)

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

function toggleClass(classId: number): void {
  hiddenClasses.value = hiddenClasses.value.includes(classId)
    ? hiddenClasses.value.filter((item) => item !== classId)
    : [...hiddenClasses.value, classId]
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

useGsapScope(pageRef, ({ reducedMotion }) => {
  if (reducedMotion) return
  const tl = gsap.timeline({ defaults: { ease: 'expo.out' } })
  tl.from('.entry-panel', { opacity: 0, y: 14, duration: 0.5 }, 0.06)
    .from('.viewer-panel', { opacity: 0, y: 18, duration: 0.62 }, 0.12)
    .from('.viewer-body', { opacity: 0.4, scale: 1.012, duration: 0.9 }, 0.24)
    .from('.quantify-panel', { opacity: 0, y: 12, duration: 0.45 }, 0.3)
    .from('.lower-grid > *', { opacity: 0, y: 12, duration: 0.45, stagger: 0.07 }, 0.34)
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
  <section ref="pageRef" class="recognition-page">
    <PageHeader
      title="病害识别"
      :summary="
        demo
          ? '选择已确认可公开展示的样图，查看 R800-s43 预先计算的实例框、裁剪掩膜与指标；仅作辅助检视，不给出安全结论。'
          : '上传单张桥检图片，使用 GadaSeg-R@800 返回实例框与裁剪掩膜；仅作辅助检视，不给出安全结论。'
      "
    />

    <div class="briefing" :class="{ 'has-demo': demo }">
      <p class="safety-note" role="note">
        置信度不是结构安全概率，结果需人工复核；框面积不代表病害面积。
      </p>
      <p v-if="demo" class="demo-note" data-test="demo-note" role="note">
        演示使用预先计算的结果；在线识别需本地启动后端。样例图已确认可公开展示。
      </p>
    </div>

    <div class="recognition-grid">
      <RecognitionEntry
        :demo="demo"
        :samples="demoManifest?.samples ?? []"
        :selected-id="demoSample?.id ?? null"
        :loading="!demoManifest && submitting"
        :submitting="submitting"
        :file="file"
        :file-size="fileSize"
        :file-error="fileError"
        :error="requestError"
        :submit-label="submitLabel"
        :disabled="submitDisabled"
        :conf="conf"
        @select-sample="selectDemo"
        @select-file="selectFile"
        @submit="submit"
      />

      <RecognitionViewer
        :demo="demo"
        :conf="conf"
        :show-masks="showMasks"
        :show-boxes="showBoxes"
        :result="result"
        :preview-url="previewUrl"
        :submitting="submitting"
        :instances="visibleInstances"
        :class-summary="classSummary"
        :hidden-classes="hiddenClasses"
        @update:conf="conf = $event"
        @update:show-masks="showMasks = $event"
        @update:show-boxes="showBoxes = $event"
        @toggle-class="toggleClass"
      />
    </div>

    <QuantifyPanel :result="result" :image-url="previewUrl" />

    <div class="lower-grid">
      <InstanceTable :result="result" :instances="visibleInstances" />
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

.briefing {
  display: grid;
  grid-template-columns: 1fr;
  gap: 10px;
}

.safety-note {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 13px;
  border: 1px solid var(--signal-orange-border);
  border-left: 3px solid var(--signal-orange);
  border-radius: 5px;
  background: var(--signal-orange-soft);
  color: var(--ink-primary);
  font-size: 12.5px;
  line-height: 1.5;
}

.demo-note {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 13px;
  border: 1px solid var(--signal-jade-border);
  border-left: 3px solid var(--signal-jade);
  border-radius: 5px;
  background: var(--signal-jade-soft);
  color: var(--ink-primary);
  font-size: 12.5px;
  line-height: 1.5;
}

.recognition-grid {
  display: grid;
  grid-template-columns: minmax(300px, 0.6fr) minmax(0, 1.72fr);
  gap: 16px;
  align-items: stretch;
}

.lower-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(300px, 0.9fr);
  gap: 16px;
  align-items: start;
}

@media (min-width: 900px) {
  .briefing.has-demo {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
  }
}

@media (max-width: 1100px) {
  .recognition-grid,
  .lower-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 860px) {
  .briefing.has-demo {
    grid-template-columns: 1fr;
  }
}
</style>
