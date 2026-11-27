<script setup lang="ts">
import PendingFeature from '@/components/PendingFeature.vue'

/** 报告中心；依赖接口尚未由后端实现。 */
const plannedFields = [
  { label: '固定版本', note: '报告引用生成时刻的预测与复核版本，后续修订产生新报告。' },
  { label: '像素统计', note: '按类别统计像素面积与区域占比，明确 ROI 分母。' },
  { label: '人工结论', note: '由复核人员确认；模型置信度不作为安全概率展示。' },
  { label: '未解决问题', note: '列出待补充资料与待确认项，不生成无来源的处置结论。' },
] as const
</script>

<template>
  <PendingFeature
    title="报告中心"
    summary="汇总单一任务的证据、像素统计、模型版本与人工结论。报告一旦生成即固定引用版本，不随后续修订变化。"
    :endpoint-ids="['reports']"
    :planned-fields="plannedFields"
  />
</template>
