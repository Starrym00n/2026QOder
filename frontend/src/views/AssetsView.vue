<script setup lang="ts">
import PendingFeature from '@/components/PendingFeature.vue'

/** 资产查询与登记；依赖接口尚未由后端实现。 */
const plannedFields = [
  { label: '构件编号', note: '资产与构件之间的从属关系，用于台账归集。' },
  { label: '资产名称与类型', note: '首期工程对象待确认后固定为一种类型。' },
  { label: '采集记录数', note: '该资产下已登记的采集批次；空值不虚构为 0。' },
  { label: '最近采集时间', note: '按采集时间倒序，便于发现长期未巡检的资产。' },
] as const
</script>

<template>
  <PendingFeature
    title="资产列表"
    summary="按项目查看构件与资产的登记情况。采集记录可以没有资产归属，但不会因此被自动归入某个构件。"
    :endpoint-ids="['assets', 'files', 'captures']"
    :planned-fields="plannedFields"
  />
</template>
