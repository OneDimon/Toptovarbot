<template>
  <section class="publish-product">
    <h1>Публикация товара</h1>
    <p class="required-legend">
      Поля со звёздочкой <span class="required-mark" aria-hidden="true">*</span> обязательны для заполнения.
    </p>

    <form class="publish-form" @submit.prevent="submitForm">
      <FormField label="Название товара" required>
        <input v-model.trim="form.name" type="text" maxlength="100" required :disabled="isBusy" />
      </FormField>

      <FormField label="Описание" required>
        <textarea v-model.trim="form.description" maxlength="1000" rows="4" required :disabled="isBusy" />
      </FormField>

      <CategoryPicker
        id="publish-category"
        ref="categoryPickerRef"
        :disabled="isBusy"
        @select="selectedCategory = $event"
      />

      <FormField label="Цена (в рублях, целое число)" required>
        <input v-model="form.price" type="number" min="0" step="1" required :disabled="isBusy" />
      </FormField>

      <FormField label="Количество (шт., по желанию)" optional-hint="необязательно">
        <input v-model.trim="form.quantity" inputmode="numeric" pattern="[0-9]*" maxlength="9" placeholder="Например: 50" :disabled="isBusy" />
      </FormField>

      <PhotoUploadField
        ref="photoFieldRef"
        label="Фото товара"
        required
        :disabled="isBusy"
        :preview-url="previewUrl"
        :error="photoError"
        @select="pickPhoto"
        @clear="clearPhoto"
        @error="photoError = $event"
      />

      <button type="submit" :disabled="isBusy">
        {{ submitting ? "Публикуем..." : polling ? "Проверяем публикацию..." : "Опубликовать товар" }}
      </button>
    </form>

    <p v-if="errorMessage" class="status-error" role="alert">{{ errorMessage }}</p>

    <section v-if="duplicateProduct" class="duplicate-card" aria-label="Найден похожий товар">
      <h2>Товар уже есть в вашем прайс-листе</h2>
      <p>{{ duplicateProduct.name }} (#{{ duplicateProduct.product_id }})</p>
      <button type="button" @click="editNewProduct">Это новый товар</button>
      <form @submit.prevent="activateOldProduct">
        <FormField label="Цена старой карточки">
          <input v-model="activation.price" type="number" min="0" step="1" required :disabled="activating" />
        </FormField>
        <FormField label="Количество старой карточки">
          <input v-model="activation.quantity" type="number" min="0" step="1" :disabled="activating" />
        </FormField>
        <button type="submit" :disabled="activating">Активировать старую карточку</button>
      </form>
    </section>

    <div
      v-if="publishedProduct"
      class="status-card"
      :class="`status-card--${publishedProduct.publication_status === 'published' ? 'published' : publishedProduct.publication_status === 'failed' ? 'failed' : 'queued'}`"
      :role="publishedProduct.publication_status === 'failed' ? 'alert' : 'status'"
    >
      <template v-if="publishedProduct.publication_status === 'published'">
        <h2>Товар опубликован</h2>
        <p>Товар #{{ publishedProduct.id }}: {{ publishedProduct.name }}</p>
        <router-link class="status-card__link" to="/feed">Открыть ленту товаров</router-link>
      </template>

      <template v-else-if="publishedProduct.publication_status === 'failed'">
        <h2>Товар не опубликован</h2>
        <p>Товар #{{ publishedProduct.id }}: {{ publishedProduct.name }}</p>
        <p class="status-error">Причина: {{ formatDeliveryError(publishedProduct.delivery_error) }}</p>
      </template>

      <template v-else>
        <h2>{{ pollTimedOut ? "Товар в очереди на публикацию" : "Проверяем публикацию…" }}</h2>
        <p>Товар #{{ publishedProduct.id }}: {{ publishedProduct.name }}</p>
        <button
          v-if="pollTimedOut"
          type="button"
          class="status-card__retry"
          @click="recheckStatus"
        >
          Проверить статус
        </button>
      </template>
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
  formatDeliveryError,
  recheckStatus,
  pickPhoto,
  clearPhoto,
  submitForm,
} = usePublishProduct();
</script>

<style scoped src="./PublishProductView.css"></style>
