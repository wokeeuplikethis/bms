<script setup lang="ts">
import OkvedEditor from "./OkvedEditor.vue";
import type { Business } from "../services/api";

defineProps<{ business: Business }>();
const emit = defineEmits<{ edit: [] }>();
const topics = [
  { title: "Госзакупки и контракты", description: "44-ФЗ, 223-ФЗ, требования заказчиков, участие в закупках и изменения правил.", tag: "Закупки" },
  { title: "Пищевая безопасность", description: "Технические регламенты ЕАЭС, санитарные требования, производственный контроль.", tag: "Производство" },
  { title: "Ветеринарные требования", description: "«Меркурий», ветеринарные сопроводительные документы и прослеживаемость продукции.", tag: "Ветеринария" },
  { title: "Маркировка и оборот продукции", description: "«Честный знак», маркировка молочной продукции и требования к участникам оборота.", tag: "Маркировка" },
  { title: "Налоги и отчётность", description: "Изменения для УСН, обязанности организации, сроки и новые формы отчётности.", tag: "Налоги" },
  { title: "Региональные требования", description: "Нормы и меры поддержки, действующие в Санкт-Петербурге.", tag: "Регион" },
];
</script>

<template>
  <div class="owner-dashboard">
    <header class="owner-heading">
      <div>
        <p class="eyebrow">ВАШ БИЗНЕС</p>
        <h1>Мониторинг изменений</h1>
        <p class="muted owner-intro">Здесь будут только изменения законодательства и закупок, которые могут повлиять на вашу деятельность.</p>
      </div>
      <button class="secondary-button" @click="emit('edit')">Настройки бизнеса</button>
    </header>

    <section class="panel owner-business">
      <div class="owner-business-main">
        <div class="owner-business-label">ПРОФИЛЬ КОМПАНИИ</div>
        <h2>{{ business.display_name }}</h2>
        <div class="owner-business-meta">
          <span>{{ business.legal_form === "IP" ? "ИП" : "Юридическое лицо" }}</span>
          <span>{{ business.tax_regime === "USN" ? "УСН" : business.tax_regime || "Налоговый режим не указан" }}</span>
          <span>{{ business.municipality || "Регион не указан" }}</span>
          <span>{{ business.has_employees === null ? "Сотрудники не указаны" : business.has_employees ? "Есть сотрудники" : "Без сотрудников" }}</span>
        </div>
      </div>
      <div class="owner-business-action">
        <span class="owner-status-dot"></span>
        <span>Профиль используется для отбора изменений</span>
      </div>
      <div class="owner-okved">
        <OkvedEditor :business-id="business.id" />
      </div>
    </section>

    <section class="owner-feed">
      <div class="owner-section-heading">
        <div>
          <p class="eyebrow">ПЕРСОНАЛЬНАЯ ЛЕНТА</p>
          <h2>Что изменилось для вашего бизнеса</h2>
        </div>
        <span class="owner-count">0 подтверждённых изменений</span>
      </div>
      <div class="panel owner-empty">
        <div class="owner-empty-icon">⌕</div>
        <div>
          <h3>Подключаем профильные источники</h3>
          <p>Сейчас BMS получает общие публикации Банка России, но не выдаёт их за изменения, относящиеся к вашей компании. Нормативные акты, закупки и отраслевые требования ещё не подключены к персональной выдаче.</p>
          <p class="owner-empty-note">Как только источник и влияние изменения будут проверены, здесь появится карточка с сутью нововведения, датой вступления в силу, ссылкой на первоисточник и конкретным действием для бизнеса.</p>
        </div>
      </div>
    </section>

    <section class="owner-topics">
      <div class="owner-section-heading">
        <div>
          <p class="eyebrow">ПРИОРИТЕТЫ МОНИТОРИНГА</p>
          <h2>Какие направления отслеживаем</h2>
        </div>
      </div>
      <div class="owner-topic-grid">
        <article v-for="topic in topics" :key="topic.title" class="panel owner-topic">
          <span>{{ topic.tag }}</span>
          <h3>{{ topic.title }}</h3>
          <p>{{ topic.description }}</p>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.owner-dashboard { display:grid; gap:28px; }
.owner-heading { display:flex; align-items:flex-end; justify-content:space-between; gap:18px; }
.owner-heading h1 { margin:0; font-size:clamp(26px,4vw,36px); letter-spacing:-.04em; }
.owner-intro { max-width:650px; margin:9px 0 0; font-size:13px; line-height:1.55; }
.owner-business { padding:22px 24px; display:grid; grid-template-columns:minmax(0,1fr) auto; gap:18px 24px; }
.owner-business-label { color:var(--muted); font-size:10px; letter-spacing:.08em; font-weight:700; }
.owner-business h2 { margin:7px 0 10px; font-size:20px; letter-spacing:-.025em; }
.owner-business-meta { display:flex; flex-wrap:wrap; gap:7px; }
.owner-business-meta span { border:1px solid var(--line); border-radius:999px; padding:5px 9px; color:var(--muted); font-size:11px; }
.owner-business-action { display:flex; align-items:center; gap:8px; align-self:start; color:var(--muted); font-size:11px; }
.owner-status-dot { width:7px; height:7px; border-radius:50%; background:#35b779; }
.owner-okved { grid-column:1/-1; border-top:1px solid var(--line); padding-top:14px; }
.owner-feed,.owner-topics { display:grid; gap:14px; }
.owner-section-heading { display:flex; align-items:flex-end; justify-content:space-between; gap:12px; }
.owner-section-heading .eyebrow { margin:0 0 5px; }
.owner-section-heading h2 { margin:0; font-size:19px; letter-spacing:-.025em; }
.owner-count { color:var(--muted); font-size:11px; white-space:nowrap; }
.owner-empty { padding:24px; display:flex; align-items:flex-start; gap:16px; }
.owner-empty-icon { width:38px; height:38px; flex:0 0 auto; display:grid; place-items:center; border:1px solid var(--line); border-radius:12px; color:var(--muted); font-size:22px; }
.owner-empty h3 { margin:1px 0 7px; font-size:15px; }
.owner-empty p { max-width:780px; margin:0; color:var(--muted); font-size:12px; line-height:1.6; }
.owner-empty-note { margin-top:9px !important; }
.owner-topic-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }
.owner-topic { padding:17px; min-width:0; }
.owner-topic>span { color:var(--muted); font-size:10px; text-transform:uppercase; letter-spacing:.06em; }
.owner-topic h3 { margin:9px 0 6px; font-size:14px; }
.owner-topic p { margin:0; color:var(--muted); font-size:11px; line-height:1.55; }
@media(max-width:760px) {
  .owner-heading { align-items:flex-start; flex-direction:column; }
  .owner-heading .secondary-button { width:100%; }
  .owner-business { grid-template-columns:1fr; padding:18px; }
  .owner-business-action { grid-row:2; }
  .owner-okved { grid-column:1; }
  .owner-section-heading { align-items:flex-start; flex-direction:column; }
  .owner-topic-grid { grid-template-columns:1fr; }
  .owner-empty { padding:18px; }
}
</style>
