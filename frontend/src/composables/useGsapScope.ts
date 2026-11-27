import gsap from 'gsap'
import { onMounted, onUnmounted, type Ref } from 'vue'

/**
 * 判断当前运行环境是否开启“减弱动态效果”。
 *
 * 在 Vitest / happy-dom 等无完整 matchMedia 实现的环境里安全降级为 false。
 */
export function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false
  }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/**
 * Vue 3 的 GSAP 生命周期与作用域封装。
 *
 * 严格遵循 gsap-frameworks 与 gsap-performance 规范：
 * 1. 所有动画绑定到指定根元素作用域（gsap.context），避免选择器越界；
 * 2. 通过 gsap.matchMedia 自动区分正常动效与 prefers-reduced-motion；
 * 3. 组件卸载时统一执行 revert()，防止路由切换内存泄漏与测试残留。
 */
export function useGsapScope(
  scope: Ref<HTMLElement | null>,
  setup: (context: { reducedMotion: boolean }) => void,
): void {
  let ctx: gsap.Context | null = null
  let mm: gsap.MatchMedia | null = null

  onMounted(() => {
    const root = scope.value
    if (!root) return

    if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
      mm = gsap.matchMedia(root)
      mm.add(
        {
          reduce: '(prefers-reduced-motion: reduce)',
          motion: '(prefers-reduced-motion: no-preference)',
        },
        (matchContext) => {
          const reducedMotion = Boolean(matchContext.conditions?.reduce)
          setup({ reducedMotion })
        },
      )
      return
    }

    ctx = gsap.context(() => {
      setup({ reducedMotion: false })
    }, root)
  })

  onUnmounted(() => {
    mm?.revert()
    mm = null
    ctx?.revert()
    ctx = null
  })
}
