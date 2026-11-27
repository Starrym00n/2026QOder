import { computed, ref } from 'vue'

/** 后端真实健康检查状态，仅反映 GET /api/v1/health 实际响应。 */
export type LiveHealthState = 'probing' | 'online' | 'offline'

/** 3D 视口与拓扑图消费的真实连通模式。 */
export type InstrumentConnectivity = 'offline' | 'online' | 'full'

const liveHealth = ref<LiveHealthState>('probing')
const liveDispatchReady = ref(false)
const darkroomMode = ref(false)
const sessionModalOpen = ref(false)
const toastMessage = ref('')
const toastVisible = ref(false)

let toastTimer: ReturnType<typeof setTimeout> | null = null

/**
 * 工作台跨组件轻量 UI 状态（不保存业务数据或权威任务状态）。
 *
 * 用于同步左侧轨真实连通 LED、全局「暗室仪器 / 明室图纸」切换、
 * 原位会话弹窗与底部极简提示胶囊。
 */
export function useWorkspaceState() {
  const effectiveMode = computed<InstrumentConnectivity>(() => {
    if (liveHealth.value !== 'online') return 'offline'
    return liveDispatchReady.value ? 'full' : 'online'
  })

  function setLiveHealth(state: LiveHealthState, dispatchReady = false): void {
    liveHealth.value = state
    liveDispatchReady.value = state === 'online' && dispatchReady
  }

  function toggleDarkroom(): void {
    darkroomMode.value = !darkroomMode.value
  }

  function openSessionModal(): void {
    sessionModalOpen.value = true
  }

  function closeSessionModal(): void {
    sessionModalOpen.value = false
  }

  function showToast(message: string): void {
    toastMessage.value = message
    toastVisible.value = true
    if (toastTimer !== null) clearTimeout(toastTimer)
    toastTimer = setTimeout(() => {
      toastVisible.value = false
      toastTimer = null
    }, 2200)
  }

  return {
    liveHealth,
    liveDispatchReady,
    effectiveMode,
    darkroomMode,
    sessionModalOpen,
    toastMessage,
    toastVisible,
    setLiveHealth,
    toggleDarkroom,
    openSessionModal,
    closeSessionModal,
    showToast,
  }
}

/** 测试隔离用：重置工作台 UI 单例状态。 */
export function resetWorkspaceState(): void {
  liveHealth.value = 'probing'
  liveDispatchReady.value = false
  darkroomMode.value = false
  sessionModalOpen.value = false
  toastMessage.value = ''
  toastVisible.value = false
  if (toastTimer !== null) {
    clearTimeout(toastTimer)
    toastTimer = null
  }
}
