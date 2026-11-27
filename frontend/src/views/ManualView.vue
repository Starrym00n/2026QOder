<script setup lang="ts">
import gsap from 'gsap'
import { computed, ref, shallowRef } from 'vue'
import { RouterLink } from 'vue-router'

import DecryptedText from '@/components/bits/DecryptedText.vue'
import SpotlightSurface from '@/components/bits/SpotlightSurface.vue'
import { useGsapScope } from '@/composables/useGsapScope'
import { useSessionStore } from '@/stores/session'

/**
 * 独立单开网页版“桥智巡平台操作文档”（/manual）。
 *
 * 作为独立公开页面运行，支持从任意页面通过右上角“操作文档”在新标签页打开，
 * 包含 4 个分步实操章节、界面截图预览、PowerShell 一键启动命令与工程约束提示。
 */
const session = useSessionStore()
const rootRef = ref<HTMLElement | null>(null)
const activeStepId = shallowRef<'setup' | 'overview' | 'models' | 'endpoints'>('setup')

interface ManualSection {
  readonly id: 'setup' | 'overview' | 'models' | 'endpoints'
  readonly badge: string
  readonly title: string
  readonly subtitle: string
  readonly image: string
  readonly imageCaption: string
  readonly steps: readonly string[]
  readonly tips: readonly string[]
}

const SECTIONS: readonly ManualSection[] = [
  {
    id: 'setup',
    badge: '01 · 会话连接',
    title: '连接后端与凭证校验',
    subtitle: '配置本地操作员令牌与授权项目白名单，建立受控会话',
    image: '/manual/setup.png',
    imageCaption: '实机截图：连接后端与光学裂缝测绘示意台（/setup）',
    steps: [
      '在项目根目录执行 .\\tools\\start_dev.ps1（或进入 tools 目录执行 .\\start_dev.ps1）启动前后端服务。',
      '复制终端输出的临时操作员令牌（或自定义的 XUNZHENG_API_TOKEN），粘贴至“操作员令牌”输入框。',
      '在“项目标识”中填写后端 XUNZHENG_PROJECTS 白名单内的项目（默认 project-1），点击“进入平台”。',
    ],
    tips: [
      '令牌仅接受无空格的可打印 ASCII 字符，保存在当前标签页 sessionStorage 中。',
      '若浏览器禁用了会话存储，页面会立即拦截并提示，不会产生静默 401 会话。',
    ],
  },
  {
    id: 'overview',
    badge: '02 · 状态巡检',
    title: '项目概览与健康轮询',
    subtitle: '实时监控 API 进程存活、建设阶段、派发状态与当前会话上下文',
    image: '/manual/overview.png',
    imageCaption: '实机截图：项目概览与训推隔离拓扑板（/）',
    steps: [
      '进入首页后系统自动请求 GET /api/v1/health（公开接口不携带令牌），每 30 秒自动轮询。',
      '切入后台标签页时自动暂停轮询并取消在途请求；切回前台时立即刷新最新连通状态。',
      '点击右上角“刷新状态”按钮可随时手动触发探活，查看最新响应时间戳。',
    ],
    tips: [
      '“训练派发：未配置”表示 HTTP 进程仅做认证与校验，耗时训练/推理由独立 Worker 执行。',
      '左侧游标索引轨底部可随时切换项目、更换令牌或退出当前会话。',
    ],
  },
  {
    id: 'models',
    badge: '03 · 训练校验',
    title: '模型配方查询与训练计划校验',
    subtitle: '查询当前项目获授权的训练配方，生成经契约校验的 TrainingPlan',
    image: '/manual/models.png',
    imageCaption: '实机截图：模型配方注册表与训练计划校准台（/models）',
    steps: [
      '打开“模型与训练”页面，系统自动拉取当前项目获授权的训练配方列表。',
      '在“校验训练计划”表单中选择配方、输入已登记的数据集标识，并配置设备（CPU / CUDA 0）、轮次、批大小、学习率与随机种子。',
      '点击“校验计划”提交 POST /api/v1/projects/{project_id}/training-plans/validate，成功后下方签发运行 ID 与模型版本。',
    ],
    tips: [
      '学习率支持任意十进制小数（默认 0.001）；修改任意表单参数或切换项目后，旧校验结果会自动清除以防误认。',
      '所有错误提示均自动附带后端稳定错误码与 X-Request-ID 追踪标识，方便与 JSONL 日志对齐排障。',
    ],
  },
  {
    id: 'endpoints',
    badge: '04 · 契约清单',
    title: '跨端接口状态与复核边界核查',
    subtitle: '透明展示已实现与待实现接口清单，杜绝虚假数据或伪造画布',
    image: '/manual/endpoints.png',
    imageCaption: '实机截图：跨端接口能力比例刻度与契约台账（/endpoints）',
    steps: [
      '访问“接口状态”页面（无需登录也可直接查看），核对 3 个已实现接口与 9 个待实现接口的路径及阶段。',
      '在“资产列表”“巡检任务”“复核工作台”“报告中心”页面中，可查看各页面依赖的接口契约与落地后计划展示的字段。',
      '留意界面状态徽章区分：推理状态与人工审核状态严格分列。',
    ],
    tips: [
      '核心工程准则：框面积不等于病害掩膜面积，模型置信度不等于桥梁结构安全概率。',
      '原图与显示坐标换算由 frontend/src/lib/geometry.ts 统一保障，缩放显示绝不篡改原图标注坐标。',
    ],
  },
] as const

const currentSection = computed<ManualSection>(
  () => SECTIONS.find((item) => item.id === activeStepId.value) ?? SECTIONS[0]!,
)

const backTarget = computed(() => (session.hasCredentials ? '/' : '/setup'))
const backLabel = computed(() => (session.hasCredentials ? '返回项目概览' : '返回连接页'))

useGsapScope(rootRef, ({ reducedMotion }) => {
  if (reducedMotion) return
  gsap.from('.manual-head, .manual-tabs, .manual-body', {
    opacity: 0,
    y: 12,
    stagger: 0.07,
    duration: 0.55,
    ease: 'expo.out',
  })
})
</script>

<template>
  <div ref="rootRef" class="manual-page">
    <div class="manual-wrap">
      <header class="manual-head">
        <div class="manual-head-text">
          <p class="draft-section-label">独立操作手册网页 · 桥智巡工程操作指引</p>
          <h1>
            <DecryptedText text="桥智巡平台操作文档" :speed="22" :max-iterations="2" />
          </h1>
          <p class="manual-lead">
            覆盖一键启动、会话认证、健康轮询、训练计划校验与跨端接口边界核查的完整实操指引。
          </p>
        </div>

        <RouterLink class="btn-secondary" :to="backTarget">{{ backLabel }}</RouterLink>
      </header>

      <div class="manual-tabs" role="tablist" aria-label="操作文档章节">
        <button
          v-for="item in SECTIONS"
          :key="item.id"
          type="button"
          role="tab"
          class="manual-tab"
          :class="{ 'is-active': activeStepId === item.id }"
          :aria-selected="activeStepId === item.id ? 'true' : 'false'"
          @click="activeStepId = item.id"
        >
          <span class="tab-badge mono">{{ item.badge }}</span>
          <span class="tab-title">{{ item.title }}</span>
        </button>
      </div>

      <div class="manual-body">
        <SpotlightSurface class="steps-panel">
          <article class="panel-inner">
            <span class="draft-section-label">{{ currentSection.badge }}</span>
            <h2>{{ currentSection.title }}</h2>
            <p class="section-sub">{{ currentSection.subtitle }}</p>

            <ol class="step-list">
              <li v-for="(step, idx) in currentSection.steps" :key="idx" class="step-item">
                <span class="step-index mono">{{ String(idx + 1).padStart(2, '0') }}</span>
                <span class="step-text">{{ step }}</span>
              </li>
            </ol>

            <div class="tips-box">
              <h3>工程注意事项</h3>
              <ul>
                <li v-for="(tip, idx) in currentSection.tips" :key="idx">{{ tip }}</li>
              </ul>
            </div>
          </article>
        </SpotlightSurface>

        <SpotlightSurface class="shot-panel" tone="dark">
          <figure class="shot-inner">
            <div class="shot-frame">
              <img
                class="shot-img"
                :src="currentSection.image"
                :alt="currentSection.imageCaption"
              />
            </div>
            <figcaption class="shot-caption mono">{{ currentSection.imageCaption }}</figcaption>
          </figure>
        </SpotlightSurface>
      </div>
    </div>
  </div>
</template>

<style scoped>
.manual-page {
  min-height: 100vh;
  padding: 36px 24px 64px;
}

.manual-wrap {
  max-width: 1280px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.manual-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-end;
  gap: 20px;
  padding-bottom: 20px;
  border-bottom: 1px solid var(--rule-strong);
}

.manual-head-text {
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: 68ch;
}

.manual-lead {
  font-size: var(--text-sm);
  color: var(--ink-2);
}

.manual-tabs {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  border: 1px solid var(--rule);
  background: var(--paper);
}

.manual-tab {
  min-height: 64px;
  padding: 12px 16px;
  border: none;
  border-right: 1px solid var(--rule);
  background: transparent;
  text-align: left;
  display: flex;
  flex-direction: column;
  gap: 4px;
  cursor: pointer;
  transition:
    background-color 0.16s ease,
    color 0.16s ease;
}

.manual-tab:last-child {
  border-right: none;
}

.manual-tab:hover {
  background: var(--paper-2);
}

.manual-tab.is-active {
  background: var(--ink);
  color: var(--paper-pure);
}

.tab-badge {
  font-size: 11px;
  color: var(--ink-3);
}

.manual-tab.is-active .tab-badge {
  color: #7ee8fa;
}

.tab-title {
  font-size: var(--text-sm);
  font-weight: 700;
}

.manual-body {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.15fr);
  gap: 20px;
  align-items: start;
}

.panel-inner {
  padding: 24px 26px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.section-sub {
  font-size: var(--text-sm);
  color: var(--ink-2);
}

.step-list {
  list-style: none;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 4px;
}

.step-item {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--rule);
  background: var(--paper-pure);
  font-size: var(--text-sm);
}

.step-index {
  font-size: 12px;
  font-weight: 700;
  color: var(--signal);
}

.tips-box {
  margin-top: 6px;
  padding-top: 14px;
  border-top: 1px solid var(--rule);
}

.tips-box h3 {
  font-size: var(--text-xs);
  color: var(--ink-3);
  margin-bottom: 8px;
}

.tips-box ul {
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--ink-2);
}

.shot-inner {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.shot-frame {
  border: 1px solid var(--obsidian-rule);
  background: var(--obsidian-2);
  overflow: hidden;
}

.shot-img {
  display: block;
  width: 100%;
  height: auto;
}

.shot-caption {
  font-size: 11px;
  color: var(--obsidian-muted);
}

@media (max-width: 960px) {
  .manual-body {
    grid-template-columns: 1fr;
  }

  .manual-tab {
    border-right: none;
    border-bottom: 1px solid var(--rule);
  }
}
</style>
