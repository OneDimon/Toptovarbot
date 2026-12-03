import { createRouter, createWebHistory } from 'vue-router'
import { fetchSession } from '../shared/session'

import HomeView from '../views/HomeView.vue'
import LoginView from '../views/LoginView.vue'
import OnboardingView from '../views/OnboardingView.vue'
import ProfileView from '../views/ProfileView.vue'
import AboutView from '../views/AboutView.vue'
import NotFoundView from '../views/NotFoundView.vue'

import MyCatalog from '../views/MyCatalog.vue'
import ContactsSeller from '../views/ContactsSeller.vue'
import ReferralUser from '../views/ReferralUser.vue'

import sellerRoutes from '../features/seller/routes'
import catalogRoutes from '../features/catalog/routes'
import publicationRoutes from '../features/publication/routes'
import surveyRoutes from '../features/survey/routes'

const routes = [
  {
    path: '/',
    name: 'Home',
    component: HomeView,
    meta: { requiresAuth: true }
  },
  {
    path: '/login',
    name: 'Login',
    component: LoginView,
    meta: { guestOnly: true, hideNav: true }
  },
  {
    path: '/onboarding',
    name: 'Onboarding',
    component: OnboardingView,
    meta: { requiresAuth: true, hideNav: true }
  },
  {
    path: '/profile',
    name: 'Profile',
    component: ProfileView,
    meta: { requiresAuth: true }
  },
  {
    path: '/about',
    name: 'About',
    component: AboutView
  },
  {
    path: '/catalog',
    name: 'MyCatalog',
    component: MyCatalog
  },
  {
    path: '/contact',
    name: 'ContactsSeller',
    component: ContactsSeller
  },
  {
    path: '/referral',
    name: 'referralUser',
    component: ReferralUser
  },
  ...sellerRoutes,
  ...catalogRoutes,
  ...publicationRoutes,
  ...surveyRoutes,
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: NotFoundView
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  let user = null
  try {
    user = await fetchSession()
  } catch (_) {
    user = null
  }

  if (to.meta && to.meta.requiresAuth && !user) {
    return {
      path: '/login',
      query: { redirect: to.fullPath }
    }
  }

  if (user && user.onboarding_required && to.path !== '/onboarding' && to.meta && to.meta.requiresAuth) {
    return {
      path: '/onboarding',
      query: { redirect: to.fullPath }
    }
  }

  if (to.meta && to.meta.guestOnly && user) {
    if (user.onboarding_required) {
      return { path: '/onboarding' }
    }
    return { path: '/' }
  }

  return true
})

export default router
