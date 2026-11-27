import { defineStore } from 'pinia'
import { computed, shallowRef } from 'vue'

import { readOperatorToken, writeOperatorToken } from '@/api/client'
import { ApiError } from '@/api/errors'

/** 项目 ID 的会话存储键；刷新页面后恢复，不依赖内存。 */
const PROJECT_KEY = 'xunzheng.project-id'

/** 读取上次使用的项目 ID。 */
function readProjectId(): string {
  try {
    return sessionStorage.getItem(PROJECT_KEY) ?? ''
  } catch {
    return ''
  }
}

/** 写入项目 ID；空值表示清除。 */
function writeProjectId(projectId: string): void {
  try {
    if (projectId) sessionStorage.setItem(PROJECT_KEY, projectId)
    else sessionStorage.removeItem(PROJECT_KEY)
  } catch {
    throw new ApiError('STORAGE_UNAVAILABLE', '会话存储不可用，请允许本网站使用会话存储')
  }
}

/**
 * 操作员会话。
 *
 * 令牌是本地基础阶段的服务凭证，不等同于生产用户/角色体系；这里只保存
 * 用户输入的令牌与项目 ID，不缓存任何业务数据，业务状态一律回后端读取。
 */
export const useSessionStore = defineStore('session', () => {
  const token = shallowRef<string | null>(readOperatorToken())
  const projectId = shallowRef<string>(readProjectId())

  /** 是否成功保存令牌与项目；认证与项目授权仍由后端逐请求判断。 */
  const hasCredentials = computed(() => Boolean(token.value && projectId.value))

  /** 更新令牌；空字符串仅清除令牌，完整退出使用 disconnect。 */
  function setToken(value: string): void {
    const trimmed = value.trim()
    writeOperatorToken(trimmed || null)
    token.value = trimmed || null
  }

  /** 更新项目 ID。 */
  function setProjectId(value: string): void {
    const trimmed = value.trim()
    writeProjectId(trimmed)
    projectId.value = trimmed
  }

  /** 一次性写入令牌与项目，供连接页提交使用。 */
  function connect(nextToken: string, nextProjectId: string): void {
    setToken(nextToken)
    setProjectId(nextProjectId)
  }

  /** 清除全部会话状态。 */
  function disconnect(): void {
    try {
      writeOperatorToken(null)
      writeProjectId('')
    } finally {
      token.value = null
      projectId.value = ''
    }
  }

  return { token, projectId, hasCredentials, setToken, setProjectId, connect, disconnect }
})
