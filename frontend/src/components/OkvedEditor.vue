<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type OkvedItem } from "../services/api";
const props = defineProps<{ businessId: string }>();
const items = ref<OkvedItem[]>([]);
const query = ref("");
const results = ref<Pick<OkvedItem, "code" | "name">[]>([]);
const loading = ref(false);
const saving = ref(false);
const error = ref("");
let timer: ReturnType<typeof setTimeout> | undefined;
async function load() {
  try { items.value = await api.okved(props.businessId); }
  catch (e) { error.value = e instanceof Error ? e.message : "Не удалось загрузить ОКВЭД"; }
}
function search() {
  if (timer) clearTimeout(timer);
  const value = query.value.trim();
  if (value.length < 2) { results.value = []; return; }
  timer = setTimeout(async () => {
    loading.value = true;
    try { results.value = await api.searchOkved(value); }
    catch (e) { error.value = e instanceof Error ? e.message : "Ошибка поиска"; }
    finally { loading.value = false; }
  }, 250);
}
async function save(codes: string[]) {
  saving.value = true;
  error.value = "";
  try { items.value = await api.saveOkved(props.businessId, codes); }
  catch (e) { error.value = e instanceof Error ? e.message : "Не удалось сохранить ОКВЭД"; }
  finally { saving.value = false; }
}
function add(code: string) {
  if (items.value.some(item => item.code === code)) return;
  query.value = "";
  results.value = [];
  void save([...items.value.map(item => item.code), code]);
}
function remove(code: string) { void save(items.value.filter(item => item.code !== code).map(item => item.code)); }
function primary(code: string) { void save([code, ...items.value.filter(item => item.code !== code).map(item => item.code)]); }
onMounted(load);
</script>

<template>
  <section class="okved-section">
    <div class="okved-heading"><strong>Виды деятельности · ОКВЭД2</strong><span class="muted">{{ items.length }}</span></div>
    <div v-if="items.length" class="okved-list">
      <div v-for="item in items" :key="item.code" class="okved-item">
        <div class="okved-item-copy">
          <span class="okved-code">{{ item.code }}<span v-if="item.is_primary" class="primary-tag">Основной</span></span>
          <span class="okved-name">{{ item.name }}</span>
        </div>
        <div class="okved-item-actions">
          <button v-if="!item.is_primary" class="text-button edit-button" :disabled="saving" @click="primary(item.code)">Сделать основным</button>
          <button class="icon-button" :disabled="saving" @click="remove(item.code)">×</button>
        </div>
      </div>
    </div>
    <p v-else class="muted okved-empty">Добавьте основной и дополнительные коды деятельности.</p>
    <label class="okved-search-label">Найти код или название
      <input v-model="query" placeholder="Например, 62.01 или разработка ПО" @input="search" />
    </label>
    <div v-if="loading" class="muted okved-feedback">Поиск…</div>
    <div v-else-if="results.length" class="okved-results">
      <button v-for="result in results" :key="result.code" type="button" class="okved-result" :disabled="items.some(item => item.code === result.code) || saving" @click="add(result.code)">
        <strong>{{ result.code }}</strong><span>{{ result.name }}</span><span>＋</span>
      </button>
    </div>
    <p v-if="error" class="error okved-feedback">{{ error }}</p>
    <p v-if="saving" class="muted okved-feedback">Сохранение…</p>
  </section>
</template>