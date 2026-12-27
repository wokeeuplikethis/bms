<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type AdminAuditItem } from "../services/api";
const items = ref<AdminAuditItem[]>([]);
const loading = ref(true);
const error = ref("");
async function load() {
  loading.value = true; error.value = "";
  try { items.value = await api.adminAudit(); }
  catch (e) { error.value = e instanceof Error ? e.message : "Не удалось загрузить журнал действий"; }
  finally { loading.value = false; }
}
function formatDate(value: string) {
  return new Date(value).toLocaleString("ru-RU", { dateStyle:"medium", timeStyle:"short" });
}
function actionLabel(action: string) {
  if (action === "legal_change.verified") return "Изменение законодательства подтверждено";
  if (action === "legal_change.unverified") return "Подтверждение изменения снято";
  if (action === "law_source.updated") return "Изменены настройки источника";
  if (action === "legislation.sync") return "Запущена синхронизация источников";
  return action;
}
</script>
<template>
  <section class="panel audit-panel">
    <div class="audit-heading"><div><p class="eyebrow">КОНТРОЛЬ ДОСТУПА И ДЕЙСТВИЙ</p><h2>Журнал администратора</h2></div><button class="secondary-button" :disabled="loading" @click="load">Обновить</button></div>
    <p v-if="loading" class="muted">Загрузка журнала…</p>
    <p v-else-if="error" class="error">{{ error }}</p>
    <div v-else-if="items.length" class="audit-list">
      <article v-for="item in items" :key="item.id" class="audit-item">
        <div><strong>{{ actionLabel(item.action) }}</strong><small>{{ item.actor_email || "Пользователь удалён" }} · {{ formatDate(item.created_at) }}</small></div>
        <p v-if="item.details && Object.keys(item.details).length">{{ JSON.stringify(item.details) }}</p>
      </article>
    </div>
    <p v-else class="muted">Административных действий пока нет.</p>
  </section>
</template>
<style scoped>
.audit-panel{padding:18px 20px;display:grid;gap:12px;margin-top:14px}.audit-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}
.audit-heading h2{margin:0;font-size:15px}.audit-heading .eyebrow{margin:0 0 4px}.audit-list{display:grid;gap:0}
.audit-item{display:grid;gap:6px;padding:10px 0;border-bottom:1px solid var(--line)}.audit-item:last-child{border-bottom:0}
.audit-item>div{display:grid;gap:4px}.audit-item strong{font-size:11px}.audit-item small,.audit-item p{margin:0;color:var(--muted);font-size:10px;line-height:1.45;overflow-wrap:anywhere}
</style>