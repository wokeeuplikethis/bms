<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type ApplicabilityRule } from "../services/api";
const rules=ref<ApplicabilityRule[]>([]), loading=ref(false), saving=ref(false), error=ref(""), selectedId=ref<string|null>(null);
const slug=ref(""), topic=ref(""), weight=ref(50), explanation=ref(""), conditionsText=ref("{}"), includeTermsText=ref(""), excludeTermsText=ref(""), isActive=ref(true);
function clearForm(){selectedId.value=null;slug.value="";topic.value="";weight.value=50;explanation.value="";conditionsText.value="{}";includeTermsText.value="";excludeTermsText.value="";isActive.value=true;error.value="";}
function editRule(r:ApplicabilityRule){selectedId.value=r.id;slug.value=r.slug;topic.value=r.topic;weight.value=r.weight;explanation.value=r.explanation;conditionsText.value=JSON.stringify(r.conditions||{},null,2);includeTermsText.value=(r.include_terms||[]).join("\n");excludeTermsText.value=(r.exclude_terms||[]).join("\n");isActive.value=r.is_active;error.value="";}
async function load(){loading.value=true;try{rules.value=await api.applicabilityRules();}catch(e){error.value=e instanceof Error?e.message:"Не удалось загрузить правила";}finally{loading.value=false;}}
async function save(){error.value="";let conditions:Record<string,unknown>;try{conditions=JSON.parse(conditionsText.value);if(!conditions||Array.isArray(conditions)||typeof conditions!=="object")throw new Error("Условия должны быть JSON-объектом");}catch(e){error.value=e instanceof Error?e.message:"Проверьте условия";return;}
const payload={slug:slug.value.trim(),topic:topic.value.trim(),conditions,include_terms:includeTermsText.value.split("\n").map(v=>v.trim()).filter(Boolean),exclude_terms:excludeTermsText.value.split("\n").map(v=>v.trim()).filter(Boolean),weight:Number(weight.value),explanation:explanation.value.trim(),is_active:isActive.value};
saving.value=true;try{if(selectedId.value)await api.updateApplicabilityRule(selectedId.value,payload);else await api.createApplicabilityRule(payload);await load();}catch(e){error.value=e instanceof Error?e.message:"Не удалось сохранить правило";}finally{saving.value=false;}}
onMounted(load);
</script>
<template>
<section class="section-block applicability-admin">
<div class="section-heading"><div><h2>Правила применимости</h2><p class="muted">Условия хранятся в базе данных. Новую отрасль или территорию можно добавить правилом, без изменения программного кода.</p></div><button class="secondary-button" type="button" @click="clearForm">Новое правило</button></div>
<div class="applicability-layout">
<div class="panel applicability-list"><p v-if="loading" class="muted">Загрузка…</p><button v-for="r in rules" :key="r.id" type="button" class="applicability-rule-row" :class="{selected:selectedId===r.id}" @click="editRule(r)"><strong>{{r.topic}}</strong><small>{{r.slug}} · версия {{r.version}}</small><span>{{r.affected_businesses}} бизнесов · {{r.is_active?"Активно":"Выключено"}}</span></button><p v-if="!loading&&!rules.length" class="muted">Правил пока нет.</p></div>
<form class="panel applicability-form" @submit.prevent="save"><h3>{{selectedId?"Редактирование правила":"Новое правило"}}</h3>
<label>Код правила<input v-model="slug" required pattern="[a-z0-9][a-z0-9-]+" minlength="3" maxlength="100" placeholder="food-safety"/></label>
<label>Тема<input v-model="topic" required maxlength="120"/></label>
<label>Условия профиля · JSON<textarea v-model="conditionsText" rows="6" spellcheck="false"/></label>
<p class="field-hint">Признаки: legal_forms, okved_prefixes, okpd2_prefixes, tax_regimes, has_employees, procurement_participation, procurement_laws, region_codes, municipality_codes, country_codes.</p>
<label>Термины для совпадения · по одному в строке<textarea v-model="includeTermsText" rows="4"/></label>
<label>Исключающие термины · по одному в строке<textarea v-model="excludeTermsText" rows="3"/></label>
<label>Объяснение для пользователя<textarea v-model="explanation" rows="3" required minlength="10" maxlength="3000"/></label>
<label>Вес правила<input v-model.number="weight" type="number" min="0" max="100"/></label>
<label class="applicability-active"><input v-model="isActive" type="checkbox"/> Правило активно</label>
<p v-if="error" class="error">{{error}}</p><div class="form-actions"><button class="primary-button" type="submit" :disabled="saving">{{saving?"Сохраняем…":"Сохранить правило"}}</button></div>
</form></div></section>
</template>
<style scoped>
.applicability-layout{display:grid;grid-template-columns:minmax(230px,.8fr) minmax(340px,1.2fr);gap:16px;align-items:start}
.applicability-list,.applicability-form{padding:16px;display:grid;gap:12px}
.applicability-rule-row{display:grid;gap:4px;padding:12px;border:1px solid var(--line);border-radius:9px;background:transparent;color:var(--text);text-align:left;cursor:pointer}
.applicability-rule-row.selected{border-color:var(--accent)}
.applicability-rule-row small,.applicability-rule-row span{font-size:11px;color:var(--muted)}
.applicability-form label{display:grid;gap:6px;font-size:12px}
.applicability-form input:not([type=checkbox]),.applicability-form textarea{width:100%;min-width:0;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit;font-size:13px}
.applicability-form textarea{resize:vertical;line-height:1.5}
.applicability-active{display:flex!important;align-items:center;gap:8px}
@media(max-width:850px){.applicability-layout{grid-template-columns:1fr}}
</style>
