<script setup lang="ts">
/**
 * RemoteControl.vue — 定稿（Dinggao）猪舍精密机械调校与 3D 沙盘控制中心
 * =========================================================================
 * - 集成 DinggaoVernierRuler 精密磁力游标刻度尺（惯性阻尼 + 逢 5 节奏刻度 + 低速磁吸 + 逐位锁死读数），
 *   实时驱动风机负压功率、恒温微气候设定、保育照明与单次投喂定量；
 * - 彻底清除橙/绿/粉多色块，统一为冷白 #F8F9FB 面板、#050608 深黑沙盘与唯一冰蓝/钴蓝激活焦点。
 */
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue';
import {
  CheckCircle2,
  Clock,
  Droplets,
  Eye,
  Fan,
  Lightbulb,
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
import DinggaoVernierRuler from '../components/DinggaoVernierRuler.vue';
import { magneticDirective as vMagnetic, springTiltDirective as vSpringTilt } from '../composables/useSpringTilt';
import { cn } from '../utils';

const STORAGE_KEY = 'liangtouwu_remote_control_state_v4';

const feedingStatus = ref({
  active: false,
  progress: 0,
  amount: 2.5,
  history: [
    { time: '06:00', amount: '2.5kg', status: '完成' },
    { time: '09:00', amount: '1.2kg', status: '完成' },
  ],
});

const nextFeedingTime = computed(() => {
  const hour = new Date().getHours();
  if (hour < 6) return '06:00';
  if (hour < 12) return '12:00';
  if (hour < 18) return '18:00';
  return '次日 06:00';
});

const wateringStatus = ref({
  active: true,
  pressure: 0.35,
  dailyUsage: 0.78,
  flowRate: 1.8,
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
        amount: `${feedingStatus.value.amount.toFixed(1)}kg`,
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

function handleRulerInput(device: ControlDevice, nextVal: number) {
  const prevState = device.state;
  device.value = nextVal;
  if (device.type !== 'temp') {
    if (nextVal > 0 && !device.state) {
      device.state = true;
      if (device.type === 'fan' && !prevState) {
        void apiService.controlIoTDevice('on', 'ESP32_Fan_Gateway').catch(() => {});
      }
    } else if (nextVal === 0 && device.state) {
      device.state = false;
      if (device.type === 'fan' && prevState) {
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
  feedingStatus.value.amount = 2.5;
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
    if (iot && (typeof iot.current_state === 'string' || typeof iot.fan_state === 'string')) {
      const fan = devices.value.find((d) => d.type === 'fan');
      if (fan && !localStorage.getItem(STORAGE_KEY)) {
        const stateStr = String(iot.current_state ?? iot.fan_state ?? '').toUpperCase();
        fan.state = stateStr === 'OPEN' || stateStr === 'ON';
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
    <!-- 页面标题区 -->
    <div class="page-header">
      <div>
        <h1 class="page-title">猪舍设备控制</h1>
        <p class="page-subtitle">
          拖拽或滚轮拨动精密游标尺即可调校风机、恒温与照明参数，上方 3D 猪舍实时同步每个设备物理状态。
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-3 shrink-0">
        <p
          v-if="resetToast"
          class="inline-flex items-center gap-1.5 text-sm font-semibold text-[#2563EB]"
          role="status"
        >
          <CheckCircle2 class="w-4 h-4" />
          已恢复默认设置
        </p>

        <button
          type="button"
          class="apple-pill"
          @click="resetAllDevices"
        >
          <RotateCcw class="w-4 h-4" />
          <span>恢复默认设置</span>
        </button>
      </div>
    </div>

    <!-- =========================================================
         3D 可掀顶透视智慧猪舍沙盘舞台（#050608 纯深黑舞台，零 backdrop-blur）
         ========================================================= -->
    <section class="apple-glass-dark !rounded-[28px] relative overflow-hidden">
      <div class="absolute top-4 inset-x-5 z-20 flex flex-wrap items-center justify-between gap-3 pointer-events-none">
        <div class="pointer-events-auto flex flex-wrap items-center gap-2">
          <div class="inline-flex items-center rounded-full p-1 bg-[#050608]/90 border border-white/12" role="group" aria-label="屋顶显示">
            <button
              type="button"
              :aria-pressed="roofOpen"
              :class="
                cn(
                  'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-sm font-semibold transition-colors whitespace-nowrap',
                  roofOpen ? 'bg-white text-[#0B0E14]' : 'text-slate-300 hover:text-white',
                )
              "
              @click="roofOpen = true"
            >
              <Eye class="w-4 h-4" />
              <span>透视</span>
            </button>
            <button
              type="button"
              :aria-pressed="!roofOpen"
              :class="
                cn(
                  'px-3.5 py-1.5 rounded-full text-sm font-semibold transition-colors whitespace-nowrap',
                  !roofOpen ? 'bg-white text-[#0B0E14]' : 'text-slate-300 hover:text-white',
                )
              "
              @click="roofOpen = false"
            >
              加盖
            </button>
          </div>

          <button
            type="button"
            :aria-pressed="alertPenIndex !== null"
            :class="
              cn(
                'px-3.5 py-2 rounded-full text-sm font-semibold border transition-colors whitespace-nowrap',
                alertPenIndex !== null
                  ? 'bg-[#DC2626]/20 border-[#DC2626]/45 text-red-100'
                  : 'bg-[#050608]/90 border-white/12 text-slate-300 hover:text-white',
              )
            "
            @click="alertPenIndex = alertPenIndex === null ? 0 : null"
          >
            {{ alertPenIndex !== null ? '异常栏位高亮：开启' : '异常栏位高亮：关闭' }}
          </button>
        </div>

        <div class="hidden md:flex items-center gap-4 px-4 py-2 rounded-full bg-[#050608]/90 border border-white/12 font-mono text-xs text-slate-200 tabular-nums whitespace-nowrap">
          <span>风机 <strong class="text-[#7DD3FC]">{{ fanDevice?.state ? `${fanDevice.value}%` : 'OFF' }}</strong></span>
          <span class="text-white/25">·</span>
          <span>照明 <strong>{{ lightDevice?.state ? `${lightDevice.value}%` : 'OFF' }}</strong></span>
          <span class="text-white/25">·</span>
          <span>空调 <strong>{{ tempDevice?.value }}°C</strong></span>
        </div>
      </div>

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
         自动喂料精密调校舱 + 恒压供水舱
         ========================================================= -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- 自动喂料系统 -->
      <section v-spring-tilt="{ maxTilt: 1.8, lift: 2 }" class="lg:col-span-7 apple-glass p-6 sm:p-7 flex flex-col justify-between">
        <div class="flex items-start justify-between gap-4 pb-5 border-b border-black/[0.06]">
          <div class="flex items-center gap-3.5">
            <div class="w-11 h-11 rounded-2xl bg-[#F3F5F8] border border-black/[0.06] text-[#0B0E14] flex items-center justify-center shrink-0">
              <Utensils class="w-5 h-5" />
            </div>
            <div>
              <h2 class="section-title">自动喂料</h2>
              <p class="section-note">定时定量管线下料，支持游标尺微调单次投喂配额</p>
            </div>
          </div>

          <span
            class="px-3 py-1 rounded-full text-xs font-bold whitespace-nowrap"
            :class="
              feedingStatus.active
                ? 'bg-[#2563EB]/10 text-[#2563EB]'
                : 'bg-black/[0.05] text-[#525B6A]'
            "
          >
            {{ feedingStatus.active ? '投喂中' : '待机中' }}
          </span>
        </div>

        <div class="grid grid-cols-1 md:grid-cols-12 gap-6 pt-5">
          <div class="md:col-span-7 flex flex-col justify-between space-y-4">
            <div class="grid grid-cols-2 gap-3">
              <div class="rounded-2xl bg-[#F8F9FB] p-4 border border-black/[0.05]">
                <span class="text-xs text-[#525B6A] flex items-center gap-1">
                  <Clock class="w-3.5 h-3.5" /> 下次自动投喂
                </span>
                <p class="font-mono text-2xl font-semibold text-[#0B0E14] mt-1 tabular-nums">
                  {{ nextFeedingTime }}
                </p>
              </div>
              <div class="rounded-2xl bg-[#F8F9FB] p-4 border border-black/[0.05]">
                <span class="text-xs text-[#525B6A] flex items-center gap-1">
                  <Utensils class="w-3.5 h-3.5" /> 标准投喂量
                </span>
                <p class="font-mono text-2xl font-semibold text-[#0B0E14] mt-1 tabular-nums">
                  {{ feedingStatus.amount.toFixed(1) }} <small class="font-sans text-xs font-medium text-[#525B6A]">kg/头</small>
                </p>
              </div>
            </div>

            <!-- 定稿精密磁力游标尺：定量下料微调 -->
            <DinggaoVernierRuler
              v-model="feedingStatus.amount"
              :min="0.5"
              :max="5.0"
              :step="0.1"
              :decimals="1"
              unit="kg"
              label="单次下料配额游标"
              :disabled="feedingStatus.active"
            />

            <div v-if="feedingStatus.active" class="rounded-2xl bg-[#2563EB]/[0.07] border border-[#2563EB]/20 p-3.5 space-y-2">
              <div class="flex justify-between text-xs font-bold text-[#0B0E14]">
                <span>管线精准下料进度</span>
                <span class="font-mono tabular-nums text-[#2563EB]">{{ feedingStatus.progress }}%</span>
              </div>
              <div class="w-full h-1.5 bg-white rounded-full overflow-hidden">
                <div
                  class="h-full bg-gradient-to-r from-[#2563EB] to-[#7DD3FC] rounded-full transition-[width] duration-150"
                  :style="{ width: `${feedingStatus.progress}%` }"
                ></div>
              </div>
            </div>

            <button
              v-magnetic="5"
              type="button"
              :disabled="feedingStatus.active"
              class="w-full apple-btn-primary !py-3.5 disabled:opacity-55"
              @click="toggleFeeding"
            >
              <RefreshCw v-if="feedingStatus.active" class="w-4 h-4 animate-spin text-[#7DD3FC]" />
              <Zap v-else class="w-4 h-4 text-[#7DD3FC]" />
              <span>{{ feedingStatus.active ? '正在投喂…' : '立即投喂' }}</span>
            </button>
          </div>

          <div class="md:col-span-5 rounded-2xl bg-[#F8F9FB] border border-black/[0.05] p-4 flex flex-col">
            <h3 class="section-note font-semibold mb-3">今日投喂记录</h3>
            <div class="space-y-2 overflow-y-auto max-h-56 custom-scrollbar">
              <div
                v-for="(log, i) in feedingStatus.history"
                :key="i"
                class="flex items-center justify-between rounded-xl bg-white px-3.5 py-2.5 border border-black/[0.05]"
              >
                <div>
                  <p class="font-mono text-xs font-bold text-[#0B0E14] tabular-nums">{{ log.time }}</p>
                  <p class="section-note font-mono tabular-nums">投喂 {{ log.amount }}</p>
                </div>
                <span class="px-2.5 py-0.5 rounded-full bg-black/[0.05] text-[#0B0E14] text-xs font-semibold">
                  {{ log.status }}
                </span>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- 自动供水中心 -->
      <section v-spring-tilt="{ maxTilt: 1.8, lift: 2 }" class="lg:col-span-5 apple-glass p-6 sm:p-7 flex flex-col justify-between">
        <div>
          <div class="flex items-start justify-between gap-4 pb-5 border-b border-black/[0.06]">
            <div class="flex items-center gap-3.5">
              <div class="w-11 h-11 rounded-2xl bg-[#2563EB]/[0.08] border border-[#2563EB]/20 text-[#2563EB] flex items-center justify-center shrink-0">
                <Droplets class="w-5 h-5" />
              </div>
              <div>
                <h2 class="section-title">供水</h2>
                <p class="section-note">恒压饮水管网，关阀后压力与流量归零</p>
              </div>
            </div>
            <span
              :class="[
                'w-2.5 h-2.5 rounded-full mt-2',
                wateringStatus.active ? 'bg-[#2563EB] pulse-indicator' : 'bg-slate-300',
              ]"
            ></span>
          </div>

          <div class="grid grid-cols-2 gap-3 mt-5">
            <div class="rounded-2xl bg-[#F8F9FB] p-4 border border-black/[0.05]">
              <p class="section-note">当前水压</p>
              <p
                class="font-mono text-2xl font-semibold mt-1 tabular-nums transition-colors"
                :class="wateringStatus.active ? 'text-[#0B0E14]' : 'text-[#7B8494]'"
              >
                {{ effectiveWaterPressure }} <small class="font-sans text-xs font-normal text-[#525B6A]">MPa</small>
              </p>
            </div>
            <div class="rounded-2xl bg-[#F8F9FB] p-4 border border-black/[0.05]">
              <p class="section-note">实时流速</p>
              <p
                class="font-mono text-2xl font-semibold mt-1 tabular-nums transition-colors"
                :class="wateringStatus.active ? 'text-[#0B0E14]' : 'text-[#7B8494]'"
              >
                {{ effectiveWaterFlow }} <small class="font-sans text-xs font-normal text-[#525B6A]">L/min</small>
              </p>
            </div>
          </div>

          <!-- 精密阻尼拨杆开关（唯一钴蓝激活焦点） -->
          <div class="mt-4 rounded-2xl bg-[#F8F9FB] border border-black/[0.05] p-4 flex items-center justify-between">
            <div>
              <p class="text-xs font-bold text-[#0B0E14]">供水总阀</p>
              <p class="text-xs text-[#525B6A] mt-0.5">
                当前处于 <strong :class="wateringStatus.active ? 'text-[#2563EB]' : 'text-[#525B6A]'">{{ wateringStatus.active ? '开启稳压' : '关闭截断' }}</strong> 状态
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
                  wateringStatus.active ? 'bg-[#2563EB]' : 'bg-black/15',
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
            <span class="text-[#525B6A] font-medium">今日累计用水</span>
            <span class="font-mono font-bold text-[#0B0E14] tabular-nums">{{ wateringStatus.dailyUsage }} m³</span>
          </div>
          <div class="h-8 w-full">
            <svg class="w-full h-full chart-line" viewBox="0 0 100 30" preserveAspectRatio="none">
              <path d="M 0,24 Q 15,19 30,21 T 50,14 T 75,17 T 100,18" fill="none" stroke="#2563EB" stroke-linecap="round" stroke-width="2.2"></path>
            </svg>
          </div>
        </div>
      </section>
    </div>

    <!-- =========================================================
         云端设备集群：定稿精密游标卡尺控制瓷砖
         ========================================================= -->
    <section class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
      <div
        v-for="device in devices"
        :key="device.id"
        class="apple-glass p-6 flex flex-col justify-between"
      >
        <div>
          <div class="flex items-start justify-between mb-4">
            <div
              :class="
                cn(
                  'w-11 h-11 rounded-2xl flex items-center justify-center transition-colors',
                  device.state
                    ? 'bg-[#0B0E14] text-white shadow-sm'
                    : 'bg-black/[0.05] text-[#525B6A]',
                )
              "
            >
              <Fan v-if="device.type === 'fan'" :class="['w-5 h-5', device.state ? 'animate-spin-slow text-[#7DD3FC]' : '']" />
              <Lightbulb v-else-if="device.type === 'light'" :class="['w-5 h-5', device.state ? 'text-[#7DD3FC]' : '']" />
              <Thermometer v-else-if="device.type === 'temp'" :class="['w-5 h-5', device.state ? 'text-[#7DD3FC]' : '']" />
              <Video v-else :class="['w-5 h-5', device.state ? 'text-[#7DD3FC]' : '']" />
            </div>

            <button
              type="button"
              role="switch"
              :aria-checked="device.state"
              :aria-label="`切换 ${device.name}`"
              :class="
                cn(
                  'w-12 h-7 rounded-full relative transition-colors duration-300 ease-apple-spring',
                  device.state ? 'bg-[#2563EB]' : 'bg-black/15',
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

          <h3 class="section-title">{{ device.name }}</h3>
          <p class="text-xs text-[#525B6A] mt-0.5">
            {{ device.zone }} ·
            <strong :class="device.state ? 'text-[#2563EB]' : 'text-[#525B6A]'">
              {{ device.state ? '运行中' : '已关闭' }}
            </strong>
          </p>
        </div>

        <!-- 数值型设备：采用定稿精密磁力游标刻度尺替代简陋加减按钮（关机态收敛为中性灰针，仅运行中设备点亮冰蓝/钴蓝焦点） -->
        <div v-if="device.value !== null" class="mt-4 pt-3.5 border-t border-black/[0.06]">
          <DinggaoVernierRuler
            :model-value="device.state ? device.value : (device.type === 'temp' ? device.value : 0)"
            :min="device.type === 'temp' ? 16 : 0"
            :max="device.type === 'temp' ? 32 : 100"
            :step="device.type === 'temp' ? 1 : 5"
            :decimals="0"
            :unit="device.type === 'temp' ? '°C' : '%'"
            :label="device.type === 'temp' ? '目标恒温' : '输出功率'"
            :disabled="!device.state"
            @update:model-value="(val) => handleRulerInput(device, val)"
          />
        </div>

        <!-- 云台设备：等宽角度锁位与精密微动按键 -->
        <div v-else class="mt-4 pt-3.5 border-t border-black/[0.06] space-y-3 text-xs">
          <div class="flex items-center justify-between">
            <span class="font-mono tabular-nums text-xs text-[#0B0E14] font-medium">
              水平 {{ ptzState.pan >= 0 ? `+${ptzState.pan}` : ptzState.pan }}° · 俯仰 {{ ptzState.tilt }}°
            </span>
            <span
              class="inline-flex items-center gap-1 font-bold whitespace-nowrap"
              :class="device.state ? 'text-[#2563EB]' : 'text-[#525B6A]'"
            >
              <CheckCircle2 v-if="device.state" class="w-3.5 h-3.5" />
              {{ device.state ? '在线' : '待机' }}
            </span>
          </div>
          <div class="grid grid-cols-4 gap-1.5">
            <button
              type="button"
              class="py-1.5 rounded-lg bg-[#F8F9FB] hover:bg-white border border-black/[0.06] text-xs font-semibold text-[#0B0E14] transition-colors"
              @click="nudgePtz(-15, 0)"
            >
              左旋
            </button>
            <button
              type="button"
              class="py-1.5 rounded-lg bg-[#F8F9FB] hover:bg-white border border-black/[0.06] text-xs font-semibold text-[#0B0E14] transition-colors"
              @click="nudgePtz(0, -6)"
            >
              俯视
            </button>
            <button
              type="button"
              class="py-1.5 rounded-lg bg-[#F8F9FB] hover:bg-white border border-black/[0.06] text-xs font-semibold text-[#0B0E14] transition-colors"
              @click="nudgePtz(15, 0)"
            >
              右旋
            </button>
            <button
              type="button"
              class="py-1.5 rounded-lg bg-black/[0.05] hover:bg-black/[0.1] text-xs font-semibold text-[#525B6A] transition-colors"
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
