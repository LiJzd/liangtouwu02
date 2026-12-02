<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue';
import { BrainCircuit, Fan, Settings2, Stethoscope, X } from 'lucide-vue-next';
import { SIMULATION_ACTION_EVENT } from '../services/alertVoice';

interface ActionDetail {
  action: string;
  icon: string;
  target: string;
}

const isVisible = ref(false);
const detail = ref<ActionDetail | null>(null);
let timer: number | null = null;

function handleAction(event: Event) {
  const data = (event as CustomEvent<ActionDetail>).detail;
  detail.value = data;
  isVisible.value = true;

  if (timer) window.clearTimeout(timer);
  timer = window.setTimeout(() => {
    isVisible.value = false;
  }, 6000);
}

onMounted(() => {
  window.addEventListener(SIMULATION_ACTION_EVENT, handleAction as EventListener);
});

onBeforeUnmount(() => {
  if (timer) window.clearTimeout(timer);
  window.removeEventListener(SIMULATION_ACTION_EVENT, handleAction as EventListener);
});
</script>

<template>
  <Transition
    enter-active-class="transition duration-500 ease-apple-spring"
    enter-from-class="transform -translate-y-6 opacity-0 scale-90"
    enter-to-class="transform translate-y-0 opacity-100 scale-100"
    leave-active-class="transition duration-250 ease-in"
    leave-from-class="transform translate-y-0 opacity-100 scale-100"
    leave-to-class="transform -translate-y-3 opacity-0 scale-95"
  >
    <div
      v-if="isVisible && detail"
      role="status"
      aria-live="polite"
      class="fixed top-20 left-1/2 -translate-x-1/2 z-[110] w-[92vw] max-w-md"
    >
      <!-- iPhone Dynamic Island 灵动岛黑曜石液态玻璃弹出舱 -->
      <div class="apple-glass-dark !rounded-full pl-3 pr-4 py-2.5 flex items-center gap-3.5 apple-intelligence-ring">
        <div class="relative shrink-0">
          <div class="w-10 h-10 rounded-full bg-emerald-500/20 border border-emerald-400/30 flex items-center justify-center text-emerald-400">
            <Fan v-if="detail.icon === 'fan'" class="w-5 h-5 animate-spin" />
            <Stethoscope v-else-if="detail.icon === 'medical'" class="w-5 h-5" />
            <BrainCircuit v-else-if="detail.icon === 'brain'" class="w-5 h-5" />
            <Settings2 v-else class="w-5 h-5" />
          </div>
          <span class="absolute top-0 right-0 w-2.5 h-2.5 rounded-full bg-[#34C759] ring-2 ring-[#0D131A]"></span>
        </div>

        <div class="flex-1 min-w-0">
          <div class="flex items-center gap-2">
            <span class="text-[10px] font-mono uppercase tracking-widest text-emerald-400 font-bold">
              AI AUTO-DISPATCH
            </span>
            <span class="text-[11px] text-white/50 truncate">· {{ detail.target }}</span>
          </div>
          <p class="text-xs sm:text-sm font-semibold text-white truncate mt-0.5">
            {{ detail.action }}
          </p>
        </div>

        <button
          type="button"
          aria-label="关闭通知"
          class="w-7 h-7 rounded-full bg-white/10 hover:bg-white/20 text-white/70 hover:text-white flex items-center justify-center transition-colors shrink-0"
          @click="isVisible = false"
        >
          <X class="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  </Transition>
</template>
