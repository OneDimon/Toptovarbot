import { onMounted, ref, watch } from "vue";
import { apiClient, generateUuid, normalizeApiError } from "../../shared/api/client";

export function useSellerPriceList() {
  const query = ref("");
  const items = ref([]);
  const loading = ref(false);
  const savingId = ref(null);
  const error = ref("");
  const notice = ref("");
  const edits = ref({});
  const availabilityKeys = new Map();
  let requestNumber = 0;
  let searchTimer;

  async function load() {
    const current = ++requestNumber;
    loading.value = true;
    error.value = "";
    try {
      const { data } = await apiClient.get("/api/v1/products", { params: { q: query.value } });
      if (current !== requestNumber) return;
      items.value = data.items || [];
      edits.value = Object.fromEntries(items.value.map(item => [item.id, {
        price: String(item.price), quantity: item.quantity == null ? "" : String(item.quantity)
      }]));
    } catch (err) {
      if (current === requestNumber) error.value = normalizeApiError(err).message;
    } finally {
      if (current === requestNumber) loading.value = false;
    }
  }

  watch(query, () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(load, 250);
  });
  onMounted(load);

  async function setAvailability(item, available, republish = false) {
    if (savingId.value !== null) return;
    const edit = edits.value[item.id];
    const price = Number(edit.price);
    const quantity = edit.quantity === "" ? null : Number(edit.quantity);
    if (!Number.isInteger(price) || price < 0 || (quantity !== null && (!Number.isInteger(quantity) || quantity < 0))) {
      error.value = "Укажите цену и количество целыми неотрицательными числами.";
      return;
    }
    savingId.value = item.id;
    error.value = "";
    notice.value = "";
    const payload = { available, price, quantity, republish };
    const signature = JSON.stringify([item.id, payload]);
    if (!availabilityKeys.has(signature)) availabilityKeys.set(signature, generateUuid());
    try {
      const { data } = await apiClient.patch(`/api/v1/products/${item.id}/availability`, payload,
        { headers: { "Idempotency-Key": availabilityKeys.get(signature) } });
      availabilityKeys.delete(signature);
      items.value = items.value.map(old => old.id === item.id ? data : old);
      notice.value = available ? "Карточка активирована." : "Карточка снята с продажи.";
    } catch (err) {
      error.value = normalizeApiError(err).message;
    } finally {
      savingId.value = null;
    }
  }

  return { query, items, loading, savingId, error, notice, edits, load, setAvailability };
}
