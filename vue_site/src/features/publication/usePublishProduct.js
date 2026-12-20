import { onBeforeUnmount, reactive, ref } from "vue";
import { apiClient, generateUuid, normalizeApiError } from "../../shared/api/client";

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
  });

  const selectedCategory = ref(null);
  const photoFieldRef = ref(null);
  const photoFile = ref(null);
  const previewUrl = ref("");
  const photoError = ref("");
  let uploadedPhotoUrl = "";

  const submitting = ref(false);
  const errorMessage = ref("");
  const publishedProduct = ref(null);

  function statusLabel(status) {
    return STATUS_LABELS[status] || status;
  }

  function pickPhoto(file) {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
    photoFile.value = file;
    previewUrl.value = URL.createObjectURL(file);
    photoError.value = "";
    uploadedPhotoUrl = "";
  }

  function clearPhoto() {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
    photoFile.value = null;
    previewUrl.value = "";
    photoError.value = "";
    uploadedPhotoUrl = "";
  }

  onBeforeUnmount(() => {
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value);
  });

  async function submitForm() {
    errorMessage.value = "";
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

      const { data } = await apiClient.post(
        "/api/v1/products/publish",
        {
          name: form.name,
          description: form.description,
          category: selectedCategory.value.category_one,
          category_two: selectedCategory.value.category_two || "",
          category_three: selectedCategory.value.category_three || "",
          price: parsedPrice,
          photo: uploadedPhotoUrl,
        },
        { headers: { "Idempotency-Key": generateUuid() } }
      );
      publishedProduct.value = data.product;
    } catch (err) {
      errorMessage.value = normalizeApiError(err).message;
    } finally {
      submitting.value = false;
    }
  }

  return {
    form,
    selectedCategory,
    photoFieldRef,
    previewUrl,
    photoError,
    submitting,
    errorMessage,
    publishedProduct,
    statusLabel,
    pickPhoto,
    clearPhoto,
    submitForm,
  };
}
