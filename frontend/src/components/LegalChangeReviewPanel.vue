<script setup lang="ts">
import { onMounted, ref } from "vue";
import BmsIcon from "./BmsIcon.vue";
import { api, type AdminLegalChangeItem } from "../services/api";

const items=ref<AdminLegalChangeItem[]>([]);
const notes=ref<Record<string,string>>({});
const loading=ref(true),error=ref(""),savingId=ref("");
const reviewFilter=ref<"unreviewed"|"confirmed"|"rejected">("unreviewed");
async function load(){
  loading.value=true;error.value="";
  try{items.value=await api.adminLegalChanges(reviewFilter.value);notes.value=Object.fromEntries(items.value.map(item=>[item.id,item.review_note||item.verification_note||""]));}
  catch(e){error.value=e instanceof Error?e.message:"Не удалось загрузить список изменений";}
  finally{loading.value=false;}
}
async function decide(item:AdminLegalChangeItem,decision:"confirmed"|"rejected"){
  error.value="";const note=(notes.value[item.id]||"").trim();
  if(note.length<10){error.value="Добавьте комментарий с основанием решения — не менее 10 символов.";return;}
  savingId.value=item.id;
  try{await api.verifyLegalChange(item.id,{decision,review_note:note});await load();}
  catch(e){error.value=e instanceof Error?e.message:"Не удалось сохранить решение проверки";}
  finally{savingId.value="";}
}
function diffParts(before:string|null,after:string|null){
  const a=before||"",b=after||"";let prefix=0;
  while(prefix<a.length&&prefix<b.length&&a[prefix]===b[prefix])prefix++;
  let suffix=0;
  while(suffix<a.length-prefix&&suffix<b.length-prefix&&a[a.length-1-suffix]===b[b.length-1-suffix])suffix++;
  return {beforePrefix:a.slice(0,prefix),beforeChanged:a.slice(prefix,a.length-suffix),beforeSuffix:suffix?a.slice(a.length-suffix):"",afterPrefix:b.slice(0,prefix),afterChanged:b.slice(prefix,b.length-suffix),afterSuffix:suffix?b.slice(b.length-suffix):""};
}
function changeLabel(type:string){return type==="added"?"Добавлено":type==="repealed"?"Удалено":type==="moved"?"Перенесено или перенумеровано":"Изменено";}
function reviewLabel(status:string){return status==="confirmed"?"Подтверждено":status==="rejected"?"Отклонено":"Ожидает проверки";}
function formatDate(value:string|null){return value?new Date(value).toLocaleDateString("ru-RU",{day:"numeric",month:"long",year:"numeric"}):"Дата не определена";}
onMounted(load);
</script>
<template>
<section class="panel legal-review-panel">
  <div class="legal-review-heading">
    <div class="legal-review-icon"><BmsIcon name="shield-check" :size="19"/></div>
    <div><p class="eyebrow">КОНТРОЛЬ КАЧЕСТВА</p><h2>Проверка изменений законодательства</h2><p>Автоматическое сравнение — сигнал для проверки, а не юридический вывод. Каждое решение сохраняется в аудите.</p></div>
    <button class="secondary-button" :disabled="loading" @click="load"><BmsIcon name="refresh-cw" :size="14"/> Обновить</button>
  </div>
  <div class="review-filters">
    <button :class="{active:reviewFilter==='unreviewed'}" @click="reviewFilter='unreviewed';load()">Ожидают проверки</button>
    <button :class="{active:reviewFilter==='confirmed'}" @click="reviewFilter='confirmed';load()">Подтверждённые</button>
    <button :class="{active:reviewFilter==='rejected'}" @click="reviewFilter='rejected';load()">Отклонённые</button>
  </div>
  <p v-if="error" class="error">{{error}}</p>
  <div v-if="loading" class="muted">Загружаем обнаруженные изменения…</div>
  <div v-else-if="!items.length" class="legal-review-empty"><BmsIcon name="check-circle" :size="18"/><div><strong>В этой очереди записей нет</strong><p>Новые автоматически обнаруженные различия появятся здесь после загрузки редакций.</p></div></div>
  <div v-else class="legal-review-list">
    <article v-for="item in items" :key="item.id" class="legal-review-item">
      <div class="legal-review-meta"><span>{{item.document_title}}</span><span :class="item.review_status">{{reviewLabel(item.review_status)}}</span></div>
      <h3>{{item.previous_section_path ? item.previous_section_path.replaceAll(":"," · ") + " → " : ""}}{{item.section_path.replaceAll(":"," · ")}} · {{changeLabel(item.change_type)}}</h3>
      <p v-if="item.summary" class="legal-review-summary">{{item.summary}}</p>
      <div v-if="item.before_text||item.after_text" class="comparison-grid">
        <div><strong>Предыдущая редакция</strong><p><span>{{diffParts(item.before_text,item.after_text).beforePrefix}}</span><mark v-if="diffParts(item.before_text,item.after_text).beforeChanged">{{diffParts(item.before_text,item.after_text).beforeChanged}}</mark><span>{{diffParts(item.before_text,item.after_text).beforeSuffix}}</span></p></div>
        <div><strong>Новая редакция</strong><p><span>{{diffParts(item.before_text,item.after_text).afterPrefix}}</span><mark v-if="diffParts(item.before_text,item.after_text).afterChanged">{{diffParts(item.before_text,item.after_text).afterChanged}}</mark><span>{{diffParts(item.before_text,item.after_text).afterSuffix}}</span></p></div>
      </div>
      <div class="legal-review-footer"><span>Вступление в силу: {{formatDate(item.effective_from)}} · {{item.source_name}}</span><a :href="item.document_url" target="_blank" rel="noopener noreferrer">Первоисточник ↗</a></div>
      <p v-if="item.review_status==='rejected'&&item.review_note" class="review-decision-note">Причина отклонения: {{item.review_note}}</p>
      <p v-if="item.review_status==='confirmed'&&item.review_note" class="review-decision-note">Основание подтверждения: {{item.review_note}}</p>
      <label class="legal-review-note">Комментарий к решению<textarea v-model="notes[item.id]" rows="2" maxlength="2000" placeholder="Укажите, что проверено и на каком основании…"/></label>
      <div class="legal-review-actions">
        <span v-if="item.reviewed_at" class="legal-review-reviewed">Рассмотрено {{formatDate(item.reviewed_at)}}</span>
        <button class="secondary-button compact" :disabled="savingId===item.id" @click="decide(item,'rejected')">{{savingId===item.id?"Сохраняем…":"Отклонить результат"}}</button>
        <button class="primary-button compact" :disabled="savingId===item.id" @click="decide(item,'confirmed')">{{savingId===item.id?"Сохраняем…":"Подтвердить изменение"}}</button>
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
.legal-review-heading p:last-child{margin:5px 0 0;color:var(--muted);font-size:12px;line-height:1.5}
.legal-review-icon{width:38px;height:38px;display:grid;place-items:center;border:1px solid var(--line);border-radius:11px;color:var(--muted);flex:0 0 38px}
.review-filters{display:flex;gap:6px;flex-wrap:wrap}
.review-filters button{padding:7px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface);color:var(--muted);font:inherit;font-size:11px}
.review-filters button.active{background:var(--surface-2);color:var(--text);border-color:var(--accent)}
.legal-review-empty{display:flex;gap:10px;align-items:center;color:var(--muted);font-size:12px}
.legal-review-empty p{margin:4px 0 0;font-size:11px}
.legal-review-list{display:grid;gap:12px}
.legal-review-item{padding:14px;border:1px solid var(--line);border-radius:12px;background:var(--surface-2);display:grid;gap:10px}
.legal-review-meta{display:flex;align-items:center;justify-content:space-between;gap:12px;color:var(--muted);font-size:11px}
.legal-review-meta span:last-child{white-space:nowrap}.legal-review-meta .confirmed{color:#35b779}.legal-review-meta .rejected{color:#d39b55}
.legal-review-item h3{margin:0;font-size:14px}
.legal-review-summary{margin:0;font-size:12px;line-height:1.55;color:var(--muted)}
.comparison-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.comparison-grid>div{min-width:0;padding:11px;border:1px solid var(--line);border-radius:9px;background:var(--surface)}
.comparison-grid strong{font-size:12px}.comparison-grid p{margin:8px 0 0;font-size:12px;line-height:1.6;white-space:pre-wrap;overflow-wrap:anywhere}
.comparison-grid mark{background:color-mix(in srgb,var(--accent) 25%,transparent);color:var(--text);border-radius:2px}
.legal-review-footer{display:flex;justify-content:space-between;gap:10px;font-size:11px;color:var(--muted)}
.legal-review-footer a{color:var(--text);text-decoration:none;white-space:nowrap}
.review-decision-note{margin:0;padding:9px 11px;border-left:2px solid var(--accent);font-size:11px;line-height:1.5;color:var(--muted)}
.legal-review-note{display:grid;gap:6px;font-size:12px;color:var(--muted)}
.legal-review-note textarea{width:100%;resize:vertical;min-height:60px;padding:9px 10px;border:1px solid var(--line);border-radius:9px;background:var(--surface);color:var(--text);font:inherit;font-size:12px}
.legal-review-actions{display:flex;align-items:center;justify-content:flex-end;gap:8px;flex-wrap:wrap}
.legal-review-reviewed{margin-right:auto;font-size:11px;color:var(--muted)}
@media(max-width:640px){.legal-review-panel{padding:15px}.legal-review-heading{flex-wrap:wrap}.legal-review-heading>div:nth-child(2){width:calc(100% - 50px)}.legal-review-heading>.secondary-button{margin-left:auto}.comparison-grid{grid-template-columns:1fr}.legal-review-footer{flex-direction:column}.legal-review-actions>*{width:100%}}
</style>
