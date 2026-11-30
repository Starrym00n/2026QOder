<script setup lang="ts">
/**
 * 单图上传统入口：文件选择、拖放与错误提示。
 *
 * 只负责把原始 File 交给页面；格式、大小与结果失效规则仍由页面统一处理。
 */
defineProps<{
  file: File | null
  fileSize: string
  error: string | null
}>()

const emit = defineEmits<{ select: [file: File | null] }>()

function handleInput(event: Event): void {
  const target = event.target as HTMLInputElement
  emit('select', target.files?.[0] ?? null)
  target.value = ''
}

function handleDrop(event: DragEvent): void {
  emit('select', event.dataTransfer?.files?.[0] ?? null)
}
</script>

<template>
  <div class="uploader">
    <label
      class="dropzone"
      :class="{ 'has-file': file, 'has-error': error }"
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

    <p v-if="error" class="field-error" role="alert">{{ error }}</p>
  </div>
</template>

<style scoped>
.uploader {
  display: flex;
  flex-direction: column;
  gap: 13px;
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
  background: var(--bg-surface);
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
</style>
