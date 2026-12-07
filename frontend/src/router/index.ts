import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: () => import('../views/BoardView.vue') },
    { path: '/agents', component: () => import('../views/AgentsView.vue') },
    { path: '/shared-info', component: () => import('../views/SharedInfoView.vue') },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

export default router
