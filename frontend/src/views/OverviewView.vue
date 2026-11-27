<script setup lang="ts">
import gsap from 'gsap'
import { computed, onMounted, onUnmounted, ref, shallowRef, watch } from 'vue'

import { fetchHealth } from '@/api/endpoints'
import type { HealthResponse } from '@/api/types'
import Magnet from '@/components/bits/Magnet.vue'
import BridgeViewport3D from '@/components/BridgeViewport3D.vue'
import PageHeader from '@/components/PageHeader.vue'
import { useAsync } from '@/composables/useAsync'
import { useGsapScope } from '@/composables/useGsapScope'
import { useWorkspaceState } from '@/composables/useWorkspaceState'
import { useSessionStore } from '@/stores/session'

type NodeKey = 'browser' | 'fastapi' | 'worker'

const POLL_OPTIONS = [15, 30, 60] as const

const session = useSessionStore()
const rootRef = ref<HTMLElement | null>(null)
const {
  effectiveMode,
  darkroomMode,
  setLiveHealth,
  toggleDarkroom,
  openSessionModal,
  showToast,
} = useWorkspaceState()

/** 实时健康检查（GET /api/v1/health）。 */
const health = useAsync<HealthResponse>((signal) => fetchHealth(signal))
const lastCheckedAt = shallowRef<Date | null>(null)
const lastRttMs = ref<number | null>(null)

const pollIntervalSec = ref<number>(30)
const remainingSec = ref<number>(30)
const pollPaused = ref<boolean>(false)
const selectedNode = ref<NodeKey>('browser')

let countdownTimer: ReturnType<typeof setInterval> | null = null

const isOnline = computed(() => effectiveMode.value === 'online' || effectiveMode.value === 'full')
const isFull = computed(() => effectiveMode.value === 'full')

const statusHeading = computed(() => {
  if (health.state.value === 'loading' && !health.data.value) return '正在探测后端…'
  if (isFull.value) return '全链路就绪'
  if (isOnline.value) return '服务在线'
  return '服务离线'
})

const statusSubline = computed(() => {
  if (isOnline.value) return 'FastAPI 网关与鉴权契约响应正常'
  return health.error.value ?? '未连接到后端服务，请检查本地实例'
})

const displayStatus = computed(() => health.data.value?.status ?? 'offline')
const displayStage = computed(() => health.data.value?.stage ?? '—')
const displayDispatch = computed(() => {
  const raw = health.data.value?.training_dispatch
  if (!raw || raw === 'not_configured') return '未配置'
  return raw
})

const scopeWavePath = computed(() =>
  isOnline.value
    ? 'M0 10 L42 10 L50 10 L56 3 L62 17 L68 6 L73 10 L130 10 L138 10 L144 3 L150 17 L156 6 L161 10 L240 10'
    : 'M0 10 L240 10',
)

const scopeReadoutText = computed(() => {
  if (!isOnline.value) return 'RTT: -- ms'
  return lastRttMs.value !== null ? `RTT: ${lastRttMs.value} ms` : 'RTT: <1 ms'
})

const pollProgressScale = computed(() => {
  const ratio = remainingSec.value / pollIntervalSec.value
  return Math.max(0, Math.min(1, ratio))
})

const lastCheckFormatted = computed(() => {
  if (!lastCheckedAt.value) return '—'
  const d = lastCheckedAt.value
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
})

const nodeInspectorTitle = computed(() => {
  if (selectedNode.value === 'browser') return '01 浏览器会话层'
  if (selectedNode.value === 'fastapi') return '02 FastAPI 契约与鉴权层'
  return '03 独立 Worker 训推进程'
})

const nodeInspectorDetail = computed(() => {
  if (selectedNode.value === 'browser') {
    return '令牌与项目范围隔离保存在当前标签页，切入后台自动暂停健康轮询。'
  }
  if (selectedNode.value === 'fastapi') {
    return isOnline.value
      ? `网关在线（stage: ${displayStage.value}），负责令牌与训练计划参数校验。`
      : '健康接口无响应，请确认 FastAPI 服务进程已启动。'
  }
  return isFull.value
    ? '独立 Worker 进程与异步派发通道在线。'
    : '训推耗时任务与 HTTP 层隔离执行，当前派发链路尚未配置。'
})

async function refresh(fromManual = false): Promise<void> {
  if (health.state.value === 'loading') return
  remainingSec.value = pollIntervalSec.value
  const startedAt = performance.now()
  await health.run()
  const elapsed = Math.max(1, Math.round(performance.now() - startedAt))

  if (health.state.value === 'ready' && health.data.value) {
    lastCheckedAt.value = new Date()
    lastRttMs.value = elapsed
    const dispatchReady =
      health.data.value.training_dispatch !== 'not_configured' &&
      Boolean(health.data.value.training_dispatch)
    setLiveHealth(health.data.value.status === 'ok' ? 'online' : 'offline', dispatchReady)
    if (fromManual) showToast(`健康探测完成 · ${elapsed}ms`)
  } else if (health.state.value === 'error') {
    lastCheckedAt.value = new Date()
    lastRttMs.value = null
    setLiveHealth('offline', false)
    if (fromManual) showToast('后端暂未响应')
  }
}

function startCountdown(): void {
  if (countdownTimer !== null) return
  countdownTimer = setInterval(() => {
    if (document.hidden || pollPaused.value) return
    remainingSec.value -= 1
    if (remainingSec.value <= 0) {
      remainingSec.value = pollIntervalSec.value
      void refresh(false)
    }
  }, 1000)
}

function stopCountdown(): void {
  if (countdownTimer === null) return
  clearInterval(countdownTimer)
  countdownTimer = null
}

function togglePollPause(): void {
  pollPaused.value = !pollPaused.value
  showToast(pollPaused.value ? '已暂停轮询' : '已恢复轮询')
}

function setPollInterval(seconds: number): void {
  pollIntervalSec.value = seconds
  remainingSec.value = seconds
  showToast(`轮询间隔已设为 ${seconds}s`)
}

function selectNode(node: NodeKey): void {
  selectedNode.value = node
}

function onVisibilityChange(): void {
  if (document.hidden) {
    stopCountdown()
    health.reset()
  } else {
    void refresh(false)
    startCountdown()
  }
}

function onKeydown(event: KeyboardEvent): void {
  const activeTag = (document.activeElement as HTMLElement | null)?.tagName
  if (activeTag === 'INPUT' || activeTag === 'TEXTAREA' || activeTag === 'SELECT') return
  if ((event.key === 'r' || event.key === 'R') && !event.metaKey && !event.ctrlKey && !event.altKey) {
    void refresh(true)
  }
}

useGsapScope(rootRef, ({ reducedMotion }) => {
  if (reducedMotion || !rootRef.value) return
  const tl = gsap.timeline({ defaults: { ease: 'expo.out', duration: 0.56 } })
  tl.from('.hero-deck > *', { opacity: 0, y: 10, stagger: 0.07 }, 0.04)
    .from('.topology-bay', { opacity: 0, y: 10 }, 0.14)
    .from('.session-strip', { opacity: 0, y: 8 }, 0.2)
})

watch(
  () => session.projectId,
  () => {
    void refresh(false)
  },
)

onMounted(() => {
  onVisibilityChange()
  document.addEventListener('visibilitychange', onVisibilityChange)
  document.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  stopCountdown()
  document.removeEventListener('visibilitychange', onVisibilityChange)
  document.removeEventListener('keydown', onKeydown)
  health.reset()
})
</script>

<template>
  <section ref="rootRef" class="overview">
    <!-- 恢复 PageHeader（内置 DecryptedText 标题解码动效与 1px 贯穿基线） -->
    <PageHeader title="项目概览" summary="后端连通状态与桥梁光学巡检工作台">
      <template #actions>
        <button
          class="btn-secondary theme-toggle-btn"
          :class="{ 'active-toggle': darkroomMode }"
          type="button"
          :aria-pressed="darkroomMode"
          @click="toggleDarkroom"
        >
          <span class="toggle-dot" aria-hidden="true" />
          <span>{{ darkroomMode ? '明室图纸' : '暗室仪器' }}</span>
        </button>

        <Magnet :disabled="health.state.value === 'loading'" :strength="4" :max-offset="5">
          <button
            class="btn-primary refresh-btn"
            :class="{ 'is-spinning': health.state.value === 'loading' }"
            type="button"
            :disabled="health.state.value === 'loading'"
            @click="refresh(true)"
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M13.5 8A5.5 5.5 0 1 1 11.8 4M13.5 2.5V5.5H10.5"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            <span>刷新状态</span>
            <kbd class="kbd-hint mono">R</kbd>
          </button>
        </Magnet>
      </template>
    </PageHeader>

    <!-- 首屏非对称主副区（1.62fr : 1fr）：左 3D 桥梁视口 | 右精简后端连通诊断卡 -->
    <div class="hero-deck">
      <BridgeViewport3D :mode="effectiveMode" :darkroom="darkroomMode" />

      <article class="instrument-card" aria-label="后端连通诊断">
        <div class="poll-progress-track" aria-hidden="true">
          <div
            class="poll-progress-fill"
            :class="{ online: isOnline }"
            :style="{ transform: `scaleX(${pollProgressScale})` }"
          />
        </div>

        <div class="card-head">
          <h2 class="card-title">后端连通</h2>
          <span class="card-endpoint mono">GET /api/v1/health</span>
        </div>

        <div class="card-body">
          <div class="signal-panel">
            <div class="signal-stripe" :class="{ online: isOnline }" aria-hidden="true" />
            <div class="signal-content">
              <div class="signal-summary">
                <div class="signal-status-row">
                  <span class="led-dot" :class="isOnline ? 'online' : 'offline'" />
                  <p class="signal-heading">{{ statusHeading }}</p>
                </div>
                <p class="signal-detail">{{ statusSubline }}</p>
              </div>

              <dl class="health-metrics">
                <div class="metric-cell">
                  <dt>进程状态</dt>
                  <dd class="mono">{{ displayStatus }}</dd>
                </div>
                <div class="metric-cell">
                  <dt>建设阶段</dt>
                  <dd class="mono">{{ displayStage }}</dd>
                </div>
                <div class="metric-cell">
                  <dt>训练派发</dt>
                  <dd class="mono">{{ displayDispatch }}</dd>
                </div>
              </dl>

              <div class="oscilloscope" aria-hidden="true">
                <svg class="scope-svg" viewBox="0 0 240 20" preserveAspectRatio="none">
                  <line
                    x1="0"
                    y1="10"
                    x2="240"
                    y2="10"
                    stroke="rgba(22,23,25,0.08)"
                    stroke-width="1"
                  />
                  <path
                    :d="scopeWavePath"
                    fill="none"
                    :stroke="isOnline ? '#1F7A5C' : '#D9481E'"
                    stroke-width="1.5"
                    :stroke-dasharray="isOnline ? undefined : '4 3'"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
                <span class="scope-readout mono">{{ scopeReadoutText }}</span>
              </div>

              <div class="signal-actions">
                <button
                  class="btn-secondary btn-sm"
                  type="button"
                  :disabled="health.state.value === 'loading'"
                  @click="refresh(true)"
                >
                  重新探测
                </button>
                <button
                  class="btn-subtle btn-sm"
                  type="button"
                  :aria-pressed="pollPaused"
                  @click="togglePollPause"
                >
                  <svg
                    v-if="pollPaused"
                    width="10"
                    height="10"
                    viewBox="0 0 12 12"
                    fill="currentColor"
                    aria-hidden="true"
                  >
                    <path d="M3 2L10 6L3 10V2Z" />
                  </svg>
                  <svg
                    v-else
                    width="10"
                    height="10"
                    viewBox="0 0 12 12"
                    fill="currentColor"
                    aria-hidden="true"
                  >
                    <rect x="2.5" y="2" width="2.5" height="8" rx="0.5" />
                    <rect x="7" y="2" width="2.5" height="8" rx="0.5" />
                  </svg>
                  <span>{{ pollPaused ? '恢复轮询' : '暂停轮询' }}</span>
                </button>
              </div>
            </div>
          </div>

          <div class="card-footnote mono">
            <span>上次 {{ lastCheckFormatted }}</span>
            <span>下次 {{ pollPaused ? '已暂停' : `${remainingSec}s` }}</span>
          </div>
        </div>
      </article>
    </div>

    <!-- 中层凹槽式训推隔离拓扑 -->
    <section
      class="topology-bay"
      :class="{ 'dark-plate': darkroomMode }"
      aria-label="训推隔离拓扑"
    >
      <div class="bay-header">
        <span class="micro-label">训推隔离拓扑</span>
        <span class="bay-badge mono">
          <span class="led-dot" :class="isOnline ? 'online' : 'offline'" />
          <span>{{ isOnline ? 'GATEWAY ONLINE' : 'STANDBY' }}</span>
        </span>
      </div>

      <div class="topology-grid">
        <article
          class="node-card"
          :class="{ selected: selectedNode === 'browser' }"
          tabindex="0"
          data-node="browser"
          @click="selectNode('browser')"
          @keydown.enter.prevent="selectNode('browser')"
          @keydown.space.prevent="selectNode('browser')"
        >
          <span class="socket-pin right active-jade" aria-hidden="true" />
          <div class="node-top">
            <span class="node-num mono">01</span>
            <span class="node-state-tag ok mono">ACTIVE</span>
          </div>
          <h3 class="node-title">浏览器会话层</h3>
          <p class="node-desc">会话令牌与项目范围隔离</p>
        </article>

        <div class="bus-link" aria-hidden="true">
          <div class="bus-label mono" :class="isOnline ? 'ok' : 'warn'">/api/v1/health</div>
          <svg class="bus-svg" viewBox="0 0 110 24" fill="none">
            <line
              x1="2"
              y1="12"
              x2="104"
              y2="12"
              :class="isOnline ? 'conduit-live' : 'conduit-err'"
            />
            <g v-if="!isOnline">
              <circle
                cx="55"
                cy="12"
                r="6.5"
                :fill="darkroomMode ? '#1B1D21' : '#E9E7DF'"
                stroke="#D9481E"
                stroke-width="1.2"
              />
              <path
                d="M52.5 9.5L57.5 14.5M57.5 9.5L52.5 14.5"
                stroke="#D9481E"
                stroke-width="1.3"
                stroke-linecap="round"
              />
            </g>
            <polygon points="103,8 109,12 103,16" :fill="isOnline ? '#1F7A5C' : '#D9481E'" />
          </svg>
        </div>

        <article
          class="node-card"
          :class="{ selected: selectedNode === 'fastapi' }"
          tabindex="0"
          data-node="fastapi"
          @click="selectNode('fastapi')"
          @keydown.enter.prevent="selectNode('fastapi')"
          @keydown.space.prevent="selectNode('fastapi')"
        >
          <span
            class="socket-pin left"
            :class="isOnline ? 'active-jade' : 'active-orange'"
            aria-hidden="true"
          />
          <span class="socket-pin right" :class="{ 'active-jade': isFull }" aria-hidden="true" />
          <div class="node-top">
            <span class="node-num mono">02</span>
            <span class="node-state-tag mono" :class="isOnline ? 'ok' : 'err'">
              {{ isOnline ? 'ONLINE' : 'OFFLINE' }}
            </span>
          </div>
          <h3 class="node-title">FastAPI 契约与鉴权层</h3>
          <p class="node-desc">令牌校验与训练计划校验</p>
        </article>

        <div class="bus-link" aria-hidden="true">
          <div class="bus-label mono" :class="isFull ? 'ok' : 'warn'">
            {{ isFull ? 'DISPATCH' : '未配置' }}
          </div>
          <svg class="bus-svg" viewBox="0 0 110 24" fill="none">
            <template v-if="isFull">
              <line x1="2" y1="12" x2="104" y2="12" class="conduit-live" />
            </template>
            <template v-else>
              <line x1="2" y1="12" x2="46" y2="12" class="conduit-idle" />
              <line x1="64" y1="12" x2="104" y2="12" class="conduit-idle" />
              <circle cx="46" cy="12" r="2.2" fill="none" stroke="#8A8C92" stroke-width="1.3" />
              <circle cx="64" cy="12" r="2.2" fill="none" stroke="#8A8C92" stroke-width="1.3" />
              <line
                x1="48"
                y1="10.5"
                x2="62"
                y2="4.5"
                stroke="#D9481E"
                stroke-width="1.4"
                stroke-linecap="round"
              />
            </template>
            <polygon points="103,8 109,12 103,16" :fill="isFull ? '#1F7A5C' : '#8A8C92'" />
          </svg>
        </div>

        <article
          class="node-card"
          :class="{ selected: selectedNode === 'worker' }"
          tabindex="0"
          data-node="worker"
          @click="selectNode('worker')"
          @keydown.enter.prevent="selectNode('worker')"
          @keydown.space.prevent="selectNode('worker')"
        >
          <span class="socket-pin left" :class="{ 'active-jade': isFull }" aria-hidden="true" />
          <div class="node-top">
            <span class="node-num mono">03</span>
            <span class="node-state-tag mono" :class="{ ok: isFull }">
              {{ isFull ? 'READY' : 'ISOLATED' }}
            </span>
          </div>
          <h3 class="node-title">独立 Worker 训推进程</h3>
          <p class="node-desc">耗时推理与训练隔离执行</p>
        </article>
      </div>

      <div class="bay-telemetry">
        <strong>{{ nodeInspectorTitle }}</strong>
        <span class="telemetry-sep" aria-hidden="true">·</span>
        <span>{{ nodeInspectorDetail }}</span>
      </div>
    </section>

    <!-- 底部紧凑横向会话规格条（项目 ID 第二且最后一次出现） -->
    <section class="session-strip" aria-label="当前会话配置">
      <div class="strip-cell">
        <span class="micro-label">项目标识</span>
        <span class="strip-val mono">{{ session.projectId || '未设置' }}</span>
      </div>

      <div class="strip-cell">
        <span class="micro-label">令牌状态</span>
        <span class="strip-val">
          <span class="led-dot" :class="session.token ? 'online' : 'offline'" />
          <span>{{ session.token ? '已配置' : '未填写' }}</span>
        </span>
      </div>

      <div class="strip-cell strip-cell-last">
        <span class="micro-label">轮询间隔</span>
        <div class="interval-group" role="group" aria-label="健康轮询间隔">
          <button
            v-for="sec in POLL_OPTIONS"
            :key="sec"
            class="interval-opt mono"
            :class="{ active: pollIntervalSec === sec }"
            type="button"
            :aria-pressed="pollIntervalSec === sec"
            @click="setPollInterval(sec)"
          >
            {{ sec }}s
          </button>
        </div>
      </div>

      <div class="strip-action">
        <button class="btn-secondary btn-sm" type="button" @click="openSessionModal">
          修改会话
        </button>
      </div>
    </section>
  </section>
</template>

<style scoped>
.overview {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.overview :deep(.page-head) {
  margin-bottom: 0;
}

.theme-toggle-btn {
  min-height: 30px;
  padding: 0 11px;
  font-size: 12px;
}

.theme-toggle-btn.active-toggle {
  background: var(--bg-darkroom);
  border-color: var(--bg-darkroom);
  color: #f2f3f5;
  box-shadow: none;
}

.toggle-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ink-muted);
}

.theme-toggle-btn.active-toggle .toggle-dot {
  background: var(--signal-orange);
}

.refresh-btn {
  min-height: 30px;
  padding: 0 12px;
  font-size: 12px;
}

.kbd-hint {
  font-size: 10px;
  line-height: 1;
  padding: 2px 4.5px;
  border-radius: 2px;
  background: rgba(255, 255, 255, 0.14);
  color: rgba(249, 248, 244, 0.85);
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.is-spinning svg {
  animation: spin 0.7s linear infinite;
}

.hero-deck {
  display: grid;
  grid-template-columns: minmax(0, 1.62fr) minmax(310px, 1fr);
  gap: 14px;
  align-items: stretch;
}

/* 右侧后端连通诊断卡 */
.instrument-card {
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-md);
  box-shadow:
    var(--surface-highlight),
    0 1px 3px rgba(22, 23, 25, 0.03);
  display: flex;
  flex-direction: column;
  position: relative;
  overflow: hidden;
}

.poll-progress-track {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 2px;
  background: rgba(22, 23, 25, 0.08);
  overflow: hidden;
}

.poll-progress-fill {
  height: 100%;
  width: 100%;
  background: var(--signal-orange);
  transform-origin: left center;
  transition:
    transform 0.25s linear,
    background-color 0.25s ease;
}

.poll-progress-fill.online {
  background: var(--signal-jade);
}

.card-head {
  padding: 13px 16px 11px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  border-bottom: 1px solid var(--hairline);
}

.card-title {
  font-size: 14.5px;
  font-weight: 600;
  letter-spacing: -0.015em;
  color: var(--ink-primary);
}

.card-endpoint {
  font-size: 10.5px;
  color: var(--ink-muted);
  padding: 2px 6px;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
}

.card-body {
  padding: 14px 16px;
  flex: 1;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 10px;
}

.signal-panel {
  border: 1px solid var(--hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-paper);
  display: flex;
  overflow: hidden;
  flex: 1;
}

.signal-stripe {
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

.signal-stripe.online {
  background: var(--signal-jade);
}

.signal-content {
  padding: 13px 14px;
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 10px;
}

.signal-status-row {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 3px;
}

.signal-heading {
  font-size: 14.5px;
  font-weight: 600;
  color: var(--ink-primary);
}

.signal-detail {
  font-size: 12px;
  color: var(--ink-secondary);
  line-height: 1.48;
}

.health-metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  padding-top: 8px;
  border-top: 1px dashed var(--hairline);
}

.metric-cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.metric-cell dt {
  font-size: 10.5px;
  color: var(--ink-muted);
}

.metric-cell dd {
  margin: 0;
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.oscilloscope {
  padding: 6px 8px;
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.scope-svg {
  flex: 1;
  height: 18px;
}

.scope-readout {
  font-size: 10.5px;
  color: var(--ink-muted);
  white-space: nowrap;
}

.signal-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-sm {
  min-height: 26px;
  padding: 0 9px;
  font-size: 11.5px;
}

.btn-subtle {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
  color: var(--ink-secondary);
  cursor: pointer;
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.btn-subtle:hover {
  background: #ffffff;
  border-color: var(--hairline-strong);
  color: var(--ink-primary);
}

.card-footnote {
  padding-top: 9px;
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 10.5px;
  color: var(--ink-muted);
}

/* 中层凹槽式训推隔离拓扑 */
.topology-bay {
  background: var(--bg-recessed);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-md);
  box-shadow: var(--recessed-shadow);
  padding: 13px 16px 11px;
  position: relative;
  transition:
    background-color 0.25s ease,
    border-color 0.25s ease;
}

.topology-bay.dark-plate {
  background: var(--bg-darkroom);
  border-color: rgba(255, 255, 255, 0.08);
  box-shadow:
    inset 0 1px 0 rgba(255, 255, 255, 0.06),
    0 8px 24px rgba(22, 23, 25, 0.12);
}

.topology-bay.dark-plate .micro-label {
  color: #8e939e;
}

.topology-bay.dark-plate .bay-badge {
  background: rgba(255, 255, 255, 0.05);
  border-color: rgba(255, 255, 255, 0.12);
  color: #c4c8d0;
}

.topology-bay.dark-plate .node-card {
  background: var(--bg-darkroom-card);
  border-color: rgba(255, 255, 255, 0.09);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.topology-bay.dark-plate .node-card:hover {
  border-color: rgba(255, 255, 255, 0.22);
}

.topology-bay.dark-plate .node-card.selected {
  border-color: var(--signal-orange);
  background: #272a31;
}

.topology-bay.dark-plate .node-title {
  color: #f2f3f5;
}

.topology-bay.dark-plate .node-desc {
  color: #a6acb8;
}

.topology-bay.dark-plate .node-state-tag {
  color: #b4bac6;
  background: rgba(255, 255, 255, 0.06);
  border-color: rgba(255, 255, 255, 0.16);
}

.topology-bay.dark-plate .node-state-tag.ok {
  color: #46cf9e;
  background: rgba(63, 199, 151, 0.14);
  border-color: rgba(63, 199, 151, 0.34);
}

.topology-bay.dark-plate .node-state-tag.err {
  color: #ff8a65;
  background: rgba(217, 72, 30, 0.18);
  border-color: rgba(217, 72, 30, 0.42);
}

.topology-bay.dark-plate .bus-label.ok {
  color: #46cf9e;
}

.topology-bay.dark-plate .bus-label.warn {
  color: #ff8a65;
}

.topology-bay.dark-plate .socket-pin {
  background: var(--bg-darkroom);
  border-color: rgba(255, 255, 255, 0.35);
}

.topology-bay.dark-plate .bay-telemetry {
  border-top-color: rgba(255, 255, 255, 0.08);
  color: #a2a7b2;
}

.topology-bay.dark-plate .bay-telemetry strong {
  color: #eceef2;
}

.bay-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}

.bay-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 22px;
  padding: 0 8px;
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  font-size: 10px;
  letter-spacing: 0.06em;
  color: var(--ink-secondary);
}

.topology-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 106px minmax(0, 1fr) 106px minmax(0, 1fr);
  align-items: stretch;
}

.node-card {
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-sm);
  padding: 11px 13px;
  box-shadow:
    var(--surface-highlight),
    0 1px 2px rgba(22, 23, 25, 0.03);
  position: relative;
  display: flex;
  flex-direction: column;
  gap: 3px;
  cursor: pointer;
  transition:
    border-color 0.18s ease,
    transform 0.18s var(--ease-instrument),
    box-shadow 0.18s ease;
}

.node-card:hover {
  border-color: var(--hairline-strong);
  transform: translateY(-1px);
}

.node-card.selected {
  border-color: var(--signal-orange);
  box-shadow:
    0 0 0 1px rgba(217, 72, 30, 0.14),
    0 4px 12px rgba(22, 23, 25, 0.05);
}

.socket-pin {
  position: absolute;
  top: 50%;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--bg-paper);
  border: 1.5px solid var(--ink-muted);
  transform: translateY(-50%);
  z-index: 2;
}

.socket-pin.right {
  right: -5px;
}

.socket-pin.left {
  left: -5px;
}

.socket-pin.active-jade {
  border-color: var(--signal-jade);
  background: var(--signal-jade);
  box-shadow: 0 0 0 2.5px rgba(31, 122, 92, 0.2);
}

.socket-pin.active-orange {
  border-color: var(--signal-orange);
  background: var(--bg-surface);
}

.node-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 3px;
}

.node-num {
  font-size: 11px;
  font-weight: 600;
  color: var(--signal-orange);
}

.node-state-tag {
  font-size: 9px;
  letter-spacing: 0.06em;
  padding: 1.5px 5.5px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--hairline);
  color: var(--ink-secondary);
  text-transform: uppercase;
}

.node-state-tag.ok {
  color: var(--signal-jade);
  background: var(--signal-jade-soft);
  border-color: var(--signal-jade-border);
}

.node-state-tag.err {
  color: var(--signal-orange);
  background: var(--signal-orange-soft);
  border-color: var(--signal-orange-border);
}

.node-title {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--ink-primary);
}

.node-desc {
  font-size: 11.5px;
  color: var(--ink-secondary);
  line-height: 1.4;
}

.bus-link {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 0 2px;
}

.bus-label {
  font-size: 9px;
  letter-spacing: 0.03em;
  color: var(--ink-secondary);
  text-align: center;
  margin-bottom: 3px;
}

.bus-label.warn {
  color: var(--signal-orange);
  font-weight: 600;
}

.bus-label.ok {
  color: var(--signal-jade);
  font-weight: 600;
}

.bus-svg {
  width: 100%;
  height: 22px;
  overflow: visible;
}

@keyframes flowDash {
  to {
    stroke-dashoffset: -20;
  }
}

.conduit-live {
  stroke: var(--signal-jade);
  stroke-width: 1.5;
  stroke-dasharray: 5 5;
  animation: flowDash 0.9s linear infinite;
}

.conduit-err {
  stroke: var(--signal-orange);
  stroke-width: 1.5;
  stroke-dasharray: 3 4;
}

.conduit-idle {
  stroke: var(--ink-muted);
  stroke-width: 1.25;
  stroke-dasharray: 2 4;
  opacity: 0.6;
}

.bay-telemetry {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11.5px;
  color: var(--ink-secondary);
  flex-wrap: wrap;
}

.telemetry-sep {
  color: var(--ink-faint);
}

/* 底部精简横向会话条 */
.session-strip {
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-md);
  box-shadow: var(--surface-highlight);
  padding: 11px 16px;
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(0, 0.9fr) minmax(0, 1fr) auto;
  gap: 16px;
  align-items: center;
}

.strip-cell {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  padding-right: 14px;
  border-right: 1px solid var(--hairline);
}

.strip-cell-last {
  border-right: none;
}

.strip-val {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-primary);
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.interval-group {
  display: inline-flex;
  background: var(--bg-paper);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  padding: 1.5px;
  width: fit-content;
}

.interval-opt {
  border: none;
  background: transparent;
  font-size: 10.5px;
  color: var(--ink-secondary);
  padding: 1.5px 6px;
  border-radius: 1.5px;
  cursor: pointer;
}

.interval-opt.active {
  background: var(--ink-primary);
  color: #f9f8f4;
}

@media (max-width: 1080px) {
  .hero-deck {
    grid-template-columns: 1fr;
  }

  .topology-grid {
    grid-template-columns: 1fr;
    gap: 10px;
  }

  .socket-pin {
    display: none;
  }

  .session-strip {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .strip-cell {
    border-right: none;
    padding-right: 0;
  }
}

@media (max-width: 640px) {
  .session-strip {
    grid-template-columns: 1fr;
  }
}
</style>
