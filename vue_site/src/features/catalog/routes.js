import CatalogSearchView from './CatalogSearchView.vue';
import ContactsView from './ContactsView.vue';

export const catalogRoutes = [
  {
    path: '/catalog',
    name: 'catalog-search',
    component: CatalogSearchView,
  },
  {
    path: '/contact',
    name: 'catalog-contacts',
    component: ContactsView,
  },
];

export default catalogRoutes;
