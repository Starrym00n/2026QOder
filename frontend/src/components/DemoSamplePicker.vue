<script setup lang="ts">
import { demoAssetUrl } from '@/demo/catalog'
import type { DemoSample } from '@/demo/catalog'

/** 演示样例列表：只负责展示与选择，载入结果由页面协调。 */
defineProps<{
  samples: readonly DemoSample[]
  selectedId: string | null
  loading: boolean
}>()

const emit = defineEmits<{ select: [sample: DemoSample] }>()
</script>

<template>
  <div class="sample-list" data-test="demo-samples">
    <button
      v-for="sample in samples"
      :key="sample.id"
      class="sample-card"
      type="button"
      :class="{ 'is-active': selectedId === sample.id }"
      :aria-pressed="selectedId === sample.id"
      @click="emit('select', sample)"
    >
      <img
        class="sample-thumb"
        :src="demoAssetUrl(sample.thumbnail ?? sample.image)"
        :alt="sample.title"
        width="76"
        height="56"
        loading="lazy"
      />
      <span class="sample-title">{{ sample.title }}</span>
      <span class="sample-desc">{{ sample.description }}</span>
      <span class="mono sample-meta">
        {{ sample.width }}×{{ sample.height }} · {{ sample.instance_count }} 实例
      </span>
    </button>
    <p v-if="loading" class="sample-hint">正在载入演示清单…</p>
  </div>
</template>

<style scoped>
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
  background: var(--bg-surface);
}

.sample-card.is-active {
  border-color: var(--ink-primary);
  background: var(--bg-surface);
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

.sample-hint {
  font-size: 11.5px;
  line-height: 1.55;
  color: var(--ink-muted);
}

@media (min-width: 600px) and (max-width: 1100px) {
  .sample-list {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  .sample-card {
    grid-template-columns: 1fr;
    grid-template-areas:
      'thumb'
      'title'
      'meta';
    align-items: stretch;
  }

  .sample-thumb {
    width: 100%;
    height: 72px;
  }

  .sample-desc {
    display: none;
  }
}
</style>
