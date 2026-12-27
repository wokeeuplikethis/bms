<script setup lang="ts">
import { onMounted, ref } from "vue";
import BmsIcon from "./BmsIcon.vue";
import { api } from "../services/api";

type Status = {
  source:string;
  access_status:string;
  connected:boolean;
  notice_count:number;
  last_checked_at:string|null;
  last_success_at:string|null;
  last_error:string|null;
  message:string;
};
const status = ref<Status|null>(null);
const loading = ref(true);
const error = ref("");

async function load() {
  loading.value = true;
  error.value = "";
  try {
    status.value = await api.procurementStatus();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось получить состояние ЕИС";
  } finally {
    loading.value = false;
  }
}
function formatDate(value:string|null) {
  return value ? new Date(value).toLocaleString("ru-RU", { dateStyle:"medium", timeStyle:"short" }) : "Нет успешной синхронизации";
}
onMounted(load);
</script>

<template>
  <section class="panel eis-admin-panel">
    <div class="eis-admin-heading">
      <div class="eis-admin-icon"><BmsIcon name="database" :size="19" /></div>
      <div><p class="eyebrow">ГОСУДАРСТВЕННЫЕ ЗАКУПКИ</p><h2>Единая информационная система</h2></div>
      <button class="secondary-button" :disabled="loading" @click="load"><BmsIcon name="refresh-cw" :size="14" /> Проверить</button>
    </div>
    <p v-if="loading" class="muted">Проверяем состояние подключения…</p>
    <p v-else-if="error" class="error">{{ error }}</p>
    <template v-else-if="status">
      <div class="eis-admin-state">
        <span class="eis-admin-dot" :class="{ connected:status.connected }"></span>
        <strong>{{ status.connected ? "Источник подключён" : "Требуется регистрация получателя" }}</strong>
        <span class="eis-admin-count">{{ status.notice_count }} сохранённых извещений</span>
      </div>
      <p class="muted eis-admin-copy">{{ status.message }}</p>
      <div class="eis-admin-meta">
        <span>Последняя проверка: {{ formatDate(status.last_checked_at) }}</span>
        <span>Последняя успешная синхронизация: {{ formatDate(status.last_success_at) }}</span>
      </div>
      <p v-if="status.last_error" class="eis-admin-error">{{ status.last_error }}</p>
      <a class="eis-admin-link" href="https://zakupki.gov.ru/" target="_blank" rel="noopener noreferrer">Открыть официальный портал ЕИС <BmsIcon name="arrow-up-right" :size="14" /></a>
    </template>
  </section>
</template>

<style scoped>
.eis-admin-panel{padding:18px 20px;display:grid;gap:12px}
.eis-admin-heading{display:flex;align-items:center;gap:12px}
.eis-admin-heading>div:nth-child(2){flex:1;min-width:0}
.eis-admin-heading .eyebrow{margin:0 0 4px}
.eis-admin-heading h2{margin:0;font-size:15px;letter-spacing:-.02em}
.eis-admin-icon{width:38px;height:38px;display:grid;place-items:center;border:1px solid var(--line);border-radius:11px;color:var(--muted)}
.eis-admin-state{display:flex;align-items:center;gap:9px;flex-wrap:wrap;font-size:12px}
.eis-admin-dot{width:8px;height:8px;border-radius:50%;background:#d39b55}
.eis-admin-dot.connected{background:#35b779}
.eis-admin-count{margin-left:auto;color:var(--muted);font-size:11px}
.eis-admin-copy,.eis-admin-meta,.eis-admin-error{margin:0;font-size:11px;line-height:1.55}
.eis-admin-meta{display:grid;gap:4px;color:var(--muted)}
.eis-admin-error{color:#d39b55;overflow-wrap:anywhere}
.eis-admin-link{display:inline-flex;align-items:center;gap:5px;width:max-content;color:var(--text);font-size:11px;text-decoration:none}
@media(max-width:640px){.eis-admin-panel{padding:15px}.eis-admin-heading{flex-wrap:wrap}.eis-admin-heading .secondary-button{margin-left:auto}.eis-admin-count{margin-left:17px}}
</style>
