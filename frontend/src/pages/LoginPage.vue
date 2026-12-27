<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { api } from "../services/api";
const router=useRouter(), email=ref(""), password=ref(""), setupToken=ref("");
const isSetup=ref(false), error=ref(""), busy=ref(false);
async function submit(){
  error.value=""; busy.value=true;
  try { if(isSetup.value) await api.setup(setupToken.value,email.value,password.value); else await api.login(email.value,password.value); await router.replace("/"); }
  catch(e){error.value=e instanceof Error?e.message:"Не удалось выполнить вход";}
  finally{busy.value=false;}
}
</script>
<template>
  <main class="auth-shell"><section class="auth-card">
    <div class="brand-mark">B</div><p class="eyebrow">BUSINESS MONITORING SYSTEM</p>
    <h1>{{isSetup?"Создание администратора":"Вход в BMS"}}</h1>
    <p class="muted">Мониторинг законодательства и изменений для вашего бизнеса.</p>
    <form @submit.prevent="submit">
      <label v-if="isSetup">Токен первоначальной настройки<input v-model="setupToken" type="password" minlength="16" required autocomplete="off"/></label>
      <label>Email<input v-model="email" type="email" required autocomplete="email"/></label>
      <label>Пароль<input v-model="password" type="password" minlength="12" required :autocomplete="isSetup?'new-password':'current-password'"/></label>
      <p v-if="error" class="error">{{error}}</p>
      <button class="primary-button" :disabled="busy">{{busy?"Подождите…":isSetup?"Создать аккаунт":"Войти"}}</button>
    </form>
    <button class="text-button" @click="isSetup=!isSetup;error=''">{{isSetup?"Уже есть аккаунт? Войти":"Первый запуск? Создать администратора"}}</button>
  </section></main>
</template>
