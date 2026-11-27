import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import { ENDPOINTS } from '@/api/capabilities'
import BlurText from '@/components/bits/BlurText.vue'
import ClickSpark from '@/components/bits/ClickSpark.vue'
import CrosshairReticle from '@/components/bits/CrosshairReticle.vue'
import DecryptedText from '@/components/bits/DecryptedText.vue'
import GlareHover from '@/components/bits/GlareHover.vue'
import Magnet from '@/components/bits/Magnet.vue'
import SpotlightSurface from '@/components/bits/SpotlightSurface.vue'
import StarBorder from '@/components/bits/StarBorder.vue'
import OperationManual from '@/components/OperationManual.vue'
import { useGsapScope } from '@/composables/useGsapScope'
import { createAppRouter } from '@/router'
import SetupView from '@/views/SetupView.vue'

describe('GSAP 作用域、React Bits 原语与全屏银盐光学暗房回归测试', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
  })

  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('DecryptedText 与 BlurText 在减弱动态模式下安全呈现且保留无障碍原文', () => {
    vi.stubGlobal(
      'matchMedia',
      vi.fn().mockReturnValue({
        matches: true,
        media: '(prefers-reduced-motion: reduce)',
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        addListener: vi.fn(),
        removeListener: vi.fn(),
      }),
    )

    const dec = mount(DecryptedText, { props: { text: '连接后端', animateOn: 'view' } })
    expect(dec.attributes('aria-label')).toBe('连接后端')
    expect(dec.text()).toBe('连接后端')
    dec.unmount()

    const blur = mount(BlurText, { props: { text: '输入本地令牌与项目标识。' } })
    expect(blur.attributes('aria-label')).toBe('输入本地令牌与项目标识。')
    expect(blur.text()).toBe('输入本地令牌与项目标识。')
    blur.unmount()
  })

  it('ClickSpark、GlareHover、StarBorder、Magnet 与 SpotlightSurface 均可安全交互并卸载', async () => {
    const spark = mount(ClickSpark, {
      slots: { default: () => h('button', { type: 'button' }, '触发火花') },
    })
    await spark.trigger('click', { clientX: 64, clientY: 48 })
    expect(spark.find('canvas.click-spark-canvas').exists()).toBe(true)
    spark.unmount()

    const glare = mount(GlareHover, {
      props: { block: true, radius: '4px' },
      slots: { default: () => h('div', '镀膜视窗') },
    })
    expect(glare.classes()).toContain('is-block')
    glare.unmount()

    const star = mount(StarBorder, {
      props: { active: true, block: true },
      slots: { default: () => h('button', '进入平台') },
    })
    expect(star.classes()).toContain('is-active')
    star.unmount()

    const magnet = mount(Magnet, {
      props: { block: true },
      slots: { default: () => h('button', { type: 'button' }, '进入平台') },
    })
    expect(magnet.classes()).toContain('is-block')
    await magnet.trigger('pointermove', { clientX: 20, clientY: 20 })
    await magnet.trigger('pointerleave')
    magnet.unmount()

    const spot = mount(SpotlightSurface, {
      props: { tone: 'dark' },
      slots: { default: () => h('p', '光学暗室') },
    })
    await spot.trigger('pointermove', { clientX: 50, clientY: 40 })
    await spot.trigger('pointerleave')
    spot.unmount()
  })

  it('CrosshairReticle 支持悬浮坐标显隐与精密准星渲染', () => {
    const withReadout = mount(CrosshairReticle, {
      props: { x: 120, y: 80, active: true, readout: 'IMG 0640, 0360' },
    })
    expect(withReadout.classes()).toContain('is-active')
    expect(withReadout.text()).toContain('IMG 0640, 0360')
    withReadout.unmount()

    const quiet = mount(CrosshairReticle, {
      props: { x: 120, y: 80, active: true, readout: 'IMG 0640, 0360', showFloatingReadout: false },
    })
    expect(quiet.find('.ring-readout').exists()).toBe(false)
    quiet.unmount()
  })

  it('OperationManual dark-glass 与 minimal 变体均保持新标签页独立手册契约', () => {
    const dark = mount(OperationManual, { props: { variant: 'dark-glass' } })
    const darkLink = dark.get('a.manual-trigger')
    expect(darkLink.classes()).toContain('variant-dark-glass')
    expect(darkLink.attributes('href')).toBe('/manual')
    expect(darkLink.attributes('target')).toBe('_blank')
    dark.unmount()

    const min = mount(OperationManual, { props: { variant: 'minimal' } })
    expect(min.get('a.manual-trigger').classes()).toContain('variant-minimal')
    min.unmount()
  })

  it('SetupView 渲染全屏银盐混凝土底图、独立放大镜显影掩膜逻辑、强化外接框与浮动登录卡片', async () => {
    const router = createAppRouter()
    await router.push('/setup')
    await router.isReady()

    const wrapper = mount(SetupView, {
      global: { plugins: [router] },
    })

    const doneCount = ENDPOINTS.filter((item) => item.status === 'implemented').length
    expect(wrapper.get('img.specimen-photo').attributes('src')).toBe('/optical/concrete-specimen.webp')
    expect(wrapper.get('img.mask-img').attributes('src')).toBe('/optical/concrete-crack-mask.png')
    expect(wrapper.find('.floating-panel').exists()).toBe(true)
    expect(wrapper.find('.optical-dock').exists()).toBe(true)
    expect(wrapper.get('a.status-pill').text()).toContain(`${doneCount}/${ENDPOINTS.length}`)
    expect(wrapper.text()).toContain('1.45%')

    // 默认开启放大镜：掩膜模式下全屏掩膜隐藏，仅指针移入暗房在 3× 放大镜内局部显影
    const loupeBtn = wrapper.get('.loupe-toggle-btn')
    expect(loupeBtn.attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('.mask-overlay').classes()).not.toContain('is-active')

    await wrapper.get('.holo-stage').trigger('pointermove', { clientX: 480, clientY: 360 })
    expect(wrapper.get('.optical-loupe').classes()).toContain('is-active')

    // 关闭放大镜：掩膜直接全屏浮现
    await loupeBtn.trigger('click')
    expect(loupeBtn.attributes('aria-pressed')).toBe('false')
    expect(wrapper.get('.optical-loupe').classes()).not.toContain('is-active')
    expect(wrapper.get('.mask-overlay').classes()).toContain('is-active')

    // 切换强对比外接框
    const buttons = wrapper.findAll('.mode-btn')
    expect(buttons.length).toBe(2)
    await buttons[1]!.trigger('click')
    expect(buttons[1]!.attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('.bbox-overlay').classes()).toContain('is-active')
    expect(wrapper.text()).toContain('98.55%')

    // 切回掩膜模式（放大镜仍关闭，全屏掩膜保持浮现）
    await buttons[0]!.trigger('click')
    expect(buttons[0]!.attributes('aria-pressed')).toBe('true')
    expect(wrapper.get('.mask-overlay').classes()).toContain('is-active')

    wrapper.unmount()
  })

  it('useGsapScope 正确执行初始化回调并在组件卸载时安全回收上下文', () => {
    const spy = vi.fn()
    const Host = defineComponent({
      setup() {
        const root = ref<HTMLElement | null>(null)
        useGsapScope(root, ({ reducedMotion }) => {
          spy(reducedMotion)
        })
        return () => h('div', { ref: root }, 'scope-host')
      },
    })

    const wrapper = mount(Host)
    expect(spy).toHaveBeenCalledTimes(1)
    wrapper.unmount()
  })
})
