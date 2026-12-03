import SurveyCreateView from './SurveyCreateView.vue'
import SellerRequestsView from './SellerRequestsView.vue'
import SurveyResultsView from './SurveyResultsView.vue'

export const surveyRoutes = [
  {
    path: '/surveys/new',
    name: 'SurveyCreate',
    component: SurveyCreateView,
    meta: { requiresAuth: true }
  },
  {
    path: '/seller/requests',
    name: 'SellerRequests',
    component: SellerRequestsView,
    meta: { requiresAuth: true }
  },
  {
    path: '/surveys/:id/results',
    name: 'SurveyResults',
    component: SurveyResultsView,
    meta: { requiresAuth: true }
  }
]

export default surveyRoutes
