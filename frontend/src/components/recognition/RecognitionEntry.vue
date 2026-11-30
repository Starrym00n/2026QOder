<script setup lang="ts">
import DemoSamplePicker from '@/components/DemoSamplePicker.vue'
import ImageUploader from '@/components/ImageUploader.vue'
import type { DemoSample } from '@/demo/catalog'

/**
 * 首屏输入卡：演示样例或上传、载入按钮与提示，保持原有校验与请求流程。
 * 阈值控件已并入叠加视图工具条，这里只负责输入与触发。
 */
defineProps<{
  demo: boolean
  samples: readonly DemoSample[]
  selectedId: string | null
  loading: boolean
  submitting: boolean
  file: File | null
  fileSize: string
  fileError: string | null
  error: string | null
  submitLabel: string
  disabled: boolean
  conf: number
}>()

const emit = defineEmits<{
  'select-sample': [sample: DemoSample]
  'select-file': [file: File | null]
  submit: []
}>()
</script>

<template>
  <article class="instrument-surface panel entry-panel">
    <div class="panel-head">
      <h2>{{ demo ? '演示样例' : '影像输入' }}</h2>
      <span class="mono panel-api">{{ demo ? 'precomputed json' : 'POST /inference' }}</span>
    </div>

    <div class="panel-body">
      <DemoSamplePicker
        v-if="demo"
        :samples="samples"
        :selected-id="selectedId"
        :loading="loading"
        @select="emit('select-sample', $event)"
      />

      <ImageUploader
        v-else
        :file="file"
        :file-size="fileSize"
        :error="fileError"
        @select="emit('select-file', $event)"
      />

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
        :disabled="disabled"
        @click="emit('submit')"
      >
        <span>{{ submitLabel }}</span>
        <span class="submit-arrow mono" aria-hidden="true">→</span>
      </button>

      <div v-if="error" class="error-strip" role="alert">
        <span class="error-hazard" aria-hidden="true" />
        <p class="error-text">{{ error }}</p>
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
  flex: 1;
}

.hint {
  margin-top: auto;
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ink-muted);
}

.submit-btn {
  width: 100%;
  min-height: 44px;
  justify-content: space-between;
  padding: 0 16px;
  font-weight: 600;
}

.submit-btn:disabled {
  cursor: not-allowed;
}

.submit-arrow {
  color: var(--signal-orange);
  transition: transform var(--motion-base) var(--ease-out-expo);
}

.submit-btn:hover:not(:disabled) .submit-arrow {
  transform: translateX(4px);
}

.submit-btn:disabled .submit-arrow {
  color: var(--ink-muted);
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
</style>
