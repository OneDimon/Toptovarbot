<template>
  <section class="publish-product">
    <h1>Публикация товара</h1>
    <p class="required-legend">
      Поля со звёздочкой <span class="required-mark" aria-hidden="true">*</span> обязательны для заполнения.
    </p>

    <form class="publish-form" @submit.prevent="submitForm">
      <FormField label="Название товара" required>
        <input v-model.trim="form.name" type="text" maxlength="100" required :disabled="submitting" />
      </FormField>

      <FormField label="Описание" required>
        <textarea v-model.trim="form.description" maxlength="1000" rows="4" required :disabled="submitting" />
      </FormField>

      <CategoryPicker id="publish-category" :disabled="submitting" @select="selectedCategory = $event" />

      <FormField label="Цена (в рублях, целое число)" required>
        <input v-model="form.price" type="number" min="0" step="1" required :disabled="submitting" />
      </FormField>

      <PhotoUploadField
        ref="photoFieldRef"
        label="Фото товара"
        required
        :disabled="submitting"
        :preview-url="previewUrl"
        :error="photoError"
        @select="pickPhoto"
        @clear="clearPhoto"
        @error="photoError = $event"
      />

      <button type="submit" :disabled="submitting">
        {{ submitting ? "Публикуем..." : "Опубликовать товар" }}
      </button>
    </form>

    <p v-if="errorMessage" class="status-error" role="alert">{{ errorMessage }}</p>

    <div v-if="publishedProduct" class="status-card">
      <h2>Статус публикации: {{ statusLabel(publishedProduct.publication_status) }}</h2>
      <p>Товар #{{ publishedProduct.id }}: {{ publishedProduct.name }}</p>
      <p v-if="publishedProduct.delivery_error" class="status-error">
        Ошибка доставки: {{ publishedProduct.delivery_error }}
      </p>
    </div>
  </section>
</template>

<script setup>
import { onBeforeUnmount, reactive, ref } from "vue";
import CategoryPicker from "../catalog/CategoryPicker.vue";
import { apiClient, generateUuid, normalizeApiError } from "../../shared/api/client";
import FormField from "../../shared/ui/FormField.vue";
import PhotoUploadField from "../../shared/ui/PhotoUploadField.vue";

const STATUS_LABELS = {
  saved: "сохранено",
  queued: "в очереди",
  published: "опубликовано",
  failed: "ошибка доставки",
};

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
</script>

<style scoped>
.publish-product {
  max-width: 640px;
  margin: 0 auto;
  padding: 24px 16px;
}

.required-legend {
  margin: 0 0 12px;
  font-size: 13px;
  color: #475569;
}

.required-mark {
  color: #dc2626;
  font-weight: 700;
}

.publish-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.status-error {
  color: #b91c1c;
  margin-top: 12px;
}

.status-card {
  margin-top: 16px;
  padding: 12px 16px;
  border: 1px solid #d1d5db;
  border-radius: 8px;
}
</style>
