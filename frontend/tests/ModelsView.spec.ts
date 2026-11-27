import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ModelsView from '@/views/ModelsView.vue'
import { fetchTrainingRecipes, validateTrainingPlan } from '@/api/endpoints'
import { useSessionStore } from '@/stores/session'

vi.mock('@/api/endpoints', () => ({
  fetchTrainingRecipes: vi.fn(), validateTrainingPlan: vi.fn(),
}))

describe('训练计划生命周期', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
    useSessionStore().connect('audit-token', 'project-1')
    vi.mocked(fetchTrainingRecipes).mockResolvedValue([{ recipe_id: 'r', model_id: 'm', model_version: 'v1' }])
  })
  afterEach(() => vi.clearAllMocks())

  it('默认学习率可提交，编辑参数后旧计划消失', async () => {
    vi.mocked(validateTrainingPlan).mockResolvedValue({
      schema_version: '1.0', run_id: 'audit-run', project_id: 'project-1', model_id: 'm', model_version: 'v1',
      request: { schema_version: '1.0', recipe_id: 'r', dataset_id: 'd', device: 'cpu', epochs: 1,
        batch_size: 1, learning_rate: 0.001, seed: 42 },
    })
    const wrapper = mount(ModelsView)
    await flushPromises()
    await wrapper.get('input[type=text]').setValue('d')
    expect(wrapper.get('input[step]').attributes('step')).toBe('any')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.text()).toContain('audit-run')
    await wrapper.get('input[type=number]').setValue(2)
    expect(wrapper.text()).not.toContain('audit-run')
    wrapper.unmount()
  })

  it('重复提交被拦截，卸载会取消正在执行的校验', async () => {
    vi.mocked(validateTrainingPlan).mockImplementation(() => new Promise(() => {}))
    const wrapper = mount(ModelsView)
    await flushPromises()
    await wrapper.get('input[type=text]').setValue('d')
    await wrapper.get('form').trigger('submit')
    await wrapper.get('form').trigger('submit')
    expect(validateTrainingPlan).toHaveBeenCalledTimes(1)
    const signal = vi.mocked(validateTrainingPlan).mock.calls[0][2]
    expect(signal?.aborted).toBe(false)
    wrapper.unmount()
    expect(signal?.aborted).toBe(true)
  })
})
