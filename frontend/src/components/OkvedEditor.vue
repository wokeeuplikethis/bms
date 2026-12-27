<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import { api, type OkvedItem } from "../services/api";
const props = defineProps<{ businessId: string }>();
const emit = defineEmits<{ saved: [] }>();
const items = ref<OkvedItem[]>([]);
const query = ref("");
const results = ref<Pick<OkvedItem, "code" | "name">[]>([]);
const loading = ref(false);
const loaded = ref(false);
const loadFailed = ref(false);
const saving = ref(false);
const error = ref("");
let timer: ReturnType<typeof setTimeout> | undefined;
let searchSequence = 0;
async function load() {
  loading.value = true;
  loadFailed.value = false;
  error.value = "";
  try {
    items.value = await api.okved(props.businessId);
    loaded.value = true;
  } catch (e) {
    loadFailed.value = true;
    error.value = e instanceof Error ? e.message : "Не удалось загрузить ОКВЭД";
  } finally {
    loading.value = false;
  }
}
function search() {
  if (timer) clearTimeout(timer);
  const sequence = ++searchSequence;
  loading.value = false;
  const value = query.value.trim();
  // Catalog search is independent from loading the saved business profile.
  // Keep suggestions available even if the profile read is slow or temporarily fails.
  if (value.length < 1) { results.value = []; return; }
  timer = setTimeout(async () => {
    loading.value = true;
    try {
      const found = await api.searchOkved(value);
      if (sequence === searchSequence && query.value.trim() === value) results.value = found;
    } catch (e) {
      if (sequence === searchSequence) error.value = e instanceof Error ? e.message : "Ошибка поиска";
    } finally {
      if (sequence === searchSequence) loading.value = false;
    }
  }, 250);
}
async function save(codes: string[]) {
  if (!loaded.value || saving.value) return;
  saving.value = true;
  error.value = "";
  try {
    const saved = await api.saveOkved(props.businessId, codes);
    items.value = saved;
    loaded.value = true;
    emit("saved");
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось сохранить ОКВЭД";
    // Reconcile local state with the server after any failed write.
    try { items.value = await api.okved(props.businessId); } catch { /* preserve the original save error */ }
  } finally {
    saving.value = false;
  }
}
function add(code: string) {
  if (!loaded.value || saving.value) return;
  searchSequence++;
  if (timer) clearTimeout(timer);
  if (items.value.some(item => item.code === code)) return;
  query.value = "";
  results.value = [];
  void save([...items.value.map(item => item.code), code]);
}
function remove(code: string) { if (loaded.value && !saving.value) void save(items.value.filter(item => item.code !== code).map(item => item.code)); }
function primary(code: string) { if (loaded.value && !saving.value) void save([code, ...items.value.filter(item => item.code !== code).map(item => item.code)]); }
onMounted(load);
onBeforeUnmount(() => { if (timer) clearTimeout(timer); searchSequence++; });
</script>

<template>
  <section class="okved-section">
    <div class="okved-heading"><strong>Виды деятельности · ОКВЭД2</strong><span class="muted">{{ items.length }}</span></div>
    <p v-if="!loaded && loading" class="muted okved-feedback">Загружаем сохранённые виды деятельности…</p>
    <div v-else-if="items.length" class="okved-list">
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
    <p v-else-if="loaded" class="muted okved-empty">Добавьте основной и дополнительные коды деятельности.</p>
    <label class="okved-search-label">Найти код или название
      <input v-model="query" :disabled="saving" placeholder="Например, 62.01 или разработка ПО" @input="search" />
    </label>
    <div v-if="loading" class="muted okved-feedback">Поиск…</div>
    <div v-else-if="results.length" class="okved-results">
      <button v-for="result in results" :key="result.code" type="button" class="okved-result" :disabled="items.some(item => item.code === result.code) || saving || !loaded" @click="add(result.code)">
        <strong>{{ result.code }}</strong><span>{{ result.name }}</span><span>＋</span>
      </button>
    </div>
    <div v-if="loadFailed" class="okved-feedback"><p class="error">{{ error }}</p><button class="text-button" type="button" @click="load">Повторить загрузку</button></div>
    <p v-else-if="error" class="error okved-feedback">{{ error }}</p>
    <p v-if="saving" class="muted okved-feedback">Сохранение…</p>
  </section>
</template>