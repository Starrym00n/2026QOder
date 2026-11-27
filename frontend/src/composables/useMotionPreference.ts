import { readonly, shallowRef } from 'vue'

/**
 * 全局交互动效暂停状态（共享给背景点阵、封面微点阵光场与光学物镜）。
 *
 * 确保顶部“暂停动效”按钮在所有页面（含全出血封面 /setup）均产生直观即时效果。
 */
const motionPaused = shallowRef(false)

export function useMotionPreference() {
  function toggleMotion(): void {
    motionPaused.value = !motionPaused.value
  }

  return {
    motionPaused: readonly(motionPaused),
    toggleMotion,
  }
}
