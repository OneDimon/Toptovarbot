import PublishProductView from "./PublishProductView.vue";

export const publicationRoutes = [
  {
    path: "/publish",
    name: "publish-product",
    component: PublishProductView,
    meta: { requiresAuth: true, requiredRole: 'seller' },
  },
];

export default publicationRoutes;
