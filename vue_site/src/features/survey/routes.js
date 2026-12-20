import SurveyCreateView from './SurveyCreateView.vue'
import BuyerSurveysView from './BuyerSurveysView.vue'
import SellerRequestsView from './SellerRequestsView.vue'
import SurveyResultsView from './SurveyResultsView.vue'

export const surveyRoutes = [
  {
    path: '/surveys/new',
    name: 'SurveyCreate',
    component: SurveyCreateView,
    meta: { requiresAuth: true, requiredRole: 'buyer' }
  },
  {
    path: '/surveys/history',
    name: 'BuyerSurveys',
    component: BuyerSurveysView,
    meta: { requiresAuth: true, requiredRole: 'buyer' }
  },
  {
    path: '/seller/requests',
    name: 'SellerRequests',
    component: SellerRequestsView,
    meta: { requiresAuth: true, requiredRole: 'seller' }
  },
  {
    path: '/surveys/:id/results',
    name: 'SurveyResults',
    component: SurveyResultsView,
    meta: { requiresAuth: true, requiredRole: 'buyer' }
  }
]

export default surveyRoutes
