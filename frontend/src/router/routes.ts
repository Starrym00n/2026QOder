import type { RouteRecordRaw } from 'vue-router'

/**
 * 页面标题与路由的对应关系。
 *
 * 顺序即侧栏顺序，与设计方案 4.3 的六个界面一致：项目概览、资产列表、
 * 巡检任务、任务详情、复核工作台、报告中心，另加连接、接口状态与独立操作文档页。
 */
export const ROUTES: readonly RouteRecordRaw[] = [
  {
    path: '/',
    name: 'overview',
    component: () => import('@/views/OverviewView.vue'),
    meta: { title: '项目概览', requiresCredentials: true },
  },
  {
    path: '/assets',
    name: 'assets',
    component: () => import('@/views/AssetsView.vue'),
    meta: { title: '资产列表', requiresCredentials: true },
  },
  {
    path: '/tasks',
    name: 'tasks',
    component: () => import('@/views/TasksView.vue'),
    meta: { title: '巡检任务', requiresCredentials: true },
  },
  {
    path: '/recognition',
    name: 'recognition',
    component: () => import('@/views/RecognitionView.vue'),
    meta: { title: '病害识别', requiresCredentials: true },
  },
  {
    path: '/tasks/:taskId',
    name: 'task-detail',
    component: () => import('@/views/TaskDetailView.vue'),
    meta: { title: '任务详情', requiresCredentials: true },
  },
  {
    path: '/review/:predictionId',
    name: 'review',
    component: () => import('@/views/ReviewView.vue'),
    meta: { title: '复核工作台', requiresCredentials: true },
  },
  {
    path: '/reports',
    name: 'reports',
    component: () => import('@/views/ReportsView.vue'),
    meta: { title: '报告中心', requiresCredentials: true },
  },
  {
    path: '/models',
    name: 'models',
    component: () => import('@/views/ModelsView.vue'),
    meta: { title: '模型与训练', requiresCredentials: true },
  },
  {
    path: '/endpoints',
    name: 'endpoints',
    component: () => import('@/views/EndpointsView.vue'),
    meta: { title: '接口状态' },
  },
  {
    path: '/manual',
    name: 'manual',
    component: () => import('@/views/ManualView.vue'),
    meta: { title: '操作文档' },
  },
  {
    path: '/setup',
    name: 'setup',
    component: () => import('@/views/SetupView.vue'),
    meta: { title: '连接后端' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { title: '页面不存在' },
  },
]
