<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type LawSource, type LegalDocument } from "../services/api";

const sources = ref<LawSource[]>([]);
const documents = ref<LegalDocument[]>([]);
const loading = ref(true);
const syncing = ref(false);
const error = ref("");
const syncMessage = ref("");

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [sourceRows, documentRows] = await Promise.all([api.legislationSources(), api.legalDocuments()]);
    sources.value = sourceRows;
    documents.value = documentRows;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить мониторинг";
  } finally {
    loading.value = false;
  }
}

async function syncNow() {
  syncing.value = true;
  error.value = "";
  syncMessage.value = "";
  try {
    const result = await api.syncLegislation();
    const rows = result.results;
    const created = rows.reduce((sum, item) => sum + (item.items_created ?? 0), 0);
    const failed = rows.filter((item) => item.status !== "success").length;
    syncMessage.value = failed
      ? `Проверка завершена. Новых публикаций: ${created}. Источников с ошибками: ${failed}.`
      : `Проверка завершена. Новых публикаций: ${created}.`;
    await load();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка синхронизации";
  } finally {
    syncing.value = false;
  }
}

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" }) : "Дата не указана";
}

onMounted(load);
</script>

<template>
  <section class="legislation-panel">
    <div class="section-heading legislation-heading">
      <div>
        <p class="eyebrow">ПРАВОВОЙ МОНИТОРИНГ</p>
        <h2>Источники и публикации</h2>
      </div>
      <button class="primary-button compact" :disabled="syncing" @click="syncNow">
        {{ syncing ? "Проверяем…" : "Проверить источники" }}
      </button>
    </div>

    <p class="muted legislation-note">Публикации ведомств и нормативные акты учитываются раздельно. Новость не считается обязательным требованием.</p>
    <p v-if="syncMessage" class="success">{{ syncMessage }}</p>
    <p v-if="error" class="error">{{ error }}</p>

    <div v-if="loading" class="panel muted loading-state">Загрузка источников…</div>
    <div v-else class="source-grid">
      <article v-for="source in sources" :key="source.id" class="panel source-card">
        <div class="source-top">
          <span class="source-dot" :class="{ enabled: source.is_enabled }"></span>
          <span class="source-kind">{{ source.content_class === "official_news" ? "ОФИЦИАЛЬНЫЕ НОВОСТИ" : "НОРМАТИВНЫЕ АКТЫ" }}</span>
          <span class="source-state">{{ source.is_enabled ? "Подключён" : "Ожидает интеграции" }}</span>
        </div>
        <h3>{{ source.name }}</h3>
        <p class="muted">{{ source.owner }}</p>
        <div class="source-meta">
          <span>Последняя проверка: {{ formatDate(source.last_checked_at) }}</span>
          <span v-if="source.last_error" class="error">{{ source.last_error }}</span>
        </div>
        <a :href="source.website_url" target="_blank" rel="noopener noreferrer">Открыть первоисточник ↗</a>
      </article>
    </div>

    <div class="section-heading documents-heading">
      <h2>Последние публикации</h2>
      <span class="count">{{ documents.length }}</span>
    </div>
    <div v-if="!loading && !documents.length" class="panel empty-documents">
      <strong>Публикаций пока нет</strong>
      <p class="muted">Нажмите «Проверить источники», чтобы получить первые записи.</p>
    </div>
    <div v-else class="document-list">
      <article v-for="document in documents" :key="document.id" class="panel document-card">
        <div class="document-meta">
          <span>{{ document.source_name }}</span>
          <span>{{ formatDate(document.published_at) }}</span>
        </div>
        <h3><a :href="document.document_url" target="_blank" rel="noopener noreferrer">{{ document.title }}</a></h3>
        <p v-if="document.summary" class="muted">{{ document.summary }}</p>
        <span class="document-class">{{ document.legal_status === "informational" ? "Информационная публикация · не нормативный акт" : "Статус требует проверки" }}</span>
      </article>
    </div>
  </section>
</template>

<style scoped>
.legislation-panel { margin-top:28px; }
.legislation-heading { align-items:center; }
.legislation-heading h2 { margin:0; }
.legislation-note { margin:10px 0 18px; max-width:760px; }
.source-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }
.source-card { padding:18px; min-width:0; }
.source-top,.source-meta,.document-meta { display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px; }
.source-top { margin-bottom:12px; }
.source-dot { width:7px; height:7px; border-radius:50%; background:var(--muted); }
.source-dot.enabled { background:#35b779; }
.source-kind,.document-class { font-size:10px; letter-spacing:.06em; color:var(--muted); }
.source-state { margin-left:auto; font-size:11px; color:var(--muted); }
.source-card h3 { margin:0 0 5px; font-size:16px; }
.source-card p { margin:0 0 12px; font-size:13px; }
.source-meta { flex-direction:column; align-items:flex-start; font-size:11px; color:var(--muted); margin-bottom:12px; }
.source-card a,.document-card h3 a { color:inherit; text-decoration:none; }
.source-card a { font-size:12px; }
.documents-heading { margin:26px 0 12px; }
.documents-heading h2 { margin:0; }
.document-list { display:grid; gap:10px; }
.document-card { padding:16px 18px; }
.document-meta { justify-content:space-between; color:var(--muted); font-size:11px; }
.document-card h3 { font-size:15px; line-height:1.45; margin:9px 0 5px; }
.document-card p { font-size:13px; margin:0 0 10px; }
.empty-documents { padding:20px; }
.empty-documents p { margin:6px 0 0; }
@media(max-width:700px) { .source-grid { grid-template-columns:1fr; } .legislation-heading { align-items:flex-start; flex-direction:column; } }
</style>
