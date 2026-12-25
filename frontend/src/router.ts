import { createRouter, createWebHashHistory } from 'vue-router'
import WorkspaceView from './views/WorkspaceView.vue'
import NeteaseLikedView from './views/NeteaseLikedView.vue'
import HistoryView from './views/HistoryView.vue'
import TasksView from './views/TasksView.vue'
import SettingsView from './views/SettingsView.vue'

const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', name: 'workspace', component: WorkspaceView, meta: { title: '工作台' } },
    {
      path: '/netease-liked',
      name: 'netease-liked',
      component: NeteaseLikedView,
      meta: { title: '网易云喜欢' },
    },
    { path: '/history', name: 'history', component: HistoryView, meta: { title: '解析历史' } },
    { path: '/tasks', name: 'tasks', component: TasksView, meta: { title: '下载任务' } },
    { path: '/settings', name: 'settings', component: SettingsView, meta: { title: '设置' } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  const title = (to.meta.title as string) || ''
  document.title = title ? `${title} · 文案捕手` : '文案捕手 · 本地工作台'
})

export default router
