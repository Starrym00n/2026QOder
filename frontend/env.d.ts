/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<Record<string, unknown>, Record<string, unknown>, unknown>
  export default component
}

interface ImportMetaEnv {
  /** 后端地址；留空时走同源（开发期由 Vite 代理转发到 127.0.0.1:8000）。 */
  readonly VITE_API_BASE_URL?: string
  /** 开发期代理目标，仅在 vite.config.ts 与 vitest 中读取。 */
  readonly VITE_DEV_PROXY_TARGET?: string
  /** 构建时静态演示开关；只有 `true` 启用，默认关闭。 */
  readonly VITE_DEMO_MODE?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
