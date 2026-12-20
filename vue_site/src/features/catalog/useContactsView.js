import { onMounted, ref } from 'vue';
import { useRoute } from 'vue-router';
import { apiClient, normalizeApiError } from '../../shared/api/client';

export function useContactsView() {
  const route = useRoute();
  const category = ref('');
  const sellers = ref([]);
  const loading = ref(false);
  const error = ref('');

  onMounted(async () => {
    const link = String(route.query.link || '').trim();
    if (!link) {
      return;
    }
    loading.value = true;
    error.value = '';
    try {
      const { data } = await apiClient.get('/api/v1/catalog/contacts', { params: { link } });
      category.value = data.category || '';
      sellers.value = data.sellers || [];
    } catch (err) {
      error.value = normalizeApiError(err).message || 'Не удалось загрузить контакты';
    } finally {
      loading.value = false;
    }
  });

  return {
    category,
    sellers,
    loading,
    error,
  };
}
