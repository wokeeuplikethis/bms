<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../services/api";
import BmsIcon from "./BmsIcon.vue";

const status = ref<{ source: string; source_url: string; okato_source_url?: string; counts: Record<string, number>; last_updated_at?: string | null; automatic_updates?: boolean; update_schedule?: string } | null>(null);
const loading = ref(false);
const busy = ref(false);
const error = ref("");

async function load() {
  loading.value = true;
  error.value = "";
  try { status.value = await api.territoryCatalogStatus(); }
  catch (e) { error.value = e instanceof Error ? e.message : "Не удалось получить состояние справочника территорий"; }
  finally { loading.value = false; }
}
async function sync() {
  busy.value = true;
  error.value = "";
  try { await api.syncTerritories(); await load(); }
  catch (e) { error.value = e instanceof Error ? e.message : "Не удалось обновить справочник ОКТМО"; }
  finally { busy.value = false; }
}
onMounted(load);
</script>

<template>
  <section class="panel territory-catalog-panel">
    <div class="territory-catalog-copy">
      <div>
        <p class="eyebrow">ОФИЦИАЛЬНЫЙ СПРАВОЧНИК</p>
        <h3>Территории России · ОКТМО</h3>
        <p class="muted">Регионы и муниципальные образования загружаются из открытых данных Росстата. Коды используются для точного сопоставления территорий.</p>
      </div>
      <button class="secondary-button" :disabled="busy || loading" @click="sync">
        <BmsIcon name="refresh-cw" :size="15" />
        {{ busy ? "Обновляем…" : "Обновить справочник" }}
      </button>
    </div>
    <div v-if="loading" class="muted">Проверяем справочник…</div>
    <div v-else-if="status" class="territory-catalog-counts">
      <span>Регионы: <strong>{{ status.counts.region || 0 }}</strong></span>
      <span>Муниципалитеты: <strong>{{ status.counts.municipality || 0 }}</strong></span>
      <span v-if="status.last_updated_at">Обновлено: <strong>{{ new Date(status.last_updated_at).toLocaleString('ru-RU') }}</strong></span>
      <span v-if="status.automatic_updates">Автообновление: <strong>{{ status.update_schedule || "ежедневно" }}</strong></span>
      <span v-if="!(status.counts.region || 0) || !(status.counts.municipality || 0)" class="error">Справочник ещё не загружен</span>
      <a :href="status.source_url" target="_blank" rel="noopener noreferrer">ОКТМО ↗</a>
      <a v-if="status.okato_source_url" :href="status.okato_source_url" target="_blank" rel="noopener noreferrer">ОКАТО ↗</a>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
  </section>
</template>

<style scoped>
.territory-catalog-panel{padding:18px 20px;display:grid;gap:14px}
.territory-catalog-copy{display:flex;align-items:center;justify-content:space-between;gap:18px}
.territory-catalog-copy h3{margin:0 0 7px;font-size:15px}
.territory-catalog-copy p:not(.eyebrow){max-width:760px;margin:0;font-size:12px;line-height:1.55}
.territory-catalog-counts{display:flex;align-items:center;gap:18px;flex-wrap:wrap;color:var(--muted);font-size:12px}
.territory-catalog-counts strong{color:var(--text)}
.territory-catalog-counts a{color:var(--text);text-decoration:none}
@media(max-width:600px){.territory-catalog-copy{align-items:stretch;flex-direction:column}.territory-catalog-copy .secondary-button{width:100%}}
</style>
