<script setup lang="ts">
import { computed } from "vue";
import type { BusinessSignal } from "../services/api";
const props=defineProps<{signals:BusinessSignal[];dataStatus:Array<{kind:string;label:string}>;newThisWeek:number;loading:boolean;error:string}>();
const emit=defineEmits<{openTasks:[]}>();
const actions=computed(()=>props.signals.filter(s=>s.status==="new"||s.status==="in_progress").sort((a,b)=>b.significance-a.significance).slice(0,5));
const upcoming=computed(()=>props.signals.filter(s=>s.due_at&&s.status!=="completed"&&s.status!=="not_relevant").sort((a,b)=>new Date(a.due_at!).getTime()-new Date(b.due_at!).getTime()).slice(0,5));
function formatDate(value:string|null){return value?new Date(value).toLocaleString("ru-RU",{dateStyle:"medium",timeStyle:"short"}):"Без установленного срока";}
function verification(value:BusinessSignal["verification_status"]){return value==="verified"?"Проверено":value==="source_data"?"Данные первоисточника":value==="rejected"?"Отклонено":"Требует проверки";}
function statusLabel(value:BusinessSignal["status"]){return value==="in_progress"?"В работе":value==="completed"?"Выполнено":value==="not_relevant"?"Не касается":"Новое";}
function scoreExplanation(signal:BusinessSignal){const b=signal.scoring_breakdown;return `Срочность ${Number(b.urgency??0)} × ${Number(b.urgency_weight??0)} + влияние ${Number(b.impact??0)} × ${Number(b.impact_weight??0)} = ${signal.significance}. `;}
function confidenceExplanation(signal:BusinessSignal){const b=signal.confidence_breakdown;return `Профиль ${Number(b.profile_completeness??0)} × ${Number(b.profile_completeness_weight??0)} + совпадение ${Number(b.match_quality??0)} × ${Number(b.match_quality_weight??0)} + проверка ${Number(b.verification??0)} × ${Number(b.verification_weight??0)} = ${signal.confidence}.`;}
</script>
<template>
<section class="owner-section today-panel">
  <div class="owner-section-heading"><div><p class="eyebrow">РАБОЧИЙ ДЕНЬ</p><h2>Сегодня</h2><p class="muted">До пяти наиболее значимых сигналов и ближайшие сроки по выбранному бизнесу.</p><span class="today-week-count">Новых сигналов за неделю: {{newThisWeek}}</span></div><button class="secondary-button" @click="emit('openTasks')">Все задачи и сроки</button></div>
  <div v-if="dataStatus.length" class="panel today-data-status"><strong>Состояние данных</strong><p v-for="item in dataStatus" :key="item.kind">{{item.label}}</p></div>
  <div v-if="loading" class="panel muted loading-state">Собираем актуальные сигналы…</div>
  <p v-else-if="error" class="error">{{error}}</p>
  <div v-else-if="!actions.length" class="panel today-empty"><strong>Нет активных действий</strong><p class="muted">Новые сигналы появятся после получения и проверки подходящих данных.</p><button class="secondary-button" @click="emit('openTasks')">Открыть задачи</button></div>
  <div v-else class="today-actions">
    <article v-for="(signal,index) in actions" :key="signal.id" class="panel today-action">
      <div class="today-action-top"><span class="today-index">{{index+1}}</span><span class="today-score">Значимость {{signal.significance}}/100</span><span class="today-verification">{{verification(signal.verification_status)}}</span></div>
      <h3>{{signal.title}}</h3>
      <div class="today-meta"><span>{{statusLabel(signal.status)}}</span><span>Уверенность {{signal.confidence}}%</span><span v-if="signal.due_at">Срок: {{formatDate(signal.due_at)}}</span></div>
      <div class="today-explanation"><strong>Что произошло</strong><p>{{signal.what_happened}}</p></div>
      <div class="today-explanation"><strong>Почему это важно</strong><p>{{signal.why_relevant}}</p></div>
      <div class="today-action-next"><strong>Что сделать</strong><p>{{signal.recommended_action}}</p></div>
      <details class="today-score-details"><summary>Как рассчитаны показатели</summary><p>{{scoreExplanation(signal)}}</p><p>{{confidenceExplanation(signal)}}</p></details>
      <a v-if="signal.sources[0]?.url" :href="signal.sources[0].url" target="_blank" rel="noopener noreferrer">Открыть первоисточник ↗</a>
    </article>
  </div>
  <div class="upcoming-deadlines">
    <h3>Ближайшие сроки</h3>
    <div v-if="upcoming.length" class="upcoming-deadline-list">
      <div v-for="signal in upcoming" :key="signal.id" class="panel upcoming-deadline">
        <span>{{formatDate(signal.due_at)}}</span><strong>{{signal.title}}</strong>
      </div>
    </div>
    <p v-else class="muted">Ближайшие сроки пока не определены.</p>
  </div>
</section>
</template>
<style scoped>
.today-panel{display:grid;gap:14px}
.today-panel .owner-section-heading{align-items:flex-start}
.today-panel h2{margin:0;font-size:22px}
.today-panel .owner-section-heading p:not(.eyebrow){margin:5px 0 0;font-size:12px}.today-week-count{display:inline-block;margin-top:7px;color:var(--muted);font-size:11px}
.today-data-status{padding:14px 16px;border-left:3px solid var(--muted)}
.today-data-status p{margin:5px 0 0;color:var(--muted);font-size:12px;line-height:1.5}
.today-actions{display:grid;gap:10px}
.today-action{padding:16px;display:grid;gap:10px}
.today-action-top,.today-meta{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.today-index{display:grid;place-items:center;width:22px;height:22px;border-radius:7px;background:var(--surface-2);font-size:11px}
.today-score,.today-verification,.today-meta{font-size:11px;color:var(--muted)}
.today-action h3{margin:0;font-size:15px;line-height:1.4}
.today-explanation strong,.today-action-next strong{font-size:11px}
.today-explanation p,.today-action-next p{margin:4px 0 0;font-size:12px;line-height:1.55;color:var(--muted)}
.today-action-next{padding:10px 12px;border-radius:9px;background:var(--surface-2)}
.today-action a{font-size:12px;color:var(--text);text-decoration:none}.today-score-details{font-size:11px;color:var(--muted)}.today-score-details summary{cursor:pointer}.today-score-details p{margin:5px 0;line-height:1.5}
.upcoming-deadlines{display:grid;gap:9px}.upcoming-deadlines h3{margin:0;font-size:14px}.upcoming-deadline-list{display:grid;gap:6px}.upcoming-deadline{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:11px 13px}.upcoming-deadline span{font-size:11px;color:var(--muted)}.upcoming-deadline strong{font-size:12px;text-align:right}.today-empty{padding:20px;display:grid;gap:8px}
.today-empty p{margin:0;font-size:12px}
@media(max-width:600px){.today-panel .owner-section-heading{flex-direction:column}.today-panel .owner-section-heading button{width:100%}}
</style>
