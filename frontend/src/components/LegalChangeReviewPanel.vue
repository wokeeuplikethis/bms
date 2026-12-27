<script setup lang="ts">
import { onMounted, ref } from "vue";
import BmsIcon from "./BmsIcon.vue";
import { api, type AdminLegalChangeItem } from "../services/api";

const items = ref<AdminLegalChangeItem[]>([]);
const notes = ref<Record<string, string>>({});
const loading = ref(true);
const error = ref("");
const savingId = ref("");

async function load() {
  loading.value = true;
  error.value = "";
  try {
    items.value = await api.adminLegalChanges();
    notes.value = Object.fromEntries(items.value.map((item) => [item.id, item.verification_note || ""]));
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить список изменений";
  } finally {
    loading.value = false;
  }
}

async function setVerified(item: AdminLegalChangeItem, verified: boolean) {
  error.value = "";
  const note = (notes.value[item.id] || "").trim();
  if (verified && note.length < 10) {
    error.value = "Для подтверждения укажите основание проверки — минимум 10 символов.";
    return;
  }
  savingId.value = item.id;
  try {
    await api.verifyLegalChange(item.id, {
      is_verified: verified,
      verification_note: note || null,
    });
    await load();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось сохранить результат проверки";
  } finally {
    savingId.value = "";
  }
}

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleDateString("ru-RU", { day:"numeric", month:"long", year:"numeric" }) : "Дата не определена";
}
onMounted(load);
</script>

<template>
  <section class="panel legal-review-panel">
    <div class="legal-review-heading">
      <div class="legal-review-icon"><BmsIcon name="shield-check" :size="19" /></div>
      <div><p class="eyebrow">КОНТРОЛЬ КАЧЕСТВА</p><h2>Проверка изменений законодательства</h2><p>Автоматический diff — только сигнал для проверки. Подтверждение сохраняет администратора, дату и основание.</p></div>
      <button class="secondary-button" :disabled="loading" @click="load"><BmsIcon name="refresh-cw" :size="14" /> Обновить</button>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <div v-if="loading" class="muted">Загружаем обнаруженные изменения…</div>
    <div v-else-if="!items.length" class="legal-review-empty">
      <BmsIcon name="check-circle" :size="18" />
      <div><strong>Нет изменений, ожидающих проверки</strong><p>После получения новых редакций BMS добавит сюда обнаруженные различия.</p></div>
    </div>
    <div v-else class="legal-review-list">
      <article v-for="item in items" :key="item.id" class="legal-review-item">
        <div class="legal-review-meta">
          <span>{{ item.document_title }}</span>
          <span :class="{ verified:item.is_verified }">{{ item.is_verified ? "Проверено" : "Требует проверки" }}</span>
        </div>
        <h3>{{ item.section_path.replaceAll(":", " · ") }} · {{ item.change_type === "added" ? "Добавлено" : item.change_type === "repealed" ? "Удалено" : "Изменено" }}</h3>
        <p v-if="item.summary" class="legal-review-summary">{{ item.summary }}</p>
        <details v-if="item.before_text || item.after_text">
          <summary>Посмотреть сравнение редакций</summary>
          <div v-if="item.before_text"><strong>До</strong><p>{{ item.before_text }}</p></div>
          <div v-if="item.after_text"><strong>После</strong><p>{{ item.after_text }}</p></div>
        </details>
        <div class="legal-review-footer">
          <span>Действие: {{ formatDate(item.effective_from) }} · {{ item.source_name }}</span>
          <a :href="item.document_url" target="_blank" rel="noopener noreferrer">Первоисточник ↗</a>
        </div>
        <label class="legal-review-note">Основание / комментарий проверки
          <textarea v-model="notes[item.id]" rows="2" maxlength="2000" placeholder="Укажите, что проверено и на каком основании…"></textarea>
        </label>
        <div class="legal-review-actions">
          <span v-if="item.is_verified" class="legal-review-verified"><BmsIcon name="shield-check" :size="14" /> Подтверждено {{ formatDate(item.verified_at) }}</span>
          <button v-if="!item.is_verified" class="primary-button compact" :disabled="savingId === item.id" @click="setVerified(item, true)">{{ savingId === item.id ? "Сохраняем…" : "Подтвердить проверку" }}</button>
          <button v-else class="secondary-button compact" :disabled="savingId === item.id" @click="setVerified(item, false)">Снять подтверждение</button>
        </div>
      </article>
    </div>
  </section>
</template>

<style scoped>
.legal-review-panel{padding:18px 20px;display:grid;gap:14px}
.legal-review-heading{display:flex;align-items:flex-start;gap:12px}
.legal-review-heading>div:nth-child(2){flex:1;min-width:0}
.legal-review-heading .eyebrow{margin:0 0 4px}
.legal-review-heading h2{margin:0;font-size:15px;letter-spacing:-.02em}
.legal-review-heading p:last-child{margin:5px 0 0;color:var(--muted);font-size:11px;line-height:1.5}
.legal-review-icon{width:38px;height:38px;display:grid;place-items:center;border:1px solid var(--line);border-radius:11px;color:var(--muted);flex:0 0 38px}
.legal-review-empty{display:flex;gap:10px;align-items:center;color:var(--muted);font-size:12px}
.legal-review-empty p{margin:4px 0 0;font-size:11px}
.legal-review-list{display:grid;gap:12px}
.legal-review-item{padding:14px;border:1px solid var(--line);border-radius:12px;background:var(--surface-2)}
.legal-review-meta{display:flex;align-items:center;justify-content:space-between;gap:12px;color:var(--muted);font-size:10px}
.legal-review-meta span:last-child{white-space:nowrap;color:#d39b55}
.legal-review-meta span:last-child.verified{color:#35b779}
.legal-review-item h3{margin:8px 0;font-size:13px}
.legal-review-summary{margin:0;font-size:11px;line-height:1.55;color:var(--muted)}
.legal-review-item details{margin-top:10px;font-size:11px}
.legal-review-item summary{cursor:pointer;color:var(--muted)}
.legal-review-item details>div{margin-top:10px}
.legal-review-item details strong{font-size:10px;color:var(--muted)}
.legal-review-item details p{margin:4px 0 0;white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.5}
.legal-review-footer{display:flex;justify-content:space-between;gap:10px;margin-top:12px;font-size:10px;color:var(--muted)}
.legal-review-footer a{color:var(--text);text-decoration:none;white-space:nowrap}
.legal-review-note{display:grid;gap:6px;margin-top:12px;font-size:10px;color:var(--muted)}
.legal-review-note textarea{width:100%;resize:vertical;min-height:56px;padding:9px 10px;border:1px solid var(--line);border-radius:9px;background:var(--surface);color:var(--text);font:inherit;font-size:11px}
.legal-review-actions{display:flex;align-items:center;justify-content:flex-end;gap:10px;margin-top:10px}
.legal-review-verified{margin-right:auto;display:flex;align-items:center;gap:5px;color:#35b779;font-size:10px}
@media(max-width:640px){.legal-review-panel{padding:15px}.legal-review-heading{flex-wrap:wrap}.legal-review-heading>div:nth-child(2){width:calc(100% - 50px)}.legal-review-heading>.secondary-button{margin-left:auto}.legal-review-footer{flex-direction:column}.legal-review-actions{align-items:flex-start;flex-direction:column}.legal-review-verified{margin:0}}
</style>
