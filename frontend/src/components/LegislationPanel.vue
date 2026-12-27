<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type LawSource, type LegalDocument, type Territory } from "../services/api";

withDefaults(defineProps<{ canSync?: boolean }>(), { canSync: false });

const sources = ref<LawSource[]>([]);
const documents = ref<LegalDocument[]>([]);
const loading = ref(true);
const syncing = ref(false);
const error = ref("");
const syncMessage = ref("");
const activePanel = ref<"sources" | "publications">("sources");
const editingDocumentId = ref<string | null>(null);
const territoryLevel = ref<"unknown" | "federal" | "region" | "municipality">("unknown");
const territoryCode = ref<string | null>(null);
const territoryName = ref("");
const territoryQuery = ref("");
const parentRegionCode = ref("");
const territoryOptions = ref<Territory[]>([]);
const regionOptions = ref<Territory[]>([]);
const topicsText = ref("");
const legalForms = ref<string[]>([]);
const lawCode = ref<"44_fz" | "223_fz" | null>(null);
const classificationSaving = ref(false);
const classificationError = ref("");


async function openClassification(document: LegalDocument) {
  editingDocumentId.value = document.id;
  territoryLevel.value = document.territory_level || "unknown";
  territoryCode.value = document.territory_code;
  territoryName.value = "";
  territoryQuery.value = "";
  parentRegionCode.value = "";
  topicsText.value = (document.topics || []).join("\n");
  legalForms.value = [...(document.legal_forms || [])];
  lawCode.value = document.law_code || document.procurement_law || null;
  classificationError.value = "";
  territoryOptions.value = [];
  try {
    regionOptions.value = await api.territories("region");
    if (document.territory_level === "municipality" && document.territory_code) {
      const current = await api.territories("municipality", document.territory_code);
      const selected = current.find(item => item.code === document.territory_code);
      if (selected) {
        territoryName.value = selected.name;
        parentRegionCode.value = selected.parent_code || "";
      }
    } else if (document.territory_level === "region" && document.territory_code) {
      const selected = regionOptions.value.find(item => item.code === document.territory_code);
      territoryName.value = selected?.name || "";
    }
  } catch (e) {
    classificationError.value = e instanceof Error ? e.message : "Не удалось загрузить справочник территорий";
  }
}
async function searchClassificationTerritories() {
  territoryCode.value = null;
  territoryName.value = "";
  const query = territoryQuery.value.trim();
  if (query.length < 2) { territoryOptions.value = []; return; }
  const level = territoryLevel.value === "region" ? "region" : "municipality";
  if (level === "municipality" && !parentRegionCode.value) {
    classificationError.value = "Сначала выберите регион для муниципального документа.";
    territoryOptions.value = [];
    return;
  }
  try {
    territoryOptions.value = await api.territories(level, query, level === "municipality" ? parentRegionCode.value : undefined);
    classificationError.value = "";
  } catch (e) {
    classificationError.value = e instanceof Error ? e.message : "Не удалось найти территорию";
  }
}
function selectClassificationTerritory(item: Territory) {
  territoryCode.value = item.code;
  territoryName.value = item.name;
  territoryQuery.value = item.name;
  territoryOptions.value = [];
  classificationError.value = "";
}
async function saveClassification() {
  if (!editingDocumentId.value) return;
  if ((territoryLevel.value === "region" || territoryLevel.value === "municipality") && !territoryCode.value) {
    classificationError.value = "Выберите территорию из официального справочника.";
    return;
  }
  classificationSaving.value = true;
  classificationError.value = "";
  try {
    await api.updateDocumentApplicability(editingDocumentId.value, {
      territory_level: territoryLevel.value,
      territory_code: territoryLevel.value === "federal" ? "RU" : territoryLevel.value === "unknown" ? null : territoryCode.value,
      topics: topicsText.value.split("\n").map(value => value.trim()).filter(Boolean),
      legal_forms: legalForms.value,
      procurement_law: lawCode.value,
      law_code: lawCode.value,
    });
    editingDocumentId.value = null;
    await load();
  } catch (e) {
    classificationError.value = e instanceof Error ? e.message : "Не удалось сохранить классификацию документа";
  } finally {
    classificationSaving.value = false;
  }
}

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [sourceRows, documentRows] = await Promise.all([api.legislationSources(), api.legalDocuments()]);
    sources.value = sourceRows;
    documents.value = documentRows;
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось загрузить мониторинг";
  } finally {
    loading.value = false;
  }
}

async function syncNow() {
  syncing.value = true;
  error.value = "";
  syncMessage.value = "";
  try {
    const result = await api.syncLegislation();
    const rows = result.results;
    const created = rows.reduce((sum, item) => sum + (item.items_created ?? 0), 0);
    const failed = rows.filter((item) => item.status !== "success");
    syncMessage.value = !rows.length
      ? "Нет активных автоматических источников. RSS-ленты временно приостановлены после проверки доступности."
      : failed.length
        ? `Проверка завершена. Новых публикаций: ${created}. Ошибок: ${failed.length}. ${failed.map(item => item.error || item.source).join("; ")}`
        : `Проверка завершена. Новых публикаций: ${created}. Всего проверено источников: ${rows.length}.`;
    await load();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Ошибка синхронизации";
  } finally {
    syncing.value = false;
  }
}

async function toggleSource(source: LawSource) {
  error.value = "";
  syncMessage.value = "";
  try {
    await api.updateLawSource(source.id, { is_enabled: !source.is_enabled });
    syncMessage.value = source.is_enabled ? "Автопроверка источника приостановлена." : "Источник включён. Первая проверка запланирована.";
    await load();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось изменить источник";
  }
}
async function changeInterval(source: LawSource, event: Event) {
  const value = Number((event.target as HTMLSelectElement).value);
  if (!Number.isInteger(value) || value < 30) return;
  error.value = "";
  try {
    await api.updateLawSource(source.id, { polling_interval_minutes: value });
    await load();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось изменить расписание";
  }
}
async function changeSourceScope(source: LawSource, event: Event) {
  const value = (event.target as HTMLSelectElement).value as "unknown" | "federal";
  if (value === source.default_territory_level) return;
  error.value = "";
  try {
    await api.updateLawSource(source.id, {
      default_territory_level: value,
      default_territory_code: value === "federal" ? "RU" : null,
    });
    syncMessage.value = "Территориальный охват источника обновлён. Ранее размеченные вручную публикации не изменены.";
    await load();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось изменить территориальный охват";
  }
}
function sourceScopeLabel(source: LawSource) {
  if (source.default_territory_level === "federal") return "Федеральный";
  if (source.default_territory_level === "region") return "Региональный · " + (source.default_territory_code || "код не указан");
  if (source.default_territory_level === "municipality") return "Муниципальный · " + (source.default_territory_code || "код не указан");
  return "Требует уточнения";
}
function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString("ru-RU", { dateStyle: "medium", timeStyle: "short" }) : "Пока не было";
}
function sourceState(source: LawSource) {
  if (!source.is_enabled) return source.access_mode === "manual" ? "Ручной источник" : source.last_error ? "Приостановлен после ошибки" : "Автопроверка приостановлена";
  if (source.last_error) return "Ошибка последней проверки";
  if (source.last_success_at) return "Последняя проверка успешна";
  return "Ожидает первой проверки";
}
function sourceStateClass(source: LawSource) {
  if (!source.is_enabled) return "";
  if (source.last_error) return "failed";
  if (!source.last_success_at) return "";
  return "ok";
}
function intervalLabel(minutes: number) {
  if (minutes < 60) return `примерно раз в ${minutes} мин.`;
  const hours = minutes / 60;
  return Number.isInteger(hours) ? `примерно раз в ${hours} ч.` : `примерно раз в ${minutes} мин.`;
}
function publicationLabel(document: LegalDocument) {
  if (document.document_type === "official_news") return "Новость ведомства";
  if (document.document_type === "normative_acts") return "Нормативный акт · статус требует проверки";
  return "Материал источника";
}

onMounted(load);
</script>

<template>
  <section class="legislation-panel">
    <div class="section-heading legislation-heading">
      <div>
        <p class="eyebrow">ПРАВОВОЙ МОНИТОРИНГ</p>
        <h2>Источники и публикации</h2>
      </div>
      <button v-if="canSync" class="primary-button compact" :disabled="syncing || loading" @click="syncNow">
        {{ syncing ? "Проверяем…" : "Проверить сейчас" }}
      </button>
    </div>

    <nav class="legislation-tabs" aria-label="Разделы правового мониторинга">
      <button :class="{ active: activePanel === 'sources' }" @click="activePanel = 'sources'">Источники <span>{{ sources.length }}</span></button>
      <button :class="{ active: activePanel === 'publications' }" @click="activePanel = 'publications'">Публикации <span>{{ documents.length }}</span></button>
    </nav>

    <div v-if="activePanel === 'sources'">
    <div class="how-it-works panel">
      <div class="how-title">Как это работает</div>
      <div class="how-steps">
        <div><span class="step-number">01</span><p><strong>Источник</strong><br>Система получает ленту официального ведомства по разрешённому адресу.</p></div>
        <div><span class="step-number">02</span><p><strong>Проверка</strong><br>Автоматически — по расписанию источника. Кнопка выше запускает проверку вручную.</p></div>
        <div><span class="step-number">03</span><p><strong>Публикация</strong><br>Новые записи сохраняются один раз и появляются ниже со ссылкой на первоисточник.</p></div>
      </div>
      <p class="how-limit">Важно: сейчас BMS собирает заголовки и краткие описания. Полный текст НПА, сравнение редакций и оценка влияния на конкретный бизнес — следующие этапы разработки.</p>
    </div>

    <p v-if="syncMessage" class="success sync-feedback">{{ syncMessage }}</p>
    <p v-if="error" class="error sync-feedback">{{ error }}</p>

    <div class="section-heading source-section-heading">
      <h3>Реестр источников</h3>
      <span class="count">{{ sources.length }}</span>
    </div>
    <div v-if="loading" class="panel muted loading-state">Загрузка источников…</div>
    <div v-else class="source-grid">
      <article v-for="source in sources" :key="source.id" class="panel source-card">
        <div class="source-top">
          <span class="source-dot" :class="{ enabled: source.is_enabled, failed: source.is_enabled && !!source.last_error, ok: source.is_enabled && !!source.last_success_at && !source.last_error }"></span>
          <span class="source-kind">{{ source.content_class === "official_news" ? "ОФИЦИАЛЬНЫЕ НОВОСТИ" : "НОРМАТИВНЫЕ АКТЫ" }}</span>
          <span class="source-state" :class="sourceStateClass(source)">{{ sourceState(source) }}</span>
        </div>
        <h3>{{ source.name }}</h3>
        <p class="muted source-owner">{{ source.owner }}</p>
        <div class="source-meta">
          <div><span>Автопроверка</span><strong>{{ source.is_enabled ? intervalLabel(source.polling_interval_minutes) : source.last_error ? "Приостановлена" : "Не настроена" }}</strong></div>
          <div><span>Территория публикаций</span><strong>{{ sourceScopeLabel(source) }}</strong></div>
          <div><span>Последняя успешная</span><strong>{{ formatDate(source.last_success_at) }}</strong></div>
          <div><span>Последняя попытка</span><strong>{{ formatDate(source.last_checked_at) }}</strong></div>
        </div>
        <p v-if="source.is_enabled && source.last_error" class="source-error">{{ source.last_error }}</p>
        <details v-else-if="canSync && source.last_error" class="source-diagnostics">
          <summary>Диагностика последней неудачной попытки</summary>
          <p>{{ source.last_error }}</p>
        </details>
        <div v-if="canSync && ['rss', 'html', 'pravo_consolidated'].includes(source.access_mode)" class="source-controls">
          <label>Интервал
            <select :value="source.polling_interval_minutes" @change="changeInterval(source, $event)">
              <option :value="60">1 час</option><option :value="180">3 часа</option><option :value="360">6 часов</option><option :value="720">12 часов</option><option :value="1440">24 часа</option>
            </select>
          </label>
          <label>Охват по умолчанию
            <select :value="source.default_territory_level" @change="changeSourceScope(source, $event)">
              <option value="unknown">Требует уточнения</option>
              <option value="federal">Федеральный</option>
              <option v-if="source.default_territory_level === 'region'" value="region" disabled>Региональный · {{ source.default_territory_code }}</option>
              <option v-if="source.default_territory_level === 'municipality'" value="municipality" disabled>Муниципальный · {{ source.default_territory_code }}</option>
            </select>
          </label>
          <button class="secondary-button compact" type="button" @click="toggleSource(source)">{{ source.is_enabled ? "Приостановить" : "Включить" }}</button>
        </div>
        <a :href="source.website_url" target="_blank" rel="noopener noreferrer">Открыть первоисточник ↗</a>
      </article>
    </div>

    </div>

    <div v-else>
    <div class="section-heading documents-heading">
      <div><h3>Последние публикации</h3><p class="muted documents-subtitle">Полученные материалы. Наличие новости само по себе не означает изменение закона.</p></div>
      <span class="count">{{ documents.length }}</span>
    </div>
    <div v-if="!loading && !documents.length" class="panel empty-documents">
      <strong>Пока нет полученных публикаций</strong>
      <p class="muted">Автоматический сбор нормативных актов и отраслевых источников ещё настраивается. Общие новости ведомств не считаются персональными изменениями для бизнеса.</p>
    </div>
    <div v-else class="document-list">
      <article v-for="document in documents" :key="document.id" class="panel document-card">
        <div class="document-meta">
          <span>{{ document.source_name }}</span>
          <span>{{ formatDate(document.published_at) }}</span>
        </div>
        <h3><a :href="document.document_url" target="_blank" rel="noopener noreferrer">{{ document.title }}</a></h3>
        <p v-if="document.summary" class="muted">{{ document.summary }}</p>
        <span class="document-class">{{ publicationLabel(document) }}</span>
        <details v-if="canSync" class="document-classification">
          <summary @click="openClassification(document)">Настроить применимость</summary>
          <form v-if="editingDocumentId === document.id" class="classification-form" @submit.prevent="saveClassification">
            <label>Территория действия
              <select v-model="territoryLevel" @change="territoryCode=null;territoryName='';territoryQuery='';territoryOptions=[];parentRegionCode=''">
                <option value="unknown">Требует уточнения</option>
                <option value="federal">Федеральная</option>
                <option value="region">Региональная</option>
                <option value="municipality">Муниципальная</option>
              </select>
            </label>
            <template v-if="territoryLevel === 'region' || territoryLevel === 'municipality'">
              <label v-if="territoryLevel === 'municipality'">Регион
                <select v-model="parentRegionCode" @change="territoryCode=null;territoryName='';territoryQuery='';territoryOptions=[]">
                  <option value="">Выберите регион</option>
                  <option v-for="region in regionOptions" :key="region.code" :value="region.code">{{ region.name }}</option>
                </select>
              </label>
              <label>Найти территорию
                <input v-model="territoryQuery" placeholder="Введите название" @input="searchClassificationTerritories" />
              </label>
              <div v-if="territoryName" class="field-hint">Выбрано: {{ territoryName }} · {{ territoryCode }}</div>
              <div v-if="territoryOptions.length" class="classification-options">
                <button v-for="item in territoryOptions" :key="item.code" type="button" @click="selectClassificationTerritory(item)">{{ item.name }} <small>{{ item.code }}</small></button>
              </div>
            </template>
            <label>Темы · по одной в строке<textarea v-model="topicsText" rows="3" placeholder="например: закупки&#10;налоги"/></label>
            <div class="classification-checks"><span>Организационные формы</span><label><input v-model="legalForms" type="checkbox" value="IP"/> ИП</label><label><input v-model="legalForms" type="checkbox" value="LEGAL_ENTITY"/> Юридическое лицо</label></div>
            <label>Код закона
              <select v-model="lawCode"><option :value="null">Не относится / не указано</option><option value="44_fz">44-ФЗ</option><option value="223_fz">223-ФЗ</option></select>
            </label>
            <p v-if="classificationError" class="error">{{ classificationError }}</p>
            <div class="classification-actions"><button type="button" class="text-button" @click="editingDocumentId=null">Отмена</button><button type="submit" class="secondary-button" :disabled="classificationSaving">{{ classificationSaving ? "Сохраняем…" : "Сохранить классификацию" }}</button></div>
          </form>
        </details>
      </article>
    </div>
    </div>
  </section>
</template>

<style scoped>
.legislation-panel { margin-top:28px; }
.legislation-heading { align-items:center; }
.legislation-heading h2 { margin:0; }
.legislation-tabs { display:flex; gap:5px; padding:5px; border:1px solid var(--line); border-radius:12px; background:var(--surface); width:max-content; max-width:100%; margin:14px 0 18px; }
.legislation-tabs button { display:flex; align-items:center; gap:8px; min-height:34px; padding:0 12px; border:1px solid transparent; border-radius:8px; background:transparent; color:var(--muted); font:inherit; font-size:12px; cursor:pointer; }
.legislation-tabs button.active { background:var(--surface-2); border-color:var(--line); color:var(--text); }
.legislation-tabs button span { min-width:18px; padding:2px 5px; border-radius:6px; background:var(--bg); color:var(--muted); font-size:10px; text-align:center; }
.how-it-works { padding:18px 20px; margin:14px 0 22px; }
.how-title { font-size:13px; font-weight:700; margin-bottom:13px; }
.how-steps { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px; }
.how-steps>div { display:flex; align-items:flex-start; gap:10px; min-width:0; }
.step-number { flex:0 0 auto; font-size:10px; font-weight:750; color:var(--muted); padding-top:2px; }
.how-steps p { margin:0; font-size:12px; line-height:1.55; color:var(--muted); }
.how-steps strong { color:var(--text); }
.how-limit { border-top:1px solid var(--line); padding-top:12px; margin:14px 0 0; color:var(--muted); font-size:11px; line-height:1.5; }
.sync-feedback { margin:10px 0; font-size:12px; }
.source-section-heading { margin:0 0 12px; }
.source-section-heading h3,.documents-heading h3 { margin:0; font-size:14px; }
.source-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px; }
.source-card { padding:18px; min-width:0; }
.source-top,.document-meta { display:flex; flex-wrap:wrap; align-items:center; gap:8px 12px; }
.source-top { margin-bottom:12px; }
.source-dot { width:7px; height:7px; border-radius:50%; background:var(--muted); flex:0 0 auto; }
.source-dot.enabled { background:#d3a54c; }
.source-dot.failed { background:#e16f6f; }\n.source-dot.ok { background:#35b779; }
.source-kind,.document-class { font-size:10px; letter-spacing:.045em; color:var(--muted); }
.source-state { margin-left:auto; font-size:10px; color:var(--muted); }
.source-state.ok { color:#35b779; }
.source-state.failed { color:#e16f6f; }
.source-card h3 { margin:0 0 5px; font-size:15px; line-height:1.4; }
.source-owner { margin:0 0 14px; font-size:12px; }
.source-meta { display:grid; gap:8px; margin-bottom:12px; }
.source-meta>div { display:flex; justify-content:space-between; align-items:baseline; gap:10px; font-size:11px; }
.source-meta span { color:var(--muted); }
.source-meta strong { text-align:right; font-size:11px; font-weight:550; }
.source-diagnostics { margin:0 0 12px; color:var(--muted); font-size:11px; }
.source-diagnostics summary { cursor:pointer; }
.source-diagnostics p { margin:7px 0 0; padding:9px 10px; border-radius:8px; background:#e16f6f12; color:#e88a8a; line-height:1.45; overflow-wrap:anywhere; }
.source-error { padding:9px 10px; margin:0 0 12px; border-radius:8px; background:#e16f6f12; color:#e88a8a; font-size:11px; line-height:1.45; overflow-wrap:anywhere; }
.source-card a,.document-card h3 a { color:inherit; text-decoration:none; }
.source-card a { font-size:12px; }
.documents-heading { margin:26px 0 12px; justify-content:space-between; }
.documents-heading h3 { margin:0; }
.documents-subtitle { margin:4px 0 0; font-size:11px; }
.document-list { display:grid; gap:10px; }
.document-card { padding:16px 18px; }
.document-meta { justify-content:space-between; color:var(--muted); font-size:11px; }
.document-card h3 { font-size:14px; line-height:1.45; margin:9px 0 5px; }
.document-card p { font-size:12px; line-height:1.5; margin:0 0 10px; }
.empty-documents { padding:20px; }
.empty-documents p { margin:7px 0 0; max-width:780px; font-size:12px; line-height:1.55; }
@media(max-width:700px) {
  .source-grid { grid-template-columns:1fr; }
  .legislation-heading { align-items:flex-start; flex-direction:column; }
  .legislation-tabs { width:100%; }
  .legislation-tabs button { flex:1; justify-content:center; }
  .legislation-heading .primary-button { width:100%; }
  .how-steps { grid-template-columns:1fr; gap:12px; }
  .how-it-works { padding:16px; }
}

.source-controls{display:flex;flex-wrap:wrap;align-items:end;justify-content:space-between;gap:10px;margin:12px 0}.source-controls label{display:grid;flex:1 1 115px;min-width:0;gap:5px;font-size:10px;color:var(--muted)}.source-controls select{width:100%;min-width:0;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--text);padding:7px 9px;font:inherit;font-size:11px}

.document-classification{margin-top:12px;border-top:1px solid var(--line);padding-top:10px;font-size:12px}
.document-classification summary{cursor:pointer;color:var(--text);font-weight:600}
.classification-form{display:grid;gap:10px;margin-top:12px}
.classification-form label{display:grid;gap:5px;color:var(--muted);font-size:11px}
.classification-form input:not([type=checkbox]),.classification-form select,.classification-form textarea{width:100%;min-width:0;padding:8px 9px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit;font-size:12px}
.classification-form textarea{resize:vertical}
.classification-options{display:grid;gap:4px;max-height:160px;overflow:auto}
.classification-options button{display:flex;justify-content:space-between;gap:10px;padding:7px 9px;border:1px solid var(--line);border-radius:7px;background:var(--surface);color:var(--text);text-align:left;font-size:11px}
.classification-options small{color:var(--muted)}
.classification-checks{display:flex;align-items:center;gap:12px;flex-wrap:wrap;font-size:11px;color:var(--muted)}
.classification-checks label{display:flex;align-items:center;gap:5px}
.classification-actions{display:flex;justify-content:flex-end;align-items:center;gap:12px}
</style>
