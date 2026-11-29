/**
 * 静态演示开关。
 *
 * 由构建时变量 `VITE_DEMO_MODE` 控制，只有显式设为 `true` 才启用；
 * 未设置或为其他值时保持本地联调行为。不要改为运行时读取，避免
 * 生产构建被查询参数意外切换。
 */
export function isDemoMode(): boolean {
  return import.meta.env.VITE_DEMO_MODE === 'true'
}
