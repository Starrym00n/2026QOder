<script setup lang="ts">
import gsap from 'gsap'
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import OperationManual from '@/components/OperationManual.vue'
import SessionModal from '@/components/SessionModal.vue'
import { prefersReducedMotion, useGsapScope } from '@/composables/useGsapScope'
import { useWorkspaceState } from '@/composables/useWorkspaceState'
import { isDemoMode } from '@/demo/config'
import { ROUTES } from '@/router/routes'
import { useSessionStore } from '@/stores/session'

const props = withDefaults(
  defineProps<{
    motionPaused?: boolean
  }>(),
  {
    motionPaused: false,
  },
)

const emit = defineEmits<{
  toggleMotion: []
}>()

const demo = isDemoMode()
const session = useSessionStore()
const route = useRoute()
const router = useRouter()
const {
  liveHealth,
  effectiveMode,
  toastMessage,
  toastVisible,
  openSessionModal,
  showToast,
} = useWorkspaceState()

const shellRef = ref<HTMLElement | null>(null)
const navListRef = ref<HTMLUListElement | null>(null)
const vernierRef = ref<HTMLElement | null>(null)
const mobileRailOpen = ref(false)

/** 主工作台 01–06 编号工位；不附加照搬的外部状态徽标。 */
const NAV_TITLES = ['项目概览', '资产列表', '巡检任务', '病害识别', '报告中心', '模型与训练', '接口状态']
const NAV_CODES: Record<string, string> = {
  overview: '01',
  assets: '02',
  tasks: '03',
  recognition: '04',
  reports: '05',
  models: '06',
  endpoints: '07',
}

const navItems = computed(() =>
  ROUTES.filter((item) => NAV_TITLES.includes(String(item.meta?.title)))
    .filter((item) => !demo || item.name === 'recognition')
    .map((item) => {
      const name = String(item.name)
      return {
        name,
        code: NAV_CODES[name] ?? '00',
        title: String(item.meta?.title ?? ''),
        path: item.path,
      }
    }),
)

/** 任务详情与复核工作台高亮其父级“巡检任务”入口。 */
const activeName = computed(() => {
  if (route.name === 'task-detail' || route.name === 'review') return 'tasks'
  return String(route.name ?? '')
})

const currentTitle = computed(() => String(route.meta?.title ?? '工作台'))
const currentCode = computed(() => NAV_CODES[activeName.value] ?? '01')

const dockLedClass = computed(() => {
  if (liveHealth.value === 'probing') return 'probing'
  return effectiveMode.value === 'offline' ? 'offline' : 'online'
})

const dockStatusText = computed(() => {
  if (liveHealth.value === 'probing') return '探测中'
  return effectiveMode.value === 'offline' ? '服务离线' : '服务在线'
})

/** GSAP 滑动游标指示条：工位切换时沿垂直轨道平滑对齐激活项。 */
function syncVernier(animate: boolean): void {
  const list = navListRef.value
  const indicator = vernierRef.value
  if (!list || !indicator) return

  const activeEl = list.querySelector<HTMLElement>('a.is-active')
  if (!activeEl) return

  const targetY = activeEl.offsetTop + 6
  const targetHeight = Math.max(18, (activeEl.offsetHeight || 36) - 12)

  if (!animate || prefersReducedMotion()) {
    gsap.set(indicator, { y: targetY, height: targetHeight, opacity: 1 })
    return
  }

  gsap.to(indicator, {
    y: targetY,
    height: targetHeight,
    opacity: 1,
    duration: 0.34,
    ease: 'expo.out',
  })
}

useGsapScope(shellRef, () => {
  syncVernier(false)
})

onMounted(() => {
  void nextTick(() => syncVernier(false))
})

watch(activeName, () => {
  void nextTick(() => syncVernier(true))
})

watch(
  () => route.fullPath,
  () => {
    mobileRailOpen.value = false
  },
)

function copyProjectId(): void {
  const value = session.projectId
  if (!value) return

  if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
    navigator.clipboard
      .writeText(value)
      .then(() => showToast('已复制项目标识'))
      .catch(() => fallbackCopy(value))
    return
  }
  fallbackCopy(value)
}

function fallbackCopy(value: string): void {
  const area = document.createElement('textarea')
  area.value = value
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  try {
    document.execCommand('copy')
  } catch {
    // 忽略无剪贴板权限时的降级错误
  }
  document.body.removeChild(area)
  showToast('已复制项目标识')
}

function handleToggleGrid(): void {
  const nextPaused = !props.motionPaused
  emit('toggleMotion')
  showToast(nextPaused ? '已暂停背景点阵' : '已恢复背景点阵')
}

function signOut(): void {
  session.disconnect()
  showToast('已退出当前会话')
  void router.replace('/setup')
}
</script>

<template>
  <div ref="shellRef" class="shell" :class="{ 'shell-darkroom': demo }">
    <!-- 移动端抽屉遮罩 -->
    <div
      v-if="mobileRailOpen"
      class="mobile-backdrop"
      aria-hidden="true"
      @click="mobileRailOpen = false"
    />

    <!-- 左侧博朗工位轨（218px，移动端可抽屉收起） -->
    <aside class="rail" :class="{ 'mobile-open': mobileRailOpen }" aria-label="主导航">
      <div class="rail-top">
        <RouterLink class="rail-brand" to="/">
          <div class="brand-mark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <circle cx="8" cy="8" r="5.5" stroke="#F9F8F4" stroke-width="1.2" />
              <path
                d="M8 1V4M8 12V15M1 8H4M12 8H15"
                stroke="#F9F8F4"
                stroke-width="1.2"
                stroke-linecap="square"
              />
              <circle cx="8" cy="8" r="1.5" fill="#D9481E" />
            </svg>
          </div>
          <div class="brand-text">
            <span class="brand-title">桥智巡</span>
            <span class="brand-sub">病害光学巡检台</span>
          </div>
        </RouterLink>

        <nav class="rail-nav-wrap">
          <div class="rail-section-head">
            <span class="micro-label">工位索引</span>
            <span class="micro-label">{{ String(navItems.length).padStart(2, '0') }}</span>
          </div>

          <div class="nav-track">
            <span ref="vernierRef" class="nav-vernier" aria-hidden="true" />
            <ul ref="navListRef" class="nav-list">
              <li v-for="item in navItems" :key="item.name">
                <RouterLink
                  class="nav-item"
                  :to="item.path"
                  :class="{ 'is-active': activeName === item.name }"
                  :aria-current="activeName === item.name ? 'page' : undefined"
                >
                  <span class="nav-index mono" aria-hidden="true">{{ item.code }}</span>
                  <span class="nav-label">{{ item.title }}</span>
                </RouterLink>
              </li>
            </ul>
          </div>
        </nav>
      </div>

      <!-- 底部紧凑会话坞：仅保留真实连通 LED 与三个精密微控 -->
      <div class="rail-dock">
        <div class="dock-status">
          <span v-if="demo" class="status-pill">
            <span class="led-dot demo-dot" />
            <span>预计算演示</span>
          </span>
          <span v-else class="status-pill">
            <span class="led-dot" :class="dockLedClass" />
            <span>{{ dockStatusText }}</span>
          </span>
          <span class="micro-label">{{ demo ? 'STATIC' : 'SESSION' }}</span>
        </div>

        <div class="dock-actions">
          <button
            class="dock-btn dock-icon-btn"
            type="button"
            :aria-pressed="!motionPaused"
            :title="motionPaused ? '恢复背景点阵' : '暂停背景点阵'"
            aria-label="切换背景点阵"
            @click="handleToggleGrid"
          >
            <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="4" cy="4" r="1.15" fill="currentColor" />
              <circle cx="8" cy="4" r="1.15" fill="currentColor" />
              <circle cx="12" cy="4" r="1.15" fill="currentColor" />
              <circle cx="4" cy="8" r="1.15" fill="currentColor" />
              <circle cx="8" cy="8" r="1.15" fill="currentColor" />
              <circle cx="12" cy="8" r="1.15" fill="currentColor" />
              <circle cx="4" cy="12" r="1.15" fill="currentColor" />
              <circle cx="8" cy="12" r="1.15" fill="currentColor" />
              <circle cx="12" cy="12" r="1.15" fill="currentColor" />
            </svg>
          </button>

          <template v-if="!demo">
            <button class="dock-btn dock-main-btn" type="button" @click="openSessionModal">
              会话与令牌
            </button>

            <button
              class="dock-btn dock-icon-btn dock-exit-btn"
              type="button"
              title="退出会话"
              aria-label="退出会话"
              @click="signOut"
            >
              <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M6 2.5H3.5C2.95 2.5 2.5 2.95 2.5 3.5V12.5C2.5 13.05 2.95 13.5 3.5 13.5H6"
                  stroke="currentColor"
                  stroke-width="1.3"
                  stroke-linecap="round"
                />
                <path
                  d="M10.5 5L13.5 8L10.5 11M13.2 8H6.5"
                  stroke="currentColor"
                  stroke-width="1.3"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </button>
          </template>
          <span v-else class="demo-dock-note">无需令牌</span>
        </div>
      </div>
    </aside>

    <!-- 右侧透底工作台主列（透出底部鼠标跟随标尺点阵） -->
    <div class="main-col">
      <div v-if="demo" class="demo-banner" role="note">
        <span class="demo-banner-tag mono">STATIC DEMO</span>
        <span>结果为冻结模型预计算；在线识别需本地启动后端。</span>
      </div>

      <header class="topbar">
        <div class="topbar-left">
          <div v-if="demo" class="demo-brand">
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="8" cy="8" r="5.5" stroke="currentColor" stroke-width="1.2" />
              <path
                d="M8 1V4M8 12V15M1 8H4M12 8H15"
                stroke="currentColor"
                stroke-width="1.2"
                stroke-linecap="square"
              />
              <circle cx="8" cy="8" r="1.5" fill="#D9481E" />
            </svg>
            <strong class="demo-brand-title">桥智巡</strong>
            <span class="demo-brand-sub">病害光学巡检</span>
          </div>

          <button
            class="mobile-menu-btn"
            type="button"
            aria-label="打开工位导航"
            @click="mobileRailOpen = !mobileRailOpen"
          >
            <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M2.5 4.5H13.5M2.5 8H13.5M2.5 11.5H13.5"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
              />
            </svg>
          </button>

          <div class="breadcrumb">
            <span class="crumb-idx mono">{{ currentCode }}</span>
            <span class="crumb-sep mono" aria-hidden="true">/</span>
            <strong class="crumb-title">{{ currentTitle }}</strong>
          </div>
        </div>

        <div class="topbar-right">
          <span v-if="demo" class="demo-chip mono">预计算演示 · STATIC</span>
          <button
            v-else
            class="project-capsule"
            type="button"
            :title="`点击复制项目标识：${session.projectId || '未设置'}`"
            @click="copyProjectId"
          >
            <span class="capsule-key">项目</span>
            <span class="capsule-val mono">{{ session.projectId || '未设置' }}</span>
            <span class="capsule-icon" aria-hidden="true">
              <svg width="12" height="12" viewBox="0 0 16 16" fill="none">
                <rect
                  x="5.5"
                  y="5.5"
                  width="8"
                  height="8"
                  rx="1"
                  stroke="currentColor"
                  stroke-width="1.25"
                />
                <path
                  d="M10.5 5.5V3.5C10.5 2.95 10.05 2.5 9.5 2.5H3.5C2.95 2.5 2.5 2.95 2.5 3.5V9.5C2.5 10.05 2.95 10.5 3.5 10.5H5.5"
                  stroke="currentColor"
                  stroke-width="1.25"
                />
              </svg>
            </span>
          </button>

          <OperationManual v-if="!demo" />
        </div>
      </header>

      <main class="workspace">
        <slot />
      </main>

      <footer class="site-footer">
        <p>
          模型由 Ultralytics YOLO11 训练并导出（AGPL-3.0）。源码仓库：
          <a href="https://github.com/Starrym00n/2026QOder" target="_blank" rel="noreferrer">
            github.com/Starrym00n/2026QOder
          </a>
        </p>
        <p>
          指标口径来自 <span class="mono">assets/gadaseg/metrics.json</span>；实验室口径，非现场验收。
        </p>
        <p v-if="demo">
          演示使用预先计算的结果；在线识别需本地启动后端。置信度不是结构安全概率，结果需人工复核。
        </p>
      </footer>
    </div>

    <SessionModal />

    <div class="toast" :class="{ show: toastVisible }" role="status" aria-live="polite">
      <span class="led-dot online toast-led" />
      <span>{{ toastMessage }}</span>
    </div>
  </div>
</template>

<style scoped>
.shell {
  display: flex;
  min-height: 100vh;
  width: 100%;
  position: relative;
  z-index: 1;
}

/* 静态演示：整套工作台切换为 /setup 登录页的暗房表面与可读文本色阶 */
.shell-darkroom {
  --bg-paper: #12161e;
  --bg-rail: rgba(8, 10, 14, 0.92);
  --bg-surface: #171c25;
  --bg-recessed: #0d1117;
  --bg-hover: rgba(255, 255, 255, 0.055);
  --ink-primary: var(--darkroom-ink);
  --ink-secondary: var(--darkroom-ink-2);
  --ink-muted: var(--darkroom-ink-3);
  --ink-faint: rgba(148, 163, 184, 0.5);
  --hairline: var(--darkroom-rule);
  --hairline-strong: var(--darkroom-rule-strong);
  --surface-highlight: var(--darkroom-highlight);
  --recessed-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.5);
  --signal-orange: var(--darkroom-orange);
  --signal-orange-soft: var(--darkroom-orange-soft);
  --signal-orange-border: var(--darkroom-orange-border);
  --signal-jade: var(--darkroom-jade);
  --signal-jade-soft: var(--darkroom-jade-soft);
  --signal-jade-border: var(--darkroom-jade-border);
  --warn: #fbbf24;
  --warn-tint: rgba(251, 191, 36, 0.12);
  color-scheme: dark;
  color: var(--ink-primary);
  background:
    radial-gradient(ellipse 88% 72% at 50% 26%, rgba(19, 25, 34, 0.9) 0%, rgba(8, 10, 14, 0) 100%),
    var(--darkroom-stage);
}

/* 演示模式只有识别页：收起左侧工位轨，把宽度让给主内容 */
.shell-darkroom .rail {
  display: none;
}

.shell-darkroom .mobile-menu-btn {
  display: none;
}

.shell-darkroom .demo-brand {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: var(--darkroom-ink);
  white-space: nowrap;
}

.shell-darkroom .demo-brand-title {
  font-family: var(--font-serif);
  font-size: 15px;
  letter-spacing: 0.02em;
}

.shell-darkroom .demo-brand-sub {
  padding-left: 8px;
  border-left: 1px solid var(--darkroom-rule);
  font-size: 11px;
  color: var(--darkroom-ink-3);
}

.shell-darkroom .workspace {
  max-width: 1440px;
  padding: 18px 28px 28px;
}

.shell-darkroom .site-footer {
  max-width: 1440px;
  padding: 0 28px 22px;
}

.shell-darkroom .topbar {
  padding: 0 28px;
}

/* 任何锚点滚动都让开吸附顶栏，避免标题或提示被压住 */
.shell-darkroom .workspace :is(section, article, h2, h3) {
  scroll-margin-top: calc(var(--topbar-height) + 18px);
}

@media (max-width: 860px) {
  .shell-darkroom .workspace {
    padding: 14px 16px 24px;
  }

  .shell-darkroom .site-footer {
    padding: 0 16px 20px;
  }

  .shell-darkroom .topbar {
    padding: 0 16px;
  }

  .shell-darkroom .demo-brand-sub {
    display: none;
  }
}

.shell-darkroom .rail-brand {
  border-bottom-color: var(--darkroom-rule);
}

.shell-darkroom .brand-mark {
  background: var(--darkroom-fill);
  border: 1px solid var(--darkroom-rule);
  box-shadow: none;
}

.shell-darkroom .nav-item.is-active {
  background: var(--darkroom-fill);
  border-color: var(--darkroom-rule);
  box-shadow: var(--darkroom-highlight);
}

.shell-darkroom .nav-item:hover {
  background: var(--bg-hover);
}

.shell-darkroom .rail-dock {
  background: rgba(8, 10, 14, 0.72);
  border-top-color: var(--darkroom-rule);
}

.shell-darkroom .dock-btn {
  background: var(--darkroom-fill);
  box-shadow: none;
}

.shell-darkroom .dock-btn:hover {
  background: var(--darkroom-fill-strong);
  border-color: var(--darkroom-rule-strong);
}

.shell-darkroom .topbar {
  background: rgba(8, 10, 14, 0.72);
  border-bottom-color: var(--darkroom-rule);
}

.shell-darkroom .mobile-menu-btn {
  background: var(--darkroom-fill);
}

.shell-darkroom .demo-banner {
  background: rgba(11, 13, 18, 0.86);
  border-bottom-color: var(--darkroom-rule);
  color: var(--darkroom-ink-2);
}

.shell-darkroom .demo-banner-tag {
  background: var(--darkroom-orange-soft);
  border-color: var(--darkroom-orange-border);
  color: var(--darkroom-orange);
}

.shell-darkroom .demo-chip {
  background: var(--darkroom-orange-soft);
  border-color: var(--darkroom-orange-border);
  color: var(--darkroom-ink);
}

.shell-darkroom .site-footer {
  color: var(--darkroom-ink-3);
}

.shell-darkroom .site-footer a {
  color: var(--darkroom-ink-2);
}

.shell-darkroom .toast {
  background: var(--darkroom-panel-strong);
  border: 1px solid var(--darkroom-rule);
  color: var(--darkroom-ink);
  box-shadow: var(--darkroom-shadow-soft);
}

.mobile-backdrop {
  display: none;
}

/* 左侧博朗工位轨 */
.rail {
  width: var(--rail-width);
  flex-shrink: 0;
  background: var(--bg-rail);
  border-right: 1px solid var(--hairline);
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  position: sticky;
  top: 0;
  height: 100vh;
  z-index: 30;
  transition: transform 0.26s var(--ease-instrument);
}

.rail-top {
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1;
}

.rail-brand {
  height: var(--topbar-height);
  padding: 0 16px;
  display: flex;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid var(--hairline);
  text-decoration: none;
  flex-shrink: 0;
}

.brand-mark {
  width: 26px;
  height: 26px;
  background: var(--ink-primary);
  border-radius: var(--radius-xs);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.14);
}

.brand-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.brand-title {
  font-size: 13.5px;
  font-weight: 600;
  letter-spacing: 0.02em;
  color: var(--ink-primary);
  line-height: 1.2;
}

.brand-sub {
  font-size: 10.5px;
  color: var(--ink-muted);
  margin-top: 1px;
  white-space: nowrap;
}

.rail-nav-wrap {
  padding: 16px 12px;
  flex: 1;
  overflow-y: auto;
}

.rail-section-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 8px 9px;
}

.nav-track {
  position: relative;
}

.nav-vernier {
  position: absolute;
  left: 0;
  top: 0;
  width: 2.5px;
  height: 24px;
  border-radius: 1px;
  background: var(--signal-orange);
  opacity: 0;
  pointer-events: none;
  z-index: 2;
}

.nav-list {
  list-style: none;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-item {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-secondary);
  font-size: 13px;
  font-weight: 450;
  text-decoration: none;
  position: relative;
  transition:
    background-color 0.15s ease,
    color 0.15s ease,
    border-color 0.15s ease;
}

.nav-item:hover {
  background: var(--bg-hover);
  color: var(--ink-primary);
}

.nav-item.is-active {
  background: var(--bg-surface);
  color: var(--ink-primary);
  font-weight: 550;
  border-color: var(--hairline);
  box-shadow:
    var(--surface-highlight),
    0 1px 2px rgba(22, 23, 25, 0.03);
}

.nav-index {
  font-size: 11px;
  color: var(--ink-muted);
  width: 18px;
  flex-shrink: 0;
}

.nav-item.is-active .nav-index {
  color: var(--signal-orange);
  font-weight: 600;
}

/* 底部紧凑会话坞 */
.rail-dock {
  padding: 12px 14px 14px;
  border-top: 1px solid var(--hairline);
  background: rgba(244, 243, 238, 0.65);
  display: flex;
  flex-direction: column;
  gap: 9px;
}

.dock-status {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 11.5px;
  font-weight: 500;
  color: var(--ink-secondary);
}

.dock-actions {
  display: flex;
  align-items: center;
  gap: 6px;
}

.dock-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 26px;
  border-radius: var(--radius-xs);
  border: 1px solid var(--hairline-strong);
  background: var(--bg-surface);
  color: var(--ink-primary);
  font-size: 11.5px;
  font-weight: 500;
  cursor: pointer;
  box-shadow: var(--surface-highlight);
  transition:
    background-color 0.15s ease,
    border-color 0.15s ease,
    color 0.15s ease;
}

.dock-btn:hover {
  background: #ffffff;
  border-color: rgba(22, 23, 25, 0.32);
}

.dock-icon-btn {
  width: 26px;
  padding: 0;
  color: var(--ink-secondary);
  flex-shrink: 0;
}

.dock-main-btn {
  flex: 1;
  padding: 0 8px;
}

.dock-exit-btn:hover {
  border-color: var(--signal-orange-border);
  color: var(--signal-orange);
  background: var(--signal-orange-soft);
}

/* 右侧主列透明，呈现底层暖石纸白与动态点阵 */
.main-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  background: transparent;
}

/* 顶部仪器栏（52px） */
.topbar {
  height: var(--topbar-height);
  padding: 0 var(--gutter);
  background: rgba(249, 248, 244, 0.88);
  backdrop-filter: blur(8px);
  -webkit-backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  position: sticky;
  top: 0;
  z-index: 20;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.mobile-menu-btn {
  display: none;
  width: 28px;
  height: 28px;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
  color: var(--ink-primary);
  cursor: pointer;
}

.breadcrumb {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12.5px;
  white-space: nowrap;
}

.crumb-idx {
  font-size: 11px;
  font-weight: 600;
  color: var(--signal-orange);
}

.crumb-sep {
  color: var(--ink-faint);
  font-size: 11px;
}

.crumb-title {
  font-weight: 550;
  color: var(--ink-primary);
}

.topbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
}

.project-capsule {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  height: 28px;
  padding: 0 9px;
  background: var(--bg-surface);
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  box-shadow: var(--surface-highlight);
  cursor: pointer;
  transition:
    border-color 0.15s ease,
    background-color 0.15s ease;
}

.project-capsule:hover {
  border-color: var(--hairline-strong);
  background: #ffffff;
}

.capsule-key {
  font-size: 11px;
  color: var(--ink-muted);
}

.capsule-val {
  font-size: 11px;
  font-weight: 500;
  color: var(--ink-primary);
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.capsule-icon {
  color: var(--ink-muted);
  display: flex;
  align-items: center;
}

.workspace {
  flex: 1;
  width: 100%;
  max-width: 1280px;
  margin: 0 auto;
  padding: 16px var(--gutter) 26px;
}

/* 静态演示提示条与页脚 */
.demo-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 10px;
  padding: 8px var(--gutter);
  border-bottom: 1px solid var(--signal-orange-border);
  background: var(--signal-orange-soft);
  color: var(--ink-primary);
  font-size: 12px;
  line-height: 1.5;
}

.demo-banner-tag {
  padding: 2px 7px;
  border: 1px solid var(--signal-orange-border);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
  color: var(--signal-orange);
  font-size: 10px;
  letter-spacing: 0.06em;
}

.demo-chip {
  padding: 3px 8px;
  border: 1px solid var(--signal-orange-border);
  border-radius: var(--radius-xs);
  background: var(--signal-orange-soft);
  color: var(--ink-primary);
  font-size: 10.5px;
  white-space: nowrap;
}

.led-dot.demo-dot {
  background: var(--signal-jade);
}

.demo-dock-note {
  flex: 1;
  padding: 0 8px;
  font-size: 10.5px;
  color: var(--ink-muted);
  text-align: center;
}

.site-footer {
  width: 100%;
  max-width: 1280px;
  margin: 0 auto;
  padding: 0 var(--gutter) 22px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 10.5px;
  line-height: 1.55;
  color: var(--ink-muted);
}

.site-footer a {
  color: var(--ink-secondary);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.site-footer a:hover {
  color: var(--signal-orange);
}

/* 极简炭墨黑 Toast */
.toast {
  position: fixed;
  right: 22px;
  bottom: 20px;
  z-index: 90;
  background: var(--ink-primary);
  color: #f9f8f4;
  padding: 8px 13px;
  border-radius: var(--radius-sm);
  font-size: 12px;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  box-shadow: 0 10px 26px rgba(22, 23, 25, 0.22);
  opacity: 0;
  transform: translateY(8px);
  pointer-events: none;
  transition:
    opacity 0.2s ease,
    transform 0.22s var(--ease-instrument);
}

.toast.show {
  opacity: 1;
  transform: translateY(0);
}

.toast-led {
  width: 6px;
  height: 6px;
}

@media (max-width: 860px) {
  .mobile-menu-btn {
    display: inline-flex;
  }

  .mobile-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    background: rgba(22, 23, 25, 0.28);
    z-index: 35;
  }

  .rail {
    position: fixed;
    left: 0;
    top: 0;
    bottom: 0;
    transform: translateX(-100%);
    z-index: 40;
    box-shadow: 12px 0 32px rgba(22, 23, 25, 0.14);
  }

  .rail.mobile-open {
    transform: translateX(0);
  }

  .nav-vernier {
    display: none;
  }

  .topbar {
    padding: 0 14px;
  }

  .capsule-val {
    max-width: 100px;
  }

  .workspace {
    padding: 14px 14px 24px;
  }
}
</style>
