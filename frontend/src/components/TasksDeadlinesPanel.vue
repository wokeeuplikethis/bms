<script setup lang="ts">
import { computed, ref, watch } from "vue";
import { api, type BusinessSignal } from "../services/api";
const props=defineProps<{businessId:string;signals:BusinessSignal[];loading:boolean;error?:string}>();
const emit=defineEmits<{refresh:[]}>();
const filter=ref<"all"|"new"|"in_progress"|"completed"|"not_relevant">("all");
const filterOptions=[{id:"all" as const,label:"Все"},{id:"new" as const,label:"Новые"},{id:"in_progress" as const,label:"В работе"},{id:"completed" as const,label:"Выполненные"},{id:"not_relevant" as const,label:"Не касается"}];
const dismissReasonId=ref<string|null>(null);
const dismissReason=ref("");
const error=ref("");
const saving=ref(false);
const title=ref("");
const description=ref("");
const dueAt=ref("");
const addOpen=ref(false);
const filtered=computed(()=>props.signals.filter(s=>filter.value==="all"||s.status===filter.value));
watch(()=>props.businessId,()=>{filter.value="all";});
function formatDate(value:string|null){return value?new Date(value).toLocaleString("ru-RU",{dateStyle:"medium",timeStyle:"short"}):"Срок не задан";}
function statusLabel(value:BusinessSignal["status"]){return value==="in_progress"?"В работе":value==="completed"?"Выполнено":value==="not_relevant"?"Не касается":"Новое";}
function verificationLabel(value:BusinessSignal["verification_status"]){return value==="verified"?"Проверено":value==="source_data"?"Источник данных":value==="rejected"?"Отклонено":"Требует проверки";}
function scoreExplanation(signal:BusinessSignal){const b=signal.scoring_breakdown;return `Срочность ${Number(b.urgency??0)} × ${Number(b.urgency_weight??0)} + влияние ${Number(b.impact??0)} × ${Number(b.impact_weight??0)} = ${signal.significance}. `;}
function confidenceExplanation(signal:BusinessSignal){const b=signal.confidence_breakdown;return `Профиль ${Number(b.profile_completeness??0)} × ${Number(b.profile_completeness_weight??0)} + совпадение ${Number(b.match_quality??0)} × ${Number(b.match_quality_weight??0)} + проверка ${Number(b.verification??0)} × ${Number(b.verification_weight??0)} = ${signal.confidence}.`;}
async function updateStatus(signal:BusinessSignal,status:BusinessSignal["status"]){
  error.value="";
  if(status==="not_relevant"){if(dismissReasonId.value!==signal.id){dismissReasonId.value=signal.id;dismissReason.value="";return;}if(dismissReason.value.trim().length<5){error.value="Укажите причину (не менее пяти символов).";return;}}
  saving.value=true;
  try{await api.updateSignalStatus(signal.id,{status,reason:status==="not_relevant"?dismissReason.value.trim():null});dismissReasonId.value=null;dismissReason.value="";emit("refresh");}
  catch(e){error.value=e instanceof Error?e.message:"Не удалось обновить статус";}finally{saving.value=false;}
}
async function createDeadline(){
  error.value="";
  if(!title.value.trim()||!dueAt.value){error.value="Укажите название и срок.";return;}
  saving.value=true;
  try{
    await api.createBusinessDeadline(props.businessId,{title:title.value.trim(),description:description.value.trim()||null,deadline_type:"user_task",due_at:new Date(dueAt.value).toISOString(),source_url:null,source_label:"Задача бизнеса"});
    title.value="";description.value="";dueAt.value="";addOpen.value=false;emit("refresh");
  }catch(e){error.value=e instanceof Error?e.message:"Не удалось создать задачу";}finally{saving.value=false;}
}
</script>
<template>
<section class="owner-section tasks-panel">
  <div class="owner-section-heading"><div><p class="eyebrow">ПЛАНИРОВАНИЕ</p><h2>Задачи и сроки</h2><p class="muted">Здесь собраны сигналы мониторинга и ваши собственные задачи.</p></div><button class="primary-button" @click="addOpen=!addOpen">{{addOpen?"Закрыть":"Добавить задачу"}}</button></div>
  <form v-if="addOpen" class="panel task-create-form" @submit.prevent="createDeadline">
    <label>Название<input v-model="title" required maxlength="500" placeholder="Например, подготовить документы"/></label>
    <label>Описание<textarea v-model="description" rows="2" maxlength="5000"/></label>
    <label>Срок<input v-model="dueAt" type="datetime-local" required/></label>
    <div class="task-create-actions"><button type="button" class="text-button" @click="addOpen=false">Отмена</button><button type="submit" class="primary-button" :disabled="saving">{{saving?"Сохраняем…":"Сохранить задачу"}}</button></div>
  </form>
  <div class="task-filters"><button v-for="item in filterOptions" :key="item.id" :class="{active:filter===item.id}" @click="filter=item.id">{{item.label}}</button></div>
  <p v-if="error || props.error" class="error">{{error || props.error}}</p>
  <div v-if="loading" class="panel muted loading-state">Загрузка задач…</div>
  <div v-else-if="!filtered.length" class="panel task-empty"><strong>Задач пока нет</strong><p class="muted">Добавьте собственный срок или дождитесь новых сигналов мониторинга.</p></div>
  <div v-else class="task-list">
    <article v-for="signal in filtered" :key="signal.id" class="panel task-card">
      <div class="task-card-top"><span class="task-type">{{signal.signal_type==="legal_change"?"Изменение закона":signal.signal_type==="procurement"?"Закупка":signal.signal_type==="deadline"?"Задача":"Публикация"}}</span><span class="task-status">{{statusLabel(signal.status)}}</span><span class="task-confidence">Уверенность {{signal.confidence}}%</span></div>
      <h3>{{signal.title}}</h3>
      <p class="task-what">{{signal.what_happened}}</p>
      <div class="task-score-row"><span>Значимость {{signal.significance}}/100</span><span>{{verificationLabel(signal.verification_status)}}</span><span v-if="signal.due_at">Срок: {{formatDate(signal.due_at)}}</span></div>
      <p class="task-reason">{{signal.why_relevant}}</p>
      <p class="task-action">{{signal.recommended_action}}</p>
      <details class="task-score-details"><summary>Как рассчитаны показатели</summary><p>{{scoreExplanation(signal)}}</p><p>{{confidenceExplanation(signal)}}</p></details>
      <a v-if="signal.sources[0]?.url" :href="signal.sources[0].url" target="_blank" rel="noopener noreferrer">Первоисточник ↗</a>
      <div v-if="signal.status==='new'||signal.status==='in_progress'" class="task-actions">
        <button v-if="signal.status==='new'" class="secondary-button" :disabled="saving" @click="updateStatus(signal,'in_progress')">В работу</button>
        <button class="secondary-button" :disabled="saving" @click="updateStatus(signal,'completed')">Выполнено</button>
        <button class="text-button" :disabled="saving" @click="updateStatus(signal,'not_relevant')">Не касается</button>
      </div>
      <div v-if="dismissReasonId===signal.id" class="dismiss-reason">
        <label>Почему сигнал не относится к бизнесу?<textarea v-model="dismissReason" rows="2" maxlength="2000"/></label>
        <button class="secondary-button" :disabled="saving" @click="updateStatus(signal,'not_relevant')">Подтвердить</button>
      </div>
      <div v-if="signal.status==='completed'||signal.status==='not_relevant'" class="task-actions">
        <button class="text-button" :disabled="saving" @click="updateStatus(signal,'new')">Вернуть в новые</button>
      </div>
      <p v-if="signal.not_relevant_reason" class="task-dismiss-note">Причина: {{signal.not_relevant_reason}}</p>
    </article>
  </div>
</section>
</template>
<style scoped>
.tasks-panel{display:grid;gap:14px}
.tasks-panel h2{margin:0;font-size:22px}
.tasks-panel .owner-section-heading p:not(.eyebrow){margin:5px 0 0;font-size:12px}
.task-create-form{padding:16px;display:grid;gap:10px}
.task-create-form label,.dismiss-reason label{display:grid;gap:5px;font-size:12px;color:var(--muted)}
.task-create-form input,.task-create-form textarea,.dismiss-reason textarea{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit;font-size:13px}
.task-create-actions,.task-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap}
.task-filters{display:flex;gap:5px;flex-wrap:wrap}
.task-filters button{padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--muted);font:inherit;font-size:11px}
.task-filters button.active{background:var(--surface-2);color:var(--text);border-color:var(--accent)}
.task-list{display:grid;gap:10px}
.task-card{padding:15px;display:grid;gap:9px}
.task-card-top,.task-score-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap;color:var(--muted);font-size:11px}
.task-card h3{margin:0;font-size:14px;line-height:1.45}
.task-what,.task-reason,.task-action{margin:0;font-size:12px;line-height:1.5;color:var(--muted)}
.task-action{padding:9px 11px;border-radius:8px;background:var(--surface-2)}
.task-card a{font-size:12px;color:var(--text);text-decoration:none}.task-score-details{font-size:11px;color:var(--muted)}.task-score-details summary{cursor:pointer}.task-score-details p{margin:5px 0;line-height:1.5}
.dismiss-reason{display:grid;gap:8px;padding:10px;border:1px solid var(--line);border-radius:9px}
.task-dismiss-note{font-size:11px;color:var(--muted);margin:0}
.task-empty{padding:20px}.task-empty p{margin:6px 0 0;font-size:12px}
@media(max-width:600px){.tasks-panel .owner-section-heading{flex-direction:column}.tasks-panel .owner-section-heading button{width:100%}}
</style>
