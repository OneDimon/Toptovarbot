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
import CategoryPicker from "../catalog/CategoryPicker.vue";
import FormField from "../../shared/ui/FormField.vue";
import PhotoUploadField from "../../shared/ui/PhotoUploadField.vue";
import { usePublishProduct } from "./usePublishProduct";

const {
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
} = usePublishProduct();
</script>

<style scoped src="./PublishProductView.css"></style>
