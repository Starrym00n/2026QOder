<script setup lang="ts">
import PendingFeature from '@/components/PendingFeature.vue'

/** 巡检任务列表；依赖接口尚未由后端实现。 */
const plannedFields = [
  { label: '任务标识', note: '服务端生成的稳定标识，用于追踪与关联执行记录。' },
  { label: '任务类型', note: '检测与语义分割独立建任务，不强制先检测再分割。' },
  { label: '推理状态', note: 'pending / running / retry_wait / succeeded / failed / canceled。' },
  { label: '审核状态', note: '与推理状态分列展示；推理成功不等于人工确认。' },
  { label: '失败原因', note: '展示稳定错误码，不返回内部路径与堆栈。' },
] as const
</script>

<template>
  <PendingFeature
    title="巡检任务"
    summary="按状态、资产与时间筛选推理任务。首版以轮询获取进度，页面刷新后从后端恢复，不依赖浏览器内存。"
    :endpoint-ids="['inference-task-list', 'inference-tasks']"
    :planned-fields="plannedFields"
  />
</template>
