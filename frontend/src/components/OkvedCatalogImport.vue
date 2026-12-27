<script setup lang="ts">
import { ref } from "vue";
import { api } from "../services/api";

const emit = defineEmits<{ imported: [] }>();
const busy = ref(false);
const message = ref("");
const error = ref("");

async function upload(event: Event) {
  const input = event.target as HTMLInputElement;
  const file = input.files?.[0];
  if (!file) return;
  busy.value = true;
  message.value = "";
  error.value = "";
  try {
    const result = await api.uploadOkvedCatalog(file);
    message.value = `Загружено записей: ${result.imported}. Всего в файле: ${result.total}.`;
    emit("imported");
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить каталог";
  } finally {
    busy.value = false;
    input.value = "";
  }
}
</script>

<template>
  <section class="panel okved-import-panel">
    <div>
      <p class="eyebrow">СПРАВОЧНИК</p>
      <h2>Каталог ОКВЭД2</h2>
      <p class="muted">Загрузите официальный CSV-файл Росстата. Импорт доступен только администратору.</p>
    </div>
    <label class="secondary-button okved-upload-label">
      {{ busy ? "Загрузка…" : "Выбрать CSV-файл" }}
      <input type="file" accept=".csv,text/csv" :disabled="busy" @change="upload" />
    </label>
    <p v-if="message" class="success">{{ message }}</p>
    <p v-if="error" class="error">{{ error }}</p>
  </section>
</template>

<style scoped>
.okved-import-panel { display:flex; align-items:center; justify-content:space-between; gap:20px; margin:24px 0; }
.okved-import-panel h2 { margin:0 0 6px; }
.okved-import-panel p { margin-top:6px; }
.okved-upload-label { position:relative; overflow:hidden; white-space:nowrap; cursor:pointer; }
.okved-upload-label input { position:absolute; inset:0; width:100%; height:100%; opacity:0; cursor:pointer; }
@media (max-width: 640px) { .okved-import-panel { align-items:stretch; flex-direction:column; } }
</style>
