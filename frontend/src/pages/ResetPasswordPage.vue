<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "../services/api";
const route=useRoute(),router=useRouter();
const token=String(route.params.token||"");
const email=ref(""),password=ref(""),confirmation=ref(""),loading=ref(true),saving=ref(false),error=ref("");
onMounted(async()=>{try{const info=await api.inspectPasswordReset(token);email.value=info.email;}catch(e){error.value=e instanceof Error?e.message:"Ссылка восстановления недействительна";}finally{loading.value=false;}});
async function submit(){error.value="";if(password.value!==confirmation.value){error.value="Пароли не совпадают.";return;}saving.value=true;try{await api.completePasswordReset(token,password.value);await router.replace("/today");}catch(e){error.value=e instanceof Error?e.message:"Не удалось изменить пароль";}finally{saving.value=false;}}
</script>
<template>
<main class="token-page"><section class="panel token-card"><p class="eyebrow">BMS · ВОССТАНОВЛЕНИЕ ДОСТУПА</p><h1>Новый пароль</h1><p v-if="loading" class="muted">Проверяем ссылку…</p><template v-else-if="email"><p class="muted">Изменение пароля для {{email}}. После сохранения другие активные сессии будут завершены.</p><form @submit.prevent="submit"><label>Новый пароль<input v-model="password" type="password" minlength="12" maxlength="128" required autocomplete="new-password"/></label><label>Повторите пароль<input v-model="confirmation" type="password" minlength="12" maxlength="128" required autocomplete="new-password"/></label><p class="field-hint">Не менее 12 символов.</p><p v-if="error" class="error">{{error}}</p><button class="primary-button" :disabled="saving">{{saving?"Сохраняем…":"Сохранить новый пароль"}}</button></form></template><p v-else class="error">{{error}}</p></section></main>
</template>
<style scoped>
.token-page{min-height:100vh;display:grid;place-items:center;padding:20px}
.token-card{width:min(100%,440px);padding:24px;display:grid;gap:14px}
.token-card h1{margin:0;font-size:23px}
.token-card p{margin:0;font-size:12px;line-height:1.5}
.token-card form{display:grid;gap:12px}
.token-card label{display:grid;gap:6px;font-size:12px}
.token-card input{width:100%;padding:11px 12px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit}
</style>
