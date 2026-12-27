<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useRouter, useRoute } from "vue-router";
import { api, type Business, type BusinessPayload, type User, type Territory } from "../services/api";
import OkvedEditor from "../components/OkvedEditor.vue";
import OkvedCatalogImport from "../components/OkvedCatalogImport.vue";
import Okpd2CatalogImport from "../components/Okpd2CatalogImport.vue";
import LegislationPanel from "../components/LegislationPanel.vue";
import BusinessOwnerDashboard from "../components/BusinessOwnerDashboard.vue";
import BmsIcon from "../components/BmsIcon.vue";
import ProcurementSourcePanel from "../components/ProcurementSourcePanel.vue";
import LegalChangeReviewPanel from "../components/LegalChangeReviewPanel.vue";
import NotificationCenter from "../components/NotificationCenter.vue";
import AdminAuditPanel from "../components/AdminAuditPanel.vue";
import TerritoryCatalogPanel from "../components/TerritoryCatalogPanel.vue";
import ApplicabilityRulesPanel from "../components/ApplicabilityRulesPanel.vue";
import BusinessSetupWizard from "../components/BusinessSetupWizard.vue";
import UsersManagementPanel from "../components/UsersManagementPanel.vue";

const router = useRouter();
const route = useRoute();
const initialOwnerSection = computed(() => (route.meta.section as "today"|"changes"|"orders"|"risks"|"tasks"|"search"|"digest"|"profile") || "today");
const user = ref<User | null>(null);
const businesses = ref<Business[]>([]);
const activeBusinessId = ref<string | null>(localStorage.getItem("bms-active-business-id"));
const activeBusiness = computed(() => businesses.value.find(item => item.id === activeBusinessId.value) || businesses.value[0] || null);
const setupBusinessId = ref<string | null>(null);
const setupBusinessName = ref("");
watch(activeBusinessId, value => { if (value) localStorage.setItem("bms-active-business-id", value); else localStorage.removeItem("bms-active-business-id"); });
const loading = ref(true);
const saving = ref(false);
const error = ref("");
const impersonationError = ref("");
const impersonationBusy = ref(false);
const showForm = ref(false);
const adminSection = ref<"overview" | "businesses" | "sources" | "procurement" | "catalog" | "rules" | "users">("overview");
const adminNavCollapsed = ref(false);
const editingId = ref<string | null>(null);

const legalForm = ref<"IP" | "LEGAL_ENTITY">("IP");
const displayName = ref("");
const regionCode = ref("");
const legacyRegionCode = ref("");
const municipalityCode = ref("");
const municipality = ref("");
const municipalityQuery = ref("");
const regionOptions = ref<Territory[]>([]);
const municipalityOptions = ref<Territory[]>([]);
const territoryLoading = ref(false);
const territoryError = ref("");
let territorySearchSequence = 0;
const taxRegime = ref("");
const hasEmployees = ref<"unknown" | "yes" | "no">("unknown");
const dark = ref(localStorage.getItem("bms-theme") !== "light");

function toggleTheme() {
  dark.value = !dark.value;
  localStorage.setItem("bms-theme", dark.value ? "dark" : "light");
  document.documentElement.dataset.theme = dark.value ? "dark" : "light";
}

function resetForm() {
  editingId.value = null;
  legalForm.value = "IP";
  displayName.value = "";
  regionCode.value = "";
  legacyRegionCode.value = "";
  municipalityCode.value = "";
  municipality.value = "";
  municipalityQuery.value = "";
  municipalityOptions.value = [];
  territoryError.value = "";
  taxRegime.value = "";
  hasEmployees.value = "unknown";
  error.value = "";
}

async function loadRegions() {
  territoryError.value = "";
  try { regionOptions.value = await api.territories("region"); }
  catch (e) { territoryError.value = e instanceof Error ? e.message : "Не удалось загрузить справочник регионов"; }
}
async function searchMunicipalities() {
  const sequence = ++territorySearchSequence;
  const query = municipalityQuery.value.trim();
  municipalityCode.value = "";
  municipality.value = "";
  if (!regionCode.value || query.length < 2) { municipalityOptions.value = []; return; }
  territoryLoading.value = true;
  try {
    const found = await api.territories("municipality", query, regionCode.value);
    if (sequence === territorySearchSequence && query === municipalityQuery.value.trim()) municipalityOptions.value = found;
  } catch (e) {
    if (sequence === territorySearchSequence) territoryError.value = e instanceof Error ? e.message : "Не удалось найти муниципальное образование";
  } finally {
    if (sequence === territorySearchSequence) territoryLoading.value = false;
  }
}
function selectMunicipality(item: Territory) {
  municipalityCode.value = item.code;
  municipality.value = item.name;
  municipalityQuery.value = item.name;
  municipalityOptions.value = [];
  territoryError.value = "";
}
function changeRegion() {
  municipalityCode.value = "";
  municipality.value = "";
  municipalityOptions.value = [];
}
function openCreateForm() {
  resetForm();
  showForm.value = true;
  void loadRegions();
}

function openEditForm(business: Business) {
  editingId.value = business.id;
  legalForm.value = business.legal_form;
  displayName.value = business.display_name;
  regionCode.value = business.region_territory_code ?? "";
  legacyRegionCode.value = business.region_territory_code ? "" : (business.region_code ?? "");
  municipalityCode.value = business.municipality_code ?? "";
  municipality.value = business.municipality ?? "";
  municipalityQuery.value = business.municipality ?? "";
  taxRegime.value = business.tax_regime ?? "";
  hasEmployees.value = business.has_employees === null ? "unknown" : business.has_employees ? "yes" : "no";
  error.value = "";
  showForm.value = true;
  void loadRegions().then(() => { if (!municipalityCode.value && regionCode.value && municipalityQuery.value.trim().length >= 2) void searchMunicipalities(); });
  window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" });
}

async function load() {
  loading.value = true;
  try {
    user.value = await api.restore();
    businesses.value = await api.businesses();
    if (!businesses.value.some(item => item.id === activeBusinessId.value)) activeBusinessId.value = businesses.value[0]?.id ?? null;
    const pendingSetup = localStorage.getItem("bms-setup-business-id");
    const pendingBusiness = businesses.value.find(item => item.id === pendingSetup);
    if (pendingBusiness) { setupBusinessId.value = pendingBusiness.id; setupBusinessName.value = pendingBusiness.display_name; }
    else if (pendingSetup) localStorage.removeItem("bms-setup-business-id");
  } catch {
    await router.replace("/login");
  } finally {
    loading.value = false;
  }
}

async function enterAsUser(business: Business) {
  impersonationBusy.value = true;
  impersonationError.value = "";
  try {
    await api.startImpersonation(business.id);
    await load();
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (e) {
    impersonationError.value = e instanceof Error ? e.message : "Не удалось открыть тестовый интерфейс";
  } finally {
    impersonationBusy.value = false;
  }
}

async function exitAsUser() {
  impersonationBusy.value = true;
  impersonationError.value = "";
  try {
    await api.stopImpersonation();
    await load();
    window.scrollTo({ top: 0, behavior: "smooth" });
  } catch (e) {
    impersonationError.value = e instanceof Error ? e.message : "Не удалось вернуться в админ-режим";
  } finally {
    impersonationBusy.value = false;
  }
}

async function saveBusiness() {
  error.value = "";
  saving.value = true;
  const payload: BusinessPayload = {
    legal_form: legalForm.value,
    display_name: displayName.value.trim(),
    country_code: "RU",
    region_code: regionCode.value || legacyRegionCode.value || null,
    region_territory_code: regionCode.value || null,
    municipality_code: municipalityCode.value || null,
    municipality: municipality.value.trim() || null,
    tax_regime: taxRegime.value || null,
    has_employees: hasEmployees.value === "unknown" ? null : hasEmployees.value === "yes",
  };

  try {
    if (editingId.value) {
      const updated = await api.updateBusiness(editingId.value, payload);
      businesses.value = businesses.value.map((item) => item.id === updated.id ? updated : item);
    } else {
      const firstBusiness = businesses.value.length === 0;
      const created = await api.createBusiness(payload);
      businesses.value.unshift(created);
      activeBusinessId.value = created.id;
      if (firstBusiness && (user.value?.role === "user" || user.value?.is_impersonating)) {
        setupBusinessId.value = created.id;
        setupBusinessName.value = created.display_name;
        localStorage.setItem("bms-setup-business-id", created.id);
      }
    }
    showForm.value = false;
    resetForm();
  } catch (e) {
    error.value = e instanceof Error ? e.message : "Не удалось сохранить профиль";
  } finally {
    saving.value = false;
  }
}

function finishBusinessSetup() {
  if (setupBusinessId.value) localStorage.removeItem("bms-setup-business-id");
  setupBusinessId.value = null;
  setupBusinessName.value = "";
  void router.push("/today");
}

async function logout() {
  try {
    await api.logout();
  } finally {
    await router.replace("/login");
  }
}

onMounted(() => {
  document.documentElement.dataset.theme = dark.value ? "dark" : "light";
  load();
});
</script>

<template>
  <main class="app-shell">
    <div v-if="user?.is_impersonating" class="impersonation-banner">
      <div><strong>Тестовый режим пользователя</strong><span>Вы просматриваете BMS от имени {{ user.email }}. Административные действия отключены.</span></div>
      <button class="impersonation-exit" :disabled="impersonationBusy" @click="exitAsUser">{{ impersonationBusy ? "Возвращаем…" : "Вернуться в админ-аккаунт" }}</button>
    </div>
    <header class="topbar">
      <div class="brand"><span class="brand-mark small">B</span><span>BMS</span></div>
      <div class="top-actions">
        <select v-if="(user?.role === 'user' || user?.is_impersonating) && businesses.length > 1" v-model="activeBusinessId" class="active-business-select" aria-label="Выбранный бизнес">
          <option v-for="business in businesses" :key="business.id" :value="business.id">{{ business.display_name }}</option>
        </select>
        <NotificationCenter v-if="user?.role === 'user' || user?.is_impersonating" />
        <button class="icon-button theme-toggle" aria-label="Переключить тему" :title="dark ? 'Светлая тема' : 'Тёмная тема'" @click="toggleTheme"><BmsIcon :name="dark ? 'sun' : 'moon'" :size="18" /></button>
        <span class="user-email">{{ user?.email }}</span>
        <button class="text-button logout-button" @click="logout"><BmsIcon name="logout" :size="15" /> Выйти</button>
      </div>
    </header>

    <section class="page-content" :class="{ 'admin-layout': user?.role === 'admin' && !user?.is_impersonating, 'admin-layout-collapsed': adminNavCollapsed }">
      <template v-if="loading">
        <div class="panel muted loading-state">Загрузка рабочего пространства…</div>
      </template>
      <template v-else-if="user && (user.role === 'user' || user.is_impersonating)">
        <BusinessSetupWizard v-if="setupBusinessId" :business-id="setupBusinessId" :business-name="setupBusinessName || activeBusiness?.display_name || 'ваш бизнес'" @complete="finishBusinessSetup" />
        <BusinessOwnerDashboard v-else-if="activeBusiness" :business="activeBusiness" :initial-section="initialOwnerSection" @edit="openEditForm(activeBusiness)" />
        <div v-else class="panel empty-state owner-no-business">
          <h2>Настройте профиль бизнеса</h2>
          <p class="muted">Укажите сферу деятельности, регион и налоговый режим — это нужно для персонального мониторинга.</p>
          <button class="primary-button" @click="openCreateForm">Настроить бизнес</button>
        </div>
      </template>
      <template v-else>
      <div class="page-heading">
        <div>
          <p class="eyebrow">АДМИНИСТРИРОВАНИЕ BMS</p>
          <h1>{{ adminSection === "overview" ? "Обзор системы" : adminSection === "businesses" ? "Бизнесы" : adminSection === "users" ? "Пользователи" : adminSection === "sources" ? "Законодательство" : adminSection === "procurement" ? "ЕИС и закупки" : "Справочники" }}</h1>
          <p class="muted">{{ adminSection === "overview" ? "Состояние основных модулей и быстрый переход к управлению." : adminSection === "businesses" ? "Профили компаний и настройки персонального мониторинга." : adminSection === "users" ? "Приглашения, восстановление доступа и блокировка учётных записей." : adminSection === "sources" ? "Официальные правовые источники, новости и история сбора." : adminSection === "procurement" ? "Доступ ЕИС, машиночитаемые сведения, извещения и контракты." : "Классификаторы и справочные данные BMS." }}</p>
        </div>
        <button v-if="adminSection === 'businesses'" class="primary-button compact" @click="openCreateForm"><BmsIcon name="plus" :size="16" /> Добавить бизнес</button>
      </div>

      <nav v-if="user?.role === 'admin' && !user?.is_impersonating" class="admin-workspace-nav" :class="{ collapsed: adminNavCollapsed }" aria-label="Разделы администрирования">
        <button class="admin-nav-toggle" type="button" :title="adminNavCollapsed ? 'Развернуть меню' : 'Свернуть меню'" :aria-label="adminNavCollapsed ? 'Развернуть меню' : 'Свернуть меню'" @click="adminNavCollapsed = !adminNavCollapsed"><BmsIcon :name="adminNavCollapsed ? 'chevron-right' : 'chevron-left'" :size="17" /><span class="admin-nav-label">{{ adminNavCollapsed ? "Развернуть" : "Свернуть" }}</span></button>
        <button :class="{ active: adminSection === 'overview' }" @click="adminSection = 'overview'"><span class="admin-nav-icon"><BmsIcon name="dashboard" :size="19" /></span><span class="admin-nav-label">Обзор</span></button>
        <button :class="{ active: adminSection === 'businesses' }" @click="adminSection = 'businesses'"><span class="admin-nav-icon"><BmsIcon name="building" :size="19" /></span><span class="admin-nav-label">Бизнесы</span></button>
        <button :class="{ active: adminSection === 'users' }" @click="adminSection = 'users'"><span class="admin-nav-icon"><BmsIcon name="users" :size="19" /></span><span class="admin-nav-label">Пользователи</span></button>
        <button :class="{ active: adminSection === 'sources' }" @click="adminSection = 'sources'"><span class="admin-nav-icon"><BmsIcon name="file" :size="19" /></span><span class="admin-nav-label">Законодательство</span></button>
        <button :class="{ active: adminSection === 'procurement' }" @click="adminSection = 'procurement'"><span class="admin-nav-icon"><BmsIcon name="orders" :size="19" /></span><span class="admin-nav-label">ЕИС и закупки</span></button>
        <button :class="{ active: adminSection === 'catalog' }" @click="adminSection = 'catalog'"><span class="admin-nav-icon"><BmsIcon name="book-open" :size="19" /></span><span class="admin-nav-label">Справочники</span></button>
        <button :class="{ active: adminSection === 'rules' }" @click="adminSection = 'rules'"><span class="admin-nav-icon"><BmsIcon name="sliders-horizontal" :size="19" /></span><span class="admin-nav-label">Правила</span></button>
      </nav>
      <div v-if="impersonationError" class="error impersonation-error">{{ impersonationError }}</div>
      <div v-if="user?.role === 'admin' && !user?.is_impersonating && adminSection === 'catalog'" class="section-block"><TerritoryCatalogPanel /><OkvedCatalogImport /><Okpd2CatalogImport /></div>
      <ApplicabilityRulesPanel v-if="user?.role === 'admin' && !user?.is_impersonating && adminSection === 'rules'" />
      <UsersManagementPanel v-if="user?.role === 'admin' && !user?.is_impersonating && adminSection === 'users'" />
      <LegislationPanel v-if="user && user.role === 'admin' && !user.is_impersonating && adminSection === 'sources'" :can-sync="true" />
      <LegalChangeReviewPanel v-if="user && user.role === 'admin' && !user.is_impersonating && adminSection === 'sources'" />
      <AdminAuditPanel v-if="user && user.role === 'admin' && !user.is_impersonating && adminSection === 'sources'" />
      <ProcurementSourcePanel v-if="user && user.role === 'admin' && !user.is_impersonating && adminSection === 'procurement'" />

      <div v-if="loading" class="panel muted loading-state">Загрузка профилей…</div>

      <div v-else-if="adminSection === 'businesses'" class="section-block">
        <div class="section-heading">
          <h2>Профили бизнеса</h2>
          <span class="count">{{ businesses.length }}</span>
        </div>

        <div v-if="!businesses.length" class="empty-state panel">
          <div class="empty-icon"><BmsIcon name="building" :size="25" /></div>
          <h3>Пока нет профилей</h3>
          <p class="muted">Добавьте ИП или организацию, чтобы настроить персональный мониторинг.</p>
          <button class="secondary-button" @click="openCreateForm">Создать профиль</button>
        </div>

        <div v-else class="business-grid">
          <article v-for="business in businesses" :key="business.id" class="business-card panel">
            <div class="business-card-top">
              <span class="business-type">{{ business.legal_form === "IP" ? "ИНДИВИДУАЛЬНЫЙ ПРЕДПРИНИМАТЕЛЬ" : "ЮРИДИЧЕСКОЕ ЛИЦО" }}</span>
              <div class="business-card-actions">
                <button v-if="user?.role === 'admin' && !user?.is_impersonating" class="text-button impersonate-button" :disabled="impersonationBusy" @click="enterAsUser(business)">Открыть как пользователь ↗</button>
                <button class="text-button edit-button" @click="openEditForm(business)">Изменить</button>
              </div>
            </div>
            <h3>{{ business.display_name }}</h3>
            <p class="muted">{{ business.tax_regime || "Налоговый режим не указан" }}</p>
            <div class="business-meta">
              <span v-if="business.region_code || business.municipality">
                {{ [business.region_code, business.municipality].filter(Boolean).join(" · ") }}
              </span>
              <span v-else class="muted">Регион не указан</span>
              <span>{{ business.has_employees === null ? "Сотрудники: не указано" : business.has_employees ? "Есть сотрудники" : "Без сотрудников" }}</span>
            </div>
            <OkvedEditor :business-id="business.id" />
          </article>
        </div>
      </div>

      </template>

      <form v-if="showForm" class="panel profile-form" @submit.prevent="saveBusiness">
        <div class="section-heading">
          <div>
            <p class="eyebrow form-eyebrow">{{ editingId ? "ПРОФИЛЬ БИЗНЕСА" : "НОВАЯ ЗАПИСЬ" }}</p>
            <h2>{{ editingId ? "Редактирование профиля" : "Новый профиль" }}</h2>
          </div>
          <button type="button" class="icon-button close-form" aria-label="Закрыть" @click="showForm = false; resetForm()">×</button>
        </div>

        <label>
          Организационно-правовая форма
          <select v-model="legalForm">
            <option value="IP">Индивидуальный предприниматель</option>
            <option value="LEGAL_ENTITY">Юридическое лицо (малый бизнес)</option>
          </select>
        </label>

        <label>
          Название или наименование
          <input v-model="displayName" required minlength="2" maxlength="250" placeholder="Например, ИП Иванов или ООО «Компания»" />
        </label>

        <div class="form-grid">
          <label>
            Регион
            <select v-model="regionCode" @change="changeRegion">
              <option value="">Выберите регион из справочника</option>
              <option v-for="item in regionOptions" :key="item.code" :value="item.code">{{ item.name }}</option>
            </select>
            <span class="field-hint">Используется официальный код территории Росстата.</span>
            <span v-if="legacyRegionCode" class="field-hint">Старое значение «{{ legacyRegionCode }}» не сопоставлено со справочником и пока не участвует в территориальном отборе.</span>
          </label>
          <label>
            Муниципальное образование
            <input v-model="municipalityQuery" :disabled="!regionCode" maxlength="160" placeholder="Начните вводить название" @input="searchMunicipalities" />
            <span v-if="municipalityCode" class="field-hint">Выбрано: {{ municipality }} · {{ municipalityCode }}</span>
            <span v-else-if="municipality" class="field-hint">Старое значение «{{ municipality }}» не сопоставлено со справочником и пока не участвует в территориальном отборе.</span>
            <span v-else class="field-hint">Сначала выберите регион, затем выберите муниципалитет из результатов.</span>
            <div v-if="territoryLoading" class="field-hint">Ищем в справочнике…</div>
            <div v-if="municipalityOptions.length" class="territory-options">
              <button v-for="item in municipalityOptions" :key="item.code" type="button" class="territory-option" @click="selectMunicipality(item)">{{ item.name }} <span>{{ item.code }}</span></button>
            </div>
          </label>
        </div>
        <p v-if="!regionOptions.length && !territoryError" class="field-hint">Справочник территорий пока не загружен. Администратор может обновить его в разделе «Справочники».</p>
        <p v-if="territoryError" class="error">{{ territoryError }}</p>

        <label>
          Налоговый режим
          <select v-model="taxRegime">
            <option value="">Не указан</option>
            <option value="OSNO">ОСНО</option>
            <option value="USN">УСН</option>
            <option value="PATENT">Патент</option>
            <option value="NPD">НПД</option>
            <option value="ESHN">ЕСХН</option>
          </select>
        </label>

        <label>
          Есть наёмные работники?
          <select v-model="hasEmployees">
            <option value="unknown">Пока не указано</option>
            <option value="yes">Да</option>
            <option value="no">Нет</option>
          </select>
        </label>

        <p v-if="error" class="error">{{ error }}</p>
        <div class="form-actions">
          <button type="button" class="secondary-button" @click="showForm = false; resetForm()">Отмена</button>
          <button class="primary-button" :disabled="saving">{{ saving ? "Сохранение…" : editingId ? "Сохранить изменения" : "Создать профиль" }}</button>
        </div>
      </form>

      <section v-if="user?.role === 'admin' && !user?.is_impersonating && adminSection === 'overview'" class="section-block admin-overview">
        <div class="admin-overview-grid">
          <article class="panel admin-overview-card">
            <div class="admin-overview-icon"><BmsIcon name="building" :size="19" /></div>
            <span>Профили бизнеса</span><strong>{{ businesses.length }}</strong>
            <button class="text-button" @click="adminSection = 'businesses'">Управлять профилями <BmsIcon name="arrow-up-right" :size="14" /></button>
          </article>
          <article class="panel admin-overview-card">
            <div class="admin-overview-icon"><BmsIcon name="radio-tower" :size="19" /></div>
            <span>Законодательство</span><strong>Источники</strong>
            <button class="text-button" @click="adminSection = 'sources'">Управлять источниками <BmsIcon name="arrow-up-right" :size="14" /></button>
          </article>
          <article class="panel admin-overview-card">
            <div class="admin-overview-icon"><BmsIcon name="book-open" :size="19" /></div>
            <span>Справочные данные</span><strong>ОКВЭД</strong>
            <button class="text-button" @click="adminSection = 'catalog'">Открыть справочники <BmsIcon name="arrow-up-right" :size="14" /></button>
          </article>
          <article class="panel admin-overview-card">
            <div class="admin-overview-icon"><BmsIcon name="orders" :size="19" /></div>
            <span>ЕИС и закупки</span><strong>Доступ</strong>
            <button class="text-button" @click="adminSection = 'procurement'">Проверить подключение <BmsIcon name="arrow-up-right" :size="14" /></button>
          </article>
        </div>
        <div class="panel admin-module-status">
          <div class="section-heading"><h2>Состояние модулей</h2><span class="muted">Фактическая готовность</span></div>
          <div class="module-list">
            <div class="module-row"><span class="module-dot active"></span><span>Авторизация и профили бизнеса</span><span class="module-status ready">Работает</span></div>
            <div class="module-row"><span class="module-dot active"></span><span>Реестр источников и сбор публикаций</span><span class="module-status ready">Часть источников работает</span></div>
            <div class="module-row"><span class="module-dot"></span><span>Официальные редакции 44-ФЗ и 223-ФЗ</span><span class="module-status ready">Загружены · diff требуют проверки</span></div>
            <div class="module-row"><span class="module-dot"></span><span>ЕИС: схема и подбор закупок</span><span class="module-status">Доступ ожидает регистрации</span></div>
            <div class="module-row"><span class="module-dot"></span><span>Поиск: PostgreSQL FTS + similarity + RRF</span><span class="module-status ready">Базовый поиск работает</span></div>
          </div>
        </div>
      </section>
    </section>
  </main>
</template>
