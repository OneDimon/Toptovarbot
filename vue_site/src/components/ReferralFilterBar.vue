<template>
  <form class="tt-filter-bar" aria-label="Фильтры рефералов" @submit.prevent="emit('apply')">
    <label class="tt-filter-field tt-filter-field--search">
      <span>Поиск</span>
      <input
        type="search"
        :value="q"
        placeholder="Поиск по имени или ID..."
        aria-label="Поиск"
        @input="emit('update:q', $event.target.value)"
      />
    </label>

    <label class="tt-filter-field">
      <span>Статус</span>
      <select :value="status" aria-label="Статус" @change="emit('update:status', $event.target.value)">
        <option value="">Все статусы</option>
        <option value="STAR_1">1★</option>
        <option value="STAR_2">2★</option>
        <option value="STAR_3">3★</option>
        <option value="DIRECTOR">Директор</option>
        <option value="SILVER_DIRECTOR">Серебряный директор</option>
        <option value="GOLD_DIRECTOR">Золотой директор</option>
        <option value="EMERALD_DIRECTOR">Изумрудный директор</option>
        <option value="DIAMOND_DIRECTOR">Бриллиантовый директор</option>
        <option value="DIAMOND_PLUS">Бриллиантовый+</option>
        <option value="BRONZE_MASTER">Бронзовый мастер</option>
        <option value="SILVER_MASTER">Серебряный мастер</option>
        <option value="GOLD_MASTER">Золотой мастер</option>
        <option value="PLATINUM_MASTER">Платиновый мастер</option>
        <option value="STAR_MASTER">Звёздный мастер</option>
      </select>
    </label>

    <label class="tt-filter-field">
      <span>Активность</span>
      <select :value="active" aria-label="Активность" @change="emit('update:active', $event.target.value)">
        <option value="">Все</option>
        <option value="active">Активные</option>
        <option value="inactive">Неактивные</option>
      </select>
    </label>

    <label class="tt-filter-field">
      <span>Сортировка</span>
      <select :value="sort" aria-label="Сортировка" @change="emit('update:sort', $event.target.value)">
        <option value="points_desc">По ЛО</option>
        <option value="nso_desc">По НСО</option>
        <option value="balance_desc">По балансу</option>
        <option value="status_desc">По рангу</option>
        <option value="name_asc">По имени</option>
      </select>
    </label>

    <label class="tt-filter-field">
      <span>Список прямых</span>
      <select
        :value="directLimit"
        aria-label="Список прямых"
        @change="emit('update:directLimit', Number($event.target.value))"
      >
        <option :value="20">20</option>
        <option :value="50">50</option>
        <option :value="100">100</option>
        <option :value="200">200</option>
      </select>
    </label>

    <label class="tt-filter-field">
      <span>Узлов на уровень</span>
      <select
        :value="childrenLimit"
        aria-label="Узлов на уровень"
        @change="emit('update:childrenLimit', Number($event.target.value))"
      >
        <option :value="5">5</option>
        <option :value="10">10</option>
        <option :value="20">20</option>
        <option :value="50">50</option>
      </select>
    </label>

    <div class="tt-filter-bar__actions">
      <button type="submit" :disabled="disabled">Применить</button>
      <button type="button" :disabled="disabled" @click="emit('reset')">Сбросить</button>
    </div>
  </form>
</template>

<script setup>
/* eslint-env vue/setup-compiler-macros */
defineProps({
  q: { type: String, default: '' },
  status: { type: String, default: '' },
  active: { type: String, default: '' },
  sort: { type: String, default: 'points_desc' },
  directLimit: { type: Number, default: 50 },
  childrenLimit: { type: Number, default: 10 },
  disabled: { type: Boolean, default: false }
})

const emit = defineEmits([
  'update:q',
  'update:status',
  'update:active',
  'update:sort',
  'update:directLimit',
  'update:childrenLimit',
  'apply',
  'reset'
])
</script>

<style scoped src="./ReferralFilterBar.css"></style>
