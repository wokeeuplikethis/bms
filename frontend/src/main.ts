import { createApp } from "vue";
import { createRouter, createWebHistory } from "vue-router";
import App from "./App.vue";
import LoginPage from "./pages/LoginPage.vue";
import DashboardPage from "./pages/DashboardPage.vue";
import InviteAcceptPage from "./pages/InviteAcceptPage.vue";
import ResetPasswordPage from "./pages/ResetPasswordPage.vue";
import "./styles.css";

const dashboardSections = [
  ["today", "/today"],
  ["changes", "/changes"],
  ["orders", "/procurement"],
  ["risks", "/risks"],
  ["tasks", "/tasks"],
  ["search", "/search"],
  ["digest", "/reports"],
  ["profile", "/business"],
] as const;

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/login", component: LoginPage },
    { path: "/invite/:token", component: InviteAcceptPage },
    { path: "/reset-password/:token", component: ResetPasswordPage },
    { path: "/", redirect: "/today" },
    ...dashboardSections.map(([section, path]) => ({
      path,
      component: DashboardPage,
      meta: { section },
    })),
  ],
});
createApp(App).use(router).mount("#app");
