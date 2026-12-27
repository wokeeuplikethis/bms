import { ref } from "vue";
import { api, type BusinessSignal } from "../services/api";

export function useBusinessSignals(getBusinessId:()=>string) {
  const signals=ref<BusinessSignal[]>([]);
  const loading=ref(false);
  const error=ref("");
  const dataStatus=ref<Array<{kind:string;label:string}>>([]);
  const newThisWeek=ref(0);
  async function load() {
    const businessId=getBusinessId();
    if(!businessId)return;
    loading.value=true;error.value="";
    try {
      signals.value=await api.businessSignals(businessId);
      const today=await api.todayOverview(businessId);
      dataStatus.value=today.data_status;
      newThisWeek.value=today.new_this_week;
    } catch(e) {
      error.value=e instanceof Error?e.message:"Не удалось загрузить задачи и сигналы";
    } finally { loading.value=false; }
  }
  function reset() { signals.value=[];dataStatus.value=[];newThisWeek.value=0;error.value=""; }
  return {signals,loading,error,dataStatus,newThisWeek,load,reset};
}
