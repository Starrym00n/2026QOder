<script setup lang="ts">
import gsap from 'gsap'
import { computed, nextTick, onMounted, onUnmounted, reactive, ref, shallowRef, watch } from 'vue'

import { fetchTrainingRecipes, validateTrainingPlan } from '@/api/endpoints'
import { toMessage } from '@/api/errors'
import type { TrainingDevice, TrainingPlan, TrainingRecipe } from '@/api/types'
import AsyncPanel from '@/components/AsyncPanel.vue'
import Magnet from '@/components/bits/Magnet.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { prefersReducedMotion, useGsapScope } from '@/composables/useGsapScope'
import { useSessionStore } from '@/stores/session'

const session = useSessionStore()
const rootRef = ref<HTMLElement | null>(null)
const ticketRef = ref<HTMLElement | null>(null)

/** 训练配方列表；受项目范围限制。 */
const recipes = useAsync<TrainingRecipe[]>((signal) =>
  fetchTrainingRecipes(session.projectId, signal),
)

interface TrainingForm {
  schema_version: '1.0'
  recipe_id: string
  dataset_id: string
  device: TrainingDevice
  epochs: number
  batch_size: number
  learning_rate: number
  seed: number
}

const form = reactive<TrainingForm>({
  schema_version: '1.0',
  recipe_id: '',
  dataset_id: '',
  device: 'cpu',
  epochs: 1,
  batch_size: 1,
  learning_rate: 0.001,
  seed: 42,
})

const plan = shallowRef<TrainingPlan | null>(null)
const submitting = shallowRef(false)
const submitError = shallowRef<string | null>(null)
let submitController: AbortController | null = null

/** 编辑参数或切换项目后使旧计划和未完成提交失效。 */
function invalidatePlan(): void {
  submitController?.abort()
  submitController = null
  submitting.value = false
  plan.value = null
  submitError.value = null
}
watch(form, invalidatePlan, { flush: 'sync' })
watch(
  () => session.projectId,
  () => {
    invalidatePlan()
    recipes.reset()
    void loadRecipes()
  },
)

const DEVICES: readonly { value: TrainingDevice; label: string }[] = [
  { value: 'cpu', label: 'CPU' },
  { value: 'cuda:0', label: 'CUDA 0' },
]

const recipeOptions = computed(() => recipes.data.value ?? [])

async function loadRecipes(): Promise<void> {
  await recipes.run()
  const first = recipes.data.value?.[0]
  if (first && !form.recipe_id) form.recipe_id = first.recipe_id
}

async function submit(): Promise<void> {
  if (submitting.value) return
  const controller = new AbortController()
  submitController = controller
  submitting.value = true
  submitError.value = null
  plan.value = null
  try {
    const result = await validateTrainingPlan(session.projectId, { ...form }, controller.signal)
    if (!controller.signal.aborted) {
      plan.value = result
      await nextTick()
      if (ticketRef.value && !prefersReducedMotion()) {
        gsap.from(ticketRef.value, { y: 10, opacity: 0, duration: 0.36, ease: 'expo.out' })
      }
    }
  } catch (error) {
    if (!controller.signal.aborted) submitError.value = toMessage(error)
  } finally {
    if (submitController === controller) submitting.value = false
  }
}

useGsapScope(rootRef, ({ reducedMotion }) => {
  if (reducedMotion || !rootRef.value) return
  gsap.from('.models-grid > *', {
    opacity: 0,
    y: 12,
    stagger: 0.08,
    duration: 0.52,
    ease: 'expo.out',
  })
})

onMounted(() => {
  void loadRecipes()
})

onUnmounted(() => {
  invalidatePlan()
  recipes.reset()
})
</script>

<template>
  <section ref="rootRef" class="models-page">
    <PageHeader
      title="模型与训练"
      summary="查询项目获授权的训练配方并校验计划参数；校验通过仅代表配置有效，不代表任务已入队。"
    />

    <div class="models-grid">
      <!-- 左栏：获授权配方注册表（等高对齐 + 顶部快捷刷新 + 底部契约备注） -->
      <article class="instrument-surface panel">
        <div class="panel-head">
          <h2>可用训练配方</h2>
          <div class="panel-head-right">
            <span class="mono panel-api">GET /training-recipes</span>
            <button
              class="btn-secondary head-refresh-btn"
              type="button"
              :disabled="recipes.state.value === 'loading'"
              @click="loadRecipes"
            >
              刷新
            </button>
          </div>
        </div>

        <div class="panel-body">
          <AsyncPanel
            :state="recipes.state.value"
            :error="recipes.error.value"
            :has-data="(recipes.data.value?.length ?? 0) > 0"
            empty-text="项目暂无获授权的训练配方，需由可信启动模块显式注册。"
            @retry="loadRecipes"
          >
            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">配方</th>
                    <th scope="col">模型</th>
                    <th scope="col">版本</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in recipes.data.value" :key="item.recipe_id">
                    <td class="mono">{{ item.recipe_id }}</td>
                    <td class="mono">{{ item.model_id }}</td>
                    <td class="mono">{{ item.model_version }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </AsyncPanel>

          <dl class="recipe-notes">
            <div class="note-item">
              <dt>注册约束</dt>
              <dd>模型与训练配方仅通过可信后端代码显式注册，请求不接受任意路径或外部 URL。</dd>
            </div>
            <div class="note-item">
              <dt>执行隔离</dt>
              <dd>校验后的计划由独立 Worker 校验设备并执行，HTTP 层不直接承载训练任务。</dd>
            </div>
          </dl>
        </div>
      </article>

      <!-- 右栏：训练计划校准矩阵（3+2 均衡排布，零孤儿字段） -->
      <article class="instrument-surface panel">
        <div class="panel-head">
          <h2>校验训练计划</h2>
          <span class="mono panel-api">POST /training-plans/validate</span>
        </div>

        <div class="panel-body">
          <form class="form" @submit.prevent="submit">
            <label class="field field-full">
              <span>配方</span>
              <select v-model="form.recipe_id" required>
                <option value="" disabled>选择获授权配方</option>
                <option v-for="item in recipeOptions" :key="item.recipe_id" :value="item.recipe_id">
                  {{ item.recipe_id }}（{{ item.model_id }} {{ item.model_version }}）
                </option>
              </select>
            </label>

            <label class="field field-full">
              <span>数据集标识</span>
              <input
                v-model.trim="form.dataset_id"
                type="text"
                required
                spellcheck="false"
                placeholder="例如 bridge-crack-v1（须已由后端登记）"
              />
            </label>

            <div class="field-row-3 field-full">
              <label class="field">
                <span>设备</span>
                <select v-model="form.device">
                  <option v-for="item in DEVICES" :key="item.value" :value="item.value">
                    {{ item.label }}
                  </option>
                </select>
              </label>

              <label class="field">
                <span>轮次</span>
                <input v-model.number="form.epochs" type="number" min="1" max="100" required />
              </label>

              <label class="field">
                <span>批大小</span>
                <input v-model.number="form.batch_size" type="number" min="1" max="256" required />
              </label>
            </div>

            <div class="field-row-2 field-full">
              <label class="field">
                <span>学习率</span>
                <input
                  v-model.number="form.learning_rate"
                  type="number"
                  min="0.000001"
                  max="1"
                  step="any"
                  required
                />
              </label>

              <label class="field">
                <span>随机种子</span>
                <input v-model.number="form.seed" type="number" min="0" required />
              </label>
            </div>

            <div class="form-actions field-full">
              <span class="action-hint">
                {{
                  !form.recipe_id
                    ? '请先加载并选择可用配方'
                    : !form.dataset_id
                      ? '请输入已登记的数据集标识'
                      : '参数已就绪，可提交校验'
                }}
              </span>
              <Magnet
                :disabled="submitting || !form.recipe_id || !form.dataset_id"
                :strength="4"
                :max-offset="5"
              >
                <button
                  class="btn-primary submit-btn"
                  type="submit"
                  :disabled="submitting || !form.recipe_id || !form.dataset_id"
                >
                  {{ submitting ? '校验中…' : '校验计划' }}
                </button>
              </Magnet>
            </div>
          </form>

          <div v-if="submitError" class="error-strip" role="alert">
            <span class="error-hazard" aria-hidden="true" />
            <p class="error-text">{{ submitError }}</p>
          </div>

          <div v-if="plan" ref="ticketRef" class="plan-ticket">
            <div class="plan-head">
              <h3>已校验的计划</h3>
              <span class="mono plan-stamp">VALIDATED CONTRACT</span>
            </div>
            <dl class="facts">
              <div class="fact-item">
                <dt>运行 ID</dt>
                <dd class="mono">{{ plan.run_id }}</dd>
              </div>
              <div class="fact-item">
                <dt>项目</dt>
                <dd class="mono">{{ plan.project_id }}</dd>
              </div>
              <div class="fact-item">
                <dt>模型</dt>
                <dd class="mono">{{ plan.model_id }} · {{ plan.model_version }}</dd>
              </div>
            </dl>
            <p class="plan-note">
              该计划尚未派发至独立 Worker，实际执行与设备可用性将在 Worker 侧二次校验。
            </p>
          </div>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.models-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.25fr);
  gap: 16px;
  align-items: stretch;
}

.panel {
  overflow: hidden;
  display: flex;
  flex-direction: column;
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

.panel-head-right {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.panel-api {
  font-size: 10.5px;
  color: var(--ink-secondary);
  padding: 2px 6px;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
}

.head-refresh-btn {
  min-height: 24px;
  padding: 0 8px;
  font-size: 11px;
}

.panel-body {
  padding: 16px 18px;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.table-wrap {
  overflow-x: auto;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
}

.recipe-notes {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.note-item {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr);
  gap: 10px;
  align-items: baseline;
}

.note-item dt {
  font-size: 11.5px;
  font-weight: 600;
  color: var(--ink-primary);
}

.note-item dd {
  margin: 0;
  font-size: 12px;
  color: var(--ink-secondary);
  line-height: 1.5;
}

.form {
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.field-row-3 {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

.field-row-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field span {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-secondary);
}

.field input,
.field select {
  width: 100%;
  height: 36px;
  padding: 0 11px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  color: var(--ink-primary);
  font: inherit;
  font-size: 13px;
  outline: none;
  transition:
    border-color 0.15s ease,
    background-color 0.15s ease;
}

.field select {
  cursor: pointer;
}

.field input::placeholder {
  color: var(--ink-muted);
  font-size: 12px;
}

.field input:focus,
.field select:focus {
  border-color: var(--ink-primary);
  background-color: #ffffff;
}

.form-actions {
  margin-top: 4px;
  padding-top: 12px;
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.action-hint {
  font-size: 12px;
  color: var(--ink-muted);
}

.submit-btn {
  min-width: 112px;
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
}

.plan-ticket {
  padding: 14px 16px;
  background: var(--bg-recessed);
  border: 1px solid var(--hairline);
  border-left: 3px solid var(--signal-jade);
  border-radius: var(--radius-sm);
  box-shadow: var(--recessed-shadow);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.plan-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}

.plan-stamp {
  font-size: 10px;
  color: var(--signal-jade);
  background: var(--signal-jade-soft);
  border: 1px solid var(--signal-jade-border);
  border-radius: var(--radius-xs);
  padding: 1.5px 7px;
  letter-spacing: 0.06em;
}

.facts {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 10px;
}

.fact-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.fact-item dt {
  font-size: 10.5px;
  color: var(--ink-muted);
}

.fact-item dd {
  margin: 0;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}

.plan-note {
  font-size: 11.5px;
  color: var(--ink-secondary);
  border-top: 1px solid var(--hairline);
  padding-top: 9px;
}

@media (max-width: 1040px) {
  .models-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 600px) {
  .field-row-3,
  .field-row-2 {
    grid-template-columns: 1fr;
  }

  .form-actions {
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
