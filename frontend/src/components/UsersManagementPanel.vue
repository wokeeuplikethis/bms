<script setup lang="ts">
import { onMounted, ref } from "vue";
import { api, type AdminUser } from "../services/api";
const users=ref<AdminUser[]>([]),loading=ref(false),saving=ref(false),error=ref(""),email=ref(""),inviteLink=ref(""),resetLink=ref(""),notice=ref("");
async function load(){loading.value=true;error.value="";try{users.value=await api.users();}catch(e){error.value=e instanceof Error?e.message:"Не удалось загрузить пользователей";}finally{loading.value=false;}}
async function invite(){saving.value=true;error.value="";notice.value="";inviteLink.value="";try{const result=await api.createInvitation(email.value.trim());inviteLink.value=window.location.origin+result.invite_path;notice.value="Ссылка действует до "+new Date(result.expires_at).toLocaleString("ru-RU")+". Передайте её пользователю вручную.";email.value="";await load();}catch(e){error.value=e instanceof Error?e.message:"Не удалось создать приглашение";}finally{saving.value=false;}}
async function toggle(user:AdminUser){if(user.is_active&&!window.confirm("Отключить учётную запись? Все её активные сессии будут завершены."))return;saving.value=true;error.value="";try{await api.setUserActive(user.id,!user.is_active);await load();}catch(e){error.value=e instanceof Error?e.message:"Не удалось изменить доступ";}finally{saving.value=false;}}
async function issueReset(user:AdminUser){saving.value=true;error.value="";resetLink.value="";try{const result=await api.issuePasswordReset(user.id);resetLink.value=window.location.origin+result.reset_path;notice.value="Ссылка восстановления действует один час. Передайте её пользователю вручную.";}catch(e){error.value=e instanceof Error?e.message:"Не удалось создать ссылку восстановления";}finally{saving.value=false;}}
async function copy(value:string){try{await navigator.clipboard.writeText(value);notice.value="Ссылка скопирована.";}catch{notice.value="Не удалось скопировать автоматически. Выделите ссылку и скопируйте её вручную.";}}
onMounted(load);
</script>
<template>
<section class="section-block users-management">
  <div class="section-heading"><div><h2>Пользователи</h2><p class="muted">Доступ предоставляется только по одноразовым приглашениям. Блокировка завершает активные сессии.</p></div></div>
  <form class="panel invite-form" @submit.prevent="invite">
    <h3>Пригласить пользователя</h3>
    <div class="invite-controls"><label>Email<input v-model="email" type="email" required maxlength="320" placeholder="name@example.com"/></label><button class="primary-button" type="submit" :disabled="saving">{{saving?"Создаём…":"Создать приглашение"}}</button></div>
    <p class="field-hint">Пока ссылка передаётся вручную. Отправка приглашений по email будет подключена вместе с каналами уведомлений.</p>
    <div v-if="inviteLink" class="generated-link"><label>Одноразовая ссылка приглашения<input :value="inviteLink" readonly/></label><button class="secondary-button" type="button" @click="copy(inviteLink)">Копировать</button></div>
  </form>
  <div v-if="resetLink" class="panel generated-link reset-link"><label>Ссылка восстановления пароля<input :value="resetLink" readonly/></label><button class="secondary-button" type="button" @click="copy(resetLink)">Копировать</button></div>
  <p v-if="notice" class="success-text">{{notice}}</p><p v-if="error" class="error">{{error}}</p>
  <div class="panel users-table">
    <div class="users-table-head"><strong>Учётные записи</strong><span>{{users.length}}</span></div>
    <p v-if="loading" class="muted">Загрузка…</p>
    <div v-for="user in users" :key="user.id" class="user-row">
      <div class="user-info"><strong>{{user.email}}</strong><span>{{user.role==="admin"?"Администратор":"Пользователь"}} · {{user.is_active?"Активна":"Отключена"}}</span></div>
      <div class="user-actions"><button class="text-button" :disabled="saving||!user.is_active" @click="issueReset(user)">Ссылка сброса пароля</button><button class="secondary-button" :disabled="saving" @click="toggle(user)">{{user.is_active?"Отключить":"Включить"}}</button></div>
    </div>
    <p v-if="!loading&&!users.length" class="muted">Пользователей пока нет.</p>
  </div>
</section>
</template>
<style scoped>
.users-management{display:grid;gap:14px}
.invite-form,.users-table,.reset-link{padding:16px;display:grid;gap:12px}
.invite-form h3{margin:0;font-size:14px}
.invite-controls{display:flex;align-items:end;gap:10px}
.invite-controls label,.generated-link label{display:grid;gap:6px;flex:1;font-size:12px;color:var(--muted)}
.invite-controls input,.generated-link input{width:100%;padding:9px 10px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit;font-size:12px}
.generated-link{display:flex;align-items:end;gap:10px}
.users-table-head{display:flex;justify-content:space-between;font-size:13px}
.user-row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 0;border-top:1px solid var(--line)}
.user-info{display:grid;gap:4px;min-width:0}.user-info strong{font-size:13px;overflow-wrap:anywhere}.user-info span{font-size:11px;color:var(--muted)}
.user-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.success-text{font-size:12px;color:var(--success)}
@media(max-width:650px){.invite-controls,.generated-link,.user-row{align-items:stretch;flex-direction:column}.invite-controls button,.generated-link button,.user-actions>*{width:100%}.user-actions{display:grid;grid-template-columns:1fr 1fr}}
</style>
