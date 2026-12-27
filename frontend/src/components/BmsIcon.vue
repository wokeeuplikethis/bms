<script setup lang="ts">
import type { Component } from "vue";
import {
  Activity, ArrowUpRight, BookOpen, Building2, CalendarDays, CheckCircle, ChevronLeft, Database,
  ChevronRight, CircleAlert, CircleHelp, FileText, LayoutDashboard, LogOut, Moon,
  Plus, RadioTower, RefreshCw, Search, Settings2, ShieldAlert, ShieldCheck, ShoppingBag, SlidersHorizontal,
  Sun,
} from "lucide-vue-next";

const props = withDefaults(defineProps<{
  name: string;
  size?: number;
  strokeWidth?: number;
}>(), { size: 18, strokeWidth: 1.8 });

const icons: Record<string, Component> = {
  activity: Activity,
  "arrow-up-right": ArrowUpRight,
  database: Database,
  "alert-circle": CircleAlert,
  "check-circle": CheckCircle,
  plus: Plus,
  "book-open": BookOpen,
  building: Building2,
  calendar: CalendarDays,
  "chevron-left": ChevronLeft,
  "chevron-right": ChevronRight,
  help: CircleHelp,
  file: FileText,
  dashboard: LayoutDashboard,
  logout: LogOut,
  moon: Moon,
  sources: RadioTower,
  "refresh-cw": RefreshCw,
  search: Search,
  settings: Settings2,
  risks: ShieldAlert,
  "shield-check": ShieldCheck,
  orders: ShoppingBag,
  filters: SlidersHorizontal,
  sun: Sun,
};
</script>

<template>
  <component
    :is="icons[props.name] || CircleHelp"
    :size="props.size"
    :stroke-width="props.strokeWidth"
    aria-hidden="true"
    focusable="false"
  />
</template>
