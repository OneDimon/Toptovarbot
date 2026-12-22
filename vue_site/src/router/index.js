import { createRouter, createWebHistory } from 'vue-router'
import { getInitData, removeTelegramLaunchHash } from '../platform/telegram'
import { clearSession, fetchSession, signInWithTelegram } from '../shared/session'
import { getRoleSettings } from '../shared/roleSettings'

import BuyerDeliveriesView from '../features/delivery/BuyerDeliveriesView.vue'
import LoaderDeliveriesView from '../features/loader/LoaderDeliveriesView.vue'
import PublicProfileView from '../features/reviews/PublicProfileView.vue'
import LoaderConfirmLocationView from '../features/moderation/LoaderConfirmLocationView.vue'
import AdminPanelView from '../features/admin/AdminPanelView.vue'
import SellerVerificationView from '../features/verification/SellerVerificationView.vue'
import VerifierTasksView from '../features/verification/VerifierTasksView.vue'
import HomeView from '../views/HomeView.vue'
import LoginView from '../views/LoginView.vue'
import OnboardingView from '../views/OnboardingView.vue'
import ProfileView from '../views/ProfileView.vue'
import AboutView from '../views/AboutView.vue'
import NotFoundView from '../views/NotFoundView.vue'

import ReferralUser from '../views/ReferralUser.vue'
import WalletView from '../features/wallet/WalletView.vue'
import SubscriptionView from '../features/subscription/SubscriptionView.vue'
import NotificationsView from '../features/notifications/NotificationsView.vue'
import SurveyResultsView from '../features/survey/SurveyResultsView.vue'
import ProductFeedView from '../features/feed/ProductFeedView.vue'
import ChatsListView from '../features/chat/ChatsListView.vue'
import ChatRoomView from '../features/chat/ChatRoomView.vue'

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
    path: '/feed',
    name: 'ProductFeed',
    component: ProductFeedView
  },
  {
    path: '/chats',
    name: 'Chats',
    component: ChatsListView,
    meta: { requiresAuth: true }
  },
  {
    path: '/chats/:roomId',
    name: 'ChatRoom',
    component: ChatRoomView,
    meta: { requiresAuth: true }
  },
  {
    path: '/seller/profile',
    alias: '/seller',
    redirect: { name: 'Profile', query: { role: 'seller' } }
  },
  {
    path: '/surveys/results',
    name: 'SurveyResultsByHash',
    component: SurveyResultsView,
    meta: { requiresAuth: true, requiredRole: 'buyer' }
  },
  {
    path: '/referral',
    name: 'referralUser',
    component: ReferralUser,
    meta: { requiresAuth: true }
  },
  {
    path: '/wallet',
    name: 'Wallet',
    component: WalletView,
    meta: { requiresAuth: true }
  },
  {
    path: '/subscription',
    name: 'Subscription',
    component: SubscriptionView,
    meta: { requiresAuth: true }
  },
  {
    path: '/notifications',
    name: 'Notifications',
    component: NotificationsView,
    meta: { requiresAuth: true }
  },
  {
    path: '/deliveries/:orderId?',
    name: 'BuyerDeliveries',
    component: BuyerDeliveriesView,
    meta: { requiresAuth: true, requiredRole: 'buyer' }
  },
  {
    path: '/loader/deliveries',
    name: 'LoaderDeliveries',
    component: LoaderDeliveriesView,
    meta: { requiresAuth: true, requiredRole: 'loader' }
  },
  {
    path: '/users/:userId',
    name: 'PublicProfile',
    component: PublicProfileView,
    meta: { requiresAuth: true }
  },
  {
    path: '/loader/confirm-location',
    name: 'LoaderConfirmLocation',
    component: LoaderConfirmLocationView,
    meta: { requiresAuth: true, requiredRole: 'loader' }
  },
  {
    path: '/admin',
    name: 'AdminPanel',
    component: AdminPanelView,
    meta: { requiresAuth: true }
  },
  {
    path: '/seller/verification',
    name: 'SellerVerification',
    component: SellerVerificationView,
    meta: { requiresAuth: true, requiredRole: 'seller' }
  },
  {
    path: '/verify',
    name: 'VerifierTasks',
    component: VerifierTasksView,
    meta: { requiresAuth: true, requiredRole: 'loader' }
  },
  ...catalogRoutes,
  ...publicationRoutes,
  ...surveyRoutes,
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: NotFoundView
  }
]

removeTelegramLaunchHash()

const router = createRouter({
  history: createWebHistory(),
  routes
})

let initialNavigation = true

router.beforeEach(async (to) => {
  let user = null
  const initData = initialNavigation ? getInitData() : ''
  initialNavigation = false

  if (initData) {
    user = await signInWithTelegram(initData)
    if (!user && !to.meta.guestOnly) {
      return { name: 'Login', query: { redirect: to.fullPath }, replace: true }
    }
  } else {
    try {
      user = await fetchSession()
    } catch (_) {
      user = null
    }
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
    const redirect = to.query.redirect
    const destination = typeof redirect === 'string' && /^\/(?![/\\])/.test(redirect)
      ? router.resolve(redirect)
      : router.resolve('/')
    const next = destination.meta.guestOnly ? '/' : destination.fullPath
    if (user.onboarding_required && destination.name !== 'Onboarding') {
      return { name: 'Onboarding', query: { redirect: next }, replace: true }
    }
    return next
  }

  if (to.name === 'catalog-search' && typeof to.query.hash === 'string' && to.query.hash) {
    return { name: 'SurveyResultsByHash', query: { hash: to.query.hash }, replace: true }
  }

  const { requiredRole } = to.meta
  if (requiredRole) {
    try {
      const roles = await getRoleSettings()
      if (roles?.[requiredRole]?.ready) return true
    } catch (error) {
      if (error.normalized?.status === 401) {
        clearSession()
        return { name: 'Login', query: { redirect: to.fullPath }, replace: true }
      }
    }
    return {
      name: 'Profile',
      query: { role: requiredRole, required: '1', returnTo: to.fullPath },
      replace: true
    }
  }

  return true
})

export default router
