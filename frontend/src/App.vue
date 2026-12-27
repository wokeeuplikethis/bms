<script setup lang="ts">
import { onMounted } from "vue";
import { useRouter } from "vue-router";
import { api } from "./services/api";
const router = useRouter();
onMounted(async () => {
  if (router.currentRoute.value.path !== "/login") {
    try { await api.restore(); } catch { router.replace("/login"); }
  }
});
</script>
<template><router-view /></template>
