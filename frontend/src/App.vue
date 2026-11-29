<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'

import OperationManual from '@/components/OperationManual.vue'
import ParticleBackground from '@/components/ParticleBackground.vue'
import { useMotionPreference } from '@/composables/useMotionPreference'
import { isDemoMode } from '@/demo/config'
import AppShell from '@/layouts/AppShell.vue'
import { useSessionStore } from '@/stores/session'

const demo = isDemoMode()
const session = useSessionStore()
const route = useRoute()
const { motionPaused, toggleMotion } = useMotionPreference()

/** 连接页与独立操作文档页使用全屏舞台；演示模式与已连接页面加载工作台外壳。 */
const shellVisible = computed(
  () =>
    (demo || session.hasCredentials) &&
    route.name !== 'setup' &&
    route.name !== 'manual',
)

const isSetupRoute = computed(() => route.name === 'setup')
</script>

<template>
  <div class="app-root">
    <!-- 封面暗房与已登录工作台均共享静息零开销的鼠标涟漪标尺点阵 -->
    <ParticleBackground :paused="motionPaused" :theme="isSetupRoute ? 'dark' : 'light'" />

    <AppShell v-if="shellVisible" :motion-paused="motionPaused" @toggle-motion="toggleMotion">
      <RouterView />
    </AppShell>

    <div
      v-else
      class="public-stage"
      :class="{ 'public-page': !isSetupRoute && route.name !== 'manual' }"
    >
      <!-- 封面全屏沉浸暗房右上角极简磨砂浮控（仅控制背景点阵，与放大镜完全解耦） -->
      <div v-if="isSetupRoute" class="setup-floating-controls">
        <button
          class="setup-motion-btn"
          type="button"
          :aria-pressed="motionPaused"
          @click="toggleMotion"
        >
          {{ motionPaused ? '恢复点阵' : '暂停点阵' }}
        </button>
        <OperationManual variant="dark-glass" />
      </div>

      <!-- 其他未登录公开页（如 /endpoints）保留返回连接页的简洁顶栏 -->
      <header v-else-if="route.name !== 'manual'" class="public-topbar">
        <div class="public-topbar-left">
          <RouterLink class="public-back" to="/setup">返回连接页</RouterLink>
        </div>

        <div class="public-topbar-right">
          <button
            class="motion-toggle"
            type="button"
            :aria-pressed="motionPaused"
            @click="toggleMotion"
          >
            {{ motionPaused ? '恢复背景点阵' : '暂停背景点阵' }}
          </button>
          <OperationManual />
        </div>
      </header>

      <RouterView />
    </div>
  </div>
</template>

<style scoped>
.app-root {
  position: relative;
  min-height: 100vh;
}

.public-stage {
  position: relative;
  min-height: 100vh;
}

.setup-floating-controls {
  position: fixed;
  top: 0;
  right: 32px;
  height: var(--setup-top-rail);
  display: flex;
  align-items: center;
  gap: 16px;
  z-index: 40;
}

.setup-motion-btn {
  min-height: 34px;
  padding: 0 6px;
  border: none;
  background: transparent;
  color: rgba(226, 232, 240, 0.68);
  font-size: var(--text-xs);
  cursor: pointer;
  transition: color 0.18s ease;
}

.setup-motion-btn:hover {
  color: #ffffff;
}

.public-topbar {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  height: var(--topbar-height);
  padding: 0 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  background: rgba(249, 248, 244, 0.9);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid var(--hairline);
  z-index: 40;
}

.public-topbar-left,
.public-topbar-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.public-back {
  display: inline-flex;
  align-items: center;
  min-height: 28px;
  padding: 0 11px;
  border: 1px solid var(--hairline-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-surface);
  color: var(--ink-primary);
  font-size: 12px;
  font-weight: 500;
  text-decoration: none;
  box-shadow: var(--surface-highlight);
}

.public-back:hover {
  border-color: rgba(22, 23, 25, 0.34);
  background: #ffffff;
  color: var(--ink-primary);
}

.motion-toggle {
  min-height: 28px;
  padding: 0 10px;
  border: 1px solid var(--hairline);
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-secondary);
  font-size: 12px;
  cursor: pointer;
  transition:
    border-color 0.16s ease,
    color 0.16s ease;
}

.motion-toggle:hover {
  border-color: var(--hairline-strong);
  color: var(--ink-primary);
}

.public-page {
  max-width: 1280px;
  margin: 0 auto;
  padding: calc(var(--topbar-height) + 24px) 24px 56px;
}

@media (max-width: 980px) {
  .setup-floating-controls {
    position: absolute;
    top: 0;
    right: 16px;
  }

  .setup-motion-btn {
    display: none;
  }
}

@media (max-width: 640px) {
  .public-topbar {
    padding: 0 14px;
  }

  .motion-toggle {
    display: none;
  }

  .public-page {
    padding: calc(var(--topbar-height) + 18px) 16px 40px;
  }
}
</style>
