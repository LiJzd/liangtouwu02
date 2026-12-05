<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  Bell,
  Bot,
  FileText,
  LayoutGrid,
  LogOut,
  Menu,
  ScanEye,
  ShieldAlert,
  Sliders,
  Sparkles,
  TrendingUp,
  Video,
  Volume2,
  X,
} from 'lucide-vue-next';
import { cn } from './utils';
import { apiService } from './api';
import { SESSION_EXPIRING_EVENT, stopSessionRenewal } from './sessionRenewal';
import { alertVoiceState, setTTSMode, startAlertVoiceListener, stopAlertVoiceListener } from './services/alertVoice';

const router = useRouter();
const route = useRoute();

const mobileMenuOpen = ref(false);
const loggingOut = ref(false);
const sessionExpiringMinutes = ref<number | null>(null);

const currentUser = computed(() => {
  try {
    const raw = localStorage.getItem('user_info');
    return raw
      ? (JSON.parse(raw) as { username?: string; role?: string; tenantId?: string })
      : null;
  } catch {
    return null;
  }
});

const navItems = [
  { id: 'dashboard', label: '空间总览', icon: LayoutGrid, path: '/dashboard' },
  { id: 'anatomy', label: '全息解剖', icon: ScanEye, path: '/anatomy' },
  { id: 'monitor', label: '实况视窗', icon: Video, path: '/monitor' },
  { id: 'growth-curve', label: '生长全息', icon: TrendingUp, path: '/growth-curve' },
  { id: 'daily-briefing', label: '诊断特辑', icon: FileText, path: '/daily-briefing' },
  { id: 'alerts', label: '病灶预警', icon: ShieldAlert, path: '/alerts' },
  { id: 'remote-control', label: '猪舍沙盘', icon: Sliders, path: '/remote-control' },
  { id: 'pig-bot', label: 'PigBOT', icon: Bot, path: '/pig-bot', ai: true },
];

const currentPath = computed(() => route.path);

watch(
  () => route.path,
  () => {
    mobileMenuOpen.value = false;
  },
);

function isItemActive(path: string) {
  return path === currentPath.value;
}

function handleNavigate(path: string) {
  void router.push(path);
}

function toggleTTS() {
  setTTSMode(!alertVoiceState.useBrowserTTS);
}

function handleSessionExpiring(event: Event) {
  const seconds = (event as CustomEvent<{ secondsRemaining?: number }>).detail?.secondsRemaining;
  if (typeof seconds === 'number' && seconds > 0) {
    sessionExpiringMinutes.value = Math.max(1, Math.ceil(seconds / 60));
  }
}

async function handleLogout() {
  if (loggingOut.value) return;
  loggingOut.value = true;
  stopSessionRenewal();
  stopAlertVoiceListener();
  try {
    const { revoked } = await apiService.logout();
    if (!revoked) {
      console.warn('[auth] 服务端未确认令牌吊销，该令牌可能在到期前仍然有效');
    }
  } finally {
    loggingOut.value = false;
    await router.replace('/login');
  }
}

onMounted(() => {
  if (apiService.isAuthenticated()) {
    startAlertVoiceListener();
  }
  window.addEventListener(SESSION_EXPIRING_EVENT, handleSessionExpiring as EventListener);
});

onBeforeUnmount(() => {
  window.removeEventListener(SESSION_EXPIRING_EVENT, handleSessionExpiring as EventListener);
});
</script>

<template>
  <div class="min-h-[100dvh] flex flex-col">
    <!-- 顶部 Apple VisionOS 风格悬浮液态玻璃灵动岛导航舱（/anatomy 全息剧场使用其自带的极简五点式顶栏） -->
    <header
      v-if="!currentPath.startsWith('/anatomy')"
      class="sticky top-0 z-50 px-4 sm:px-6 pt-4 pb-2 pointer-events-none"
    >
      <div class="max-w-[1520px] mx-auto flex items-center justify-between gap-3">
        <!-- 左岛：品牌圆章胶囊 -->
        <button
          type="button"
          class="pointer-events-auto apple-glass !rounded-full pl-2.5 pr-4 py-1.5 flex items-center gap-2.5 hover:scale-[1.02] transition-transform"
          @click="handleNavigate('/dashboard')"
        >
          <div class="w-8 h-8 rounded-full bg-white shadow-sm p-1 flex items-center justify-center shrink-0">
            <img alt="掌上明猪" class="w-full h-full object-contain" src="/logo.png" />
          </div>
          <div class="text-left leading-tight">
            <span class="text-xs font-bold text-[#1D1D1F] tracking-tight block">两头乌 · 掌上明猪</span>
            <span class="text-[9px] font-mono text-[#6E6E73] uppercase tracking-widest block">
              3D Digital Twin
            </span>
          </div>
        </button>

        <!-- 中央主岛：8 大模块胶囊轨道（宽屏桌面端） -->
        <nav
          aria-label="主导航"
          class="pointer-events-auto hidden xl:flex items-center gap-1 apple-glass !rounded-full p-1.5"
        >
          <button
            v-for="item in navItems"
            :key="item.id"
            type="button"
            :class="
              cn(
                'relative flex items-center gap-1.5 px-4 py-2 rounded-full text-xs font-semibold transition-all duration-300 ease-apple-spring',
                isItemActive(item.path)
                  ? item.ai
                    ? 'bg-gradient-to-r from-emerald-600 to-teal-500 text-white shadow-md shadow-emerald-500/25'
                    : 'bg-[#1D1D1F] text-white shadow-md shadow-black/15'
                  : 'text-[#515154] hover:text-[#1D1D1F] hover:bg-white/65',
              )
            "
            @click="handleNavigate(item.path)"
          >
            <Sparkles v-if="item.ai" class="w-3.5 h-3.5" />
            <component :is="item.icon" v-else class="w-3.5 h-3.5" />
            <span>{{ item.label }}</span>
          </button>
        </nav>

        <!-- 右岛：实时链路状态、语音引擎、账户胶囊与移动端菜单开关 -->
        <div class="pointer-events-auto apple-glass !rounded-full px-2.5 py-1.5 flex items-center gap-2">
          <!-- SSE 链路呼吸胶囊 -->
          <button
            type="button"
            class="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white/70 hover:bg-white text-[11px] font-medium text-[#1D1D1F] transition-colors"
            title="点击切换语音合成引擎"
            @click="toggleTTS"
          >
            <span
              :class="[
                'w-2 h-2 rounded-full',
                alertVoiceState.connected ? 'bg-[#34C759] pulse-indicator' : 'bg-[#FF9F0A] animate-pulse',
              ]"
            ></span>
            <Volume2 :class="['w-3 h-3', alertVoiceState.speaking ? 'text-emerald-600 animate-bounce' : 'text-[#6E6E73]']" />
            <span class="hidden xl:inline">
              {{ alertVoiceState.useBrowserTTS ? '原生语音' : '讯飞引擎' }}
            </span>
          </button>

          <!-- 告警铃铛 -->
          <button
            type="button"
            aria-label="查看环境告警"
            class="relative w-8 h-8 rounded-full bg-white/70 hover:bg-white flex items-center justify-center text-[#1D1D1F] transition-colors"
            @click="handleNavigate('/alerts')"
          >
            <Bell class="w-3.5 h-3.5" />
            <span
              v-if="alertVoiceState.pendingCount > 0"
              class="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-[#FF3B30]"
            ></span>
          </button>

          <!-- 登录用户头像与退出 -->
          <template v-if="currentUser">
            <div class="hidden sm:flex items-center gap-2 pl-1 pr-1">
              <div class="w-7 h-7 rounded-full bg-[#1D1D1F] text-white flex items-center justify-center text-[11px] font-bold uppercase">
                {{ (currentUser.username || 'U').slice(0, 1) }}
              </div>
              <div class="hidden md:flex flex-col leading-none text-left">
                <span class="text-[11px] font-bold text-[#1D1D1F]">{{ currentUser.username }}</span>
                <span class="text-[9px] font-mono text-[#6E6E73] uppercase mt-0.5">
                  {{ currentUser.role || 'ADMIN' }}
                </span>
              </div>
            </div>

            <button
              aria-label="退出登录"
              title="退出登录"
              type="button"
              :disabled="loggingOut"
              class="w-8 h-8 rounded-full bg-white/70 hover:bg-rose-50 text-[#515154] hover:text-[#FF3B30] flex items-center justify-center transition-colors disabled:opacity-50"
              @click="handleLogout"
            >
              <LogOut class="w-3.5 h-3.5" />
            </button>
          </template>

          <!-- 移动端/平板菜单按钮 -->
          <button
            type="button"
            aria-label="打开导航菜单"
            class="xl:hidden w-8 h-8 rounded-full bg-[#1D1D1F] text-white flex items-center justify-center shrink-0"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <X v-if="mobileMenuOpen" class="w-4 h-4" />
            <Menu v-else class="w-4 h-4" />
          </button>
        </div>
      </div>

      <!-- 会话即将到顶灵动提示胶囊 -->
      <div v-if="sessionExpiringMinutes !== null" class="max-w-xl mx-auto mt-2 pointer-events-auto">
        <div
          role="status"
          class="apple-glass !rounded-full px-5 py-2 flex items-center justify-between text-xs text-amber-900"
        >
          <span>会话将在约 {{ sessionExpiringMinutes }} 分钟后到达安全上限，建议择机重新登录</span>
          <button
            type="button"
            class="font-bold text-amber-700 hover:underline ml-3 shrink-0"
            @click="handleLogout"
          >
            重新登录
          </button>
        </div>
      </div>

      <!-- 移动端/中等屏悬浮液态玻璃抽屉（含完整身份徽标与语音引擎开关） -->
      <Transition
        enter-active-class="transition duration-300 ease-apple-spring"
        enter-from-class="opacity-0 -translate-y-3 scale-95"
        enter-to-class="opacity-100 translate-y-0 scale-100"
        leave-active-class="transition duration-200 ease-in"
        leave-from-class="opacity-100"
        leave-to-class="opacity-0 -translate-y-2 scale-95"
      >
        <div
          v-if="mobileMenuOpen"
          class="xl:hidden mt-3 pointer-events-auto apple-glass p-3.5 space-y-3 max-w-md ml-auto"
        >
          <div class="flex items-center justify-between gap-2 pb-2.5 border-b border-black/[0.06] px-1">
            <div v-if="currentUser" class="flex items-center gap-2 min-w-0">
              <div class="w-7 h-7 rounded-full bg-[#1D1D1F] text-white flex items-center justify-center text-[11px] font-bold uppercase shrink-0">
                {{ (currentUser.username || 'U').slice(0, 1) }}
              </div>
              <div class="leading-tight truncate">
                <span class="text-xs font-bold text-[#1D1D1F] block truncate">{{ currentUser.username }}</span>
                <span class="text-[10px] font-mono text-[#6E6E73] uppercase">{{ currentUser.role || 'ADMIN' }}</span>
              </div>
            </div>

            <button
              type="button"
              class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/85 text-xs font-semibold text-[#1D1D1F] shadow-sm shrink-0"
              @click="toggleTTS"
            >
              <span
                :class="[
                  'w-2 h-2 rounded-full',
                  alertVoiceState.connected ? 'bg-[#34C759]' : 'bg-[#FF9F0A]',
                ]"
              ></span>
              <Volume2 class="w-3.5 h-3.5 text-[#515154]" />
              <span>{{ alertVoiceState.useBrowserTTS ? '原生语音' : '讯飞引擎' }}</span>
            </button>
          </div>

          <div class="grid grid-cols-2 gap-2">
            <button
              v-for="item in navItems"
              :key="item.id"
              type="button"
              :class="
                cn(
                  'flex items-center gap-2 px-3.5 py-2.5 rounded-2xl text-xs font-semibold transition-all text-left',
                  isItemActive(item.path)
                    ? 'bg-[#1D1D1F] text-white shadow-sm'
                    : 'bg-white/60 text-[#1D1D1F] hover:bg-white',
                )
              "
              @click="handleNavigate(item.path)"
            >
              <component :is="item.icon" class="w-4 h-4 shrink-0" />
              <span>{{ item.label }}</span>
            </button>
          </div>
        </div>
      </Transition>
    </header>

    <!-- 主内容叙事画卷 -->
    <main class="flex-1 w-full max-w-[1520px] mx-auto px-4 sm:px-6 lg:px-8 pt-3 pb-12">
      <router-view />
    </main>
  </div>
</template>
