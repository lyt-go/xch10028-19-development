import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import StratumPositioning from '@/views/StratumPositioning.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/stratum-positioning', name: 'stratum-positioning', component: StratumPositioning },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
