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
const deadlineType=ref<"user_task"|"tax"|"reporting"|"legal"|"other">("user_task");
const dueAt=ref("");
const addOpen=ref(false);
const viewMode=ref<"list"|"calendar">("list");
const calendarMonth=ref(new Date());
const weekdays=["Пн","Вт","Ср","Чт","Пт","Сб","Вс"];
const monthLabel=computed(()=>calendarMonth.value.toLocaleDateString("ru-RU",{month:"long",year:"numeric"}));
const calendarCells=computed(()=>{
  const year=calendarMonth.value.getFullYear(),month=calendarMonth.value.getMonth();
  const first=new Date(year,month,1),offset=(first.getDay()+6)%7,days=new Date(year,month+1,0).getDate();
  const count=Math.ceil((offset+days)/7)*7;
  return Array.from({length:count},(_,index)=>{
    const date=new Date(year,month,index-offset+1);
    const key=[date.getFullYear(),String(date.getMonth()+1).padStart(2,"0"),String(date.getDate()).padStart(2,"0")].join("-");
    return {key,day:date.getDate(),inMonth:date.getMonth()===month,items:props.signals.filter(signal=>signal.due_at&&localDateKey(signal.due_at)===key&&signal.status!=="not_relevant")};
  });
});
function localDateKey(value:string){const date=new Date(value);return [date.getFullYear(),String(date.getMonth()+1).padStart(2,"0"),String(date.getDate()).padStart(2,"0")].join("-");}
function shiftMonth(delta:number){calendarMonth.value=new Date(calendarMonth.value.getFullYear(),calendarMonth.value.getMonth()+delta,1);}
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
    await api.createBusinessDeadline(props.businessId,{title:title.value.trim(),description:description.value.trim()||null,deadline_type:deadlineType.value,due_at:new Date(dueAt.value).toISOString(),source_url:null,source_label:"Задача бизнеса"});
    title.value="";description.value="";deadlineType.value="user_task";dueAt.value="";addOpen.value=false;emit("refresh");
  }catch(e){error.value=e instanceof Error?e.message:"Не удалось создать задачу";}finally{saving.value=false;}
}
</script>
<template>
<section class="owner-section tasks-panel">
  <div class="owner-section-heading"><div><p class="eyebrow">ПЛАНИРОВАНИЕ</p><h2>Задачи и сроки</h2><p class="muted">Здесь собраны сигналы мониторинга и ваши собственные задачи.</p></div><button class="primary-button" @click="addOpen=!addOpen">{{addOpen?"Закрыть":"Добавить задачу"}}</button></div>
  <form v-if="addOpen" class="panel task-create-form" @submit.prevent="createDeadline">
    <label>Название<input v-model="title" required maxlength="500" placeholder="Например, подготовить документы"/></label>
    <label>Описание<textarea v-model="description" rows="2" maxlength="5000"/></label>
    <label>Тип срока<select v-model="deadlineType"><option value="user_task">Моя задача</option><option value="tax">Налоговый срок</option><option value="reporting">Отчётность</option><option value="legal">Срок по законодательству</option><option value="other">Другое</option></select></label>
    <label>Срок<input v-model="dueAt" type="datetime-local" required/></label>
    <div class="task-create-actions"><button type="button" class="text-button" @click="addOpen=false">Отмена</button><button type="submit" class="primary-button" :disabled="saving">{{saving?"Сохраняем…":"Сохранить задачу"}}</button></div>
  </form>
  <div class="task-view-switch">
    <button :class="{active:viewMode==='list'}" @click="viewMode='list'">Список</button>
    <button :class="{active:viewMode==='calendar'}" @click="viewMode='calendar'">Календарь</button>
  </div>
  <div v-if="viewMode==='calendar'" class="task-calendar">
    <div class="calendar-heading"><button class="text-button" @click="shiftMonth(-1)">‹</button><strong>{{monthLabel}}</strong><button class="text-button" @click="shiftMonth(1)">›</button></div>
    <div class="calendar-grid calendar-weekdays"><span v-for="day in weekdays" :key="day">{{day}}</span></div>
    <div class="calendar-grid">
      <div v-for="cell in calendarCells" :key="cell.key" class="calendar-day" :class="{outside:!cell.inMonth,hasItems:cell.items.length}">
        <span>{{cell.day}}</span>
        <small v-for="item in cell.items.slice(0,2)" :key="item.id" :title="item.title">{{item.title}}</small>
        <small v-if="cell.items.length>2">+{{cell.items.length-2}} ещё</small>
      </div>
    </div>
  </div>
  <div class="task-filters"><button v-for="item in filterOptions" :key="item.id" :class="{active:filter===item.id}" @click="filter=item.id">{{item.label}}</button></div>
  <p v-if="error || props.error" class="error">{{error || props.error}}</p>
  <div v-if="loading" class="panel muted loading-state">Загрузка задач…</div>
  <div v-else-if="!filtered.length" class="panel task-empty"><strong>Задач пока нет</strong><p class="muted">Добавьте собственный срок или дождитесь новых сигналов мониторинга.</p></div>
  <div v-else-if="viewMode==='list'" class="task-list">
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
.task-create-form input,.task-create-form select,.task-create-form textarea,.dismiss-reason textarea{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit;font-size:13px}
.task-create-actions,.task-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap}
.task-view-switch{display:flex;gap:5px}.task-view-switch button{padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--muted);font:inherit;font-size:11px}.task-view-switch button.active{background:var(--surface-2);color:var(--text);border-color:var(--accent)}
.task-calendar{padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--surface)}
.calendar-heading{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;text-transform:capitalize;font-size:13px}
.calendar-grid{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:4px}
.calendar-weekdays span{text-align:center;padding:5px 0;color:var(--muted);font-size:10px}
.calendar-day{min-height:74px;padding:5px;border:1px solid var(--line);border-radius:6px;display:grid;align-content:start;gap:3px;overflow:hidden}
.calendar-day>span{font-size:11px;font-weight:650}
.calendar-day.outside{opacity:.35}
.calendar-day.hasItems{background:var(--surface-2)}
.calendar-day small{font-size:9px;line-height:1.2;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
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
