<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { api, type Okpd2SearchItem } from "../services/api";
const props = defineProps<{ modelValue: string[] }>();
const emit = defineEmits<{ "update:modelValue": [value: string[]] }>();
const query = ref("");
const results = ref<Okpd2SearchItem[]>([]);
const selectedNames = ref<Record<string, string>>({});
const loading = ref(false);
const error = ref("");
const catalogReady = ref(false);
const catalogCount = ref(0);
let timer: ReturnType<typeof setTimeout> | undefined;
const selected = computed(() => props.modelValue || []);
async function loadStatus() {
  try {
    const status = await api.okpd2CatalogStatus();
    catalogReady.value = status.records > 0;
    catalogCount.value = status.records;
    for (const code of selected.value) {
      if (!selectedNames.value[code]) {
        const match = await api.searchOkpd2(code, 100);
        const exact = match.find((item) => item.code === code);
        if (exact) selectedNames.value[code] = exact.name;
      }
    }
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось проверить каталог ОКПД2"; }
}
function search() {
  if (timer) clearTimeout(timer);
  const term = query.value.trim();
  if (term.length < 2) { results.value = []; return; }
  timer = setTimeout(async () => {
    loading.value = true; error.value = "";
    try {
      results.value = await api.searchOkpd2(term, 40);
      for (const item of results.value) selectedNames.value[item.code] = item.name;
    } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось выполнить поиск ОКПД2"; }
    finally { loading.value = false; }
  }, 220);
}
function add(item: Okpd2SearchItem) {
  if (selected.value.includes(item.code)) return;
  selectedNames.value[item.code] = item.name;
  emit("update:modelValue", [...selected.value, item.code]);
}
function remove(code: string) { emit("update:modelValue", selected.value.filter((item) => item !== code)); }
onMounted(loadStatus);
</script>
<template>
  <div class="okpd2-editor">
    <div v-if="selected.length" class="selected-list">
      <div v-for="code in selected" :key="code" class="selected-item">
        <span><strong>{{ code }}</strong><small>{{ selectedNames[code] || "Позиция из сохранённого профиля" }}</small></span>
        <button type="button" aria-label="Удалить код" @click="remove(code)">×</button>
      </div>
    </div>
    <p v-else class="muted empty-selected">Коды пока не выбраны.</p>
    <label class="catalog-search"><span>Найти по коду или названию</span>
      <input v-model="query" :disabled="!catalogReady" placeholder="Например, 10.51 или молочная продукция" @input="search" />
    </label>
    <p v-if="!catalogReady" class="catalog-note">Каталог ОКПД2 ещё не загружен администратором. Поиск станет доступен после импорта официального справочника.</p>
    <p v-else class="catalog-note">Официальный каталог Росстата · {{ catalogCount.toLocaleString("ru-RU") }} позиций</p>
    <p v-if="loading" class="muted feedback">Поиск…</p>
    <div v-else-if="results.length" class="results-list">
      <button v-for="item in results" :key="item.code" type="button" :disabled="selected.includes(item.code)" @click="add(item)">
        <strong>{{ item.code }}</strong><span>{{ item.name }}</span><span>{{ selected.includes(item.code) ? "Добавлен" : "＋" }}</span>
      </button>
    </div>
    <p v-else-if="query.trim().length >= 2 && !loading && catalogReady" class="muted feedback">Совпадений не найдено.</p>
    <p v-if="error" class="error feedback">{{ error }}</p>
  </div>
</template>
<style scoped>
.okpd2-editor{display:grid;gap:9px}.selected-list,.results-list{display:grid;gap:6px}
.selected-item{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:9px 11px;border:1px solid var(--line);border-radius:9px;background:var(--surface)}
.selected-item>span{display:grid;gap:3px;min-width:0}.selected-item strong,.results-list strong{font-size:11px}
.selected-item small{font-size:10px;color:var(--muted);overflow-wrap:anywhere}
.selected-item button{border:0;background:transparent;color:var(--muted);font-size:18px;cursor:pointer}
.catalog-search{display:grid;gap:6px;font-size:11px;color:var(--text)}
.catalog-search input{width:100%;box-sizing:border-box;border:1px solid var(--line);border-radius:9px;background:var(--surface);color:var(--text);padding:11px 12px;font:inherit;font-size:13px}
.catalog-search input:disabled{opacity:.55;cursor:not-allowed}
.catalog-note,.empty-selected,.feedback{margin:0;color:var(--muted);font-size:10px;line-height:1.5}
.results-list{max-height:260px;overflow:auto;border:1px solid var(--line);border-radius:10px}
.results-list button{display:grid;grid-template-columns:110px minmax(0,1fr) auto;align-items:center;gap:10px;padding:10px;border:0;border-bottom:1px solid var(--line);background:transparent;color:var(--text);text-align:left;cursor:pointer}
.results-list button:last-child{border-bottom:0}.results-list button span:nth-child(2){font-size:11px;line-height:1.4}
.results-list button span:last-child{font-size:10px;color:var(--muted)}.results-list button:disabled{opacity:.55;cursor:default}
@media(max-width:600px){.results-list button{grid-template-columns:88px minmax(0,1fr) auto;gap:7px;padding:9px}}
</style>