<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type Okpd2CatalogStatus } from "../services/api";
const status = ref<Okpd2CatalogStatus|null>(null);
const loading = ref(true); const uploading = ref(false); const error = ref(""); const success = ref("");
async function load() {
  loading.value = true;
  try { status.value = await api.okpd2CatalogStatus(); }
  catch (e) { error.value = e instanceof Error ? e.message : "Не удалось загрузить состояние ОКПД2"; }
  finally { loading.value = false; }
}
async function syncOfficial() {
  uploading.value = true; error.value = ""; success.value = "";
  try {
    const result = await api.syncOfficialOkpd2();
    status.value = result;
    success.value = "С официального сайта добавлено позиций: " + result.imported.toLocaleString("ru-RU");
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось обновить справочник с сайта"; }
  finally { uploading.value = false; }
}
async function upload(event: Event) {
  const input = event.target as HTMLInputElement; const file = input.files?.[0]; if (!file) return;
  uploading.value = true; error.value = ""; success.value = "";
  try {
    const result = await api.uploadOkpd2Catalog(file); status.value = result;
    success.value = "Импортировано позиций: " + result.imported.toLocaleString("ru-RU");
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось импортировать каталог"; }
  finally { uploading.value = false; input.value = ""; }
}
function formatDate(value: string|null|undefined) {
  return value ? new Date(value).toLocaleString("ru-RU", { dateStyle:"medium", timeStyle:"short" }) : "Не загружен";
}
onMounted(load);
</script>
<template>
  <section class="panel okpd2-import">
    <div class="heading"><div><p class="eyebrow">КЛАССИФИКАТОР ПРОДУКЦИИ</p><h2>ОКПД2 · ОК 034-2014</h2></div><button class="secondary-button" :disabled="loading" @click="load">Обновить статус</button></div>
    <div v-if="loading" class="muted">Проверяем каталог…</div>
    <template v-else>
      <div class="status-grid">
        <div><span>Активных позиций</span><strong>{{ status?.records.toLocaleString("ru-RU") || "0" }}</strong></div>
        <div><span>Версия источника</span><strong>{{ status?.version || "Не указана" }}</strong></div>
        <div><span>Последний импорт</span><strong>{{ formatDate(status?.synced_at) }}</strong></div>
      </div>
      <p class="muted source-note">Полный классификатор: <a href="https://rosstat.gov.ru/classification" target="_blank" rel="noopener noreferrer">Росстат · ОКПД2 (RAR)</a> · <a href="https://protect.gost.ru/classificators/details/d62a528e-5761-40c2-a67b-2966a9d0911c" target="_blank" rel="noopener noreferrer">реестр изменений Росстандарта</a>. Дополнительный справочник: <a href="https://business.rosstat.gov.ru/upload/iblock/5d9/923cdj5o0d9ruqnewt4bv4n8vt43gn60.xlsx" target="_blank" rel="noopener noreferrer">XLSX Росстата · ТЗВ-2026</a>. Полный CSV заменяет текущий снимок; XLSX ТЗВ добавляется как дополнение. RAR-архив Росстата в опубликованной версии 148/2026 датирован 02.10.2026; в реестре Росстандарта уже есть изменения 154–156/2026. Перед использованием полного снимка нужно учесть более поздние изменения. RAR пока нужно распаковать и преобразовать в CSV с колонками кода и наименования.</p>
      <div class="catalog-actions"><button class="secondary-button" :disabled="uploading" @click="syncOfficial">{{ uploading ? "Обновляем…" : "Загрузить с сайта Росстата" }}</button><label class="upload-label">Загрузить файл<input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" :disabled="uploading" @change="upload" /></label></div>
      <p v-if="uploading" class="muted">Проверяем и импортируем каталог…</p><p v-if="success" class="success">{{ success }}</p><p v-if="error" class="error">{{ error }}</p>
    </template>
  </section>
</template>
<style scoped>
.okpd2-import{padding:18px 20px;display:grid;gap:13px;margin-top:14px}.heading{display:flex;align-items:center;justify-content:space-between;gap:12px}
.heading h2{margin:0;font-size:15px}.heading .eyebrow{margin:0 0 4px}
.status-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}.status-grid>div{display:grid;gap:5px;padding:12px;border:1px solid var(--line);border-radius:10px}
.status-grid span{font-size:10px;color:var(--muted)}.status-grid strong{font-size:13px;overflow-wrap:anywhere}
.source-note{margin:0;font-size:11px;line-height:1.55}.source-note a{color:inherit}.catalog-actions{display:flex;align-items:end;justify-content:space-between;gap:12px}.upload-label{display:grid;gap:7px;font-size:11px}
.upload-label input{font:inherit;font-size:11px;color:var(--muted)}.success{margin:0;color:#35b779;font-size:11px}
@media(max-width:600px){.okpd2-import{padding:15px}.status-grid{grid-template-columns:1fr}.catalog-actions{align-items:stretch;flex-direction:column}.catalog-actions .secondary-button{width:100%}}
</style>