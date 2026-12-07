<script setup lang="ts">
/**
 * Dashboard.vue — 定稿（Dinggao）真实数据驱动牧场运行总览首页
 * =========================================================================
 * - 100% 消费真实后端接口（/api/dashboard/stats, /api/pigs/list, /api/pigs/abnormal,
 *   /api/environment/trends, /api/cameras, /api/alerts 及实时 SSE）；
 * - 集成定稿蓝宝石球面表镜精密体征表盘（DinggaoOpticalDial），中心 58% 安全区定宽锁位显示真实均温；
 * - 全页严守黑白灰舞台 + 唯一冰蓝 #7DD3FC -> 钴蓝 #2563EB 焦点色谱，所有动态数字等宽锁位。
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
  Loader2,
  Scale,
  Sliders,
  TrendingUp,
  Video,
} from 'lucide-vue-next';
import { apiService, type Alert, type Camera as CameraItem } from '../api';
import { ALERT_RECEIVED_EVENT } from '../services/alertVoice';
import DinggaoOpticalDial from '../components/DinggaoOpticalDial.vue';
import { ensureMinDelay, isTestRuntime } from '../services/demoPacing';
import { assetUrl, cn } from '../utils';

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
  current_weight_kg?: number;
  currentMonth?: number;
  current_month?: number;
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
    .map((p) => Number(p.currentWeightKg ?? p.current_weight_kg ?? 0))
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
      return { label: '紧急', cls: 'bg-[#DC2626]/10 text-[#DC2626]' };
    case 'High':
      return { label: '高风险', cls: 'bg-[#0B0E14] text-white' };
    case 'Medium':
      return { label: '中风险', cls: 'bg-[#2563EB]/10 text-[#2563EB]' };
    default:
      return { label: '低风险', cls: 'bg-black/[0.06] text-[#525B6A]' };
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
let chartDelayTimer: ReturnType<typeof setTimeout> | null = null;
let isComponentUnmounted = false;

function renderEnvChart() {
  if (!envChartRef.value) return;
  if (!envChart) {
    envChart = echarts.init(envChartRef.value);
  }

  const filtered =
    selectedArea.value === '全部区域'
      ? envTrends.value
      : envTrends.value.filter((x) => x.area === selectedArea.value);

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
    animation: true,
    animationDuration: 1200,
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.98)',
      borderColor: 'rgba(11, 14, 20, 0.08)',
      borderWidth: 1,
      textStyle: {
        color: '#0B0E14',
        fontSize: 12,
        fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, sans-serif',
      },
      padding: [10, 14],
    },
    grid: { left: 10, right: 12, top: 34, bottom: 8, containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: times.length ? times : ['暂无采样'],
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        fontSize: 11,
        color: '#525B6A',
        fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, monospace',
      },
    },
    yAxis: [
      {
        type: 'value',
        name: '温度 (°C)',
        nameTextStyle: { color: '#525B6A', fontSize: 11 },
        splitLine: { lineStyle: { type: 'dashed', color: 'rgba(11,14,20,0.06)' } },
        axisLabel: {
          fontSize: 11,
          color: '#525B6A',
          fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, monospace',
        },
      },
      {
        type: 'value',
        name: '湿度 (%)',
        nameTextStyle: { color: '#525B6A', fontSize: 11 },
        splitLine: { show: false },
        axisLabel: {
          fontSize: 11,
          color: '#525B6A',
          fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, monospace',
        },
      },
    ],
    series: [
      {
        name: '舍内采样温度 (°C)',
        type: 'line',
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { width: 2.5, color: '#2563EB' },
        itemStyle: { color: '#2563EB', borderWidth: 2, borderColor: '#FFFFFF' },
        data: temps,
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(125, 211, 252, 0.26)' },
            { offset: 1, color: 'rgba(37, 99, 235, 0.0)' },
          ]),
        },
      },
      {
        name: '相对湿度 (%)',
        type: 'line',
        yAxisIndex: 1,
        smooth: 0.35,
        symbol: 'circle',
        symbolSize: 5,
        lineStyle: { width: 2, color: '#64748B', type: 'dashed' },
        itemStyle: { color: '#64748B', borderWidth: 2, borderColor: '#FFFFFF' },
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

  const startedAt = Date.now();
  const [dashRes, pigsRes, abnRes, alertsRes, camsRes, envRes] = await Promise.allSettled([
    apiService.getDashboardStats(),
    apiService.getPigsList(),
    apiService.getAbnormalPigs(),
    apiService.getAlerts(),
    apiService.getCameras(),
    apiService.getEnvironmentTrends(),
  ]);

  await ensureMinDelay(startedAt, 650, 980);
  if (isComponentUnmounted) return;

  if (dashRes.status === 'fulfilled' && dashRes.value?.data) {
    const d = dashRes.value.data;
    dashboardStats.value = {
      averageTemp: Number(d.averageTemp ?? 0),
      activityLevel: Number(d.activityLevel ?? 0),
      alertCount: Number(d.alertCount ?? 0),
    };
  }

  if (pigsRes.status === 'fulfilled' && Array.isArray(pigsRes.value?.data)) {
    pigsList.value = pigsRes.value.data;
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
  if (isComponentUnmounted) return;
  if (isTestRuntime()) {
    renderEnvChart();
  } else {
    chartDelayTimer = setTimeout(() => {
      chartDelayTimer = null;
      if (!isComponentUnmounted) renderEnvChart();
    }, 180);
  }
});

onUnmounted(() => {
  isComponentUnmounted = true;
  if (chartDelayTimer) {
    clearTimeout(chartDelayTimer);
    chartDelayTimer = null;
  }
  window.removeEventListener('resize', handleResize);
  window.removeEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
  envChart?.dispose();
  envChart = null;
});
</script>

<template>
  <div class="space-y-7 pb-8">
    <!-- 页面标题区 -->
    <section class="page-header pt-1">
      <div>
        <h1 class="page-title">牧场运行总览</h1>
        <p v-if="loading" class="page-subtitle inline-flex items-center gap-2">
          <Loader2 class="w-3.5 h-3.5 animate-spin text-[#2563EB]" />
          <span>正在同步牧场实时遥测与体征数据…</span>
        </p>
        <p v-else class="page-subtitle">
          当前建档在栏 <span class="font-mono tabular-nums font-semibold text-[#0B0E14]">{{ pigsList.length }}</span> 头，耳均体温 <span class="font-mono tabular-nums font-semibold text-[#0B0E14]">{{ avgTempDisplay }}</span>，今日告警 <span class="font-mono tabular-nums font-semibold text-[#0B0E14]">{{ dashboardStats.alertCount }}</span> 条，<span class="font-mono tabular-nums font-semibold text-[#0B0E14]">{{ abnormalList.length }}</span> 头个体需重点复核。
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2.5 shrink-0">
        <button
          type="button"
          class="apple-pill"
          @click="router.push('/anatomy')"
        >
          <Layers class="w-4 h-4 text-[#2563EB]" />
          <span>全息解剖诊断</span>
        </button>
        <button
          type="button"
          class="apple-btn-primary !py-2.5 !px-5"
          @click="router.push('/pig-bot')"
        >
          <Bot class="w-4 h-4 text-[#7DD3FC]" />
          <span>进入异常问诊</span>
        </button>
      </div>
    </section>

    <!-- 第一幕：蓝宝石球面表镜真实均温盘 + 三栏精密等宽指标（单一 BK7 光学面板 + 1px 细线，零重复读数） -->
    <section class="apple-glass p-6 sm:p-7">
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:gap-0 items-center lg:divide-x lg:divide-black/[0.06]">
        <!-- 左 3 列：唯一光学焦点 —— 定稿蓝宝石球面表镜真实体温表盘 -->
        <div class="lg:col-span-3 lg:pr-6 flex items-center justify-center">
          <DinggaoOpticalDial
            :value="dashboardStats.averageTemp"
            :min="36.5"
            :max="41.5"
            :decimals="1"
            unit="°C"
            label="耳根均温"
            sublabel="正常区间 38.0–39.5 °C"
          />
        </div>

        <!-- 右 9 列：3 项核心等宽锁位聚合读数 -->
        <dl class="lg:col-span-9 grid grid-cols-1 sm:grid-cols-3 gap-6 sm:gap-0 sm:divide-x sm:divide-black/[0.06]">
          <div class="sm:px-6 flex flex-col justify-between gap-2.5">
            <dt class="flex items-center justify-between text-xs font-semibold text-[#525B6A]">
              <span>建档在栏生猪</span>
              <Scale class="w-4 h-4 text-[#0B0E14]" />
            </dt>
            <dd class="flex items-baseline gap-2">
              <span class="font-mono text-4xl font-semibold tracking-[-0.03em] text-[#0B0E14] tabular-nums">{{ pigsList.length }}</span>
              <span class="text-sm font-semibold text-[#525B6A]">头</span>
            </dd>
            <p class="section-note">
              <template v-if="avgWeightKg">平均实测体重 <span class="font-mono tabular-nums font-medium text-[#0B0E14]">{{ avgWeightKg }}</span> kg</template>
              <template v-else>来自当前养殖场建档记录</template>
            </p>
          </div>

          <div class="sm:px-6 flex flex-col justify-between gap-2.5">
            <dt class="flex items-center justify-between text-xs font-semibold text-[#525B6A]">
              <span>群体平均活跃度</span>
              <Activity class="w-4 h-4 text-[#2563EB]" />
            </dt>
            <dd class="flex items-baseline gap-1.5">
              <span class="font-mono text-4xl font-semibold tracking-[-0.03em] text-[#0B0E14] tabular-nums">{{ dashboardStats.activityLevel }}</span>
              <span class="font-mono text-sm font-medium text-[#525B6A] tabular-nums">/ 100</span>
            </dd>
            <!-- 逢 5 节奏微刻度条 -->
            <div class="space-y-1">
              <svg class="w-full h-2 block" viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true">
                <line
                  v-for="k in 21"
                  :key="k"
                  :x1="(k - 1) * 5"
                  y1="8"
                  :x2="(k - 1) * 5"
                  :y2="(k - 1) % 5 === 0 ? 1 : 4"
                  :stroke="(k - 1) * 5 <= dashboardStats.activityLevel ? ((k - 1) * 5 >= dashboardStats.activityLevel - 5 ? '#2563EB' : '#0B0E14') : '#CBD5E1'"
                  :stroke-width="(k - 1) % 5 === 0 ? '1.3' : '0.9'"
                />
              </svg>
              <p class="section-note">基于在栏行为监测实测汇总</p>
            </div>
          </div>

          <div class="sm:pl-6 flex flex-col justify-between gap-2.5">
            <dt class="flex items-center justify-between text-xs font-semibold text-[#525B6A]">
              <span>待处置告警 · 监控</span>
              <AlertTriangle
                class="w-4 h-4"
                :class="dashboardStats.alertCount > 0 ? 'text-[#DC2626]' : 'text-[#525B6A]'"
              />
            </dt>
            <dd class="flex items-baseline gap-2.5 flex-wrap">
              <span class="font-mono text-4xl font-semibold tracking-[-0.03em] text-[#0B0E14] tabular-nums">{{ dashboardStats.alertCount }}</span>
              <span class="text-sm font-semibold text-[#525B6A]">条</span>
              <span class="font-mono text-xs font-medium text-[#2563EB] tabular-nums ml-auto whitespace-nowrap">
                通道 {{ onlineCameras }}/{{ camerasList.length }} 在线
              </span>
            </dd>
            <p class="section-note">实时接入告警流与边缘视频节点</p>
          </div>
        </dl>
      </div>
    </section>

    <!-- 第二幕：左侧真实环境采样趋势图 + 右侧真实异常个体待诊队列 -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
      <!-- 左 7 列：猪舍温湿度实测趋势 -->
      <div class="lg:col-span-7 apple-glass p-6 sm:p-7 flex flex-col min-h-[380px]">
        <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4 shrink-0">
          <div>
            <h2 class="section-title">猪舍温湿度实测趋势</h2>
            <p class="section-note mt-0.5">来自各猪舍传感器周期采样记录</p>
          </div>
          <div class="segmented self-start sm:self-auto overflow-x-auto max-w-full no-scrollbar" role="group" aria-label="按猪舍区域筛选">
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
        <div class="relative flex-1 w-full min-h-[260px]">
          <div
            v-if="loading"
            class="absolute inset-0 z-10 rounded-2xl bg-white/95 flex flex-col items-center justify-center gap-2"
          >
            <Loader2 class="w-6 h-6 animate-spin text-[#2563EB]" />
            <p class="text-xs font-semibold text-[#525B6A]">正在聚合传感器时序曲线…</p>
          </div>
          <div ref="envChartRef" class="w-full h-full min-h-[260px]"></div>
        </div>
      </div>

      <!-- 右 5 列：真实异常个体待诊队列 -->
      <div class="lg:col-span-5 apple-glass p-6 flex flex-col justify-between">
        <div>
          <div class="flex items-start justify-between gap-2 mb-4">
            <div>
              <h2 class="section-title">待复核异常个体</h2>
              <p class="section-note mt-0.5">
                共 <span class="font-mono tabular-nums font-semibold text-[#0B0E14]">{{ abnormalList.length }}</span> 头，进入异常问诊或 3D 解剖查看病灶
              </p>
            </div>
            <button
              type="button"
              class="text-xs font-semibold text-[#2563EB] hover:underline shrink-0 whitespace-nowrap"
              @click="router.push('/growth-curve')"
            >
              生长档案
            </button>
          </div>

          <div v-if="loading" class="space-y-3">
            <div
              v-for="n in 3"
              :key="`abn-skeleton-${n}`"
              class="p-4 rounded-2xl bg-[#F8F9FB] border border-black/[0.05] space-y-2.5 animate-pulse"
            >
              <div class="h-4 w-1/2 rounded bg-black/[0.06]"></div>
              <div class="h-3 w-3/4 rounded bg-black/[0.05]"></div>
              <div class="h-7 w-40 rounded-xl bg-black/[0.05]"></div>
            </div>
          </div>

          <div v-else-if="abnormalList.length > 0" class="space-y-3">
            <div
              v-for="pig in abnormalList"
              :key="resolvePigId(pig)"
              class="p-4 rounded-2xl bg-[#F8F9FB] border border-black/[0.06] space-y-2.5 transition-colors hover:bg-white"
            >
              <div class="flex items-center justify-between gap-2">
                <div class="flex items-center gap-2 min-w-0">
                  <span class="font-mono text-sm font-bold text-[#0B0E14] tabular-nums">{{ resolvePigId(pig) }}</span>
                  <span class="text-xs text-[#525B6A] truncate">{{ pig.breed || '两头乌' }} · {{ pig.area || '未分区' }}</span>
                </div>
                <span class="px-2.5 py-0.5 rounded-full bg-[#DC2626]/10 text-[#DC2626] font-mono text-xs font-semibold tabular-nums shrink-0">
                  评分 {{ pig.score ?? '--' }}
                </span>
              </div>

              <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#525B6A] tabular-nums">
                <span>异常项：<strong class="text-[#0B0E14]">{{ pig.issue || '体征波动' }}</strong></span>
                <span v-if="pig.bodyTemp" class="font-mono">体温 {{ Number(pig.bodyTemp).toFixed(1) }} °C</span>
                <span v-if="pig.activityLevel !== undefined" class="font-mono">活跃度 {{ pig.activityLevel }}</span>
              </div>

              <div class="pt-1 flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#0B0E14] text-white text-xs font-semibold hover:bg-[#181F2C] transition-colors whitespace-nowrap"
                  @click="openAbnormalConsult(pig)"
                >
                  <Bot class="w-3.5 h-3.5 text-[#7DD3FC]" />
                  <span>AI 异常问诊</span>
                </button>
                <button
                  type="button"
                  class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white border border-black/[0.1] text-[#0B0E14] text-xs font-semibold hover:border-[#2563EB]/40 hover:text-[#2563EB] transition-colors whitespace-nowrap"
                  @click="openAnatomyInspect(pig)"
                >
                  <Layers class="w-3.5 h-3.5 text-[#2563EB]" />
                  <span>3D 解剖定位</span>
                </button>
              </div>
            </div>
          </div>

          <div
            v-else
            class="py-12 text-center space-y-2 rounded-2xl bg-[#F8F9FB] border border-dashed border-black/[0.08]"
          >
            <CheckCircle2 class="w-8 h-8 text-[#2563EB] mx-auto" />
            <p class="text-sm font-semibold text-[#0B0E14]">当前未检出异常生猪</p>
            <p class="section-note">全部在栏建档个体体征处于正常范围</p>
          </div>
        </div>

        <div class="mt-4 pt-3 border-t border-black/[0.06] flex items-center justify-between text-xs text-[#525B6A]">
          <span>数据源：实时体征异常筛查接口</span>
          <button
            type="button"
            class="inline-flex items-center gap-1 font-semibold text-[#2563EB] hover:underline whitespace-nowrap"
            @click="router.push('/alerts')"
          >
            <span>查看告警中心</span>
            <ArrowUpRight class="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </section>

    <!-- 第三幕：深黑舞台实况监控预览 + 真实告警记录 -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <!-- 左 5 列：实况监控预览（#050608 纯深黑舞台 + 径向暗光晕兜底，零 backdrop-blur） -->
      <div class="lg:col-span-5 apple-glass-dark p-5 flex flex-col justify-between min-h-[300px] overflow-hidden relative group">
        <video
          autoplay
          loop
          muted
          playsinline
          :poster="assetUrl('screenshot_mid.jpg')"
          class="absolute inset-0 w-full h-full object-cover opacity-80 group-hover:scale-[1.03] transition-transform duration-700"
          :src="assetUrl('4abdf5306f1a7165dc7eca7ed3f39f3e.mp4')"
        ></video>
        <div class="absolute inset-0 bg-gradient-to-t from-[#050608]/92 via-[#050608]/25 to-[#050608]/65 pointer-events-none"></div>

        <div class="relative z-10 flex items-center justify-between gap-2">
          <div class="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#050608]/88 border border-white/15 text-sm font-semibold text-white">
            <Video class="w-4 h-4 text-[#7DD3FC]" />
            <span>猪舍实况监控</span>
          </div>
          <button
            type="button"
            class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-white text-[#0B0E14] text-sm font-semibold hover:bg-[#F8F9FB] transition-colors whitespace-nowrap"
            @click="router.push('/monitor')"
          >
            <span>打开监控</span>
            <ArrowUpRight class="w-4 h-4" />
          </button>
        </div>

        <div class="relative z-10 rounded-2xl bg-[#050608]/88 border border-white/12 p-4 flex items-center justify-between gap-3">
          <div class="space-y-0.5 min-w-0">
            <p class="text-sm font-semibold text-white">
              在线通道 <span class="font-mono tabular-nums text-[#7DD3FC]">{{ onlineCameras }} / {{ camerasList.length }}</span> 路
            </p>
            <p class="text-xs text-slate-300 truncate">
              {{ camerasList.filter((c) => c.status === 'online').map((c) => c.name).slice(0, 2).join(' · ') || '等待摄像头接入' }}
            </p>
          </div>
          <Camera class="w-5 h-5 text-slate-300 shrink-0" />
        </div>
      </div>

      <!-- 右 7 列：最新告警记录 -->
      <div class="lg:col-span-7 apple-glass p-6 flex flex-col justify-between">
        <div>
          <div class="flex items-center justify-between gap-3 mb-3">
            <div>
              <h2 class="section-title">最新告警记录</h2>
              <p class="section-note mt-0.5">仅展示当前养殖场租户的真实告警，支持实时 SSE 推送</p>
            </div>
            <button
              type="button"
              class="inline-flex items-center gap-1 text-sm font-semibold text-[#2563EB] hover:underline shrink-0 whitespace-nowrap"
              @click="router.push('/alerts')"
            >
              <span>全部告警</span>
              <ArrowUpRight class="w-4 h-4" />
            </button>
          </div>

          <div v-if="loading" class="space-y-3 py-2">
            <div
              v-for="n in 3"
              :key="`alert-skeleton-${n}`"
              class="h-14 rounded-2xl bg-[#F8F9FB] border border-black/[0.05] animate-pulse"
            ></div>
          </div>

          <ul v-else-if="alertsList.length > 0" class="divide-y divide-black/[0.06]">
            <li v-for="alert in alertsList.slice(0, 4)" :key="alert.id">
              <button
                type="button"
                class="w-full flex items-start justify-between gap-3 py-3.5 text-left group"
                @click="router.push('/alerts')"
              >
                <div class="flex items-start gap-3 min-w-0">
                  <span
                    class="w-8 h-8 rounded-xl flex items-center justify-center shrink-0 mt-0.5"
                    :class="alert.risk === 'Critical' ? 'bg-[#DC2626]/10 text-[#DC2626]' : 'bg-[#F3F5F8] text-[#0B0E14]'"
                  >
                    <AlertTriangle class="w-4 h-4" />
                  </span>
                  <div class="min-w-0">
                    <div class="flex flex-wrap items-center gap-2">
                      <span class="text-sm font-semibold text-[#0B0E14] group-hover:text-[#2563EB] transition-colors">
                        <span class="font-mono tabular-nums">{{ alert.pigId }}</span> · {{ alert.type }}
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
                <span class="section-note font-mono tabular-nums shrink-0">{{ alert.timestamp }}</span>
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
            <TrendingUp class="w-3.5 h-3.5 text-[#2563EB]" />
            <span>生长曲线分析</span>
          </button>
          <button type="button" class="apple-pill !py-1.5 !px-3.5 text-xs" @click="router.push('/remote-control')">
            <Sliders class="w-3.5 h-3.5 text-[#0B0E14]" />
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
