<script setup lang="ts">
import metrics from '../../../assets/gadaseg/metrics.json'

/**
 * 模型指标面板：valid 最佳单模型与 3 seed 均值并列，另列冻结后一次性 test。
 *
 * 所有数值直接读取 `assets/gadaseg/metrics.json`；test 小节完整展示
 * `required_caveats`，不折叠、不省略。
 */
defineProps<{ loadedSha?: string | null; demoMode?: boolean }>()

const model = metrics.model
const validS43 = metrics.accuracy_onnx_s43
const validPytorch = metrics.accuracy_valid_s43
const seeds = metrics.accuracy_onnx_3seed
const testOnce = metrics.test_once
const testResult = testOnce.gadaseg_r800_s43
const baseline = testOnce.baseline_b640_s44
const delta = testOnce.delta_vs_baseline
const latency = metrics.latency
const caveats = testOnce.required_caveats

const validCount = Number(metrics.scope.match(/valid (\d+) 张/)?.[1] ?? 0)
const seedList = seeds.mask_AP50_each.map((value) => value.toFixed(2)).join(' / ')
const shaPrefix = model.sha256.slice(0, 12)
const paramsMillions = (model.params / 1_000_000).toFixed(2)
const gflops = model.gflops.toFixed(1)
const latencyValue = latency.P50_ms.segment_sum.toFixed(2)
const fixed = (value: number): string => value.toFixed(2)
</script>

<template>
  <article class="instrument-surface panel">
    <div class="panel-head">
      <h2>模型口径</h2>
      <span class="mono panel-api">{{ model.id }}</span>
    </div>

    <div class="panel-body">
      <section class="metric-block" data-test="valid-metrics">
        <h3>valid（T10 {{ validCount }} 张）</h3>
        <div class="valid-grid">
          <div class="valid-cell">
            <h4>最佳单模型 s43</h4>
            <dl class="mini">
              <div>
                <dt>Mask AP50</dt>
                <dd>{{ fixed(validS43.mask_AP50) }}%</dd>
              </div>
              <div>
                <dt>M2（Mask AP50-95）</dt>
                <dd>{{ fixed(validS43.mask_AP50_95) }}%</dd>
              </div>
              <div>
                <dt>弱类 M1</dt>
                <dd>{{ fixed(validS43.weak_mask_AP50_95_M1) }}%</dd>
              </div>
            </dl>
          </div>
          <div class="valid-cell">
            <h4>3 seed 均值</h4>
            <dl class="mini">
              <div>
                <dt>Mask AP50</dt>
                <dd>{{ fixed(seeds.mask_AP50_mean) }}%</dd>
              </div>
              <div>
                <dt>单 seed AP50</dt>
                <dd>{{ seedList }}</dd>
              </div>
            </dl>
          </div>
        </div>
        <p class="note">
          s43 为 ONNX 导出评价；同权重 PyTorch FP32（U 口径）Mask AP50
          {{ fixed(validPytorch.mask_AP50) }}%。{{ validS43.note }}
        </p>
        <p class="scope-note">
          T10 valid {{ validCount }} 张，实验室口径，非现场验收。最佳单模型与 3 seed
          均值并列，不跨模型或 seed 挑选单项。
        </p>
      </section>

      <section class="metric-block test-block" data-test="test-once">
        <h3>冻结后一次性 test</h3>
        <p class="test-meta">
          test {{ testOnce.images }} 张 · {{ testOnce.frozen }} 冻结；s43 单模型结果。
        </p>
        <dl class="metrics">
          <div class="metric">
            <dt>Mask AP50</dt>
            <dd>{{ fixed(testResult.mask_AP50) }}%</dd>
          </div>
          <div class="metric">
            <dt>M2（Mask AP50-95）</dt>
            <dd>{{ fixed(testResult.mask_AP50_95) }}%</dd>
          </div>
          <div class="metric">
            <dt>弱类 M1（Mask AP50-95）</dt>
            <dd>{{ fixed(testResult.weak_mask_AP50_95_M1) }}%</dd>
          </div>
        </dl>
        <p class="delta-note">
          相对原配置 B640-s44：M2
          <strong>+{{ fixed(delta.mask_AP50_95) }}</strong>
          （{{ fixed(baseline.mask_AP50_95) }} → {{ fixed(testResult.mask_AP50_95) }}）；弱类 M1
          <strong>+{{ fixed(delta.weak_mask_AP50_95_M1) }}</strong>
          （{{ fixed(baseline.weak_mask_AP50_95_M1) }} →
          {{ fixed(testResult.weak_mask_AP50_95_M1) }}）。
        </p>
        <div class="caveat-box" data-test="test-caveats">
          <h4>展示说明（全部保留）</h4>
          <ol>
            <li
              v-for="(note, index) in caveats"
              :key="index"
              data-test="test-caveat"
            >
              {{ note }}
            </li>
          </ol>
        </div>
      </section>

      <section class="metric-block" data-test="latency-metrics">
        <h3>推理延迟与规模</h3>
        <dl class="metrics">
          <div class="metric">
            <dt>ONNX 延迟</dt>
            <dd>{{ latencyValue }} ms/张</dd>
            <p>
              {{ latencyValue }} ms 为 {{ latency.device }}
              上的分段和（预处理+前向+后处理，不含读图）；CPU/浏览器延迟未实测。
            </p>
          </div>
          <div class="metric">
            <dt>规模</dt>
            <dd>{{ paramsMillions }}M 参数 · {{ gflops }} GFLOPs</dd>
            <p>{{ model.base }}，{{ model.classes.length }} 类实例分割，opset {{ model.opset }}。</p>
          </div>
        </dl>
      </section>

      <p class="model-sha mono">
        权重 SHA-256 前缀 {{ shaPrefix }}
        <template v-if="loadedSha">
          · {{ demoMode ? '预计算模型' : '本次加载' }} {{ loadedSha }}
        </template>
      </p>

      <p class="license-note">
        模型由 Ultralytics YOLO11 训练并导出（AGPL-3.0），仅用于本次比赛演示；
        后端推理服务与页面展示均需遵守该许可。
      </p>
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
  gap: 14px;
  flex: 1;
}

.metric-block {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding-bottom: 13px;
  border-bottom: 1px solid var(--hairline);
}

.metric-block:last-of-type {
  border-bottom: none;
  padding-bottom: 0;
}

.metric-block h3 {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-primary);
}

.metric-block h4 {
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-secondary);
}

.valid-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.valid-cell {
  padding: 9px 10px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.mini {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.mini > div {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
}

.mini dt {
  font-size: 10.5px;
  color: var(--ink-muted);
}

.mini dd {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-primary);
  white-space: nowrap;
}

.note {
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.scope-note {
  padding: 7px 10px;
  border-left: 2px solid var(--signal-jade);
  background: var(--signal-jade-soft);
  color: var(--ink-secondary);
  font-size: 11.5px;
  line-height: 1.5;
}

.test-meta {
  font-size: 11px;
  color: var(--ink-muted);
}

.metrics {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.metric {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 2px 10px;
}

.metric dt {
  font-size: 10.5px;
  color: var(--ink-muted);
}

.metric dd {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-primary);
  grid-column: 2;
  grid-row: 1;
  white-space: nowrap;
}

.metric p {
  grid-column: 1 / -1;
  font-size: 11.5px;
  line-height: 1.5;
  color: var(--ink-secondary);
}

.delta-note {
  font-size: 11.5px;
  line-height: 1.6;
  color: var(--ink-secondary);
}

.delta-note strong {
  color: var(--signal-jade);
}

.caveat-box {
  padding: 9px 11px;
  border: 1px solid var(--signal-orange-border);
  border-left: 3px solid var(--signal-orange);
  border-radius: var(--radius-xs);
  background: var(--signal-orange-soft);
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.caveat-box h4 {
  color: var(--ink-primary);
}

.caveat-box ol {
  margin: 0;
  padding-left: 16px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.caveat-box li {
  font-size: 12px;
  line-height: 1.6;
  color: var(--ink-primary);
}

.model-sha {
  font-size: 10.5px;
  color: var(--ink-muted);
  overflow-wrap: anywhere;
}

.license-note {
  padding-top: 10px;
  border-top: 1px solid var(--hairline);
  font-size: 11px;
  line-height: 1.55;
  color: var(--ink-muted);
}

/* 宽屏把三组口径并排成卡片，避免高瘦单列在实例表旁留下大片空白 */
@media (min-width: 1100px) {
  .panel-body {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 14px;
    align-items: stretch;
  }

  .metric-block {
    padding: 12px;
    border: 1px solid var(--hairline);
    border-radius: 6px;
    background: var(--bg-paper);
    height: 100%;
  }

  .metric-block:last-of-type {
    padding-bottom: 12px;
  }

  .model-sha,
  .license-note {
    grid-column: 1 / -1;
  }
}

@media (max-width: 600px) {
  .valid-grid {
    grid-template-columns: 1fr;
  }
}
</style>
