import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import { useSessionStore } from '@/stores/session'

describe('session store', () => {
  beforeEach(() => {
    sessionStorage.clear()
    setActivePinia(createPinia())
  })

  it('初始状态无凭证', () => {
    const store = useSessionStore()
    expect(store.hasCredentials).toBe(false)
  })

  it('令牌与项目都填写后才算已连接', () => {
    const store = useSessionStore()
    store.setToken('token-a')
    expect(store.hasCredentials).toBe(false)
    store.setProjectId('project-1')
    expect(store.hasCredentials).toBe(true)
  })

  it('去除首尾空白，空字符串视为未填写', () => {
    const store = useSessionStore()
    store.setToken('  token-a  ')
    expect(store.token).toBe('token-a')
    store.setToken('   ')
    expect(store.token).toBeNull()
  })

  it('写入会话存储，刷新后可以恢复', () => {
    const store = useSessionStore()
    store.connect('token-a', 'project-1')

    expect(sessionStorage.getItem('xunzheng.operator-token')).toBe('token-a')
    expect(sessionStorage.getItem('xunzheng.project-id')).toBe('project-1')

    // 新 Pinia 实例模拟页面刷新后从存储恢复。
    setActivePinia(createPinia())
    const restored = useSessionStore()
    expect(restored.token).toBe('token-a')
    expect(restored.projectId).toBe('project-1')
  })

  it('退出后清除内存与存储', () => {
    const store = useSessionStore()
    store.connect('token-a', 'project-1')
    store.disconnect()

    expect(store.hasCredentials).toBe(false)
    expect(sessionStorage.getItem('xunzheng.operator-token')).toBeNull()
    expect(sessionStorage.getItem('xunzheng.project-id')).toBeNull()
  })
})
