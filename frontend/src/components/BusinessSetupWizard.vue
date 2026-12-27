<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api } from "../services/api";
import OkvedEditor from "./OkvedEditor.vue";
import Okpd2Editor from "./Okpd2Editor.vue";

const props=defineProps<{businessId:string;businessName:string}>();
const emit=defineEmits<{complete:[]}>();
const step=ref<2|3|4>(2);
const okpd2Codes=ref<string[]>([]);
const participationStatus=ref<"unknown"|"not_participating"|"planning"|"participating">("unknown");
const procurementLaw=ref<"44_fz"|"223_fz"|"both">("both");
const saving=ref(false);
const loading=ref(false);
const error=ref("");
const results=ref<{publications:number;changes:number;signals:number}|null>(null);
onMounted(async()=>{
  try{
    const profile=await api.procurementProfile(props.businessId);
    okpd2Codes.value=profile.okpd2_codes||[];
    participationStatus.value=profile.participation_status||"unknown";
    procurementLaw.value=profile.procurement_law||"both";
  }catch(e){error.value=e instanceof Error?e.message:"Не удалось загрузить закупочный профиль";}
});
async function saveProcurement(andContinue=true){
  saving.value=true;error.value="";
  try{
    await api.saveProcurementProfile(props.businessId,{okpd2_codes:okpd2Codes.value,procurement_law:procurementLaw.value,participation_status:participationStatus.value,min_amount:null,max_amount:null,experience_years:null});
    if(andContinue)await loadResults();
  }catch(e){error.value=e instanceof Error?e.message:"Не удалось сохранить профиль закупок";}
  finally{saving.value=false;}
}
async function loadResults(){
  loading.value=true;error.value="";
  try{
    const publications=await api.businessFeed(props.businessId);
    const changes=await api.businessLegalChanges(props.businessId);
    const signals=await api.businessSignals(props.businessId);
    results.value={publications:publications.length,changes:changes.length,signals:signals.length};
    step.value=4;
  }catch(e){error.value=e instanceof Error?e.message:"Не удалось получить первые результаты";}
  finally{loading.value=false;}
}
function complete(){emit("complete");}
</script>
<template>
<section class="setup-wizard">
  <div class="setup-wizard-head"><p class="eyebrow">ПЕРВОНАЧАЛЬНАЯ НАСТРОЙКА</p><h1>Подготовим мониторинг для {{businessName}}</h1><p class="muted">Четыре шага — чтобы BMS отбирала информацию по вашему профилю, а не показывала общую ленту.</p></div>
  <div class="setup-progress"><span :class="{active:step===2,done:step>2}">1. Бизнес</span><i></i><span :class="{active:step===2}">2. ОКВЭД</span><i></i><span :class="{active:step===3,done:step>3}">3. Закупки</span><i></i><span :class="{active:step===4}">4. Результаты</span></div>
  <div v-if="step===2" class="panel setup-step">
    <h2>Укажите виды деятельности</h2><p class="muted">Добавьте основной и дополнительные коды ОКВЭД. Они помогают определить, какие публикации могут относиться к бизнесу.</p>
    <OkvedEditor :business-id="businessId"/>
    <div class="setup-actions"><button class="primary-button" @click="step=3">Продолжить</button></div>
  </div>
  <div v-else-if="step===3" class="panel setup-step">
    <h2>Настройте участие в закупках</h2><p class="muted">ОКПД2 помогает находить подходящие закупки. Этот шаг можно пропустить — если закупки не относятся к вашему бизнесу.</p>
    <label>Участие в закупках<select v-model="participationStatus"><option value="unknown">Пока не определено</option><option value="not_participating">Не участвуем</option><option value="planning">Планируем участвовать</option><option value="participating">Участвуем</option></select></label>
    <label>Закон о закупках<select v-model="procurementLaw"><option value="44_fz">44-ФЗ</option><option value="223_fz">223-ФЗ</option><option value="both">44-ФЗ и 223-ФЗ</option></select></label>
    <div class="setup-okpd"><label>Коды ОКПД2</label><Okpd2Editor v-model="okpd2Codes"/></div>
    <p v-if="error" class="error">{{error}}</p>
    <div class="setup-actions"><button class="text-button" @click="step=2">Назад</button><button class="secondary-button" :disabled="saving" @click="saveProcurement(false)">Пропустить ОКПД2</button><button class="primary-button" :disabled="saving" @click="saveProcurement(true)">{{saving?"Сохраняем…":"Сохранить и продолжить"}}</button></div>
  </div>
  <div v-else class="panel setup-step setup-results">
    <h2>Первые результаты</h2><p class="muted">BMS проверила сохранённые данные. Нулевое количество совпадений не означает, что изменений или закупок нет: оно означает, что сейчас система не получила подтверждённых совпадений по подключённым источникам.</p>
    <div v-if="loading" class="muted">Формируем первую выборку…</div>
    <div v-else-if="results" class="setup-result-grid">
      <div><strong>{{results.publications}}</strong><span>Подходящих публикаций</span></div>
      <div><strong>{{results.changes}}</strong><span>Изменений законодательства</span></div>
      <div><strong>{{results.signals}}</strong><span>Сигналов и задач</span></div>
    </div>
    <p v-if="error" class="error">{{error}}</p>
    <div class="setup-actions"><button class="primary-button" @click="complete">Перейти в BMS</button></div>
  </div>
</section>
</template>
<style scoped>
.setup-wizard{max-width:980px;margin:24px auto;display:grid;gap:16px}
.setup-wizard-head h1{margin:0;font-size:24px;letter-spacing:-.03em}
.setup-wizard-head p:not(.eyebrow){max-width:700px;font-size:13px;line-height:1.55}
.setup-progress{display:flex;align-items:center;gap:8px;color:var(--muted);font-size:11px;flex-wrap:wrap}
.setup-progress span.active{color:var(--text);font-weight:700}
.setup-progress span.done{color:var(--success)}
.setup-progress i{width:24px;height:1px;background:var(--line)}
.setup-step{padding:18px;display:grid;gap:13px}
.setup-step h2{margin:0;font-size:17px}
.setup-step p{margin:0;font-size:12px;line-height:1.55}
.setup-step>label,.setup-okpd{display:grid;gap:6px;font-size:12px;color:var(--muted)}
.setup-step select{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit}
.setup-actions{display:flex;justify-content:flex-end;align-items:center;gap:10px;flex-wrap:wrap;margin-top:8px}
.setup-result-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.setup-result-grid>div{padding:14px;border:1px solid var(--line);border-radius:10px;display:grid;gap:5px}
.setup-result-grid strong{font-size:22px}
.setup-result-grid span{font-size:11px;color:var(--muted)}
@media(max-width:600px){.setup-wizard{margin:12px auto}.setup-result-grid{grid-template-columns:1fr}.setup-actions>*{flex:1}}
</style>
