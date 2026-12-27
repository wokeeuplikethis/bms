<script setup lang="ts">
import { onMounted, ref } from "vue";
import OkvedEditor from "./OkvedEditor.vue";
import { api, type Business, type BusinessFeedItem } from "../services/api";

const props = defineProps<{ business: Business }>();
const feedItems = ref<BusinessFeedItem[]>([]);
const feedLoading = ref(true);
const feedError = ref("");
async function loadFeed() {
  feedLoading.value = true;
  feedError.value = "";
  try {
    feedItems.value = await api.businessFeed(props.business.id);
  } catch (error) {
    feedError.value = error instanceof Error ? error.message : "Не удалось загрузить персональную ленту";
  } finally {
    feedLoading.value = false;
  }
}
function formatDate(value: string) {
  return new Date(value).toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" });
}
function documentStatus(item: BusinessFeedItem) {
  return item.legal_status === "informational" ? "Официальная информация ведомства" : "Статус документа требует проверки";
}
onMounted(loadFeed);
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
        <span>Профиль сохранён</span>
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
          <p class="owner-coverage-note">Покрытие пока частичное: подключены отраслевые публикации ВетИС. Официальные НПА, закупочное законодательство, маркировка и налоговые источники ещё подключаются.</p>
        </div>
        <span class="owner-count">{{ feedItems.length ? `${feedItems.length} подходящих публикаций` : "Персональная выдача" }}</span>
      </div>
      <div v-if="feedLoading" class="panel owner-empty">Подбираем публикации под профиль бизнеса…</div>
      <div v-else-if="feedError" class="panel owner-empty owner-feed-error">{{ feedError }}</div>
      <div v-else-if="!feedItems.length" class="panel owner-empty">
        <div class="owner-empty-icon">⌕</div>
        <div>
          <h3>Пока нет подходящих публикаций</h3>
          <p>Общие новости ведомств не попадают в эту ленту. Здесь отображаются только материалы, которые совпадают с вашим ОКВЭД, налоговым режимом или регионом. Отраслевые источники и нормативные акты продолжают подключаться.</p>
          <p class="owner-empty-note">Для каждой публикации BMS покажет, почему она относится к бизнесу, что именно изменилось и ссылку на официальный первоисточник.</p>
        </div>
      </div>
      <div v-else class="owner-document-list">
        <article v-for="item in feedItems" :key="item.id" class="panel owner-document">
          <div class="owner-document-meta">
            <span class="owner-document-category">{{ item.category }}</span>
            <span>{{ item.source_name }} · {{ formatDate(item.published_at || item.first_seen_at) }}</span>
          </div>
          <h3><a :href="item.document_url" target="_blank" rel="noopener noreferrer">{{ item.title }}</a></h3>
          <p v-if="item.summary" class="owner-document-summary">{{ item.summary }}</p>
          <div class="owner-relevance"><strong>Почему это важно:</strong> {{ item.relevance_reason }}</div>
          <div class="owner-document-footer">
            <span>{{ documentStatus(item) }}</span>
            <a :href="item.document_url" target="_blank" rel="noopener noreferrer">Открыть первоисточник ↗</a>
          </div>
        </article>
      </div>
    </section>

    <section class="owner-topics">
      <div class="owner-section-heading">
        <div>
          <p class="eyebrow">ПРИОРИТЕТЫ МОНИТОРИНГА</p>
          <h2>Приоритетные направления для вашего бизнеса</h2>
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
.owner-coverage-note { margin:7px 0 0; max-width:760px; color:var(--muted); font-size:11px; line-height:1.5; }
.owner-count { color:var(--muted); font-size:11px; white-space:nowrap; }
.owner-empty { padding:24px; display:flex; align-items:flex-start; gap:16px; }
.owner-empty-icon { width:38px; height:38px; flex:0 0 auto; display:grid; place-items:center; border:1px solid var(--line); border-radius:12px; color:var(--muted); font-size:22px; }
.owner-empty h3 { margin:1px 0 7px; font-size:15px; }
.owner-empty p { max-width:780px; margin:0; color:var(--muted); font-size:12px; line-height:1.6; }
.owner-empty-note { margin-top:9px !important; }
.owner-document-list { display:grid; gap:12px; }
.owner-document { padding:18px 20px; }
.owner-document-meta { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; color:var(--muted); font-size:11px; }
.owner-document-category { color:var(--text); font-weight:650; }
.owner-document h3 { margin:10px 0 7px; font-size:15px; line-height:1.45; }
.owner-document h3 a,.owner-document-footer a { color:inherit; text-decoration:none; }
.owner-document-summary { margin:0; color:var(--muted); font-size:12px; line-height:1.6; white-space:pre-line; }
.owner-relevance { margin-top:12px; padding:10px 12px; border-left:2px solid var(--line); color:var(--muted); font-size:11px; line-height:1.5; }
.owner-relevance strong { color:var(--text); }
.owner-document-footer { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; margin-top:12px; color:var(--muted); font-size:10px; }
.owner-feed-error { color:#e88a8a; }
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
