import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WetlandDetailView from '@/views/WetlandDetailView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import WorkPermitView from '@/views/WorkPermitView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/wetland/:wetlandId/detail', name: 'wetland-detail', component: WetlandDetailView, props: true },
    { path: '/eco_restore/permits', name: 'work-permits', component: WorkPermitView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
