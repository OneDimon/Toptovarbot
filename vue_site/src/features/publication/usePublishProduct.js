import { computed, onBeforeUnmount, reactive, ref, watch } from "vue";
import { apiClient, generateUuid, normalizeApiError } from "../../shared/api/client";

const POLL_INTERVAL_MS = 800;
const MAX_POLL_ATTEMPTS = 15;

const STATUS_LABELS = {
  saved: "сохранено",
  queued: "в очереди",
  published: "опубликовано",
  failed: "ошибка доставки",
};

export function usePublishProduct() {
  const form = reactive({
    name: "",
    description: "",
    price: "",
    quantity: "",
  });

  const selectedCategory = ref(null);
  const categoryPickerRef = ref(null);
  const photoFieldRef = ref(null);
  const photoFile = ref(null);
  const previewUrl = ref("");
  const photoError = ref("");
  let uploadedPhotoUrl = "";

  const submitting = ref(false);
  const polling = ref(false);
  const pollTimedOut = ref(false);
  const isBusy = computed(() => submitting.value || polling.value);
  const errorMessage = ref("");
  const publishedProduct = ref(null);
  const duplicateProduct = ref(null);
  const activation = reactive({ price: "", quantity: "" });
  const activating = ref(false);

  let pollTimer = null;
  let draftIdempotencyKey = "";
  const activationKeys = new Map();
  let unmounted = false;

  function statusLabel(status) {
    return STATUS_LABELS[status] || status;
  }

  function resetIdempotencyKey() {
    draftIdempotencyKey = "";
  }

  watch(
    () => [form.name, form.description, form.price, form.quantity, selectedCategory.value],
    resetIdempotencyKey
  );

  function stopPolling() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
    polling.value = false;
  }

  function pickPhoto(file) {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
    photoFile.value = file;
    previewUrl.value = URL.createObjectURL(file);
    photoError.value = "";
    uploadedPhotoUrl = "";
    resetIdempotencyKey();
  }

  function clearPhoto() {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
    photoFile.value = null;
    previewUrl.value = "";
    photoError.value = "";
    uploadedPhotoUrl = "";
    resetIdempotencyKey();
  }

  function resetForm() {
    duplicateProduct.value = null;
    form.name = "";
    form.description = "";
    form.price = "";
    form.quantity = "";
    selectedCategory.value = null;
    categoryPickerRef.value?.reset?.();
    clearPhoto();
    photoFieldRef.value?.reset?.();
    resetIdempotencyKey();
  }

  function formatDeliveryError(raw) {
    if (!raw) return "Неизвестная ошибка доставки";
    const text = String(raw);
    if (text.includes("CHANNEL is not configured")) {
      return "Канал Telegram для публикации не настроен на сервере (CHANNEL is not configured).";
    }
    if (text.includes("BOT_TOKEN is not configured")) {
      return "Токен Telegram-бота не настроен на сервере (BOT_TOKEN is not configured).";
    }
    return text;
  }

  async function pollProductStatus(productId, attempt = 0) {
    if (unmounted) return;
    try {
      const { data } = await apiClient.get(`/api/v1/products/${productId}`);
      if (unmounted) return;
      publishedProduct.value = data;
      if (data.publication_status === "published") {
        stopPolling();
        pollTimedOut.value = false;
        resetForm();
        return;
      }
      if (data.publication_status === "failed") {
        stopPolling();
        pollTimedOut.value = false;
        return;
      }
      if (attempt + 1 >= MAX_POLL_ATTEMPTS) {
        stopPolling();
        pollTimedOut.value = true;
        return;
      }
      pollTimer = setTimeout(() => pollProductStatus(productId, attempt + 1), POLL_INTERVAL_MS);
    } catch {
      if (unmounted) return;
      if (attempt + 1 >= MAX_POLL_ATTEMPTS) {
        stopPolling();
        pollTimedOut.value = true;
        return;
      }
      pollTimer = setTimeout(() => pollProductStatus(productId, attempt + 1), POLL_INTERVAL_MS);
    }
  }

  function recheckStatus() {
    if (!publishedProduct.value?.id || polling.value) return;
    pollTimedOut.value = false;
    polling.value = true;
    pollProductStatus(publishedProduct.value.id, 0);
  }

  onBeforeUnmount(() => {
    unmounted = true;
    stopPolling();
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  });

  async function submitForm() {
    if (submitting.value || polling.value) return;
    errorMessage.value = "";
    duplicateProduct.value = null;
    photoError.value = "";
    if (!selectedCategory.value?.category_one) {
      errorMessage.value = "Выберите категорию из списка.";
      return;
    }
    const parsedPrice = Number(form.price);
    if (!Number.isInteger(parsedPrice) || parsedPrice < 0) {
      errorMessage.value = "Укажите цену товара в рублях целым неотрицательным числом";
      return;
    }
    const rawQty = String(form.quantity ?? "").trim();
    let parsedQuantity = null;
    if (rawQty !== "") {
      parsedQuantity = Number(rawQty);
      if (!Number.isInteger(parsedQuantity) || parsedQuantity < 0) {
        errorMessage.value = "Укажите количество товара целым неотрицательным числом или оставьте пустым";
        return;
      }
    }
    if (!photoFile.value && !uploadedPhotoUrl) {
      photoError.value = "Прикрепите фото товара.";
      return;
    }

    submitting.value = true;
    try {
      if (photoFile.value && !uploadedPhotoUrl) {
        const fd = new FormData();
        fd.append("file", photoFile.value);
        const { data: uploaded } = await apiClient.post("/api/v1/products/photos", fd, {
          headers: { "Content-Type": "multipart/form-data" },
        });
        uploadedPhotoUrl = uploaded.photo_url;
      }

      if (!draftIdempotencyKey) {
        draftIdempotencyKey = generateUuid();
      }

      const { data } = await apiClient.post(
        "/api/v1/products/publish",
        {
          name: form.name,
          description: form.description,
          category: selectedCategory.value.category_one,
          category_two: selectedCategory.value.category_two || "",
          category_three: selectedCategory.value.category_three || "",
          price: parsedPrice,
          quantity: parsedQuantity,
          photo: uploadedPhotoUrl,
        },
        { headers: { "Idempotency-Key": draftIdempotencyKey } }
      );
      publishedProduct.value = data.product;
      pollTimedOut.value = false;
      const status = data.product?.publication_status;
      if (status === "published") {
        resetForm();
      } else if (status === "queued" || status === "saved") {
        if (data.product?.id) {
          polling.value = true;
          pollProductStatus(data.product.id, 0);
        }
      }
    } catch (err) {
      const normalized = normalizeApiError(err);
      if (normalized.status === 409 && normalized.code === "product_duplicate" && normalized.details?.product_id) {
        duplicateProduct.value = normalized.details;
        activation.price = form.price;
        activation.quantity = form.quantity;
      } else {
        errorMessage.value = normalized.message;
      }
    } finally {
      submitting.value = false;
    }
  }

  function editNewProduct() {
    duplicateProduct.value = null;
    resetIdempotencyKey();
  }

  async function activateOldProduct() {
    if (!duplicateProduct.value || activating.value) return;
    const price = Number(activation.price);
    const quantityText = String(activation.quantity ?? "").trim();
    const quantity = quantityText === "" ? null : Number(quantityText);
    if (!Number.isInteger(price) || price < 0 || (quantity !== null && (!Number.isInteger(quantity) || quantity < 0))) {
      errorMessage.value = "Укажите цену и количество целыми неотрицательными числами.";
      return;
    }
    activating.value = true;
    errorMessage.value = "";
    const productId = duplicateProduct.value.product_id;
    const payload = { available: true, price, quantity, republish: true };
    const signature = JSON.stringify([productId, payload]);
    if (!activationKeys.has(signature)) activationKeys.set(signature, generateUuid());
    try {
      const { data } = await apiClient.patch(`/api/v1/products/${productId}/availability`, payload,
        { headers: { "Idempotency-Key": activationKeys.get(signature) } });
      activationKeys.delete(signature);
      publishedProduct.value = data;
      duplicateProduct.value = null;
      if (data.publication_status === "queued" || data.publication_status === "saved") {
        polling.value = true;
        pollProductStatus(data.id, 0);
      } else if (data.publication_status === "published") resetForm();
    } catch (err) {
      errorMessage.value = normalizeApiError(err).message;
    } finally {
      activating.value = false;
    }
  }

  return {
    form,
    selectedCategory,
    categoryPickerRef,
    photoFieldRef,
    previewUrl,
    photoError,
    submitting,
    polling,
    pollTimedOut,
    isBusy,
    errorMessage,
    publishedProduct,
    duplicateProduct,
    activation,
    activating,
    editNewProduct,
    activateOldProduct,
    statusLabel,
    formatDeliveryError,
    recheckStatus,
    pickPhoto,
    clearPhoto,
    submitForm,
  };
}
