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
    message.value = `Импортировано: ${result.imported}. Записей в файле: ${result.total}.`;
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
      <p class="muted">Источник: Росстат. BMS автоматически проверяет новые версии каталога каждую неделю.</p>
      <div v-if="status" class="catalog-status">
        <span>{{ status.records.toLocaleString("ru-RU") }} записей в базе</span>
        <span v-if="status.version">Версия: {{ status.version.replace("data-", "").replace("-structure-20180402T1704.csv", "") }}</span>
        <span v-if="status.synced_at">Получена: {{ new Date(status.synced_at).toLocaleString("ru-RU") }}</span>
        <span v-else>Автосинхронизация настроена; дата первой поставки ещё не зарегистрирована.</span>
      </div>
    </div>
    <label class="secondary-button okved-upload-label">
      {{ busy ? "Загрузка…" : "Резервная загрузка CSV" }}
      <input type="file" accept=".csv,text/csv" :disabled="busy" @change="upload" />
    </label>
    <p v-if="message" class="success">{{ message }}</p>
    <p v-if="error" class="error">{{ error }}</p>
  </section>
</template>

<style scoped>
.okved-import-panel { display:flex; align-items:center; justify-content:space-between; gap:20px; margin:24px 0; }
.catalog-copy { min-width:0; }
.okved-import-panel h2 { margin:0 0 6px; }
.okved-import-panel p { margin-top:6px; }
.catalog-status { display:flex; flex-wrap:wrap; gap:8px 18px; margin-top:12px; color:var(--muted); font-size:12px; }
.okved-upload-label { position:relative; overflow:hidden; white-space:nowrap; cursor:pointer; flex-shrink:0; }
.okved-upload-label input { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; }
@media (max-width: 640px) { .okved-import-panel { align-items:stretch; flex-direction:column; } }
</style>
