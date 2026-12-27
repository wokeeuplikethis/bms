<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";
import OkvedEditor from "./OkvedEditor.vue";
import Okpd2Editor from "./Okpd2Editor.vue";
import BmsIcon from "./BmsIcon.vue";
import { api, type Business, type BusinessFeedItem, type LegalChunkSearchResult, type LegalChangeItem, type ProcurementProfile, type ProcurementFeed, type RiskFeed, type RiskItem } from "../services/api";
import TodayPanel from "./TodayPanel.vue";
import TasksDeadlinesPanel from "./TasksDeadlinesPanel.vue";
import { useBusinessSignals } from "../composables/useBusinessSignals";

type Section = "today" | "changes" | "orders" | "risks" | "tasks" | "search" | "digest" | "profile";
const props = defineProps<{ business: Business; initialSection?: Section }>();
const emit = defineEmits<{ edit: [] }>();
const router = useRouter();
const sections: { id: Section; title: string; icon: string }[] = [
  { id: "today", title: "Сегодня", icon: "sun" },
  { id: "changes", title: "Изменения", icon: "activity" },
  { id: "orders", title: "Закупки", icon: "orders" },
  { id: "risks", title: "Риски", icon: "risks" },
  { id: "tasks", title: "Задачи и сроки", icon: "calendar-clock" },
  { id: "search", title: "Поиск", icon: "search" },
  { id: "digest", title: "Отчёты", icon: "file-chart-column" },
  { id: "profile", title: "Мой бизнес", icon: "settings" },
];
const primarySections = sections.slice(0, 4);
const moreSections = sections.slice(4);
const activeSection = ref<Section>(props.initialSection || "today");
const navCollapsed = ref(false);
const mobileMoreOpen = ref(false);
const routeBySection: Record<Section, string> = { today:"/today", changes:"/changes", orders:"/procurement", risks:"/risks", tasks:"/tasks", search:"/search", digest:"/reports", profile:"/business" };
function selectSection(section: Section) {
  activeSection.value = section;
  mobileMoreOpen.value = false;
  const path = routeBySection[section];
  if (router.currentRoute.value.path !== path) void router.push(path);
}
watch(() => props.initialSection, section => { if (section) activeSection.value = section; });

const { signals, loading: signalsLoading, error: signalsError, dataStatus: todayDataStatus, newThisWeek: todayNewThisWeek, load: loadSignals, reset: resetSignals } = useBusinessSignals(() => props.business.id);
const feedItems = ref<BusinessFeedItem[]>([]);
const feedLoading = ref(true);
const feedError = ref("");
const legalChanges = ref<LegalChangeItem[]>([]);
const changesLoading = ref(true);
const changesError = ref("");

const emptyProfile = (): ProcurementProfile => ({
  business_id: props.business.id,
  okpd2_codes: [],
  procurement_law: "both",
  participation_status: "unknown",
  min_amount: null,
  max_amount: null,
  experience_years: null,
});
const procurement = ref<ProcurementProfile>(emptyProfile());
const minAmountText = ref("");
const maxAmountText = ref("");
const experienceText = ref("");
const profileLoading = ref(true);
const profileSaving = ref(false);
const profileError = ref("");
const profileSaved = ref(false);

const searchQuery = ref("");
const searchLaw = ref<"all" | "44_fz" | "223_fz">("all");
const searchStatus = ref<"in_force" | "future" | "expired" | "all">("in_force");
const searchArticle = ref("");
const searchValidFrom = ref("");
const searchValidTo = ref("");
const searchResults = ref<LegalChunkSearchResult[]>([]);
const searchLoading = ref(false);
const searchError = ref("");
const searched = ref(false);
const procurementFeed = ref<ProcurementFeed | null>(null);
const procurementLoading = ref(false);
const procurementError = ref("");
const riskFeed = ref<RiskFeed | null>(null);
const riskLoading = ref(false);
const riskError = ref("");
const digestExporting = ref(false);
const digestExportFormat = ref<"csv" | "xlsx" | "pdf">("xlsx");
const digestExportError = ref("");
const weeklyFeedItems = computed(() => {
  const cutoff = Date.now() - 7 * 24 * 60 * 60 * 1000;
  return feedItems.value.filter((item) => new Date(item.published_at || item.first_seen_at).getTime() >= cutoff);
});
const weeklyProcurementItems = computed(() => {
  const cutoff = Date.now() - 7 * 24 * 60 * 60 * 1000;
  return (procurementFeed.value?.items || []).filter((item) => item.published_at && new Date(item.published_at).getTime() >= cutoff);
});

async function loadLegalChanges() {
  changesLoading.value = true;
  changesError.value = "";
  try {
    legalChanges.value = await api.businessLegalChanges(props.business.id);
  } catch (error) {
    changesError.value = error instanceof Error ? error.message : "Не удалось загрузить изменения законодательства";
  } finally {
    changesLoading.value = false;
  }
}

async function loadFeed() {
  feedLoading.value = true;
  feedError.value = "";
  try {
    feedItems.value = await api.businessFeed(props.business.id);
  } catch (error) {
    feedError.value = error instanceof Error ? error.message : "Не удалось загрузить персональную ленту";
  } finally {
    feedLoading.value = false;
  }
}

async function refreshApplicability() {
  await loadFeed();
  await loadSignals();
}

async function loadProcurementProfile() {
  profileLoading.value = true;
  profileError.value = "";
  try {
    procurement.value = await api.procurementProfile(props.business.id);
    minAmountText.value = procurement.value.min_amount?.toString() ?? "";
    maxAmountText.value = procurement.value.max_amount?.toString() ?? "";
    experienceText.value = procurement.value.experience_years?.toString() ?? "";
  } catch (error) {
    profileError.value = error instanceof Error ? error.message : "Не удалось загрузить профиль закупок";
  } finally {
    profileLoading.value = false;
  }
}

async function saveProcurementProfile() {
  profileError.value = "";
  profileSaved.value = false;
  const parseAmount = (value: string) => value.trim() ? Number(value.replace(",", ".")) : null;
  const min = parseAmount(minAmountText.value);
  const max = parseAmount(maxAmountText.value);
  const years = experienceText.value.trim() ? Number(experienceText.value) : null;
  if ((min !== null && (!Number.isFinite(min) || min < 0)) || (max !== null && (!Number.isFinite(max) || max < 0))) {
    profileError.value = "Укажите корректный диапазон сумм.";
    return;
  }
  if (min !== null && max !== null && min > max) {
    profileError.value = "Минимальная сумма не может превышать максимальную.";
    return;
  }
  if (years !== null && (!Number.isInteger(years) || years < 0 || years > 80)) {
    profileError.value = "Опыт укажите целым числом от 0 до 80 лет.";
    return;
  }
  const codes = [...new Set(procurement.value.okpd2_codes.map((code) => code.trim()).filter(Boolean))];
  profileSaving.value = true;
  try {
    procurement.value = await api.saveProcurementProfile(props.business.id, {
      okpd2_codes: codes,
      procurement_law: procurement.value.procurement_law,
      participation_status: procurement.value.participation_status,
      min_amount: min,
      max_amount: max,
      experience_years: years,
    });
    profileSaved.value = true;
    await refreshApplicability();
  } catch (error) {
    profileError.value = error instanceof Error ? error.message : "Не удалось сохранить профиль закупок";
  } finally {
    profileSaving.value = false;
  }
}

async function loadProcurementNotices() {
  procurementLoading.value = true;
  procurementError.value = "";
  try {
    procurementFeed.value = await api.procurementNotices(props.business.id);
  } catch (error) {
    procurementError.value = error instanceof Error ? error.message : "Не удалось загрузить закупки";
  } finally {
    procurementLoading.value = false;
  }
}

async function exportWeeklyDigest() {
  digestExporting.value = true;
  digestExportError.value = "";
  try {
    const blob = await api.downloadWeeklyDigestFormat(props.business.id, digestExportFormat.value);
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "bms-weekly-digest." + digestExportFormat.value;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  } catch (error) {
    digestExportError.value = error instanceof Error ? error.message : "Не удалось выгрузить дайджест";
  } finally {
    digestExporting.value = false;
  }
}

async function loadRisks() {
  riskLoading.value = true;
  riskError.value = "";
  try {
    riskFeed.value = await api.businessRisks(props.business.id);
  } catch (error) {
    riskError.value = error instanceof Error ? error.message : "Не удалось рассчитать риски";
  } finally {
    riskLoading.value = false;
  }
}

function riskSeverityLabel(severity: RiskItem["severity"]) {
  return severity === "critical" ? "Срочно" : severity === "high" ? "Высокий" : severity === "medium" ? "Средний" : severity === "low" ? "Низкий" : "Информация";
}

async function runSearch() {
  if (searchQuery.value.trim().length < 2) {
    searchError.value = "Введите минимум два символа.";
    return;
  }
  searchLoading.value = true;
  searchError.value = "";
  searched.value = true;
  try {
    searchResults.value = await api.searchLegalText(props.business.id, searchQuery.value.trim(), { law: searchLaw.value, status: searchStatus.value, article: searchArticle.value.trim(), valid_from: searchValidFrom.value, valid_to: searchValidTo.value });
  } catch (error) {
    searchError.value = error instanceof Error ? error.message : "Не удалось выполнить поиск";
  } finally {
    searchLoading.value = false;
  }
}

function formatDate(value: string) {
  return new Date(value).toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" });
}
function formatSection(path: string) {
  const article = path.match(/article:(\d+(?:\.\d+)?)/)?.[1];
  const part = path.match(/:part:(\d+)/)?.[1];
  const paragraph = path.match(/:paragraph:(\d+)/)?.[1];
  if (!article) return "Раздел документа";
  return ["Статья " + article, part ? "часть " + part : "", paragraph ? "пункт " + paragraph : ""].filter(Boolean).join(", ");
}
function changeTitle(item: LegalChangeItem) {
  return item.change_type === "added" ? "Добавлен фрагмент текста"
    : item.change_type === "repealed" ? "Фрагмент не найден в новой редакции"
    : item.change_type === "moved" ? "Положение перенесено или перенумеровано"
    : "Изменён текст положения";
}
function changeExplanation(item: LegalChangeItem) {
  if (item.change_type === "added") return "В новой редакции обнаружен текст, которого система не нашла в предыдущей. Это ещё не означает, что появилась новая обязанность.";
  if (item.change_type === "repealed") return "В новой редакции не найден соответствующий фрагмент старого текста. Это не доказывает отмену нормы: её могли перенести, перенумеровать или изложить иначе.";
  if (item.change_type === "moved") return "Похожий фрагмент найден в другой структурной части закона. Система предполагает перенос или перенумерацию; правовой смысл ещё нужно проверить.";
  return "Формулировка положения отличается от предыдущей редакции. Чтобы понять правовой смысл, нужно сопоставить оба текста.";
}
function effectiveLabel(item: LegalChangeItem) {
  if (item.effective_state === "future") return item.effective_from
    ? "Ещё не действует · вступит в силу " + formatDate(item.effective_from)
    : "Ещё не действует";
  if (item.effective_state === "in_force") return item.effective_from
    ? "Действует с " + formatDate(item.effective_from)
    : "Действует";
  return "Дата вступления в силу не подтверждена";
}
function formatVersionLabel(value: string | null) {
  if (!value) return "Редакция не указана";
  const match = value.match(/^\s*(\d+)\.\s*на\s*\d{2}\.\d{2}\.\d{4}\s*\((№\s*\d+-ФЗ\s*от\s*\d{2}\.\d{2}\.\d{4})\),?\s*(?:не вступившая в силу редакция)?\s*$/i);
  if (match) return "Редакция № " + match[1] + " · основание: Федеральный закон " + match[2];
  return value.replace(/,?\s*не вступившая в силу редакция\s*$/i, "");
}
function documentStatus(item: BusinessFeedItem) {
  if (item.legal_status === "informational") return "Информационная публикация";
  if (item.legal_status === "unverified") return "Юридический статус не проверен";
  return "Требуется проверка статуса";
}
function formatMoney(value: number | null) {
  if (value === null) return "Без ограничения";
  return new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB", maximumFractionDigits: 0 }).format(value);
}

async function loadWorkspace() {
  resetSignals();
  await Promise.all([loadFeed(), loadLegalChanges(), loadProcurementProfile()]);
  await loadSignals();
}
onMounted(loadWorkspace);
watch(() => props.business, loadWorkspace, { deep: true });
watch(activeSection, (section) => { if (section === "orders" || section === "digest") loadProcurementNotices(); if (section === "risks" || section === "digest") loadRisks(); if (section === "today" || section === "tasks") loadSignals(); });
</script>

<template>
  <div class="owner-dashboard" :class="{ 'nav-collapsed': navCollapsed }">
    <header class="owner-heading">
      <div>
        <p class="eyebrow">РАБОЧЕЕ ПРОСТРАНСТВО</p>
        <h1>{{ business.display_name }}</h1>
        <p class="muted owner-intro">Персональный мониторинг законодательства и государственных закупок.</p>
      </div>
      <button class="secondary-button" @click="emit('edit')">Профиль бизнеса</button>
    </header>

    <section class="panel owner-business">
      <div class="owner-business-main">
        <div class="owner-business-label">ВАШ ПРОФИЛЬ</div>
        <div class="owner-business-meta">
          <span>{{ business.legal_form === "IP" ? "ИП" : "Юридическое лицо" }}</span>
          <span>{{ business.tax_regime === "USN" ? "УСН" : business.tax_regime || "Налоговый режим не указан" }}</span>
          <span>{{ [business.region_code, business.municipality].filter(Boolean).join(" · ") || "Регион не указан" }}</span>
          <span>{{ business.has_employees === null ? "Сотрудники не указаны" : business.has_employees ? "Есть сотрудники" : "Без сотрудников" }}</span>
        </div>
      </div>
      <div class="owner-business-action">
        <span class="owner-status-dot"></span>
        <span>Профиль бизнеса сохранён</span>
      </div>
    </section>

    <nav class="owner-nav" :class="{ collapsed: navCollapsed }" aria-label="Разделы BMS">
      <button class="owner-nav-toggle owner-nav-desktop-only" type="button" :title="navCollapsed ? 'Развернуть меню' : 'Свернуть меню'" :aria-label="navCollapsed ? 'Развернуть меню' : 'Свернуть меню'" @click="navCollapsed = !navCollapsed"><BmsIcon :name="navCollapsed ? 'chevron-right' : 'chevron-left'" :size="17" /><span class="owner-nav-label">{{ navCollapsed ? "Развернуть" : "Свернуть" }}</span></button>
      <button v-for="section in sections" :key="'desktop-' + section.id" class="owner-nav-desktop-only" :class="{ active: activeSection === section.id }" @click="selectSection(section.id)">
        <span class="owner-nav-icon"><BmsIcon :name="section.icon" :size="19" :stroke-width="1.85" /></span><span class="owner-nav-label">{{ section.title }}</span>
      </button>
      <button v-for="section in primarySections" :key="'mobile-' + section.id" class="owner-nav-mobile-only" :class="{ active: activeSection === section.id }" @click="selectSection(section.id)">
        <span class="owner-nav-icon"><BmsIcon :name="section.icon" :size="19" :stroke-width="1.85" /></span><span class="owner-nav-label">{{ section.title }}</span>
      </button>
      <div class="owner-nav-more-wrap owner-nav-mobile-only">
        <button class="owner-nav-more" :class="{ active: moreSections.some(section => activeSection === section.id) }" type="button" :aria-expanded="mobileMoreOpen" @click="mobileMoreOpen = !mobileMoreOpen">
          <span class="owner-nav-icon"><BmsIcon name="more-horizontal" :size="19" /></span><span class="owner-nav-label">Ещё</span>
        </button>
        <div v-if="mobileMoreOpen" class="owner-nav-more-menu">
          <button v-for="section in moreSections" :key="section.id" type="button" :class="{ active: activeSection === section.id }" @click="selectSection(section.id)">
            <BmsIcon :name="section.icon" :size="17" /><span>{{ section.title }}</span>
          </button>
        </div>
      </div>
    </nav>

    <TodayPanel v-if="activeSection === 'today'" :signals="signals" :data-status="todayDataStatus" :new-this-week="todayNewThisWeek" :loading="signalsLoading" :error="signalsError" @open-tasks="selectSection('tasks')" />
    <TasksDeadlinesPanel v-else-if="activeSection === 'tasks'" :business-id="business.id" :signals="signals" :loading="signalsLoading" :error="signalsError" @refresh="loadSignals" />

    <section v-else-if="activeSection === 'changes'" class="owner-section">
      <div class="owner-section-heading">
        <div>
          <p class="eyebrow">ПРАВОВОЙ МОНИТОРИНГ</p>
          <h2>Что изменилось для вашего бизнеса</h2>
          <p class="owner-coverage-note">Обнаруженные различия редакций 44-ФЗ/223-ФЗ показываются отдельно от новостей. Автоматический diff не считается юридическим заключением, пока не проверен.</p>
        </div>
        <span class="owner-count">{{ legalChanges.length }} обнаруженных изменений</span>
      </div>
      <div v-if="changesLoading" class="panel owner-empty">Проверяем сохранённые редакции законодательства…</div>
      <p v-else-if="changesError" class="error">{{ changesError }}</p>
      <div v-else-if="legalChanges.length" class="owner-document-list">
        <article v-for="item in legalChanges" :key="item.id" class="panel owner-document owner-change-card">
          <div class="owner-document-meta">
            <span class="owner-document-category">{{ item.document_title }}</span>
            <span>{{ item.is_verified ? "Проверено" : "Автоматическое обнаружение" }}</span>
          </div>
          <h3>{{ changeTitle(item) }} · {{ item.previous_section_path ? formatSection(item.previous_section_path) + " → " : "" }}{{ formatSection(item.section_path) }}</h3>
          <p class="owner-document-summary">{{ changeExplanation(item) }}</p>
          <div class="owner-change-impact">
            <strong>Что это означает для бизнеса</strong>
            <p>Влияние на ваш бизнес пока не определено. Автоматическое сравнение показывает различия в тексте, но не устанавливает само по себе новые обязанности, круг затронутых организаций или необходимые действия.</p>
          </div>
          <div class="owner-change-effective" :class="{ future: item.effective_state === 'future', current: item.effective_state === 'in_force' }">
            <BmsIcon :name="item.effective_state === 'future' ? 'calendar' : item.effective_state === 'in_force' ? 'check-circle' : 'calendar' " :size="15" />
            <span>{{ effectiveLabel(item) }}</span>
          </div>
          <div class="owner-change-verification" :class="{ verified:item.is_verified }">
            <BmsIcon :name="item.review_status === 'confirmed' ? 'shield-check' : 'alert-circle'" :size="14" />
            {{ item.review_status === "confirmed" ? "Изменение подтверждено проверкой" : item.review_status === "rejected" ? "Автоматический результат отклонён" : "Требуется проверка содержания и правового смысла" }}
            <template v-if="item.reviewed_at"> · {{ formatDate(item.reviewed_at) }}</template>
          </div>
          <p v-if="item.review_note" class="owner-verification-note">{{ item.review_note }}</p>
          <details v-if="item.before_text || item.after_text" class="owner-change-details">
            <summary>Посмотреть, что именно изменилось</summary>
            <div v-if="item.before_text"><strong>Было в предыдущей редакции</strong><p>{{ item.before_text }}</p></div>
            <div v-if="item.after_text"><strong>Стало в новой редакции</strong><p>{{ item.after_text }}</p></div>
            <p v-if="item.change_type === 'added' || item.change_type === 'repealed'" class="owner-change-caveat">Важно: автоматическое сопоставление структурных частей может принять перенесённый или перенумерованный текст за добавление либо удаление. До проверки это не следует считать подтверждённым изменением нормы.</p>
          </details>
          <div class="owner-document-footer">
            <span>{{ formatVersionLabel(item.version_label) }} · обнаружено {{ formatDate(item.detected_at) }}</span>
            <a :href="item.document_url" target="_blank" rel="noopener noreferrer">Официальный текст ↗</a>
          </div>
        </article>
      </div>
      <div v-else class="panel owner-empty">
        <div class="owner-empty-icon"><BmsIcon name="file" :size="20" /></div>
        <div><h3>Сопоставленных редакций пока нет</h3><p>Сначала BMS должна получить несколько официальных редакций нормативных актов. После сравнения появятся реальные изменения с датами действия. Новости ведомств не подменяют нормативные изменения.</p></div>
      </div>
      <div class="owner-subsection-heading"><h3>Профильные публикации ведомств</h3><span>{{ feedItems.length }} материалов</span></div>
      <div v-if="feedLoading" class="panel owner-empty">Загружаем публикации…</div>
      <div v-else-if="feedError" class="panel owner-empty owner-feed-error">{{ feedError }}</div>
      <div v-else-if="!feedItems.length" class="panel owner-empty"><p>Подходящих публикаций пока нет. Они появятся после получения материалов из подключённых источников.</p></div>
      <div v-else class="owner-document-list">
        <article v-for="item in feedItems" :key="item.id" class="panel owner-document">
          <div class="owner-document-meta"><span class="owner-document-category">{{ item.category }}</span><span>{{ item.source_name }} · {{ formatDate(item.published_at || item.first_seen_at) }}</span></div>
          <h3><a :href="item.document_url" target="_blank" rel="noopener noreferrer">{{ item.title }}</a></h3>
          <p v-if="item.summary" class="owner-document-summary">{{ item.summary }}</p>
          <div class="owner-relevance"><strong>Почему показано:</strong> {{ item.relevance_reason }}</div>
          <div v-if="item.matched_traits?.length" class="owner-relevance-traits"><strong>Совпало с профилем:</strong> {{ item.matched_traits.map(trait => trait.field + ": " + trait.values.join(", ")).join(" · ") }}</div>
          <div v-if="item.missing_fields?.length" class="owner-relevance-traits"><strong>Нужно уточнить:</strong> {{ item.missing_fields.join(", ") }}</div>
          <div class="owner-document-footer"><span>{{ documentStatus(item) }}</span><a :href="item.document_url" target="_blank" rel="noopener noreferrer">Официальный источник ↗</a></div>
        </article>
      </div>
    </section>

    <section v-else-if="activeSection === 'orders'" class="owner-section">
      <div class="owner-section-heading">
        <div><p class="eyebrow">ЕДИНАЯ ИНФОРМАЦИОННАЯ СИСТЕМА</p><h2>Новые заказы для вас</h2><p class="owner-coverage-note">Закупки ранжируются по совпадению ОКПД2, региону, закону и диапазону цены. Источник и время последнего обновления видны отдельно.</p></div>
        <button class="secondary-button" :disabled="procurementLoading" @click="loadProcurementNotices"><BmsIcon name="refresh-cw" :size="15" /> {{ procurementLoading ? "Обновляем…" : "Обновить" }}</button>
      </div>
      <p v-if="procurementError" class="error">{{ procurementError }}</p>
      <div v-if="procurementFeed?.source_status" class="panel owner-source-status">
        <div class="owner-source-status-main"><span class="owner-status-dot" :class="{ 'is-muted': !procurementFeed.source_status.connected }"></span><div><strong>{{ procurementFeed.source_status.source }}</strong><p>{{ procurementFeed.source_status.connected ? "Источник подключён" : "Ожидает регистрации и настройки доступа в ЕИС" }}<template v-if="procurementFeed.source_status.last_success_at"> · последнее успешное обновление {{ formatDate(procurementFeed.source_status.last_success_at) }}</template></p></div></div>
        <span v-if="procurementFeed.source_status.stale" class="owner-stale-label">Данные могут быть устаревшими</span>
      </div>
      <div v-if="procurementLoading && !procurementFeed" class="panel owner-empty"><p>Загружаем закупки…</p></div>
      <div v-else-if="procurementFeed?.items.length" class="owner-document-list">
        <article v-for="item in procurementFeed.items" :key="item.id" class="panel owner-document owner-procurement-card">
          <div class="owner-document-meta"><span class="owner-document-category">{{ item.procurement_law === "44_fz" ? "44-ФЗ" : "223-ФЗ" }} · {{ item.purchase_number || "Номер не указан" }}</span><span>{{ item.region_code || "Регион не указан" }}</span></div>
          <h3><a :href="item.notice_url" target="_blank" rel="noopener noreferrer">{{ item.title }}</a></h3>
          <p v-if="item.customer_name" class="owner-procurement-customer">{{ item.customer_name }}<template v-if="item.customer_inn"> · ИНН {{ item.customer_inn }}</template></p>
          <p v-if="item.description" class="owner-document-summary">{{ item.description }}</p>
          <div class="owner-procurement-facts"><strong>{{ item.initial_price === null ? "Цена не указана" : new Intl.NumberFormat("ru-RU", { style:"currency", currency:item.currency || "RUB", maximumFractionDigits:0 }).format(item.initial_price) }}</strong><span v-if="item.application_deadline">Заявки до {{ formatDate(item.application_deadline) }}</span></div>
          <div class="owner-relevance"><strong>Совпадение {{ item.match_score }} / 100:</strong> {{ item.match_reasons.join(" · ") }}</div>
          <div class="owner-document-footer"><span>ОКПД2: {{ item.matched_okpd2_codes.join(", ") }}</span><a :href="item.notice_url" target="_blank" rel="noopener noreferrer">Карточка закупки ↗</a></div>
        </article>
      </div>
      <div v-else-if="procurementFeed" class="panel owner-empty">
        <div class="owner-empty-icon"><BmsIcon name="orders" :size="20" /></div><div><h3>{{ procurementFeed.profile_configured ? "Закупки пока недоступны" : "Настройте профиль закупок" }}</h3><p>{{ procurementFeed.message || "Совпадающих активных закупок нет. BMS не подставляет демонстрационные объявления." }}</p><button v-if="!procurementFeed.profile_configured" class="secondary-button owner-inline-action" @click="activeSection = 'profile'">Настроить профиль закупок</button></div>
      </div>
    </section>

    <section v-else-if="activeSection === 'risks'" class="owner-section">
      <div class="owner-section-heading">
        <div><p class="eyebrow">КОНТРОЛЬ ТРЕБОВАНИЙ</p><h2>Ваши риски</h2><p class="owner-coverage-note">Сигналы рассчитываются по профилю, доступности ЕИС, срокам закупок и статусу проверки изменений законодательства.</p></div>
        <button class="secondary-button" :disabled="riskLoading" @click="loadRisks"><BmsIcon name="refresh-cw" :size="15" /> {{ riskLoading ? "Проверяем…" : "Обновить" }}</button>
      </div>
      <p v-if="riskError" class="error">{{ riskError }}</p>
      <div v-if="riskLoading && !riskFeed" class="panel owner-empty"><p class="muted">Проверяем данные профиля, законодательства и закупок…</p></div>
      <template v-else-if="riskFeed">
        <div class="owner-digest-grid risk-summary">
          <div class="panel owner-stat"><span>Всего сигналов</span><strong>{{ riskFeed.summary.total }}</strong></div>
          <div class="panel owner-stat"><span>Требуют внимания</span><strong>{{ riskFeed.summary.urgent }}</strong></div>
          <div class="panel owner-stat"><span>Сроки заявок</span><strong>{{ riskFeed.summary.procurement_deadlines }}</strong></div>
        </div>
        <div v-if="riskFeed.data_gaps.length" class="panel risk-gaps">
          <strong>Ограничения оценки</strong>
          <ul><li v-for="gap in riskFeed.data_gaps" :key="gap">{{ gap }}</li></ul>
        </div>
        <div v-if="riskFeed.items.length" class="owner-document-list">
          <article v-for="item in riskFeed.items" :key="item.id" class="panel owner-document risk-card">
            <div class="owner-document-meta">
              <span class="risk-severity" :class="'severity-' + item.severity">{{ riskSeverityLabel(item.severity) }}</span>
              <span>{{ item.kind === "legal_change" ? "Законодательство" : item.kind === "procurement_deadline" ? "Срок закупки" : "Мониторинг" }}</span>
              <span v-if="item.effective_from">{{ item.kind === "procurement_deadline" ? "Срок: " : "Дата: " }}{{ formatDate(item.effective_from) }}</span>
            </div>
            <h3>{{ item.title }}</h3>
            <p class="owner-document-summary">{{ item.description }}</p>
            <div class="owner-relevance"><strong>Что сделать:</strong> {{ item.action }}</div>
            <div v-if="item.match_reasons.length" class="owner-document-footer"><span>{{ item.match_reasons.join(" · ") }}</span><a v-if="item.source_url" :href="item.source_url" target="_blank" rel="noopener noreferrer">Первоисточник ↗</a></div>
            <div v-if="item.verification_state === 'unverified'" class="owner-change-verification"> <BmsIcon name="alert-circle" :size="13" /> Автоматическое изменение · не проверено юристом</div>
            <div v-else-if="item.verification_state === 'verified'" class="owner-change-verification verified"><BmsIcon name="check-circle" :size="13" /> Изменение прошло ручную проверку</div>
          </article>
        </div>
        <div v-else class="panel owner-empty"><div class="owner-empty-icon"><BmsIcon name="check-circle" :size="20" /></div><div><h3>Сигналов не обнаружено</h3><p>На момент проверки нет подходящих срочных сроков или изменений в доступных данных. Это не является гарантией отсутствия юридических рисков.</p></div></div>
        <p class="owner-disclaimer">{{ riskFeed.disclaimer }}</p>
      </template>
    </section>

    <section v-else-if="activeSection === 'search'" class="owner-section">
      <div class="owner-section-heading">
        <div>
          <p class="eyebrow">ПОИСК ПО ТЕКСТАМ НОРМАТИВНЫХ АКТОВ</p>
          <h2>Найти ответ в законе</h2>
          <p class="owner-coverage-note">Поиск выполняется по структурированным фрагментам действующих редакций. Ранжирование сочетает полнотекстовый поиск и сходство формулировок. В результатах показываются статья, часть, редакция, период действия и официальный первоисточник. По умолчанию отображаются действующие редакции; статус, закон и период можно изменить фильтрами.</p>
        </div>
      </div>
      <form class="panel owner-search" @submit.prevent="runSearch">
        <div class="owner-search-main">
          <input v-model="searchQuery" maxlength="300" placeholder="Например: обеспечение заявки на участие" />
          <button class="primary-button" :disabled="searchLoading">{{ searchLoading ? "Ищем…" : "Найти" }}</button>
        </div>
        <div class="owner-search-filters">
          <label>Закон<select v-model="searchLaw"><option value="all">Все законы</option><option value="44_fz">44-ФЗ</option><option value="223_fz">223-ФЗ</option></select></label>
          <label>Статус редакции<select v-model="searchStatus"><option value="in_force">Действующие</option><option value="future">Будущие</option><option value="expired">Утратившие силу</option><option value="all">Все</option></select></label>
          <label>Статья<input v-model="searchArticle" maxlength="40" placeholder="Например, 31" /></label>
          <label>Действует с<input v-model="searchValidFrom" type="date" /></label>
          <label>Действует по<input v-model="searchValidTo" type="date" /></label>
        </div>
      </form>
      <p v-if="searchError" class="error">{{ searchError }}</p>
      <div v-if="searched && !searchLoading && !searchError && !searchResults.length" class="panel owner-empty">
        <div class="owner-empty-icon"><BmsIcon name="search" :size="20" /></div>
        <div><h3>В действующих редакциях совпадений нет</h3><p>Проверьте формулировку или убедитесь, что официальные тексты нормативных актов уже загружены и проиндексированы. Система не подменяет отсутствие текста результатами поиска по новостям.</p></div>
      </div>
      <div v-if="searchResults.length" class="owner-document-list">
        <article v-for="item in searchResults" :key="item.id" class="panel owner-document owner-legal-result">
          <div class="owner-document-meta">
            <span class="owner-document-category">{{ item.document_title }}</span>
            <span>{{ item.source_name }}</span>
          </div>
          <h3>{{ item.article_number ? `Статья ${item.article_number}` : "Фрагмент нормативного акта" }}<template v-if="item.part_number"> · часть {{ item.part_number }}</template><template v-if="item.heading"> — {{ item.heading }}</template></h3>
          <p class="owner-document-summary">{{ item.content }}</p>
          <div class="owner-document-footer">
            <span>Статус: {{ item.legal_status === "in_force" ? "Действует" : item.legal_status === "not_yet_in_force" ? "Не вступил в силу" : item.legal_status === "repealed" ? "Утратил силу" : "Статус не подтверждён" }} · редакция: {{ item.version_label || "официальная" }}<template v-if="item.effective_from"> · действует с {{ formatDate(item.effective_from) }}</template><template v-if="item.effective_to"> по {{ formatDate(item.effective_to) }}</template></span>
            <a :href="item.source_url" target="_blank" rel="noopener noreferrer">Официальный текст ↗</a>
          </div>
        </article>
      </div>
    </section>

    <section v-else-if="activeSection === 'digest'" class="owner-section">
      <div class="owner-section-heading"><div><p class="eyebrow">ПОСЛЕДНИЕ 7 ДНЕЙ</p><h2>Дайджест бизнеса</h2><p class="owner-coverage-note">Сводка строится по данным, фактически сохранённым BMS. Она не означает полноту всего рынка или законодательства.</p></div><div class="digest-export"><select v-model="digestExportFormat" aria-label="Формат экспорта"><option value="csv">CSV</option><option value="xlsx">Excel XLSX</option><option value="pdf">PDF</option></select><button class="secondary-button" :disabled="digestExporting" @click="exportWeeklyDigest"><BmsIcon name="download" :size="15" /> {{ digestExporting ? "Готовим…" : "Скачать" }}</button></div></div>
      <div class="owner-digest-grid">
        <article class="panel owner-stat"><span>Профильные публикации</span><strong>{{ weeklyFeedItems.length }}</strong><small>За последние 7 дней</small></article>
        <article class="panel owner-stat"><span>Новые закупки</span><strong>{{ procurementFeed?.source_status.connected ? weeklyProcurementItems.length : "—" }}</strong><small>{{ procurementFeed?.source_status.connected ? "Совпадения по вашему профилю" : "ЕИС ещё не подключена" }}</small></article>
        <article class="panel owner-stat"><span>Сигналы внимания</span><strong>{{ riskFeed?.summary.urgent ?? "—" }}</strong><small>{{ riskFeed ? "Требуют проверки или действия" : "Нет данных для расчёта" }}</small></article>
      </div>
      <div v-if="weeklyFeedItems.length" class="owner-document-list">
        <article v-for="item in weeklyFeedItems" :key="item.id" class="panel owner-document">
          <div class="owner-document-meta"><span class="owner-document-category">{{ item.category }}</span><span>{{ item.source_name }} · {{ formatDate(item.published_at || item.first_seen_at) }}</span></div>
          <h3><a :href="item.document_url" target="_blank" rel="noopener noreferrer">{{ item.title }}</a></h3>
          <p v-if="item.summary" class="owner-document-summary">{{ item.summary }}</p>
          <div class="owner-document-footer"><span>{{ documentStatus(item) }}</span><a :href="item.document_url" target="_blank" rel="noopener noreferrer">Первоисточник ↗</a></div>
        </article>
      </div>
      <div v-else class="panel owner-empty"><div class="owner-empty-icon"><BmsIcon name="calendar" :size="20" /></div><div><h3>Новых профильных публикаций за неделю нет</h3><p>Здесь появятся материалы, которые фактически получены из подключённых источников и прошли фильтр релевантности.</p></div></div>
      <div v-if="!procurementFeed?.source_status.connected" class="panel owner-profile-note"><strong>Закупки в недельной сводке пока недоступны</strong><p>Источник ЕИС требует регистрации получателя и настройки доступа. BMS не подменяет отсутствие данных нулевым числом.</p></div>
      <p v-if="digestExportError" class="error">{{ digestExportError }}</p>
    </section>

    <section v-else class="owner-section">
      <div class="owner-section-heading"><div><p class="eyebrow">НАСТРОЙКИ РЕЛЕВАНТНОСТИ</p><h2>Профиль закупок</h2><p class="owner-coverage-note">ОКВЭД описывает деятельность компании, а ОКПД2 — предмет закупки. Эти классификаторы не заменяют друг друга.</p></div></div>
      <div class="panel owner-profile-form">
        <div v-if="profileLoading" class="muted">Загрузка профиля закупок…</div>
        <template v-else>
          <div class="owner-profile-field">
            <label>Коды ОКПД2</label>
            <Okpd2Editor v-model="procurement.okpd2_codes" />
          </div>
          <label>Участие в закупках
            <select v-model="procurement.participation_status">
              <option value="unknown">Не указано</option>
              <option value="not_participating">Не участвуем</option>
              <option value="planning">Планируем участвовать</option>
              <option value="participating">Участвуем</option>
            </select>
          </label>
          <label>По какому закону планируете участвовать
            <select v-model="procurement.procurement_law">
              <option value="44_fz">44-ФЗ</option><option value="223_fz">223-ФЗ</option><option value="both">44-ФЗ и 223-ФЗ</option>
            </select>
          </label>
          <div class="owner-form-grid">
            <label>Минимальная сумма, ₽<input v-model="minAmountText" inputmode="decimal" placeholder="Без ограничения" /></label>
            <label>Максимальная сумма, ₽<input v-model="maxAmountText" inputmode="decimal" placeholder="Без ограничения" /></label>
          </div>
          <label>Опыт участия, лет<input v-model="experienceText" inputmode="numeric" placeholder="Например, 3" /></label>
          <div class="owner-profile-actions">
            <span v-if="profileSaved" class="owner-saved">Профиль закупок сохранён</span>
            <span v-else-if="profileError" class="error">{{ profileError }}</span>
            <span v-else class="muted">Параметры используются для будущего подбора закупок.</span>
            <button class="primary-button" :disabled="profileSaving" @click="saveProcurementProfile">{{ profileSaving ? "Сохраняем…" : "Сохранить профиль" }}</button>
          </div>
        </template>
      </div>
      <div class="panel owner-profile-note"><strong>ОКВЭД компании</strong><p>Существующие коды ОКВЭД сохраняются отдельно и продолжают использоваться для отраслевого мониторинга.</p><OkvedEditor :business-id="business.id" @saved="refreshApplicability" /></div>
    </section>

    <p class="owner-disclaimer">BMS предоставляет информационно-аналитические рекомендации и не заменяет юридическую консультацию. Перед принятием решения проверяйте действующую редакцию документа в официальном источнике.</p>
  </div>
</template>

<style scoped>
.owner-dashboard { display:grid; grid-template-columns:176px minmax(0,1fr); align-items:start; gap:22px; transition:grid-template-columns .18s ease; }
.owner-dashboard.nav-collapsed { grid-template-columns:58px minmax(0,1fr); }
.owner-heading,.owner-business,.owner-disclaimer { grid-column:1 / -1; }
.owner-heading { display:flex; align-items:flex-end; justify-content:space-between; gap:18px; }
.owner-heading h1 { margin:0; font-size:clamp(26px,4vw,36px); letter-spacing:-.04em; }
.owner-intro { max-width:650px; margin:9px 0 0; font-size:13px; line-height:1.55; }
.owner-business { padding:18px 22px; display:flex; align-items:center; justify-content:space-between; gap:16px; }
.owner-business-label { color:var(--muted); font-size:10px; letter-spacing:.08em; font-weight:700; margin-bottom:9px; }
.owner-business-meta { display:flex; flex-wrap:wrap; gap:7px; }
.owner-business-meta span { border:1px solid var(--line); border-radius:999px; padding:5px 9px; color:var(--muted); font-size:11px; }
.owner-business-action { display:flex; align-items:center; gap:8px; color:var(--muted); font-size:11px; white-space:nowrap; }
.owner-status-dot { width:7px; height:7px; border-radius:50%; background:#35b779; }
.owner-nav-mobile-only { display:none; }
.owner-nav { grid-column:1; grid-row:3; display:flex; flex-direction:column; gap:5px; position:sticky; top:18px; border-right:1px solid var(--line); padding:0 12px 0 0; min-width:0; }
.owner-nav button { display:flex; align-items:center; gap:11px; min-height:42px; text-align:left; width:100%; }
.owner-nav-icon { width:20px; flex:0 0 20px; text-align:center; font-size:17px; line-height:1; }
.owner-nav-label { min-width:0; }
.owner-nav-toggle { display:flex; align-items:center; gap:10px; margin-bottom:8px; padding:8px 10px; border:0; border-radius:9px; background:transparent; color:var(--muted); font:inherit; font-size:11px; cursor:pointer; }
.owner-nav-toggle:hover { background:var(--surface-2); color:var(--text); }
.owner-nav.collapsed button:not(.owner-nav-toggle) { justify-content:center; padding:8px 4px; }
.owner-nav.collapsed .owner-nav-label { display:none; }
.owner-nav.collapsed .owner-nav-toggle { justify-content:center; padding:8px 4px; }
.owner-section { grid-column:2; grid-row:3; }
.owner-nav button { border:1px solid transparent; background:transparent; color:var(--muted); border-radius:10px; padding:9px 10px; font:inherit; font-size:12px; cursor:pointer; transition:background .16s ease,color .16s ease,border-color .16s ease; }
.owner-nav button:hover { background:var(--surface-2); color:var(--text); }
.owner-nav button.active { background:var(--surface); border-color:var(--line); color:var(--text); }
.owner-section { display:grid; gap:14px; min-width:0; }
.owner-section-heading { display:flex; align-items:flex-end; justify-content:space-between; gap:12px; }
.owner-section-heading .eyebrow { margin:0 0 5px; }
.owner-section-heading h2 { margin:0; font-size:19px; letter-spacing:-.025em; }
.owner-coverage-note { margin:7px 0 0; max-width:780px; color:var(--muted); font-size:11px; line-height:1.55; }
.owner-count { color:var(--muted); font-size:11px; white-space:nowrap; }
.owner-empty { padding:24px; display:flex; align-items:flex-start; gap:16px; }
.owner-empty-icon { width:38px; height:38px; flex:0 0 auto; display:grid; place-items:center; border:1px solid var(--line); border-radius:12px; color:var(--muted); font-size:22px; }
.owner-empty h3 { margin:1px 0 7px; font-size:15px; }
.owner-empty p { max-width:780px; margin:0; color:var(--muted); font-size:12px; line-height:1.6; }
.owner-document-list { display:grid; gap:12px; }
.owner-document { padding:18px 20px; }
.owner-document-meta { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; color:var(--muted); font-size:11px; }
.owner-document-category { color:var(--text); font-weight:650; }
.owner-document h3 { margin:10px 0 7px; font-size:15px; line-height:1.45; }
.owner-document h3 a,.owner-document-footer a { color:inherit; text-decoration:none; }
.owner-document-summary { margin:0; color:var(--muted); font-size:12px; line-height:1.6; white-space:pre-line; }
.owner-relevance { margin-top:12px; padding:10px 12px; border-left:2px solid var(--line); color:var(--muted); font-size:11px; line-height:1.5; }
.owner-relevance strong { color:var(--text); }
.owner-document-footer { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; margin-top:12px; color:var(--muted); font-size:10px; }
.owner-feed-error { color:#e88a8a; }
.owner-search { display:grid; gap:11px; padding:12px; }
.owner-search-main { display:flex; gap:9px; }
.owner-search-main input { flex:1; min-width:0; }
.owner-search-filters { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:9px; }
.owner-search-filters label { display:grid; gap:5px; font-size:10px; color:var(--muted); }
.owner-search-filters input,.owner-search-filters select { width:100%; min-width:0; box-sizing:border-box; border:1px solid var(--line); border-radius:8px; background:var(--surface); color:var(--text); padding:8px 9px; font:inherit; font-size:11px; }
.owner-inline-action { margin-top:12px; }
.owner-digest-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; }
.owner-stat { padding:17px; display:grid; gap:7px; }
.owner-stat span,.owner-stat small { color:var(--muted); font-size:11px; }
.owner-stat strong { font-size:26px; letter-spacing:-.04em; }
.owner-profile-form { padding:20px; display:grid; gap:14px; max-width:760px; }
.owner-profile-form label { display:grid; gap:7px; font-size:12px; color:var(--text); }
.owner-profile-form small { color:var(--muted); font-size:10px; line-height:1.45; }
.owner-profile-form input,.owner-profile-form select,.owner-profile-form textarea,.owner-search input { width:100%; box-sizing:border-box; border:1px solid var(--line); border-radius:9px; background:var(--surface); color:var(--text); padding:11px 12px; font:inherit; font-size:13px; }
.owner-profile-form textarea { resize:vertical; }
.owner-form-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; }
.owner-profile-actions { display:flex; align-items:center; justify-content:space-between; gap:12px; flex-wrap:wrap; }
.owner-saved { color:#35b779; font-size:11px; }
.owner-profile-note { padding:18px 20px; display:grid; gap:10px; }
.owner-profile-note p { margin:0; color:var(--muted); font-size:12px; }
.owner-disclaimer { margin:0; color:var(--muted); font-size:10px; line-height:1.5; }
@media(max-width:760px) {
  .owner-search-filters { grid-template-columns:repeat(2,minmax(0,1fr)); }
  .owner-search-main { align-items:stretch; flex-direction:column; }
  .owner-search-main .primary-button { width:100%; }
  .owner-dashboard { grid-template-columns:minmax(0,1fr); gap:18px; padding-bottom:78px; }
  .owner-heading { align-items:flex-start; flex-direction:column; }
  .owner-heading .secondary-button { width:100%; }
  .owner-business { align-items:flex-start; flex-direction:column; padding:16px; }
  .owner-nav { grid-column:1; grid-row:auto; position:fixed; z-index:30; left:8px; right:8px; bottom:max(8px,env(safe-area-inset-bottom)); top:auto; width:auto; display:flex; flex-flow:row nowrap; align-items:stretch; justify-content:space-between; gap:3px; padding:7px 6px; border:1px solid var(--line); border-radius:16px; background:var(--surface); box-shadow:0 10px 36px #0003; overflow:visible; }
  .owner-nav-desktop-only { display:none!important; }
  .owner-nav-mobile-only { display:flex; }
  .owner-nav button { flex:1 1 0; width:auto; min-width:0; max-width:none; min-height:54px; padding:5px 2px; display:flex; flex-direction:column; justify-content:center; align-items:center; gap:5px; border-radius:10px; font-size:10px; line-height:1.1; }
  .owner-nav-icon { width:auto; flex:0 0 auto; display:grid; place-items:center; }
  .owner-nav-label { display:block; overflow:visible; max-width:100%; text-overflow:clip; white-space:nowrap; font-size:10px; }
  .owner-nav-more-wrap { position:relative; flex:1 1 0; min-width:0; }
  .owner-nav-more { width:100%!important; }
  .owner-nav-more-menu { position:absolute; right:0; bottom:calc(100% + 10px); min-width:158px; padding:6px; display:grid; gap:3px; border:1px solid var(--line); border-radius:13px; background:var(--surface); box-shadow:0 12px 36px #0004; }
  .owner-nav .owner-nav-more-menu button { width:100%; min-width:0; min-height:42px; flex:none; flex-direction:row; justify-content:flex-start; gap:9px; padding:8px 10px; font-size:12px; }
  .owner-nav-more-menu button span { white-space:nowrap; }
  .owner-section { grid-column:1; grid-row:auto; }
  .owner-heading,.owner-business,.owner-disclaimer { grid-column:1; }
  .owner-section-heading { align-items:flex-start; flex-direction:column; }
  .owner-empty { padding:18px; }
  .owner-digest-grid { grid-template-columns:1fr; }
  .owner-form-grid { grid-template-columns:1fr; }
  .owner-search { flex-direction:column; }
  .owner-search .primary-button { width:100%; }
  .owner-source-status { align-items:flex-start; flex-direction:column; }
  .owner-procurement-facts { align-items:flex-start; flex-direction:column; }
  /* Mobile dock is always expanded and visible; desktop collapse state must not hide it. */
  .owner-dashboard.nav-collapsed { grid-template-columns:minmax(0,1fr); }
  .owner-nav.collapsed { width:auto; min-width:0; }
  .owner-nav { display:flex!important; visibility:visible; opacity:1; transform:none; }
}

.owner-source-status{padding:13px 16px;display:flex;align-items:center;justify-content:space-between;gap:12px}
.owner-source-status-main{display:flex;align-items:center;gap:10px;min-width:0}
.owner-source-status-main strong{font-size:12px}
.owner-source-status-main p{margin:4px 0 0;color:var(--muted);font-size:10px;line-height:1.45}
.owner-status-dot.is-muted{background:#d39b55}
.owner-stale-label{font-size:10px;color:#d39b55}
.owner-procurement-card h3 a{color:inherit;text-decoration:none}
.owner-procurement-customer{margin:0 0 8px;color:var(--muted);font-size:11px}
.owner-procurement-facts{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:12px;font-size:11px}
.owner-procurement-facts strong{font-size:15px;letter-spacing:-.02em}

.owner-subsection-heading{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-top:8px}
.owner-subsection-heading h3{margin:0;font-size:14px}
.owner-subsection-heading span{color:var(--muted);font-size:10px}
.owner-change-verification{display:flex;align-items:center;gap:6px;margin-top:12px;color:#d39b55;font-size:11px;line-height:1.45}
.owner-change-verification.verified{color:#35b779}
.owner-change-impact{margin-top:12px;padding:12px 13px;border:1px solid var(--line);border-radius:10px;background:var(--surface-2)}
.owner-change-impact strong{font-size:11px;color:var(--text)}
.owner-change-impact p{margin:5px 0 0;color:var(--muted);font-size:11px;line-height:1.55}
.owner-change-effective{display:flex;align-items:center;gap:8px;margin-top:12px;padding:10px 12px;border-radius:9px;background:var(--surface-2);font-size:12px;font-weight:600}
.owner-change-effective.future{color:#d39b55}
.owner-change-effective.current{color:#35b779}
.owner-verification-note{margin:8px 0 0;padding:9px 10px;border-left:2px solid #35b779;background:var(--surface-2);font-size:11px;line-height:1.5;color:var(--muted)}
.owner-change-details{margin-top:12px;border-top:1px solid var(--line);padding-top:10px;font-size:12px}
.owner-change-details summary{cursor:pointer;color:var(--text);font-weight:600;padding:3px 0}
.owner-change-details>div{margin-top:12px}
.owner-change-details strong{font-size:11px;color:var(--muted)}
.owner-change-details p{margin:5px 0 0;font-size:12px;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere}
.owner-change-caveat{padding:10px 12px;border-left:2px solid #d39b55;background:var(--surface-2);color:var(--muted);font-size:11px;line-height:1.55}

.digest-export{display:flex;align-items:center;gap:7px}.digest-export select{border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--text);padding:8px 10px;font:inherit;font-size:11px}
</style>

<style scoped>
.risk-summary{margin-bottom:12px}.risk-gaps{padding:14px 16px;margin-bottom:12px}.risk-gaps strong{font-size:12px}.risk-gaps ul{margin:8px 0 0;padding-left:18px;color:var(--muted);font-size:11px;line-height:1.6}.risk-card{display:grid;gap:8px}.risk-severity{display:inline-flex;align-items:center;padding:4px 7px;border-radius:6px;background:var(--surface-2);color:var(--muted);font-size:10px;font-weight:650}.risk-severity.severity-critical,.risk-severity.severity-high{color:#e58b8b}.risk-severity.severity-medium{color:#d39b55}.risk-severity.severity-low{color:#79b99a}.risk-severity.severity-info{color:var(--muted)}
</style>
