import { computed, ref, watch, type Ref } from "vue";
import type { Business } from "../services/api";

export function useBusinessSelection(businesses:Ref<Business[]>) {
  const activeBusinessId=ref<string|null>(localStorage.getItem("bms-active-business-id"));
  const activeBusiness=computed(()=>businesses.value.find(item=>item.id===activeBusinessId.value)||businesses.value[0]||null);
  function reconcile() {
    if(!businesses.value.some(item=>item.id===activeBusinessId.value))activeBusinessId.value=businesses.value[0]?.id??null;
  }
  watch(activeBusinessId,value=>{
    if(value)localStorage.setItem("bms-active-business-id",value);
    else localStorage.removeItem("bms-active-business-id");
  });
  return {activeBusinessId,activeBusiness,reconcile};
}
