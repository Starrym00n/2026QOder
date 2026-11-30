<script setup lang="ts">
import { computed } from 'vue'

import type { InferenceInstance, InferenceResponse } from '@/api/types'
import RecognitionOverlay from '@/components/RecognitionOverlay.vue'

/**
 * 叠加视图与工具条：图例、掩膜/外接框开关与阈值合并为一条控制栏，
 * 视图本身占据首屏主位；只负责展示与转发，不改变识别结果。
 */
const props = defineProps<{
  demo: boolean
  conf: number
  showMasks: boolean
  showBoxes: boolean
  result: InferenceResponse | null
  previewUrl: string | null
  submitting: boolean
  instances: readonly InferenceInstance[]
  classSummary: readonly { id: number; name: string; count: number; color: string }[]
  hiddenClasses: readonly number[]
}>()

const emit = defineEmits<{
  'update:conf': [value: number]
  'update:showMasks': [value: boolean]
  'update:showBoxes': [value: boolean]
  'toggle-class': [classId: number]
}>()

const total = computed(() => props.result?.instances.length ?? 0)
const notReadyText = computed(() => {
  if (props.demo) {
    return props.submitting ? '正在载入样例结果…' : '选择样例并载入后，在此显示掩膜与框。'
  }
  return props.submitting ? '正在执行推理…' : '上传图片并识别后，在此显示掩膜与框。'
})

function onConfInput(event: Event): void {
  emit('update:conf', Number((event.target as HTMLInputElement).value))
}

function isVisible(classId: number): boolean {
  return !props.hiddenClasses.includes(classId)
}
</script>

<template>
  <article class="instrument-surface panel viewer-panel">
    <div class="panel-head">
      <h2>叠加视图</h2>
      <span v-if="result" class="mono panel-api">
        {{ total }} 个实例 · {{ result.image.width }}×{{ result.image.height }}
      </span>
    </div>

    <div class="viewer-toolbar" role="toolbar" aria-label="叠加视图工具">
      <div class="toggle-group" role="group" aria-label="叠加显示">
        <button
          class="toggle-btn"
          type="button"
          :aria-pressed="showMasks"
          @click="emit('update:showMasks', !showMasks)"
        >
          掩膜
        </button>
        <button
          class="toggle-btn"
          type="button"
          :aria-pressed="showBoxes"
          @click="emit('update:showBoxes', !showBoxes)"
        >
          外接框
        </button>
      </div>

      <label class="conf-field">
        <span>置信度阈值</span>
        <input
          data-test="conf-input"
          type="number"
          min="0.05"
          max="1"
          step="0.01"
          :value="conf"
          :disabled="demo"
          @input="onConfInput"
        />
      </label>

    </div>

    <div class="viewer-body">
      <div class="viewer-stage">
        <RecognitionOverlay
          v-if="result && previewUrl"
          :image-url="previewUrl"
          :image-size="result.image"
          :instances="instances"
          :show-masks="showMasks"
          :show-boxes="showBoxes"
        />
        <div v-else class="placeholder">
          <span class="placeholder-mark" aria-hidden="true">◫</span>
          <p>{{ notReadyText }}</p>
          <p class="placeholder-sub">
            {{
              demo
                ? '演示结果来自预计算 JSON；显示缩放不改变坐标。'
                : '原图坐标由后端还原，显示缩放不改变检测结果。'
            }}
          </p>
        </div>
      </div>

      <aside v-if="classSummary.length" class="viewer-rail" aria-label="类别筛选">
        <h3>类别图例</h3>
        <button
          v-for="item in classSummary"
          :key="item.id"
          class="class-chip"
          data-test="class-chip"
          type="button"
          :class="{ 'is-off': !isVisible(item.id) }"
          :aria-pressed="isVisible(item.id)"
          @click="emit('toggle-class', item.id)"
        >
          <span class="chip-dot" :style="{ background: item.color }" />
          <span class="chip-name">{{ item.name }}</span>
          <span class="mono chip-count">{{ item.count }}</span>
        </button>
        <p class="rail-note">点击可隐藏或恢复该类实例；框面积不等于病害面积。</p>
      </aside>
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

.viewer-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 12px;
  padding: 9px 14px;
  border-bottom: 1px solid var(--hairline);
  background: var(--bg-paper);
}

.toggle-group {
  display: inline-flex;
  padding: 2px;
  border: 1px solid var(--hairline-strong);
  border-radius: 5px;
  background: var(--bg-surface);
}

.toggle-btn {
  min-height: 30px;
  padding: 0 13px;
  border: 1px solid transparent;
  border-radius: 4px;
  background: transparent;
  color: var(--ink-secondary);
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  transition:
    background-color var(--motion-fast) ease,
    border-color var(--motion-fast) ease,
    color var(--motion-fast) ease;
}

.toggle-btn:hover {
  color: var(--ink-primary);
}

.toggle-btn[aria-pressed='true'] {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--bg-surface);
}

.conf-field {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.conf-field span {
  font-size: 11.5px;
  color: var(--ink-secondary);
}

.conf-field input {
  width: 78px;
  height: 32px;
  padding: 0 9px;
  border: 1px solid var(--hairline-strong);
  border-radius: 4px;
  background: var(--bg-paper);
  color: var(--ink-primary);
  font-family: var(--font-mono);
  font-size: 12px;
  outline: none;
  transition:
    border-color var(--motion-fast) ease,
    background-color var(--motion-fast) ease,
    box-shadow var(--motion-fast) ease;
}

.conf-field input:focus {
  border-color: var(--ink-primary);
  background: var(--bg-surface);
  box-shadow: inset 2px 0 0 var(--signal-orange);
}

.conf-field input:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.class-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 28px;
  padding: 0 9px;
  border: 1px solid var(--hairline-strong);
  border-radius: 999px;
  background: var(--bg-surface);
  color: var(--ink-primary);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
  transition:
    opacity var(--motion-fast) ease,
    border-color var(--motion-fast) ease;
}

.chip-name {
  flex: 1;
  text-align: left;
}

.class-chip:hover {
  border-color: var(--ink-primary);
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

.viewer-body {
  flex: 1;
  height: 560px;
  min-height: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 232px;
}

.viewer-stage {
  display: flex;
  min-width: 0;
  min-height: 0;
}

.viewer-stage > * {
  flex: 1;
  min-width: 0;
}

.viewer-rail {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-height: 0;
  padding: 12px;
  border-left: 1px solid var(--hairline);
  background: var(--bg-paper);
  overflow-y: auto;
}

.viewer-rail h3 {
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--ink-muted);
}

.viewer-rail .class-chip {
  width: 100%;
}

.rail-note {
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px solid var(--hairline);
  font-size: 10.5px;
  line-height: 1.5;
  color: var(--ink-muted);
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

@media (max-width: 1100px) {
  .viewer-body {
    grid-template-columns: 1fr;
    height: auto;
  }

  .viewer-rail {
    order: -1;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    gap: 6px;
    border-left: none;
    border-bottom: 1px solid var(--hairline);
    overflow: visible;
  }

  .viewer-rail h3,
  .rail-note {
    width: 100%;
  }

  .viewer-rail .class-chip {
    width: auto;
  }

  .rail-note {
    margin-top: 0;
    padding-top: 6px;
    border-top: none;
  }

  .viewer-stage {
    height: 420px;
  }
}

@media (max-width: 600px) {
  .viewer-toolbar {
    padding: 9px 12px;
  }

  .conf-field {
    margin-left: auto;
  }

  .viewer-stage {
    height: 300px;
  }
}
</style>
