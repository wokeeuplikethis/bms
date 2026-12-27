<script setup lang="ts">
import { onMounted, ref } from "vue";
import BmsIcon from "./BmsIcon.vue";
import { api, type NotificationFeed, type NotificationPreferences } from "../services/api";

const open = ref(false);
const loading = ref(false);
const error = ref("");
const feed = ref<NotificationFeed|null>(null);
const preferences = ref<NotificationPreferences>({ weekly_digest_enabled:true, urgent_risks_enabled:true, timezone_name:"Europe/Moscow" });
const savingPreferences = ref(false);

async function load() {
  loading.value = true; error.value = "";
  try {
    feed.value = await api.notifications();
    preferences.value = { ...feed.value.preferences };
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось загрузить уведомления"; }
  finally { loading.value = false; }
}
async function toggle() {
  open.value = !open.value;
  if (open.value) await load();
}
async function markRead(id: string) {
  try {
    await api.markNotificationRead(id);
    if (feed.value) {
      const item = feed.value.items.find((entry) => entry.id === id);
      if (item && !item.read_at) {
        item.read_at = new Date().toISOString();
        feed.value.unread_count = Math.max(0, feed.value.unread_count - 1);
      }
    }
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось отметить уведомление"; }
}
async function markAllRead() {
  try {
    await api.markAllNotificationsRead();
    if (feed.value) {
      const now = new Date().toISOString();
      feed.value.items.forEach((item) => { if (!item.read_at) item.read_at = now; });
      feed.value.unread_count = 0;
    }
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось отметить уведомления"; }
}
async function savePreferences() {
  savingPreferences.value = true; error.value = "";
  try {
    preferences.value = await api.updateNotificationPreferences(preferences.value);
  } catch (e) { error.value = e instanceof Error ? e.message : "Не удалось сохранить настройки"; }
  finally { savingPreferences.value = false; }
}
onMounted(load);

function formatDate(value: string) {
  return new Date(value).toLocaleString("ru-RU", { day:"numeric", month:"short", hour:"2-digit", minute:"2-digit" });
}
</script>

<template>
  <div class="notification-center">
    <button class="icon-button notification-trigger" type="button" aria-label="Уведомления" :aria-expanded="open" @click="toggle">
      <BmsIcon name="bell" :size="17" />
      <span v-if="feed?.unread_count" class="notification-count">{{ feed.unread_count > 99 ? "99+" : feed.unread_count }}</span>
    </button>
    <div v-if="open" class="notification-popover">
      <div class="notification-heading">
        <div><strong>Уведомления</strong><span>{{ feed?.unread_count || 0 }} непрочитанных</span></div>
        <button type="button" class="text-button" :disabled="!feed?.unread_count" @click="markAllRead">Прочитать все</button>
      </div>
      <p v-if="loading" class="muted notification-empty">Загружаем уведомления…</p>
      <p v-else-if="error" class="error notification-empty">{{ error }}</p>
      <div v-else-if="feed?.items.length" class="notification-list">
        <button v-for="item in feed.items" :key="item.id" type="button" class="notification-item" :class="{ unread:!item.read_at }" @click="markRead(item.id)">
          <span class="notification-dot" :class="'severity-' + item.severity"></span>
          <span class="notification-copy"><strong>{{ item.title }}</strong><small>{{ item.body }}</small><time>{{ formatDate(item.created_at) }}</time></span>
        </button>
      </div>
      <p v-else class="muted notification-empty">Пока уведомлений нет.</p>
      <div class="notification-preferences">
        <strong>Настройки</strong>
        <label><input v-model="preferences.urgent_risks_enabled" type="checkbox" @change="savePreferences" /> Срочные сигналы</label>
        <label><input v-model="preferences.weekly_digest_enabled" type="checkbox" @change="savePreferences" /> Недельный дайджест</label>
        <label class="notification-timezone">Часовой пояс
          <select v-model="preferences.timezone_name" @change="savePreferences">
            <option value="Europe/Kaliningrad">Калининград (UTC+2)</option>
            <option value="Europe/Moscow">Москва (UTC+3)</option>
            <option value="Europe/Samara">Самара (UTC+4)</option>
            <option value="Asia/Yekaterinburg">Екатеринбург (UTC+5)</option>
            <option value="Asia/Omsk">Омск (UTC+6)</option>
            <option value="Asia/Krasnoyarsk">Красноярск (UTC+7)</option>
            <option value="Asia/Irkutsk">Иркутск (UTC+8)</option>
            <option value="Asia/Yakutsk">Якутск (UTC+9)</option>
            <option value="Asia/Vladivostok">Владивосток (UTC+10)</option>
            <option value="Asia/Magadan">Магадан (UTC+11)</option>
            <option value="Asia/Kamchatka">Камчатка (UTC+12)</option>
            <option value="Europe/Helsinki">Хельсинки</option>
            <option value="UTC">UTC</option>
          </select>
        </label>
        <span v-if="savingPreferences" class="muted">Сохраняем…</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.notification-center{position:relative}
.notification-trigger{position:relative}
.notification-count{position:absolute;top:-4px;right:-4px;min-width:15px;height:15px;padding:0 3px;display:grid;place-items:center;border-radius:10px;background:#d66b6b;color:white;font-size:9px;font-weight:700}
.notification-popover{position:absolute;z-index:80;top:calc(100% + 10px);right:-65px;width:min(360px,calc(100vw - 24px));max-height:min(70vh,560px);overflow:auto;border:1px solid var(--line);border-radius:14px;background:var(--surface);box-shadow:0 18px 50px #0005;color:var(--text)}
.notification-heading{position:sticky;top:0;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:13px 14px;border-bottom:1px solid var(--line);background:var(--surface)}
.notification-heading>div{display:grid;gap:3px}.notification-heading strong{font-size:13px}.notification-heading span{font-size:10px;color:var(--muted)}
.notification-heading button{font-size:10px}
.notification-list{display:grid}
.notification-item{display:flex;gap:9px;width:100%;padding:12px 14px;border:0;border-bottom:1px solid var(--line);background:transparent;color:inherit;text-align:left;cursor:pointer}
.notification-item.unread{background:var(--surface-2)}
.notification-dot{width:7px;height:7px;flex:0 0 7px;margin-top:5px;border-radius:50%;background:var(--muted)}
.notification-dot.severity-critical,.notification-dot.severity-high{background:#d66b6b}
.notification-dot.severity-medium{background:#d39b55}
.notification-copy{display:grid;gap:5px;min-width:0}.notification-copy strong{font-size:11px;line-height:1.4}.notification-copy small{font-size:10px;line-height:1.45;color:var(--muted)}.notification-copy time{font-size:9px;color:var(--muted)}
.notification-empty{margin:0;padding:18px 14px;font-size:11px}
.notification-preferences{display:grid;gap:8px;padding:12px 14px;border-top:1px solid var(--line)}
.notification-preferences>strong{font-size:11px}.notification-preferences label{display:flex;align-items:center;gap:8px;font-size:10px;color:var(--muted)}
.notification-preferences input{accent-color:var(--accent)}
.notification-timezone select{width:100%;margin-top:4px;padding:8px 9px;border:1px solid var(--line);border-radius:8px;background:var(--surface-2);color:var(--text);font:inherit;font-size:10px}
.notification-preferences>span{font-size:9px}
@media(max-width:600px){.notification-popover{right:-55px}}
</style>