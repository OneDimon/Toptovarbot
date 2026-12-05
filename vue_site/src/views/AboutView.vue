<template>
  <section class="tt-card">
    <h1 class="tt-title">О сервисе Toptovar</h1>
    <p class="tt-text">
      Платформа для взаимодействия покупателей, продавцов и грузчиков.
    </p>

    <div class="tt-links">
      <a
        href="https://t.me/BotTovarks_bot"
        target="_blank"
        rel="noopener noreferrer"
        class="tt-link-item"
      >
        <span class="tt-link-item__title">Telegram-бот и поддержка</span>
        <span class="tt-link-item__desc">@BotTovarks_bot</span>
      </a>
      <a
        href="https://t.me/toptovar_channel"
        target="_blank"
        rel="noopener noreferrer"
        class="tt-link-item"
      >
        <span class="tt-link-item__title">Официальный канал</span>
        <span class="tt-link-item__desc">Новости и обновления сервиса</span>
      </a>
      <a
        href="https://t.me/toptovar_chat"
        target="_blank"
        rel="noopener noreferrer"
        class="tt-link-item"
      >
        <span class="tt-link-item__title">Чат сообщества</span>
        <span class="tt-link-item__desc">Обсуждения и вопросы участников</span>
      </a>
    </div>
  </section>
</template>

<script>
export default {
  name: 'AboutView'
}
</script>

<style scoped>
.tt-card {
  max-width: 560px;
  margin: 0 auto;
  padding: 20px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
}

.tt-title {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 700;
}

.tt-text {
  margin: 0 0 20px;
  font-size: 14px;
  color: #475569;
}

.tt-links {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.tt-link-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  text-decoration: none;
  color: inherit;
}

.tt-link-item:hover {
  border-color: #93c5fd;
  background: #f8fafc;
}

.tt-link-item__title {
  font-size: 15px;
  font-weight: 600;
  color: #0f172a;
}

.tt-link-item__desc {
  font-size: 13px;
  color: #64748b;
}
</style>
