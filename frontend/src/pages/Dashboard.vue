<script setup lang="ts">
/**
 * Dashboard.vue — 真实数据驱动的牧场运行总览首页（面向正式答辩与生产运营）
 * =========================================================================
 * - 所有核心指标、环境趋势、异常待诊队列、监控在线率与最新告警均直接消费后端接口：
 *   /api/dashboard/stats, /api/pigs/list, /api/pigs/abnormal,
 *   /api/environment/trends, /api/cameras, /api/alerts 及实时 SSE 推流。
 * - 不在总览首页放置模拟拆解或假传感器演示台；异常个体的 3D 部位定位与深度问诊
 *   直接联动跳转至 /pig-bot（异常问诊）与 /anatomy（全息解剖诊断）。
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';
import * as echarts from 'echarts';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Bot,
  Camera,
  CheckCircle2,
  Layers,
  Scale,
  Sliders,
  Thermometer,
  TrendingUp,
  Video,
} from 'lucide-vue-next';
import { apiService, type Alert, type Camera as CameraItem } from '../api';
import { ALERT_RECEIVED_EVENT } from '../services/alertVoice';
import http, { assetUrl, cn } from '../utils';

const router = useRouter();

interface RealPigRecord {
  id?: string;
  pigId?: string;
  score?: number;
  issue?: string | null;
  bodyTemp?: number;
  activityLevel?: number;
  breed?: string;
  area?: string;
  currentWeightKg?: number;
  currentMonth?: number;
}

function resolvePigId(pig: RealPigRecord): string {
  return String(pig.id || pig.pigId || '');
}

interface EnvTrendItem {
  id?: number;
  time: string;
  area: string;
  temperature: number;
  humidity: number;
}

const loading = ref(true);
const pigsList = ref<RealPigRecord[]>([]);
const abnormalList = ref<RealPigRecord[]>([]);
const alertsList = ref<Alert[]>([]);
const camerasList = ref<CameraItem[]>([]);
const envTrends = ref<EnvTrendItem[]>([]);
const selectedArea = ref<string>('全部区域');

const dashboardStats = ref({
  averageTemp: 0,
  activityLevel: 0,
  alertCount: 0,
});

const availableAreas = computed(() => {
  const areas = Array.from(new Set(envTrends.value.map((x) => x.area).filter(Boolean)));
  return ['全部区域', ...areas];
});

const avgWeightKg = computed(() => {
  const weights = pigsList.value
    .map((p) => Number(p.currentWeightKg ?? 0))
    .filter((w) => Number.isFinite(w) && w > 0);
  if (weights.length === 0) return null;
  const avg = weights.reduce((a, b) => a + b, 0) / weights.length;
  return avg.toFixed(1);
});

const onlineCameras = computed(() => camerasList.value.filter((c) => c.status === 'online').length);

const avgTempDisplay = computed(() =>
  dashboardStats.value.averageTemp > 0 ? `${dashboardStats.value.averageTemp.toFixed(1)} °C` : '--',
);

const riskMeta = (risk: string) => {
  switch (risk) {
    case 'Critical':
      return { label: '紧急', cls: 'bg-[#FF3B30]/12 text-[#D70015]' };
    case 'High':
      return { label: '高风险', cls: 'bg-[#FF9500]/15 text-[#B45309]' };
    case 'Medium':
      return { label: '中风险', cls: 'bg-[#0071E3]/12 text-[#0059B3]' };
    default:
      return { label: '低风险', cls: 'bg-black/[0.06] text-[#5F6368]' };
  }
};

function openAbnormalConsult(pig: RealPigRecord) {
  const pid = resolvePigId(pig);
  router.push({
    path: '/pig-bot',
    query: {
      pigId: pid,
      issue: pig.issue || '体征异常复核',
      area: pig.area || '',
    },
  });
}

function openAnatomyInspect(pig: RealPigRecord) {
  const pid = resolvePigId(pig);
  router.push({
    path: '/anatomy',
    query: pid ? { pigId: pid } : {},
  });
}

function handleRealtimeAlert(e: Event) {
  const incoming = (e as CustomEvent<Alert>)?.detail;
  if (!incoming) return;
  const exists = alertsList.value.some((a) => String(a.id) === String(incoming.id));
  if (!exists) {
    alertsList.value = [incoming, ...alertsList.value].slice(0, 8);
    dashboardStats.value.alertCount += 1;
  }
}

const envChartRef = ref<HTMLElement | null>(null);
let envChart: echarts.ECharts | null = null;

function renderEnvChart() {
  if (!envChartRef.value) return;
  if (!envChart) {
    envChart = echarts.init(envChartRef.value);
  }

  const filtered =
    selectedArea.value === '全部区域'
      ? envTrends.value
      : envTrends.value.filter((x) => x.area === selectedArea.value);

  // 按时间点聚合（全部区域取均值；单区域取实测点）
  const grouped = new Map<string, { temps: number[]; hums: number[] }>();
  for (const row of filtered) {
    const bucket = grouped.get(row.time) || { temps: [], hums: [] };
    if (Number.isFinite(Number(row.temperature))) bucket.temps.push(Number(row.temperature));
    if (Number.isFinite(Number(row.humidity))) bucket.hums.push(Number(row.humidity));
    grouped.set(row.time, bucket);
  }

  const times = Array.from(grouped.keys());
  const temps = times.map((t) => {
    const arr = grouped.get(t)!.temps;
    return arr.length ? Number((arr.reduce((a, b) => a + b, 0) / arr.length).toFixed(1)) : 0;
  });
  const hums = times.map((t) => {
    const arr = grouped.get(t)!.hums;
    return arr.length ? Number((arr.reduce((a, b) => a + b, 0) / arr.length).toFixed(1)) : 0;
  });

  envChart.setOption({
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.96)',
      borderColor: 'rgba(15, 23, 42, 0.08)',
      borderWidth: 1,
      textStyle: { color: '#1D1D1F', fontSize: 12 },
      padding: [10, 14],
    },
    grid: { left: 10, right: 12, top: 32, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: times.length ? times : ['暂无采样'],
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { fontSize: 12, color: '#5F6368' },
    },
    yAxis: [
      {
        type: 'value',
        name: '温度 (°C)',
        nameTextStyle: { color: '#5F6368', fontSize: 11 },
        splitLine: { lineStyle: { type: 'dashed', color: 'rgba(15,23,42,0.06)' } },
        axisLabel: { fontSize: 12, color: '#5F6368' },
      },
      {
        type: 'value',
        name: '湿度 (%)',
        nameTextStyle: { color: '#5F6368', fontSize: 11 },
        splitLine: { show: false },
        axisLabel: { fontSize: 12, color: '#5F6368' },
      },
    ],
    series: [
      {
        name: '舍内采样温度 (°C)',
        type: 'line',
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 7,
        lineStyle: { width: 3, color: '#047857' },
        itemStyle: { color: '#047857', borderWidth: 2, borderColor: '#FFFFFF' },
        data: temps,
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(4, 120, 87, 0.18)' },
            { offset: 1, color: 'rgba(4, 120, 87, 0.0)' },
          ]),
        },
      },
      {
        name: '相对湿度 (%)',
        type: 'line',
        yAxisIndex: 1,
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { width: 2.5, color: '#0071E3', type: 'dashed' },
        itemStyle: { color: '#0071E3', borderWidth: 2, borderColor: '#FFFFFF' },
        data: hums,
      },
    ],
  });
}

const handleResize = () => {
  envChart?.resize();
};

watch(selectedArea, () => {
  renderEnvChart();
});

onMounted(async () => {
  window.addEventListener('resize', handleResize);
  window.addEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);

  const [dashRes, pigsRes, abnRes, alertsRes, camsRes, envRes] = await Promise.allSettled([
    apiService.getDashboardStats(),
    http.get('/pigs/list'),
    apiService.getAbnormalPigs(),
    apiService.getAlerts(),
    apiService.getCameras(),
    apiService.getEnvironmentTrends(),
  ]);

  if (dashRes.status === 'fulfilled' && dashRes.value?.data) {
    const d = dashRes.value.data;
    dashboardStats.value = {
      averageTemp: Number(d.averageTemp ?? 0),
      activityLevel: Number(d.activityLevel ?? 0),
      alertCount: Number(d.alertCount ?? 0),
    };
  }

  if (pigsRes.status === 'fulfilled' && Array.isArray(pigsRes.value?.data?.data)) {
    pigsList.value = pigsRes.value.data.data;
  }

  if (abnRes.status === 'fulfilled' && Array.isArray(abnRes.value?.data)) {
    abnormalList.value = abnRes.value.data;
  }

  if (alertsRes.status === 'fulfilled' && Array.isArray(alertsRes.value?.data)) {
    alertsList.value = alertsRes.value.data;
  }

  if (camsRes.status === 'fulfilled' && Array.isArray(camsRes.value)) {
    camerasList.value = camsRes.value;
  }

  if (envRes.status === 'fulfilled' && Array.isArray(envRes.value?.data)) {
    envTrends.value = envRes.value.data;
  }

  loading.value = false;
  await nextTick();
  renderEnvChart();
});

onUnmounted(() => {
  window.removeEventListener('resize', handleResize);
  window.removeEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
  envChart?.dispose();
  envChart = null;
});
</script>

<template>
  <div class="space-y-7 pb-8">
    <!-- 页面标题区：真实汇总当前租户状态，直接衔接异常问诊与全息解剖业务入口 -->
    <section class="page-header pt-1">
      <div>
        <h1 class="page-title">牧场运行总览</h1>
        <p class="page-subtitle">
          当前建档在栏 {{ pigsList.length }} 头，耳均体温 {{ avgTempDisplay }}，今日告警 {{ dashboardStats.alertCount }} 条，{{ abnormalList.length }} 头个体需重点复核。
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <button
          type="button"
          class="apple-pill"
          @click="router.push('/anatomy')"
        >
          <Layers class="w-4 h-4 text-[#047857]" />
          <span>全息解剖诊断</span>
        </button>
        <button
          type="button"
          class="apple-btn-primary !py-2.5 !px-5"
          @click="router.push('/pig-bot')"
        >
          <Bot class="w-4 h-4" />
          <span>进入异常问诊</span>
        </button>
      </div>
    </section>

    <!-- 第一幕：4 项真实接口聚合指标（单一玻璃面板 + 1px 分隔） -->
    <section class="apple-glass p-6 sm:p-7">
      <dl class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6 lg:gap-0 lg:divide-x lg:divide-black/[0.06]">
        <div class="lg:pr-7 flex flex-col justify-between gap-2">
          <dt class="flex items-center justify-between text-xs font-semibold text-[#5F6368]">
            <span>建档在栏生猪</span>
            <Scale class="w-4 h-4 text-[#047857]" />
          </dt>
          <dd class="flex items-baseline gap-2">
            <span class="awwwards-display text-4xl text-[#1D1D1F] tabular-nums">{{ pigsList.length }}</span>
            <span class="text-sm font-semibold text-[#5F6368]">头</span>
          </dd>
          <p class="section-note">
            <template v-if="avgWeightKg">平均实测体重 {{ avgWeightKg }} kg · 按租户隔离</template>
            <template v-else>来自当前养殖场建档记录</template>
          </p>
        </div>

        <div class="lg:px-7 flex flex-col justify-between gap-2">
          <dt class="flex items-center justify-between text-xs font-semibold text-[#5F6368]">
            <span>群体平均体温</span>
            <Thermometer class="w-4 h-4 text-[#0071E3]" />
          </dt>
          <dd class="flex items-baseline gap-2">
            <span class="awwwards-display text-4xl text-[#1D1D1F] tabular-nums">{{ avgTempDisplay }}</span>
          </dd>
          <p class="section-note">正常耳根参考区间 38.0 – 39.5 °C</p>
        </div>

        <div class="lg:px-7 flex flex-col justify-between gap-2">
          <dt class="flex items-center justify-between text-xs font-semibold text-[#5F6368]">
            <span>群体平均活跃度</span>
            <Activity class="w-4 h-4 text-[#047857]" />
          </dt>
          <dd class="flex items-baseline gap-2">
            <span class="awwwards-display text-4xl text-[#1D1D1F] tabular-nums">{{ dashboardStats.activityLevel }}</span>
            <span class="text-sm font-semibold text-[#5F6368]">/ 100</span>
          </dd>
          <p class="section-note">基于在栏生猪行为监测实测汇总</p>
        </div>

        <div class="lg:pl-7 flex flex-col justify-between gap-2">
          <dt class="flex items-center justify-between text-xs font-semibold text-[#5F6368]">
            <span>待处置告警 · 监控在线</span>
            <AlertTriangle class="w-4 h-4 text-[#D70015]" />
          </dt>
          <dd class="flex items-baseline gap-3">
            <span class="awwwards-display text-4xl text-[#1D1D1F] tabular-nums">{{ dashboardStats.alertCount }}</span>
            <span class="text-sm font-semibold text-[#5F6368]">条告警</span>
            <span class="text-xs font-semibold text-[#047857] tabular-nums ml-auto">
              摄像头 {{ onlineCameras }}/{{ camerasList.length }} 在线
            </span>
          </dd>
          <p class="section-note">实时接入告警流与视频监控节点状态</p>
        </div>
      </dl>
    </section>

    <!-- 第二幕：左侧真实环境采样趋势图 + 右侧真实异常个体待诊队列 -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
      <!-- 左 7 列：猪舍温湿度实测趋势（消费 /api/environment/trends） -->
      <div class="lg:col-span-7 apple-glass p-6 sm:p-7 flex flex-col min-h-[380px]">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4 shrink-0">
          <div>
            <h2 class="section-title">猪舍温湿度实测趋势</h2>
            <p class="section-note mt-0.5">来自各猪舍传感器周期采样记录</p>
          </div>
          <div class="segmented self-start sm:self-auto" role="group" aria-label="按猪舍区域筛选">
            <button
              v-for="area in availableAreas"
              :key="area"
              type="button"
              :class="cn('segmented-item', selectedArea === area && 'is-active')"
              @click="selectedArea = area"
            >
              {{ area }}
            </button>
          </div>
        </div>
        <div ref="envChartRef" class="flex-1 w-full min-h-[260px]"></div>
      </div>

      <!-- 右 5 列：真实异常个体待诊队列（消费 /api/pigs/abnormal，点击跳转异常问诊或 3D 解剖） -->
      <div class="lg:col-span-5 apple-glass p-6 flex flex-col justify-between">
        <div>
          <div class="flex items-start justify-between gap-2 mb-4">
            <div>
              <h2 class="section-title">待复核异常个体</h2>
              <p class="section-note mt-0.5">共 {{ abnormalList.length }} 头，进入异常问诊或 3D 解剖查看病灶</p>
            </div>
            <button
              type="button"
              class="text-xs font-semibold text-[#047857] hover:underline shrink-0"
              @click="router.push('/growth-curve')"
            >
              生长档案
            </button>
          </div>

          <div v-if="abnormalList.length > 0" class="space-y-3">
            <div
              v-for="pig in abnormalList"
              :key="resolvePigId(pig)"
              class="p-4 rounded-2xl bg-white/75 border border-black/[0.06] space-y-2.5"
            >
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2 min-w-0">
                  <span class="text-sm font-bold text-[#1D1D1F] tabular-nums">{{ resolvePigId(pig) }}</span>
                  <span class="text-xs text-[#5F6368] truncate">{{ pig.breed || '两头乌' }} · {{ pig.area || '未分区' }}</span>
                </div>
                <span class="px-2 py-0.5 rounded-full bg-[#FF3B30]/12 text-[#D70015] text-xs font-semibold tabular-nums shrink-0">
                  风险评分 {{ pig.score ?? '--' }}
                </span>
              </div>

              <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#5F6368] tabular-nums">
                <span>异常项：<strong class="text-[#1D1D1F]">{{ pig.issue || '体征波动' }}</strong></span>
                <span v-if="pig.bodyTemp">体温：{{ Number(pig.bodyTemp).toFixed(1) }} °C</span>
                <span v-if="pig.activityLevel !== undefined">活跃度：{{ pig.activityLevel }}</span>
              </div>

              <div class="pt-1 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#1D1D1F] text-white text-xs font-semibold hover:bg-black/85 transition-colors"
                  @click="openAbnormalConsult(pig)"
                >
                  <Bot class="w-3.5 h-3.5" />
                  <span>AI 异常问诊</span>
                </button>
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-black/[0.1] text-[#1D1D1F] text-xs font-semibold hover:bg-black/[0.03] transition-colors"
                  @click="openAnatomyInspect(pig)"
                >
                  <Layers class="w-3.5 h-3.5 text-[#047857]" />
                  <span>3D 解剖定位</span>
                </button>
              </div>
            </div>
          </div>

          <div
            v-else
            class="py-12 text-center space-y-2 rounded-2xl bg-white/50 border border-dashed border-black/[0.08]"
          >
            <CheckCircle2 class="w-8 h-8 text-[#047857] mx-auto" />
            <p class="text-sm font-semibold text-[#1D1D1F]">当前未检出异常生猪</p>
            <p class="section-note">全部在栏建档个体体征处于正常范围</p>
          </div>
        </div>

        <div class="mt-4 pt-3 border-t border-black/[0.06] flex items-center justify-between text-xs text-[#5F6368]">
          <span>数据源：实时体征异常筛查接口</span>
          <button
            type="button"
            class="inline-flex items-center gap-1 font-semibold text-[#047857] hover:underline"
            @click="router.push('/alerts')"
          >
            <span>查看告警中心</span>
            <ArrowUpRight class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </section>

    <!-- 第三幕：实况监控预览 + 真实告警记录与快捷入口 -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- 左 5 列：实况监控预览（真实摄像头在线数） -->
      <div class="lg:col-span-5 apple-glass-dark p-5 flex flex-col justify-between min-h-[300px] overflow-hidden relative group">
        <video
          autoplay
          loop
          muted
          playsinline
          :poster="assetUrl('screenshot_mid.jpg')"
          class="absolute inset-0 w-full h-full object-cover opacity-80 group-hover:scale-105 transition-transform duration-700"
          :src="assetUrl('4abdf5306f1a7165dc7eca7ed3f39f3e.mp4')"
        ></video>
        <div class="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-black/45 pointer-events-none"></div>

        <div class="relative z-10 flex items-center justify-between gap-2">
          <div class="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-black/55 backdrop-blur-md text-sm font-semibold text-white">
            <Video class="w-4 h-4 text-emerald-400" />
            <span>猪舍实况监控</span>
          </div>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white text-[#1D1D1F] text-sm font-semibold hover:bg-white/90 transition-colors"
            @click="router.push('/monitor')"
          >
            <span>打开监控</span>
            <ArrowUpRight class="w-4 h-4" />
          </button>
        </div>

        <div class="relative z-10 rounded-2xl bg-black/55 backdrop-blur-md border border-white/15 p-4 flex items-center justify-between gap-3">
          <div class="space-y-0.5">
            <p class="text-sm font-semibold text-white">
              在线通道 {{ onlineCameras }} / {{ camerasList.length }} 路
            </p>
            <p class="text-xs text-slate-300">
              {{ camerasList.filter((c) => c.status === 'online').map((c) => c.name).slice(0, 2).join(' · ') || '等待摄像头接入' }}
            </p>
          </div>
          <Camera class="w-5 h-5 text-slate-300 shrink-0" />
        </div>
      </div>

      <!-- 右 7 列：最新告警记录（消费 /api/alerts + 实时 SSE） -->
      <div class="lg:col-span-7 apple-glass p-6 flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between gap-3 mb-3">
            <div>
              <h2 class="section-title">最新告警记录</h2>
              <p class="section-note mt-0.5">仅展示当前养殖场租户的真实告警，支持实时 SSE 推送</p>
            </div>
            <button
              type="button"
              class="inline-flex items-center gap-1 text-sm font-semibold text-[#047857] hover:underline shrink-0"
              @click="router.push('/alerts')"
            >
              <span>全部告警</span>
              <ArrowUpRight class="w-4 h-4" />
            </button>
          </div>

          <ul v-if="alertsList.length > 0" class="divide-y divide-black/[0.06]">
            <li v-for="alert in alertsList.slice(0, 4)" :key="alert.id">
              <button
                type="button"
                class="w-full flex items-start justify-between gap-3 py-3.5 text-left group"
                @click="router.push('/alerts')"
              >
                <div class="flex items-start gap-3 min-w-0">
                  <span class="w-8 h-8 rounded-xl bg-[#FF3B30]/10 text-[#D70015] flex items-center justify-center shrink-0 mt-0.5">
                    <AlertTriangle class="w-4 h-4" />
                  </span>
                  <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-2">
                      <span class="text-sm font-semibold text-[#1D1D1F] tabular-nums group-hover:text-[#047857] transition-colors">
                        {{ alert.pigId }} · {{ alert.type }}
                      </span>
                      <span :class="cn('px-2 py-0.5 rounded-full text-xs font-semibold', riskMeta(alert.risk).cls)">
                        {{ riskMeta(alert.risk).label }}
                      </span>
                    </div>
                    <p class="section-note mt-0.5 truncate">
                      {{ alert.area }} · {{ alert.message || '请前往告警中心或异常问诊页跟进处置' }}
                    </p>
                  </div>
                </div>
                <span class="section-note tabular-nums shrink-0">{{ alert.timestamp }}</span>
              </button>
            </li>
          </ul>

          <div v-else class="py-10 text-center section-note">
            当前暂无未处置告警记录
          </div>
        </div>

        <!-- 快捷业务跳转条 -->
        <div class="mt-4 pt-4 border-t border-black/[0.06] flex flex-wrap items-center gap-2.5">
          <button type="button" class="apple-pill !py-1.5 !px-3.5 text-xs" @click="router.push('/growth-curve')">
            <TrendingUp class="w-3.5 h-3.5 text-[#047857]" />
            <span>生长曲线分析</span>
          </button>
          <button type="button" class="apple-pill !py-1.5 !px-3.5 text-xs" @click="router.push('/remote-control')">
            <Sliders class="w-3.5 h-3.5 text-[#047857]" />
            <span>猪舍设备控制</span>
          </button>
          <button type="button" class="apple-pill !py-1.5 !px-3.5 text-xs" @click="router.push('/daily-briefing')">
            <span>每日智能简报</span>
          </button>
        </div>
      </div>
    </section>
  </div>
</template>
