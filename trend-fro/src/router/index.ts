import { createRouter, createWebHistory, createWebHashHistory, RouteRecordRaw } from 'vue-router'
import Dashboard from '@/views/Dashboard.vue'
import HotList from '@/views/HotList.vue'
import Trends from '@/views/Trends.vue'
import Platforms from '@/views/Platforms.vue'
import AIAnalysis from '@/views/AIAnalysis.vue'
import AlertDashboard from '@/views/AlertDashboard.vue'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'Dashboard',
    component: Dashboard,
    meta: { title: '仪表盘' }
  },
  {
    path: '/hotlist',
    name: 'HotList',
    component: HotList,
    meta: { title: '热点榜单' }
  },
  {
    path: '/trends',
    name: 'Trends',
    component: Trends,
    meta: { title: '趋势分析' }
  },
  {
    path: '/platforms',
    name: 'Platforms',
    component: Platforms,
    meta: { title: '平台对比' }
  },
  {
    path: '/ai',
    name: 'AIAnalysis',
    component: AIAnalysis,
    meta: { title: 'AI 洞察' }
  },
  {
    path: '/alerts',
    name: 'AlertDashboard',
    component: AlertDashboard,
    meta: { title: '热点预警' }
  }
]

/**
 * 历史模式选择
 *
 * 单文件版（file:// 直接打开）必须用 hash 模式：
 * createWebHistory 会以文件路径为 base，file:// 下无法正确解析路由，
 * 结果是导航栏渲染出来了但 router-view 全空 —— 表现为白屏。
 */
const isFileProtocol = window.location.protocol === 'file:'

const router = createRouter({
  history: isFileProtocol ? createWebHashHistory() : createWebHistory(),
  routes
})

router.beforeEach((to, _from, next) => {
  document.title = to.meta.title ? `${to.meta.title} - 黔舆监控` : '黔舆监控 - 实时热点趋势分析'
  next()
})

export default router
