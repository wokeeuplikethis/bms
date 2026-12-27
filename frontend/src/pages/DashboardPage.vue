<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { api, type Business, type User } from "../services/api";
const router=useRouter(), user=ref<User|null>(null), businesses=ref<Business[]>([]);
const loading=ref(true), error=ref(""), showForm=ref(false);
const legalForm=ref<"IP"|"LEGAL_ENTITY">("IP"), displayName=ref(""), taxRegime=ref("");
const hasEmployees=ref<"unknown"|"yes"|"no">("unknown");
const dark=ref(localStorage.getItem("bms-theme")!=="light");
function toggleTheme(){dark.value=!dark.value;localStorage.setItem("bms-theme",dark.value?"dark":"light");document.documentElement.dataset.theme=dark.value?"dark":"light";}
async function load(){try{user.value=await api.restore();businesses.value=await api.businesses();}catch{await router.replace("/login");}finally{loading.value=false;}}
async function createBusiness(){
 error.value="";
 try{
  const created=await api.createBusiness({legal_form:legalForm.value,display_name:displayName.value.trim(),region_code:null,municipality:null,tax_regime:taxRegime.value||null,has_employees:hasEmployees.value==="unknown"?null:hasEmployees.value==="yes"});
  businesses.value.unshift(created);showForm.value=false;displayName.value="";taxRegime.value="";
 }catch(e){error.value=e instanceof Error?e.message:"Не удалось сохранить профиль";}
}
async function logout(){try{await api.logout();}finally{await router.replace("/login");}}
onMounted(()=>{document.documentElement.dataset.theme=dark.value?"dark":"light";load();});
</script>
<template>
 <main class="app-shell">
  <header class="topbar"><div class="brand"><span class="brand-mark small">B</span><span>BMS</span></div>
   <div class="top-actions"><button class="icon-button" aria-label="Переключить тему" @click="toggleTheme">{{dark?"☼":"◐"}}</button><span class="user-email">{{user?.email}}</span><button class="text-button" @click="logout">Выйти</button></div>
  </header>
  <section class="page-content">
   <div class="page-heading"><div><p class="eyebrow">РАБОЧЕЕ ПРОСТРАНСТВО</p><h1>Обзор</h1><p class="muted">Профили бизнеса и мониторинг правовых изменений.</p></div><button class="primary-button compact" @click="showForm=!showForm">＋ Добавить бизнес</button></div>
   <div v-if="loading" class="panel muted">Загрузка…</div>
   <div v-else class="section-block">
    <div class="section-heading"><h2>Профили бизнеса</h2><span class="count">{{businesses.length}}</span></div>
    <div v-if="!businesses.length" class="empty-state panel"><div class="empty-icon">⌂</div><h3>Пока нет профилей</h3><p class="muted">Добавьте ИП или организацию, чтобы настроить персональный мониторинг.</p><button class="secondary-button" @click="showForm=true">Создать профиль</button></div>
    <div v-else class="business-grid"><article v-for="business in businesses" :key="business.id" class="business-card panel"><span class="business-type">{{business.legal_form==="IP"?"ИНДИВИДУАЛЬНЫЙ ПРЕДПРИНИМАТЕЛЬ":"ЮРИДИЧЕСКОЕ ЛИЦО"}}</span><h3>{{business.display_name}}</h3><p class="muted">{{business.tax_regime||"Налоговый режим не указан"}}</p></article></div>
   </div>
   <form v-if="showForm" class="panel profile-form" @submit.prevent="createBusiness">
    <div class="section-heading"><h2>Новый профиль</h2><button type="button" class="icon-button" @click="showForm=false">×</button></div>
    <label>Тип бизнеса<select v-model="legalForm"><option value="IP">Индивидуальный предприниматель</option><option value="LEGAL_ENTITY">Юридическое лицо (малый бизнес)</option></select></label>
    <label>Название или наименование<input v-model="displayName" required minlength="2" maxlength="250" placeholder="Например, ИП Иванов или ООО «Компания»"/></label>
    <label>Налоговый режим<select v-model="taxRegime"><option value="">Не указан</option><option value="OSNO">ОСНО</option><option value="USN">УСН</option><option value="PATENT">Патент</option><option value="NPD">НПД</option><option value="ESHN">ЕСХН</option></select></label>
    <label>Есть наёмные работники?<select v-model="hasEmployees"><option value="unknown">Пока не указано</option><option value="yes">Да</option><option value="no">Нет</option></select></label>
    <p v-if="error" class="error">{{error}}</p><div class="form-actions"><button type="button" class="secondary-button" @click="showForm=false">Отмена</button><button class="primary-button">Сохранить профиль</button></div>
   </form>
   <div class="section-block roadmap"><div class="section-heading"><h2>Следующие модули</h2><span class="muted">В разработке</span></div><div class="module-list"><div class="module-row"><span class="module-dot"></span><span>Мониторинг законодательства</span><span class="muted">Следующий этап</span></div><div class="module-row"><span class="module-dot"></span><span>Анализ изменений и рекомендации</span><span class="muted">Запланировано</span></div></div></div>
  </section>
 </main>
</template>
