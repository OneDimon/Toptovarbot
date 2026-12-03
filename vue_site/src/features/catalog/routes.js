import CatalogSearchView from './CatalogSearchView.vue';
import ContactsView from './ContactsView.vue';

export const catalogRoutes = [
  {
    path: '/catalog',
    name: 'catalog-search',
    component: CatalogSearchView,
    meta: { requiresAuth: true, requiredRole: 'buyer' },
  },
  {
    path: '/contact',
    name: 'catalog-contacts',
    component: ContactsView,
    meta: { requiresAuth: true, requiredRole: 'buyer' },
  },
];

export default catalogRoutes;
