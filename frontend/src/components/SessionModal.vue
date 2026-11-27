<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { toMessage } from '@/api/errors'
import { useWorkspaceState } from '@/composables/useWorkspaceState'
import { useSessionStore } from '@/stores/session'

/**
 * 原位会话与令牌配置弹窗。
 *
 * 允许操作员在不离开当前工位的前提下切换项目范围或覆盖当前标签页令牌；
 * 清空会话后自动退出至 /setup，不保留任何残留凭证。
 */
const session = useSessionStore()
const router = useRouter()
const { sessionModalOpen, closeSessionModal, showToast } = useWorkspaceState()

const projectInput = ref('')
const tokenInput = ref('')
const formError = ref<string | null>(null)

watch(sessionModalOpen, (open) => {
  if (!open) return
  projectInput.value = session.projectId
  tokenInput.value = ''
  formError.value = null
})

function isValidAsciiToken(value: string): boolean {
  return /^[\x21-\x7e]+$/.test(value)
}

function handleSave(): void {
  const nextProject = projectInput.value.trim()
  const nextToken = tokenInput.value.trim()
  if (!nextProject) {
    formError.value = '项目标识不能为空。'
    return
  }
  if (nextToken && !isValidAsciiToken(nextToken)) {
    formError.value = '会话令牌仅支持可打印 ASCII 字符且不含空格。'
    return
  }

  try {
    session.setProjectId(nextProject)
    if (nextToken) session.setToken(nextToken)
    closeSessionModal()
    showToast('会话上下文已更新')
  } catch (error) {
    formError.value = toMessage(error)
  }
}

function handleLogout(): void {
  closeSessionModal()
  session.disconnect()
  showToast('已清空当前标签页会话令牌')
  void router.replace('/setup')
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && sessionModalOpen.value) {
    closeSessionModal()
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="sessionModalOpen"
      class="session-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="sessionModalTitle"
      @click.self="closeSessionModal"
    >
      <div class="session-modal">
        <div class="modal-head">
          <div>
            <div class="micro-label">SESSION CONTEXT</div>
            <h3 id="sessionModalTitle" class="modal-title">切换项目或鉴权令牌</h3>
          </div>
          <button
            class="icon-close"
            type="button"
            aria-label="关闭会话弹窗"
            @click="closeSessionModal"
          >
            ✕
          </button>
        </div>

        <form class="modal-form" @submit.prevent="handleSave">
          <div class="modal-body">
            <div class="field-group">
              <label class="field-label" for="modalProjectInput">项目标识 (Project Scope)</label>
              <input
                id="modalProjectInput"
                v-model="projectInput"
                class="field-input mono"
                type="text"
                autocomplete="off"
                placeholder="例如 project-1"
              />
            </div>

            <div class="field-group">
              <label class="field-label" for="modalTokenInput">
                会话令牌 (Bearer Token · 留空保持原令牌)
              </label>
              <input
                id="modalTokenInput"
                v-model="tokenInput"
                class="field-input mono"
                type="password"
                autocomplete="off"
                placeholder="输入新令牌以覆盖当前标签页会话…"
              />
            </div>

            <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>
          </div>

          <div class="modal-foot">
            <button class="btn-logout" type="button" @click="handleLogout">清空并退出会话</button>
            <div class="foot-right">
              <button class="btn-secondary btn-sm" type="button" @click="closeSessionModal">
                取消
              </button>
              <button class="btn-primary btn-sm" type="submit">写入会话</button>
            </div>
          </div>
        </form>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.session-overlay {
  position: fixed;
  inset: 0;
  background: rgba(22, 23, 25, 0.36);
  backdrop-filter: blur(2px);
  z-index: 80;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 20px;
}

.session-modal {
  width: 100%;
  max-width: 440px;
  background: var(--bg-surface);
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-md);
  box-shadow: 0 20px 50px rgba(22, 23, 25, 0.18);
  overflow: hidden;
}

.modal-head {
  padding: 15px 18px;
  border-bottom: 1px solid var(--hairline);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.modal-title {
  font-size: 15px;
  font-weight: 600;
  margin-top: 2px;
  color: var(--ink-primary);
}

.icon-close {
  width: 26px;
  height: 26px;
  border: 1px solid transparent;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
}

.icon-close:hover {
  background: var(--bg-hover);
  color: var(--ink-primary);
}

.modal-body {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field-group {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.field-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--ink-secondary);
}

.field-input {
  height: 36px;
  padding: 0 11px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-paper);
  font-size: 12.5px;
  color: var(--ink-primary);
  outline: none;
  transition:
    border-color 0.15s ease,
    background-color 0.15s ease;
}

.field-input:focus {
  border-color: var(--ink-primary);
  background: #ffffff;
}

.form-error {
  font-size: 12px;
  color: var(--signal-orange);
  padding: 7px 10px;
  border: 1px solid var(--signal-orange-border);
  border-radius: var(--radius-xs);
  background: var(--signal-orange-soft);
}

.modal-foot {
  padding: 13px 18px;
  border-top: 1px solid var(--hairline);
  background: var(--bg-paper);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.foot-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.btn-logout {
  height: 28px;
  padding: 0 8px;
  border: none;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--signal-orange);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
}

.btn-logout:hover {
  background: var(--signal-orange-soft);
}

.btn-sm {
  min-height: 28px;
  padding: 0 11px;
  font-size: 12px;
}
</style>
