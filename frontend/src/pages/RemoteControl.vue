<script setup lang="ts">
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import {
  CheckCircle2,
  Clock,
  Droplets,
  Eye,
  Fan,
  Lightbulb,
  Minus,
  Plus,
  RefreshCw,
  RotateCcw,
  Thermometer,
  Utensils,
  Video,
  Zap,
} from 'lucide-vue-next';
import { apiService } from '../api';
import { SIMULATION_ACTION_EVENT } from '../services/alertVoice';
import SmartBarn3DStage from '../components/SmartBarn3DStage.vue';
import { cn } from '../utils';

const STORAGE_KEY = 'liangtouwu_remote_control_state_v4';

// 喂食系统状态
const feedingStatus = ref({
  active: false,
  nextTime: '12:00',
  progress: 0,
  amount: 2.5,
  history: [
    { time: '06:00', amount: '2.5kg', status: '完成' },
    { time: '09:00', amount: '1.2kg', status: '完成' },
  ],
});

// 给水系统状态
const wateringStatus = ref({
  active: true,
  pressure: 0.35,
  dailyUsage: 42.8,
  flowRate: 1.2,
});

const effectiveWaterPressure = computed(() =>
  wateringStatus.value.active ? wateringStatus.value.pressure.toFixed(2) : '0.00',
);
const effectiveWaterFlow = computed(() =>
  wateringStatus.value.active ? wateringStatus.value.flowRate.toFixed(1) : '0.0',
);

interface ControlDevice {
  id: string;
  name: string;
  zone: string;
  type: 'fan' | 'light' | 'temp' | 'camera';
  state: boolean;
  value: number | null;
}

const DEFAULT_DEVICES: ControlDevice[] = [
  { id: 'fan-1', name: '01栋主风扇', zone: '负压新风涡轮', type: 'fan', state: true, value: 65 },
  { id: 'light-1', name: '保育舍照明', zone: '生物节律暖光', type: 'light', state: false, value: 0 },
  { id: 'temp-1', name: '恒温空调系统', zone: '全域微气候', type: 'temp', state: true, value: 24 },
  { id: 'camera-ptz', name: '云台摄像机', zone: 'AI 双目追踪', type: 'camera', state: true, value: null },
];

const devices = ref<ControlDevice[]>(DEFAULT_DEVICES.map((d) => ({ ...d })));
const ptzState = reactive({ pan: 0, tilt: -12 });
const roofOpen = ref(true);
const alertPenIndex = ref<number | null>(0);
const resetToast = ref(false);

const fanDevice = computed(() => devices.value.find((d) => d.type === 'fan'));
const lightDevice = computed(() => devices.value.find((d) => d.type === 'light'));
const tempDevice = computed(() => devices.value.find((d) => d.type === 'temp'));

let feedingTimer: ReturnType<typeof setInterval> | null = null;
let feedingDoneTimer: ReturnType<typeof setTimeout> | null = null;
let resetToastTimer: ReturnType<typeof setTimeout> | null = null;

function persistControlState() {
  try {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        devices: devices.value,
        waterActive: wateringStatus.value.active,
        roofOpen: roofOpen.value,
        alertPenIndex: alertPenIndex.value,
        ptz: { pan: ptzState.pan, tilt: ptzState.tilt },
      }),
    );
  } catch {
    // ignore storage errors
  }
}

watch(
  [devices, () => wateringStatus.value.active, roofOpen, alertPenIndex, () => ptzState.pan, () => ptzState.tilt],
  () => {
    persistControlState();
  },
  { deep: true },
);

function toggleFeeding() {
  if (feedingStatus.value.active) return;
  feedingStatus.value.active = true;
  feedingStatus.value.progress = 0;

  let p = 0;
  feedingTimer = setInterval(() => {
    p += 5;
    feedingStatus.value.progress = p;
    if (p >= 100) {
      if (feedingTimer) {
        clearInterval(feedingTimer);
        feedingTimer = null;
      }
      const nowStr = new Date().toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      });
      feedingStatus.value.history.unshift({
        time: nowStr,
        amount: `${feedingStatus.value.amount}kg`,
        status: '完成',
      });
      if (feedingDoneTimer) clearTimeout(feedingDoneTimer);
      feedingDoneTimer = setTimeout(() => {
        feedingStatus.value.active = false;
        feedingStatus.value.progress = 0;
        feedingDoneTimer = null;
      }, 800);
    }
  }, 100);
}

function toggleDevice(id: string) {
  const device = devices.value.find((d) => d.id === id);
  if (!device) return;
  device.state = !device.state;
  if (device.type === 'light') {
    device.value = device.state ? 85 : 0;
  }
  if (device.type === 'fan') {
    void apiService.controlIoTDevice(device.state ? 'on' : 'off', 'ESP32_Fan_Gateway').catch(() => {});
  }
}

function adjustDeviceValue(device: ControlDevice, delta: number) {
  if (device.value === null) return;
  if (device.type === 'temp') {
    device.value = Math.min(32, Math.max(16, device.value + delta));
  } else {
    device.value = Math.min(100, Math.max(0, device.value + delta * 5));
    if (device.value > 0 && !device.state) {
      device.state = true;
      if (device.type === 'fan') {
        void apiService.controlIoTDevice('on', 'ESP32_Fan_Gateway').catch(() => {});
      }
    } else if (device.value === 0 && device.type !== 'temp') {
      device.state = false;
      if (device.type === 'fan') {
        void apiService.controlIoTDevice('off', 'ESP32_Fan_Gateway').catch(() => {});
      }
    }
  }
}

function nudgePtz(dPan: number, dTilt: number, reset = false) {
  const cam = devices.value.find((d) => d.type === 'camera');
  if (cam && !cam.state) cam.state = true;
  if (reset) {
    ptzState.pan = 0;
    ptzState.tilt = -12;
    return;
  }
  ptzState.pan = Math.max(-90, Math.min(90, ptzState.pan + dPan));
  ptzState.tilt = Math.max(-45, Math.min(20, ptzState.tilt + dTilt));
}

function resetAllDevices() {
  devices.value = DEFAULT_DEVICES.map((d) => ({ ...d }));
  wateringStatus.value.active = true;
  roofOpen.value = true;
  alertPenIndex.value = 0;
  ptzState.pan = 0;
  ptzState.tilt = -12;
  void apiService.controlIoTDevice('on', 'ESP32_Fan_Gateway').catch(() => {});
  resetToast.value = true;
  if (resetToastTimer) clearTimeout(resetToastTimer);
  resetToastTimer = setTimeout(() => {
    resetToast.value = false;
  }, 2500);
}

function handleSimulationAction(e: Event) {
  const detail = (e as CustomEvent)?.detail;
  if (detail?.icon === 'fan') {
    const fan = devices.value.find((d) => d.type === 'fan');
    if (fan) {
      fan.state = true;
      fan.value = 85;
      void apiService.controlIoTDevice('on', 'ESP32_Fan_Gateway').catch(() => {});
    }
  }
}

onMounted(async () => {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed?.devices) && parsed.devices.length === DEFAULT_DEVICES.length) {
        devices.value = parsed.devices;
      }
      if (typeof parsed?.waterActive === 'boolean') wateringStatus.value.active = parsed.waterActive;
      if (typeof parsed?.roofOpen === 'boolean') roofOpen.value = parsed.roofOpen;
      if (parsed?.alertPenIndex === null || typeof parsed?.alertPenIndex === 'number') {
        alertPenIndex.value = parsed.alertPenIndex;
      }
      if (parsed?.ptz) {
        ptzState.pan = Number(parsed.ptz.pan ?? 0);
        ptzState.tilt = Number(parsed.ptz.tilt ?? -12);
      }
    }
  } catch {
    // ignore corrupt local state
  }

  try {
    const iot = await apiService.getIoTDeviceStatus();
    if (iot && typeof iot.fan_state === 'string') {
      const fan = devices.value.find((d) => d.type === 'fan');
      if (fan && !localStorage.getItem(STORAGE_KEY)) {
        fan.state = iot.fan_state === 'on';
      }
    }
  } catch {
    // fallback to local state
  }

  window.addEventListener(SIMULATION_ACTION_EVENT, handleSimulationAction as EventListener);
});

onUnmounted(() => {
  if (feedingTimer) clearInterval(feedingTimer);
  if (feedingDoneTimer) clearTimeout(feedingDoneTimer);
  if (resetToastTimer) clearTimeout(resetToastTimer);
  window.removeEventListener(SIMULATION_ACTION_EVENT, handleSimulationAction as EventListener);
});
</script>

<template>
  <div class="space-y-7 pb-8">
    <!-- 顶部叙事头 -->
    <div class="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
      <div>
        <span class="awwwards-label text-emerald-700 block mb-1">
          ISOMETRIC 3D BARN DIORAMA · APPLE CONTROL CENTER
        </span>
        <h1 class="awwwards-display text-3xl sm:text-4xl text-[#1D1D1F]">
          3D 智慧猪舍沙盘与远程智控
        </h1>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <span
          v-if="resetToast"
          class="apple-pill !text-emerald-700"
        >
          <CheckCircle2 class="w-3.5 h-3.5" />
          已恢复全部设备标准预设
        </span>

        <button
          v-magnetic="6"
          type="button"
          class="apple-pill cursor-pointer"
          @click="resetAllDevices"
        >
          <RotateCcw class="w-3.5 h-3.5" />
          <span>一键重置所有设备</span>
        </button>
      </div>
    </div>

    <!-- =========================================================
         3D 可掀顶透视智慧猪舍沙盘舞台（与下方全部开关/滑块实时物理联动！）
         ========================================================= -->
    <section class="apple-glass-dark !rounded-[32px] relative overflow-hidden border border-white/10 shadow-2xl">
      <!-- 悬浮于深空沙盘顶部的极简控制条 -->
      <div class="absolute top-4 inset-x-5 z-20 flex flex-wrap items-center justify-between gap-3 pointer-events-none">
        <div class="pointer-events-auto flex flex-wrap items-center gap-2">
          <button
            type="button"
            :class="
              cn(
                'px-3.5 py-1.5 rounded-full text-xs font-mono tracking-wider border backdrop-blur-xl transition-all cursor-pointer inline-flex items-center gap-1.5',
                roofOpen
                  ? 'bg-white text-[#0B0E14] border-white font-semibold'
                  : 'bg-slate-900/75 text-slate-200 border-white/15 hover:bg-slate-800',
              )
            "
            @click="roofOpen = !roofOpen"
          >
            <Eye class="w-3.5 h-3.5" />
            <span>{{ roofOpen ? '内部透视开启' : '闭合钢构屋盖' }}</span>
          </button>

          <button
            type="button"
            :class="
              cn(
                'px-3.5 py-1.5 rounded-full text-xs font-mono tracking-wider border backdrop-blur-xl transition-all cursor-pointer',
                alertPenIndex !== null
                  ? 'bg-rose-500/25 text-rose-200 border-rose-400/50'
                  : 'bg-slate-900/75 text-slate-300 border-white/15 hover:bg-slate-800',
              )
            "
            @click="alertPenIndex = alertPenIndex === null ? 0 : null"
          >
            <span>{{ alertPenIndex !== null ? '[!] 01栏热应激锁定' : '[+] 模拟栏位异常' }}</span>
          </button>
        </div>

        <div class="hidden md:flex items-center gap-4 px-4 py-1.5 rounded-full bg-slate-900/75 backdrop-blur-xl border border-white/12 text-[11px] font-mono tracking-wider text-slate-300">
          <span>FAN {{ fanDevice?.state ? `${fanDevice.value}%` : 'OFF' }}</span>
          <span class="text-slate-600">·</span>
          <span>LIGHT {{ lightDevice?.state ? 'ON' : 'OFF' }}</span>
          <span class="text-slate-600">·</span>
          <span class="tabular-nums">HVAC {{ tempDevice?.value }}°C</span>
        </div>
      </div>

      <!-- Three.js 工业精工级深空 3D 猪舍沙盘 -->
      <div class="w-full h-[380px] sm:h-[450px]">
        <SmartBarn3DStage
          :roof-open="roofOpen"
          :feeding-active="feedingStatus.active"
          :water-active="wateringStatus.active"
          :fan-active="Boolean(fanDevice?.state)"
          :fan-power="fanDevice?.value ?? 65"
          :light-active="Boolean(lightDevice?.state)"
          :temp-value="tempDevice?.value ?? 24"
          :alert-pen-index="alertPenIndex"
        />
      </div>
    </section>

    <!-- =========================================================
         iOS Control Center 风格：自动喂食舱 + 恒压供水舱
         ========================================================= -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- 自动喂食系统 -->
      <section v-spring-tilt="{ maxTilt: 2.2, lift: 3 }" class="lg:col-span-7 apple-glass p-6 sm:p-7 flex flex-col justify-between">
        <div class="flex items-start justify-between gap-4 pb-5 border-b border-black/[0.06]">
          <div class="flex items-center gap-3.5">
            <div class="w-11 h-11 rounded-2xl bg-[#FF9F0A]/15 text-[#FF9F0A] flex items-center justify-center shrink-0">
              <Utensils class="w-5 h-5" />
            </div>
            <div>
              <h2 class="text-lg font-bold text-[#1D1D1F]">自动喂食系统</h2>
              <p class="text-xs text-[#6E6E73]">智能精准下料管线 · 联动上方 3D 琥珀饲喂管</p>
            </div>
          </div>

          <span
            class="px-3 py-1 rounded-full text-xs font-bold"
            :class="
              feedingStatus.active
                ? 'bg-[#34C759]/15 text-emerald-700'
                : 'bg-black/[0.05] text-[#6E6E73]'
            "
          >
            {{ feedingStatus.active ? '投喂中' : '待机中' }}
          </span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-12 gap-6 pt-5">
          <div class="md:col-span-7 flex flex-col justify-between space-y-4">
            <div class="grid grid-cols-2 gap-3">
              <div class="rounded-2xl bg-white/75 p-4 border border-white">
                <span class="text-[11px] text-[#6E6E73] flex items-center gap-1">
                  <Clock class="w-3.5 h-3.5" /> 下次自动投喂
                </span>
                <p class="text-2xl font-bold text-[#1D1D1F] mt-1 tabular-nums">
                  {{ feedingStatus.nextTime }}
                </p>
              </div>
              <div class="rounded-2xl bg-white/75 p-4 border border-white">
                <span class="text-[11px] text-[#6E6E73] flex items-center gap-1">
                  <Utensils class="w-3.5 h-3.5" /> 标准投喂量
                </span>
                <p class="text-2xl font-bold text-[#1D1D1F] mt-1 tabular-nums">
                  {{ feedingStatus.amount }} <small class="text-xs font-medium text-[#6E6E73]">kg/头</small>
                </p>
              </div>
            </div>

            <div v-if="feedingStatus.active" class="rounded-2xl bg-emerald-500/10 p-3.5 space-y-2">
              <div class="flex justify-between text-xs font-bold text-emerald-800">
                <span>管线精准下料进度</span>
                <span class="font-mono tabular-nums">{{ feedingStatus.progress }}%</span>
              </div>
              <div class="w-full h-2 bg-white/80 rounded-full overflow-hidden">
                <div
                  class="h-full bg-gradient-to-r from-emerald-500 to-[#34C759] rounded-full transition-all duration-150"
                  :style="{ width: `${feedingStatus.progress}%` }"
                ></div>
              </div>
            </div>

            <button
              v-magnetic="6"
              type="button"
              :disabled="feedingStatus.active"
              class="w-full apple-btn-primary !py-3.5 disabled:opacity-55"
              @click="toggleFeeding"
            >
              <RefreshCw v-if="feedingStatus.active" class="w-4 h-4 animate-spin" />
              <Zap v-else class="w-4 h-4 text-[#FF9F0A]" />
              <span>{{ feedingStatus.active ? '正在执行投喂操作…' : '立即启动手动投喂' }}</span>
            </button>
          </div>

          <div class="md:col-span-5 rounded-2xl bg-white/65 border border-white p-4 flex flex-col">
            <h3 class="text-xs font-bold text-[#6E6E73] mb-3">今日投喂历史</h3>
            <div class="space-y-2 overflow-y-auto max-h-44 custom-scrollbar">
              <div
                v-for="(log, i) in feedingStatus.history"
                :key="i"
                class="flex items-center justify-between rounded-xl bg-white/90 px-3.5 py-2.5 shadow-sm"
              >
                <div>
                  <p class="text-xs font-bold text-[#1D1D1F] tabular-nums">{{ log.time }}</p>
                  <p class="text-[11px] text-[#6E6E73]">完成配额：{{ log.amount }}</p>
                </div>
                <span class="px-2.5 py-0.5 rounded-full bg-emerald-500/12 text-emerald-700 text-[11px] font-bold">
                  {{ log.status }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- 自动供水中心 -->
      <section v-spring-tilt="{ maxTilt: 2.5, lift: 3 }" class="lg:col-span-5 apple-glass p-6 sm:p-7 flex flex-col justify-between">
        <div>
          <div class="flex items-start justify-between gap-4 pb-5 border-b border-black/[0.06]">
            <div class="flex items-center gap-3.5">
              <div class="w-11 h-11 rounded-2xl bg-[#32ADE6]/15 text-[#0071E3] flex items-center justify-center shrink-0">
                <Droplets class="w-5 h-5" />
              </div>
              <div>
                <h2 class="text-lg font-bold text-[#1D1D1F]">自动供水中心</h2>
                <p class="text-xs text-[#6E6E73]">联动 3D 沙盘蓝色恒压饮水管网</p>
              </div>
            </div>
            <span
              :class="[
                'w-3 h-3 rounded-full mt-2',
                wateringStatus.active ? 'bg-[#34C759] pulse-indicator' : 'bg-slate-300',
              ]"
            ></span>
          </div>

          <div class="grid grid-cols-2 gap-3 mt-5">
            <div class="rounded-2xl bg-white/75 p-4 border border-white">
              <p class="text-[11px] text-[#6E6E73]">当前水压</p>
              <p class="text-2xl font-bold text-[#1D1D1F] mt-1 tabular-nums transition-colors" :class="!wateringStatus.active ? 'text-[#86868B]' : ''">
                {{ effectiveWaterPressure }} <small class="text-xs font-normal text-[#6E6E73]">MPa</small>
              </p>
            </div>
            <div class="rounded-2xl bg-white/75 p-4 border border-white">
              <p class="text-[11px] text-[#6E6E73]">实时流速</p>
              <p class="text-2xl font-bold text-[#1D1D1F] mt-1 tabular-nums transition-colors" :class="!wateringStatus.active ? 'text-[#86868B]' : ''">
                {{ effectiveWaterFlow }} <small class="text-xs font-normal text-[#6E6E73]">L/min</small>
              </p>
            </div>
          </div>

          <!-- iOS 原生手感饱满胶囊开关 -->
          <div class="mt-4 rounded-2xl bg-white/75 border border-white p-4 flex items-center justify-between">
            <div>
              <p class="text-xs font-bold text-[#1D1D1F]">供水总阀控制开关</p>
              <p class="text-[11px] text-[#6E6E73] mt-0.5">
                当前处于 <strong :class="wateringStatus.active ? 'text-emerald-700' : 'text-[#6E6E73]'">{{ wateringStatus.active ? '开启稳压' : '关闭截断' }}</strong> 状态
              </p>
            </div>
            <button
              type="button"
              role="switch"
              :aria-checked="wateringStatus.active"
              aria-label="供水控制开关"
              :class="
                cn(
                  'w-12 h-7 rounded-full relative transition-colors duration-300 ease-apple-spring shrink-0',
                  wateringStatus.active ? 'bg-[#34C759]' : 'bg-black/15',
                )
              "
              @click="wateringStatus.active = !wateringStatus.active"
            >
              <span
                :class="
                  cn(
                    'absolute top-0.5 left-0.5 w-6 h-6 bg-white rounded-full shadow-md transition-transform duration-300 ease-apple-spring',
                    wateringStatus.active ? 'translate-x-5' : 'translate-x-0',
                  )
                "
              ></span>
            </button>
          </div>
        </div>

        <div class="pt-4 mt-4 border-t border-black/[0.06]">
          <div class="flex justify-between text-xs mb-1.5">
            <span class="text-[#6E6E73] font-medium">今日累积饮水消耗</span>
            <span class="font-bold text-[#1D1D1F] tabular-nums">{{ wateringStatus.dailyUsage }} m³</span>
          </div>
          <div class="h-8 w-full">
            <svg class="w-full h-full chart-line" viewBox="0 0 100 30" preserveAspectRatio="none">
              <path d="M 0,24 Q 15,19 30,21 T 50,14 T 75,17 T 100,18" fill="none" stroke="#0071E3" stroke-linecap="round" stroke-width="2.5"></path>
            </svg>
          </div>
        </div>
      </section>
    </div>

    <!-- =========================================================
         云端设备集群 Apple HomeKit 风格液态玻璃控制瓷砖
         ========================================================= -->
    <section class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
      <div
        v-for="device in devices"
        :key="device.id"
        v-spring-tilt
        class="apple-glass p-6 flex flex-col justify-between"
      >
        <div>
          <div class="flex items-start justify-between mb-5">
            <div
              :class="
                cn(
                  'w-11 h-11 rounded-2xl flex items-center justify-center transition-colors',
                  device.state
                    ? 'bg-[#1D1D1F] text-white shadow-md'
                    : 'bg-black/[0.05] text-[#86868B]',
                )
              "
            >
              <Fan v-if="device.type === 'fan'" :class="['w-5 h-5', device.state ? 'animate-spin-slow' : '']" />
              <Lightbulb v-else-if="device.type === 'light'" class="w-5 h-5" />
              <Thermometer v-else-if="device.type === 'temp'" class="w-5 h-5" />
              <Video v-else class="w-5 h-5" />
            </div>

            <button
              type="button"
              role="switch"
              :aria-checked="device.state"
              :aria-label="`切换 ${device.name}`"
              :class="
                cn(
                  'w-12 h-7 rounded-full relative transition-colors duration-300 ease-apple-spring',
                  device.state ? 'bg-[#34C759]' : 'bg-black/15',
                )
              "
              @click="toggleDevice(device.id)"
            >
              <span
                :class="
                  cn(
                    'absolute top-0.5 left-0.5 w-6 h-6 bg-white rounded-full shadow-md transition-transform duration-300 ease-apple-spring',
                    device.state ? 'translate-x-5' : 'translate-x-0',
                  )
                "
              ></span>
            </button>
          </div>

          <h3 class="text-base font-bold text-[#1D1D1F]">{{ device.name }}</h3>
          <p class="text-xs text-[#6E6E73] mt-0.5">
            {{ device.zone }} ·
            <strong :class="device.state ? 'text-emerald-700' : 'text-[#86868B]'">
              {{ device.state ? '运行中' : '已关闭' }}
            </strong>
          </p>
        </div>

        <div v-if="device.value !== null" class="mt-5 pt-4 border-t border-black/[0.06] space-y-2.5">
          <div class="flex items-center justify-between text-xs">
            <span class="text-[#6E6E73] font-medium">
              {{ device.type === 'temp' ? '设定温度' : '输出功率' }}
            </span>
            <div class="flex items-center gap-1.5">
              <button
                type="button"
                aria-label="调低"
                class="w-6 h-6 rounded-full bg-white hover:bg-slate-100 shadow-sm flex items-center justify-center text-[#1D1D1F]"
                @click="adjustDeviceValue(device, -1)"
              >
                <Minus class="w-3 h-3" />
              </button>
              <span class="font-mono font-bold text-[#1D1D1F] w-11 text-center tabular-nums">
                {{ device.value }}{{ device.type === 'temp' ? '°C' : '%' }}
              </span>
              <button
                type="button"
                aria-label="调高"
                class="w-6 h-6 rounded-full bg-white hover:bg-slate-100 shadow-sm flex items-center justify-center text-[#1D1D1F]"
                @click="adjustDeviceValue(device, 1)"
              >
                <Plus class="w-3 h-3" />
              </button>
            </div>
          </div>

          <div class="w-full h-2 bg-black/[0.06] rounded-full overflow-hidden">
            <div
              :class="cn('h-full rounded-full transition-all', device.state ? 'bg-[#1D1D1F]' : 'bg-slate-300')"
              :style="{ width: `${device.type === 'temp' ? Math.min(100, (device.value / 40) * 100) : device.value}%` }"
            ></div>
          </div>
        </div>

        <div v-else class="mt-5 pt-4 border-t border-black/[0.06] space-y-2.5 text-xs">
          <div class="flex items-center justify-between">
            <span class="font-mono text-[11px] text-[#6E6E73] tabular-nums">
              PAN {{ ptzState.pan >= 0 ? `+${ptzState.pan}` : ptzState.pan }}° · TILT {{ ptzState.tilt }}°
            </span>
            <span
              class="inline-flex items-center gap-1 font-bold"
              :class="device.state ? 'text-emerald-700' : 'text-[#86868B]'"
            >
              <CheckCircle2 v-if="device.state" class="w-3.5 h-3.5" />
              {{ device.state ? '链路正常' : '休眠待机' }}
            </span>
          </div>
          <div class="grid grid-cols-4 gap-1.5">
            <button
              type="button"
              class="py-1 rounded-lg bg-white hover:bg-slate-100 shadow-sm text-[11px] font-semibold text-[#1D1D1F]"
              @click="nudgePtz(-15, 0)"
            >
              左旋
            </button>
            <button
              type="button"
              class="py-1 rounded-lg bg-white hover:bg-slate-100 shadow-sm text-[11px] font-semibold text-[#1D1D1F]"
              @click="nudgePtz(0, -6)"
            >
              俯视
            </button>
            <button
              type="button"
              class="py-1 rounded-lg bg-white hover:bg-slate-100 shadow-sm text-[11px] font-semibold text-[#1D1D1F]"
              @click="nudgePtz(15, 0)"
            >
              右旋
            </button>
            <button
              type="button"
              class="py-1 rounded-lg bg-black/[0.05] hover:bg-black/[0.1] text-[11px] font-semibold text-[#515154]"
              @click="nudgePtz(0, 0, true)"
            >
              归中
            </button>
          </div>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
@keyframes spin-slow {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}
.animate-spin-slow {
  animation: spin-slow 2.6s linear infinite;
}
</style>
