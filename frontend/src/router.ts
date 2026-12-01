import { createRouter, createWebHashHistory } from 'vue-router'
import AdminView from './views/AdminView.vue'
import OverviewView from './views/OverviewView.vue'
import AnalysisView from './views/AnalysisView.vue'
import PredictView from './views/PredictView.vue'
import ReportsView from './views/ReportsView.vue'

export const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/', redirect: '/overview' },
    {
      path: '/overview',
      name: 'overview',
      component: OverviewView,
      meta: { labelKey: 'nav.overview', icon: 'layout' }
    },
    {
      path: '/analysis',
      name: 'analysis',
      component: AnalysisView,
      meta: { labelKey: 'nav.analysis', icon: 'chart' }
    },
    {
      path: '/predict',
      name: 'predict',
      component: PredictView,
      meta: { labelKey: 'nav.predict', icon: 'sparkles' }
    },
    {
      path: '/reports',
      name: 'reports',
      component: ReportsView,
      meta: { labelKey: 'nav.reports', icon: 'file' }
    },
    {
      path: '/admin',
      name: 'admin',
      component: AdminView,
      meta: { labelKey: 'nav.admin', icon: 'shield', admin: true }
    },
    { path: '/:pathMatch(.*)*', redirect: '/overview' }
  ]
})
