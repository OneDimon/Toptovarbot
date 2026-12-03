<template>
  <section class="publish-product">
    <h1>Публикация товара</h1>

    <form class="publish-form" @submit.prevent="submitForm">
      <label class="field">
        <span>Название товара</span>
        <input v-model.trim="form.name" type="text" maxlength="100" required />
      </label>

      <label class="field">
        <span>Описание</span>
        <textarea v-model.trim="form.description" maxlength="1000" rows="4" required />
      </label>

      <div class="categories">
        <label class="field">
          <span>Категория</span>
          <input v-model.trim="form.category" type="text" maxlength="100" required />
        </label>
        <label class="field">
          <span>Подкатегория 2</span>
          <input v-model.trim="form.category_two" type="text" maxlength="100" />
        </label>
        <label class="field">
          <span>Подкатегория 3</span>
          <input v-model.trim="form.category_three" type="text" maxlength="100" />
        </label>
      </div>

      <label class="field">
        <span>Цена (в рублях, целое число)</span>
        <input v-model="form.price" type="number" min="0" step="1" required />
      </label>

      <label class="field">
        <span>Фото (URL или идентификатор)</span>
        <input v-model.trim="form.photo" type="text" maxlength="1000" required />
      </label>

      <button type="submit" :disabled="submitting">
        {{ submitting ? "Публикуем..." : "Опубликовать товар" }}
      </button>
    </form>

    <p v-if="errorMessage" class="status-error">{{ errorMessage }}</p>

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
import { reactive, ref } from "vue";

const STATUS_LABELS = {
  saved: "сохранено",
  queued: "в очереди",
  published: "опубликовано",
  failed: "ошибка доставки",
};

const form = reactive({
  name: "",
  description: "",
  category: "",
  category_two: "",
  category_three: "",
  price: "",
  photo: "",
});

const submitting = ref(false);
const errorMessage = ref("");
const publishedProduct = ref(null);

function statusLabel(status) {
  return STATUS_LABELS[status] || status;
}

function getCookie(name) {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

async function submitForm() {
  errorMessage.value = "";
  const parsedPrice = Number(form.price);
  if (!Number.isInteger(parsedPrice) || parsedPrice < 0) {
    errorMessage.value = "Укажите цену товара в рублях целым неотрицательным числом";
    return;
  }

  submitting.value = true;
  try {
    const idempotencyKey =
      typeof crypto !== "undefined" && crypto.randomUUID
        ? crypto.randomUUID()
        : `pub-${Date.now()}-${Math.random().toString(16).slice(2)}`;

    const resp = await fetch("/api/v1/products/publish", {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": getCookie("tt_csrf"),
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify({
        name: form.name,
        description: form.description,
        category: form.category,
        category_two: form.category_two || "",
        category_three: form.category_three || "",
        price: parsedPrice,
        photo: form.photo,
      }),
    });

    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      errorMessage.value = data?.error?.message || "Не удалось опубликовать товар";
      return;
    }

    publishedProduct.value = data.product;
  } catch (err) {
    errorMessage.value = err?.message || "Ошибка сети";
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

.publish-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.categories {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 10px;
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
