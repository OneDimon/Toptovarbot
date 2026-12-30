import PublishProductView from "./PublishProductView.vue";
import SellerPriceListView from "./SellerPriceListView.vue";

export const publicationRoutes = [
  { path: "/seller/products", name: "seller-price-list", component: SellerPriceListView, meta: { requiresAuth: true, requiredRole: "seller" } },
  {
    path: "/publish",
    name: "publish-product",
    component: PublishProductView,
    meta: { requiresAuth: true, requiredRole: 'seller' },
  },
];

export default publicationRoutes;
