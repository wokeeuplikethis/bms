<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type OkvedCatalogStatus } from "../services/api";

const busy = ref(false);
const message = ref("");
const error = ref("");
const status = ref<OkvedCatalogStatus | null>(null);

async function refreshStatus() {
  try {
    status.value = await api.okvedCatalogStatus();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось получить статус каталога";
  }
}

async function upload(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  busy.value = true;
  message.value = "";
  error.value = "";
  try {
    const result = await api.uploadOkvedCatalog(file);
    message.value = `Импортировано: ${result.imported.toLocaleString("ru-RU")}. Записей в файле: ${result.total.toLocaleString("ru-RU")}.`;
    await refreshStatus();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить каталог";
  } finally {
    busy.value = false;
    input.value = "";
  }
}

onMounted(refreshStatus);
</script>

<template>
  <section class="panel okved-import-panel">
    <div class="catalog-copy">
      <p class="eyebrow">СПРАВОЧНИК</p>
      <h2>Каталог ОКВЭД2</h2>
      <p class="muted catalog-description">Официальный классификатор Росстата. BMS получает новые версии автоматически; CSV ниже — резервный способ обновления.</p>
      <div v-if="status" class="catalog-status">
        <div class="catalog-stat">
          <span class="catalog-stat-value">{{ status.records.toLocaleString("ru-RU") }}</span>
          <span class="catalog-stat-label">кодов в базе</span>
        </div>
        <div class="catalog-stat">
          <span class="catalog-stat-value">{{ status.version ? status.version.replace("data-", "").replace("-structure-20180402T1704.csv", "") : "—" }}</span>
          <span class="catalog-stat-label">версия источника</span>
        </div>
        <div class="catalog-stat">
          <span class="catalog-stat-value">{{ status.synced_at ? new Date(status.synced_at).toLocaleDateString("ru-RU") : "Ожидает" }}</span>
          <span class="catalog-stat-label">последнее обновление</span>
        </div>
      </div>
      <p v-else class="catalog-loading muted">Получаем состояние справочника…</p>
    </div>
    <div class="catalog-actions">
      <span class="catalog-auto-state"><span class="catalog-state-dot"></span>{{ status?.automatic_updates ? "Автообновление включено" : "Автообновление не подтверждено" }}</span>
      <label class="secondary-button okved-upload-label">
        {{ busy ? "Загрузка…" : "Загрузить CSV вручную" }}
        <input type="file" accept=".csv,text/csv" :disabled="busy" @change="upload" />
      </label>
    </div>
    <p v-if="message" class="success catalog-feedback">{{ message }}</p>
    <p v-if="error" class="error catalog-feedback">{{ error }}</p>
  </section>
</template>

<style scoped>
.okved-import-panel {
  display:grid;
  grid-template-columns:minmax(0,1fr) auto;
  align-items:center;
  gap:18px 28px;
  margin:24px 0;
  padding:22px 24px;
}
.catalog-copy { min-width:0; display:grid; gap:0; }
.catalog-copy .eyebrow { margin:0 0 7px; }
.okved-import-panel h2 { margin:0 0 7px; font-size:18px; letter-spacing:-.025em; }
.catalog-description { margin:0; max-width:650px; font-size:13px; line-height:1.55; }
.catalog-status { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px 18px; margin-top:17px; max-width:660px; }
.catalog-stat { min-width:0; display:grid; gap:4px; padding-left:12px; border-left:1px solid var(--line); }
.catalog-stat:first-child { padding-left:0; border-left:0; }
.catalog-stat-value { font-size:13px; font-weight:700; color:var(--text); overflow-wrap:anywhere; }
.catalog-stat-label { font-size:10px; line-height:1.35; color:var(--muted); }
.catalog-actions { display:grid; justify-items:end; gap:12px; }
.catalog-auto-state { display:flex; align-items:center; gap:7px; color:var(--muted); font-size:11px; white-space:nowrap; }
.catalog-state-dot { width:7px; height:7px; border-radius:50%; background:#35b779; flex:0 0 auto; }
.okved-upload-label { position:relative; display:inline-flex; align-items:center; justify-content:center; min-height:40px; white-space:nowrap; cursor:pointer; }
.okved-upload-label input { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; }
.catalog-loading,.catalog-feedback { margin:0; font-size:12px; }
.catalog-feedback { grid-column:1/-1; }
@media(max-width:700px) {
  .okved-import-panel { grid-template-columns:minmax(0,1fr); align-items:stretch; padding:18px; gap:16px; }
  .catalog-actions { justify-items:stretch; }
  .catalog-auto-state { white-space:normal; }
  .okved-upload-label { width:100%; }
  .catalog-status { grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; }
}
@media(max-width:390px) {
  .catalog-status { grid-template-columns:1fr; gap:8px; }
  .catalog-stat { padding:0; border:0; }
}
</style>
