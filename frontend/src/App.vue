<script setup lang="ts">
import { onBeforeUnmount, onMounted } from 'vue';
import { apiService } from './api';
import { startAlertVoiceListener, stopAlertVoiceListener } from './services/alertVoice';
import { AUTH_EXPIRED_EVENT } from './utils';
import SimulationActionPopup from './components/SimulationActionPopup.vue';
import LiquidBackdrop from './components/LiquidBackdrop.vue';

function handleAuthExpired() {
  stopAlertVoiceListener();
}

onMounted(() => {
  if (apiService.isAuthenticated()) {
    startAlertVoiceListener();
  }
  window.addEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
});

onBeforeUnmount(() => {
  window.removeEventListener(AUTH_EXPIRED_EVENT, handleAuthExpired);
});
</script>

<template>
  <div class="relative font-sans antialiased text-[#1D1D1F] min-h-screen selection:bg-emerald-500/20">
    <!-- 全站持久母题：动态散景流体光球场 + 语义化阻尼光标 -->
    <LiquidBackdrop />

    <!-- 空间视图层 -->
    <div class="relative z-10 min-h-screen">
      <router-view v-slot="{ Component }">
        <Transition
          mode="out-in"
          enter-active-class="transition duration-500 ease-awwwards-expo"
          enter-from-class="opacity-0 translate-y-3 scale-[0.99]"
          enter-to-class="opacity-100 translate-y-0 scale-100"
          leave-active-class="transition duration-200 ease-in"
          leave-from-class="opacity-100"
          leave-to-class="opacity-0 -translate-y-1.5"
        >
          <component :is="Component" />
        </Transition>
      </router-view>
    </div>

    <!-- 全局 AI 自动处置液态玻璃灵动通知舱 -->
    <SimulationActionPopup />
  </div>
</template>
