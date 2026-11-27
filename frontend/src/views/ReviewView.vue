<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import PageHeader from '@/components/PageHeader.vue'

const route = useRoute()

/** 复核对象标识；仅用于展示，不作为存储路径。 */
const predictionId = computed(() => String(route.params.predictionId ?? ''))

/** 复核工作台尚无可用的预测接口，逐项说明受阻原因而非渲染伪造标注画布。 */
const BLOCKERS = [
  {
    code: '01',
    title: '预测与证据',
    detail: '缺少有效预测接口，无法取得原图标识、掩膜文件与类别映射版本。',
  },
  {
    code: '02',
    title: '叠加与修订',
    detail: '掩膜叠加、透明度调节与版本化修订需要预测接口与复核接口同时就绪。',
  },
  {
    code: '03',
    title: '坐标一致性',
    detail: '换算工具已就位，但需真实掩膜尺寸才能验证缩放后标注是否错位。',
  },
] as const
</script>

<template>
  <section class="review">
    <PageHeader
      title="复核工作台"
      :summary="`预测 ${predictionId} 的原图与掩膜叠加、类别开关与人工修订。当前接口未实现，页面不展示示例图像或伪造标注。`"
    />

    <div class="notice instrument-surface" role="status">
      <span class="notice-stripe" aria-hidden="true" />
      <div class="notice-content">
        <span class="micro-label notice-code">PIPELINE BLOCKED · AWAITING PREDICTION API</span>
        <p class="notice-title">复核流程尚未连通</p>
        <p class="notice-body">
          复核依赖预测接口与修订接口，二者均未由后端实现。在此之前不提供可操作的标注界面，
          以免用户在看似可用的画布上产生无效修订。
        </p>
      </div>
    </div>

    <ul class="blockers">
      <li v-for="item in BLOCKERS" :key="item.title" class="instrument-surface blocker-card">
        <div class="blocker-head">
          <span class="blocker-code mono">{{ item.code }}</span>
          <h2>{{ item.title }}</h2>
        </div>
        <p>{{ item.detail }}</p>
      </li>
    </ul>

    <p class="foot">
      设计约束提醒：框面积不是病害面积，模型置信度不是结构安全概率；两类指标在界面中不得混用。
    </p>
  </section>
</template>

<style scoped>
.review {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.notice {
  display: flex;
  overflow: hidden;
}

.notice-stripe {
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

.notice-content {
  padding: 14px 18px;
}

.notice-code {
  color: var(--signal-orange);
}

.notice-title {
  margin-top: 3px;
  font-weight: 600;
  font-size: 14.5px;
  color: var(--ink-primary);
}

.notice-body {
  margin-top: 4px;
  font-size: 12.5px;
  color: var(--ink-secondary);
  max-width: 74ch;
}

.blockers {
  list-style: none;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 14px;
}

.blocker-card {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.blocker-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--hairline);
}

.blocker-code {
  font-size: 11px;
  font-weight: 600;
  color: var(--signal-orange);
}

.blocker-head h2 {
  font-size: 14px;
  font-weight: 600;
}

.blocker-card p {
  font-size: 12px;
  color: var(--ink-secondary);
  line-height: 1.55;
}

.foot {
  font-size: 12px;
  color: var(--ink-muted);
}
</style>
