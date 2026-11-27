<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import PendingFeature from '@/components/PendingFeature.vue'

const route = useRoute()

/** 路径参数只用于显示，不拼接为后端口令或文件路径。 */
const taskId = computed(() => String(route.params.taskId ?? ''))

const plannedFields = [
  { label: '执行记录', note: '每次执行的 Worker、代次、起止时间与阶段耗时。' },
  { label: '模型快照', note: '创建任务时固定的模型版本、类别映射与预处理配置。' },
  { label: '结果引用', note: '有效预测的文件标识；过期代次的迟到提交必须被拒绝。' },
  { label: '空结果', note: '合法无目标预测记为成功，与执行失败分别展示。' },
] as const
</script>

<template>
  <PendingFeature
    title="任务详情"
    :summary="`任务 ${taskId} 的状态、执行记录与结果引用。详情接口尚未实现，因此不展示任何推断出的中间状态。`"
    :endpoint-ids="['inference-task-detail', 'prediction']"
    :planned-fields="plannedFields"
  />
</template>
