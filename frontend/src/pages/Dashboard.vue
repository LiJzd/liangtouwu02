<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import * as echarts from 'echarts';
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CheckCircle2,
  Droplets,
  ExternalLink,
  HeartPulse,
  Info,
  Layers,
  Package,
  Radio,
  Scale,
  Sparkles,
  TrendingUp,
  Utensils,
  Video,
} from 'lucide-vue-next';
import { apiService, type Alert } from '../api';
import { ALERT_RECEIVED_EVENT } from '../services/alertVoice';
import AnatomyPig3D, { PIG_ANATOMY_PARTS, type PigPartId } from '../components/AnatomyPig3D.vue';
import { assetUrl, cn } from '../utils';

const router = useRouter();

const stats = ref({
  count: '1,580',
  coreCohort: 100,
  healthRate: '99.2%',
  averageTemp: '38.6°C',
  alertCount: 2,
  countChange: '+2.4%',
  efficiency: '92.5%',
  mortality: '0.5%',
  avgWeight: '62.4kg',
  feedRatio: '1.52:1',
  dailyFeed: '12.5T',
  dailyWater: '48.2m³',
  deviceOnline: '99.8%',
});

const liveAlertHeadline = ref<{ title: string; desc: string; time: string } | null>(null);

const kpiCells = computed(() => [
  {
    label: '当日死亡率',
    value: stats.value.mortality,
    note: '目标不高于 0.8%',
    icon: Activity,
    color: '#047857',
    trend: '',
    trendUp: false,
    trendGood: true,
    path: 'M 0,25 Q 15,23 25,22 T 45,26 T 65,16 T 85,18 T 100,19',
  },
  {
    label: '平均体重',
    value: stats.value.avgWeight,
    note: '核心监测群 100 头均值',
    icon: Scale,
    color: '#0071E3',
    trend: '5.0%',
    trendUp: true,
    trendGood: true,
    path: 'M 0,27 Q 15,25 25,23 T 45,18 T 65,13 T 85,9 T 100,5',
  },
  {
    label: '料肉比',
    value: stats.value.feedRatio,
    note: '处于育肥期理想区间',
    icon: Utensils,
    color: '#0D9488',
    trend: '',
    trendUp: false,
    trendGood: true,
    path: 'M 0,15 Q 15,16 30,15 T 55,14 T 80,16 T 100,15',
  },
  {
    label: '日供料总量',
    value: stats.value.dailyFeed,
    note: '按体重自动配比下料',
    icon: Package,
    color: '#C2410C',
    trend: '',
    trendUp: false,
    trendGood: true,
    path: 'M 0,22 Q 15,23 30,20 T 55,23 T 80,18 T 100,20',
  },
  {
    label: '日饮水总量',
    value: stats.value.dailyWater,
    note: '较昨日略有下降，属正常波动',
    icon: Droplets,
    color: '#0284C7',
    trend: '1.2%',
    trendUp: false,
    trendGood: true,
    path: 'M 0,12 Q 15,14 30,10 T 55,15 T 80,11 T 100,13',
  },
  {
    label: '设备在线率',
    value: stats.value.deviceOnline,
    note: '9 个节点待巡检',
    icon: Radio,
    color: '#1D1D1F',
    trend: '',
    trendUp: false,
    trendGood: false,
    path: 'M 0,5 Q 15,6 30,5 T 55,6 T 80,13 T 100,4',
  },
]);

// 3D 两头乌解剖拆解连续滑块 (0 ~ 100) 与异常病灶映射联动（默认展示高对比度 X光水晶透视内脏态）
const explodeSlider = ref(28);
const selectedPart = ref<PigPartId>('head');

interface AbnormalFocusItem {
  pigId: string;
  score: number;
  issue: string;
  area: string;
  part: PigPartId;
  reading: string;
}

const abnormalFocusList = ref<AbnormalFocusItem[]>([
  { pigId: 'PIG-001', score: 95, issue: '疑似持续高热', area: '一号舍-A区', part: 'head', reading: '40.5°C' },
  { pigId: 'PIG-023', score: 88, issue: '心肺活跃度下降', area: '二号舍-B区', part: 'thorax', reading: '呼吸急促' },
  { pigId: 'PIG-105', score: 76, issue: '尾臀应激攻击行为', area: '一号舍-C区', part: 'caudal', reading: '高频躁动' },
  { pigId: 'PIG-089', score: 65, issue: '采食代谢频次偏低', area: '三号舍-A区', part: 'abdomen', reading: '-18% 采食' },
  { pigId: 'PIG-221', score: 60, issue: '后肢行走步态跛行', area: '四号舍-D区', part: 'limbs', reading: '步态偏移' },
]);

const activeAbnormalId = ref<string>('PIG-001');

const activeAbnormal = computed(() => {
  return abnormalFocusList.value.find((x) => x.pigId === activeAbnormalId.value) || null;
});

const highlightedAlertParts = computed<PigPartId[]>(() => {
  return activeAbnormal.value ? [activeAbnormal.value.part] : [];
});

const currentPartDetail = computed(() => {
  return PIG_ANATOMY_PARTS.find((p) => p.id === selectedPart.value) || PIG_ANATOMY_PARTS[0];
});

function selectAbnormalPig(item: AbnormalFocusItem) {
  activeAbnormalId.value = item.pigId;
  selectedPart.value = item.part;
  if (explodeSlider.value < 35) {
    explodeSlider.value = 55;
  }
}

function handle3DPartPick(partId: PigPartId) {
  selectedPart.value = partId;
  const matched = abnormalFocusList.value.find((x) => x.part === partId);
  if (matched) {
    activeAbnormalId.value = matched.pigId;
  } else {
    activeAbnormalId.value = '';
  }
}

function mapIssueToPart(issue: string): PigPartId {
  if (/跛|腿|蹄|步态/.test(issue)) return 'limbs';
  if (/攻击|咬|尾/.test(issue)) return 'caudal';
  if (/进食|采食|饮水|肠/.test(issue)) return 'abdomen';
  if (/活跃|呼吸|氨|肺/.test(issue)) return 'thorax';
  return 'head';
}

function handleRealtimeAlert(e: Event) {
  const incoming = (e as CustomEvent<Alert>)?.detail;
  if (!incoming) return;
  liveAlertHeadline.value = {
    title: `${incoming.pigId} · ${incoming.type}`,
    desc: incoming.message || `${incoming.area} 触发实时传感器预警，已联动 3D 定位`,
    time: '刚刚',
  };
}

const gasChartRef = ref<HTMLElement | null>(null);
let charts: echarts.ECharts[] = [];

const handleResize = () => {
  charts.forEach((c) => c.resize());
};

onMounted(async () => {
  await nextTick();
  if (gasChartRef.value) {
    initMultiGasChart(gasChartRef.value);
  }
  window.addEventListener('resize', handleResize);
  window.addEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);

  const [dashRes, abnRes, alertsRes] = await Promise.allSettled([
    apiService.getDashboardStats(),
    apiService.getAbnormalPigs(),
    apiService.getAlerts(),
  ]);

  if (dashRes.status === 'fulfilled' && dashRes.value?.data) {
    const d = dashRes.value.data;
    if (d.healthRate) {
      stats.value.healthRate = `${Number(d.healthRate).toFixed(1)}%`;
    }
    if (d.averageTemp !== undefined && d.averageTemp !== null && Number(d.averageTemp) > 0) {
      stats.value.averageTemp = `${Number(d.averageTemp).toFixed(1)}°C`;
    }
    if (d.alertCount !== undefined && d.alertCount !== null) {
      stats.value.alertCount = Number(d.alertCount);
    }
  }

  if (abnRes.status === 'fulfilled' && Array.isArray(abnRes.value?.data) && abnRes.value.data.length > 0) {
    const remoteItems: AbnormalFocusItem[] = abnRes.value.data.map((item: any) => {
      const issue = String(item.issue || '体征波动关注');
      const part = mapIssueToPart(issue);
      return {
        pigId: String(item.id || item.pigId),
        score: Number(item.score ?? 85),
        issue,
        area: String(item.area || '一号舍-A区'),
        part,
        reading: part === 'head' ? '40.5°C' : part === 'thorax' ? '活跃偏低' : '重点巡检',
      };
    });
    const remoteIds = new Set(remoteItems.map((r) => r.pigId));
    const merged = [
      ...remoteItems,
      ...abnormalFocusList.value.filter((x) => !remoteIds.has(x.pigId)),
    ].slice(0, 5);
    abnormalFocusList.value = merged;
    if (!merged.some((x) => x.pigId === activeAbnormalId.value) && merged[0]) {
      activeAbnormalId.value = merged[0].pigId;
    }
  }

  if (alertsRes.status === 'fulfilled' && Array.isArray(alertsRes.value?.data) && alertsRes.value.data.length > 0) {
    const latest = alertsRes.value.data[0];
    liveAlertHeadline.value = {
      title: `${latest.pigId} · ${latest.type}`,
      desc: latest.message || `${latest.area} 实时异常监测记录，点击进入治理中心`,
      time: latest.timestamp?.split(' ')[1] || '最新',
    };
  }
});

onUnmounted(() => {
  window.removeEventListener('resize', handleResize);
  window.removeEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
  charts.forEach((c) => c.dispose());
  charts = [];
});

function initMultiGasChart(el: HTMLElement) {
  const hexToRgba = (hex: string, alpha: number) => {
    const r = parseInt(hex.slice(1, 3), 16);
    const g = parseInt(hex.slice(3, 5), 16);
    const b = parseInt(hex.slice(5, 7), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
  };

  const myChart = echarts.init(el);
  charts.push(myChart);
  const hours = ['00:00', '06:00', '12:00', '18:00', '23:59'];
  const nh3Data = [4.2, 3.5, 6.1, 8.2, 5.0];
  const co2Data = [410, 390, 520, 680, 450];

  const option: echarts.EChartsOption = {
    tooltip: {
      trigger: 'axis',
      backgroundColor: 'rgba(255, 255, 255, 0.92)',
      borderColor: 'rgba(255, 255, 255, 0.8)',
      borderWidth: 1,
      textStyle: { color: '#1D1D1F', fontSize: 12 },
      padding: [12, 16],
      extraCssText: 'border-radius: 16px; box-shadow: 0 12px 32px rgba(0,0,0,0.08); backdrop-filter: blur(12px);',
    },
    grid: { left: 10, right: 10, bottom: 8, top: 28, containLabel: true },
    xAxis: {
      type: 'category',
      boundaryGap: false,
      data: hours,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { fontSize: 11, color: '#6E6E73', fontWeight: 600 },
    },
    yAxis: [
      {
        type: 'value',
        name: 'NH3 ppm',
        nameTextStyle: { color: '#6E6E73', fontSize: 10 },
        splitLine: { show: true, lineStyle: { type: 'dashed', color: 'rgba(15,23,42,0.06)' } },
        axisLabel: { fontSize: 11, color: '#6E6E73' },
      },
      {
        type: 'value',
        name: 'CO2 ppm',
        nameTextStyle: { color: '#86868B', fontSize: 10 },
        splitLine: { show: false },
        axisLabel: { fontSize: 11, color: '#86868B' },
      },
    ],
    series: [
      {
        name: 'NH3 氨气 (ppm)',
        type: 'line',
        smooth: 0.42,
        symbol: 'circle',
        symbolSize: 7,
        lineStyle: { width: 3.5, color: '#10B981' },
        itemStyle: { color: '#10B981', borderWidth: 2, borderColor: '#FFFFFF' },
        data: nh3Data,
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: hexToRgba('#10B981', 0.24) },
            { offset: 1, color: hexToRgba('#10B981', 0.0) },
          ]),
        },
      },
      {
        name: 'CO2 二氧化碳 (ppm)',
        type: 'line',
        yAxisIndex: 1,
        smooth: 0.42,
        symbol: 'circle',
        symbolSize: 6,
        lineStyle: { width: 2.5, color: '#0071E3', type: 'dashed' },
        itemStyle: { color: '#0071E3', borderWidth: 2, borderColor: '#FFFFFF' },
        data: co2Data,
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: hexToRgba('#0071E3', 0.12) },
            { offset: 1, color: hexToRgba('#0071E3', 0.0) },
          ]),
        },
      },
    ],
  };

  myChart.setOption(option);
}
</script>

<template>
  <div class="space-y-8 relative">
    <!-- =========================================================
         ACT 01 · 3D 两头乌部位爆炸拆解与病灶标红交互叙事主舞台
         ========================================================= -->
    <section class="relative pt-2">
      <!-- 页面标题区：直接以 h1 起笔 -->
      <div class="relative z-10 page-header mb-6">
        <div>
          <h1 class="page-title">两头乌牧场今日总览</h1>
          <p class="page-subtitle">
            在栏 {{ stats.count }} 头，耳均体温 {{ stats.averageTemp }}，今日告警 {{ stats.alertCount }} 条，{{ abnormalFocusList.length }} 头需要关注。点选关注个体，3D 模型会同步标出病灶部位。
          </p>
        </div>

        <div class="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            class="apple-pill"
            @click="router.push('/pig-bot')"
          >
            <Sparkles class="w-3.5 h-3.5 text-emerald-700" />
            <span>咨询 PigBOT</span>
          </button>
          <button
            v-magnetic="6"
            type="button"
            class="apple-btn-primary !py-2.5 !px-5"
            @click="router.push('/anatomy')"
          >
            <Layers class="w-4 h-4" />
            <span>进入全屏 3D 诊断</span>
          </button>
        </div>
      </div>

      <!-- 三栏空间舞台：左侧核心存栏/繁育液态玻璃叠卡 + 中央 3D 两头乌爆炸拆解台 + 右侧病灶标红映射舱 -->
      <div class="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
        <!-- 左翼 3 列：全场实时总数 + 繁育效率 + 锁定部位传感器气泡 -->
        <div class="lg:col-span-3 flex flex-col gap-5 justify-between">
          <!-- 全场实时存栏总数 -->
          <div v-spring-tilt class="apple-glass p-6 flex flex-col justify-between flex-1">
            <div class="flex items-start justify-between">
              <span class="text-xs font-semibold text-[#6E6E73]">全场实时存栏总数</span>
              <span class="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-500/12 text-emerald-700 text-xs font-bold tabular-nums">
                <TrendingUp class="w-3.5 h-3.5" />
                {{ stats.countChange }}
              </span>
            </div>
            <div class="my-3">
              <span class="awwwards-display text-4xl xl:text-5xl text-[#1D1D1F] tabular-nums">
                {{ stats.count }}
              </span>
              <span class="text-sm font-semibold text-[#6E6E73] ml-1.5">头</span>
            </div>
            <div class="pt-3 border-t border-black/[0.06] flex items-center justify-between text-xs">
              <span class="text-[#6E6E73]">核心耳标群 <strong class="text-[#1D1D1F] tabular-nums">{{ stats.coreCohort }} 头</strong> · 健康率 {{ stats.healthRate }}</span>
              <button
                type="button"
                class="font-semibold text-[#0071E3] hover:underline inline-flex items-center gap-1 shrink-0"
                @click="router.push('/growth-curve')"
              >
                <span>生长档案</span>
                <ExternalLink class="w-3 h-3" />
              </button>
            </div>
          </div>

          <!-- 核心繁育效率 -->
          <div v-spring-tilt class="apple-glass p-6 flex flex-col justify-between flex-1">
            <div class="flex items-center justify-between">
              <span class="text-xs font-semibold text-[#6E6E73]">核心繁育效率</span>
              <div class="w-8 h-8 rounded-full bg-emerald-500/12 text-emerald-600 flex items-center justify-center">
                <HeartPulse class="w-4 h-4" />
              </div>
            </div>
            <div class="my-2">
              <span class="awwwards-display text-4xl xl:text-5xl text-emerald-600 tabular-nums">
                {{ stats.efficiency }}
              </span>
            </div>
            <div class="space-y-2">
              <div class="w-full h-2.5 bg-black/[0.06] rounded-full overflow-hidden p-0.5">
                <div class="w-[92.5%] h-full bg-gradient-to-r from-emerald-500 to-[#34C759] rounded-full"></div>
              </div>
              <p class="text-xs text-[#6E6E73] font-medium">
                高出年度目标基准 <strong class="text-[#1D1D1F]">+4.1%</strong>
              </p>
            </div>
          </div>
        </div>

        <!-- 中央 6 列：深空黑曜石 3D 金华两头乌解剖聚光橱窗 -->
        <div class="lg:col-span-6 apple-glass-dark !rounded-[34px] !bg-[#0A0C10] p-5 flex flex-col justify-between min-h-[450px] relative overflow-hidden border border-white/10">
          <!-- 舞台顶部：当前部位与病灶读数 -->
          <div class="relative z-20 flex flex-wrap items-center justify-between gap-2">
            <p class="inline-flex items-center gap-2 text-sm font-semibold text-slate-100">
              <Layers class="w-4 h-4 text-emerald-400" />
              <span>{{ currentPartDetail.shortName }}</span>
            </p>

            <span
              v-if="activeAbnormal"
              class="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-rose-500/15 text-rose-200 text-xs font-semibold tabular-nums"
            >
              <span class="w-1.5 h-1.5 rounded-full bg-rose-400"></span>
              {{ activeAbnormal.pigId }} · {{ activeAbnormal.reading }}
            </span>
          </div>

          <!-- Three.js 高反差深空 3D 舞台 -->
          <div class="relative flex-1 w-full min-h-[300px]">
            <AnatomyPig3D
              :explode-progress="explodeSlider / 100"
              :selected-part="selectedPart"
              :alert-parts="highlightedAlertParts"
              dark-theater
              hide-internal-tooltip
              @select-part="handle3DPartPick"
            />
          </div>

          <!-- 底部极简暗调控制条 -->
          <div class="relative z-20 flex items-center gap-3 pt-2 px-3 py-2 rounded-full bg-white/[0.05] border border-white/10">
            <div class="inline-flex items-center gap-1 shrink-0 text-xs tabular-nums ">
              <button
                type="button"
                class="px-2.5 py-1 rounded-full transition-colors"
                :class="explodeSlider === 0 ? 'bg-white text-[#0A0C10] font-bold' : 'text-slate-400 hover:text-white'"
                @click="explodeSlider = 0"
              >
                活体
              </button>
              <button
                type="button"
                class="px-2.5 py-1 rounded-full transition-colors"
                :class="explodeSlider > 0 && explodeSlider <= 55 ? 'bg-white text-[#0A0C10] font-bold' : 'text-slate-400 hover:text-white'"
                @click="explodeSlider = 28"
              >
                透视
              </button>
              <button
                type="button"
                class="px-2.5 py-1 rounded-full transition-colors"
                :class="explodeSlider > 55 ? 'bg-white text-[#0A0C10] font-bold' : 'text-slate-400 hover:text-white'"
                @click="explodeSlider = 90"
              >
                机芯
              </button>
            </div>
            <input
              v-model.number="explodeSlider"
              type="range"
              min="0"
              max="100"
              aria-label="调节 3D 两头乌部位拆解深度"
              class="flex-1 accent-slate-200 h-1 bg-white/15 rounded-full cursor-pointer"
            />
            <span class="text-xs tabular-nums text-slate-300 w-9 text-right tabular-nums">
              {{ explodeSlider }}%
            </span>
          </div>
        </div>

        <!-- 右翼 3 列：异常猪只病灶标红实时锁定台 -->
        <div class="lg:col-span-3 apple-glass p-5 flex flex-col justify-between">
          <div>
            <div class="mb-4">
              <h2 class="section-title">需要关注的个体</h2>
              <p class="section-note mt-0.5">共 {{ abnormalFocusList.length }} 头，点选后在 3D 模型中标出病灶</p>
            </div>

            <div class="space-y-2">
              <button
                v-for="item in abnormalFocusList"
                :key="item.pigId"
                type="button"
                :class="cn(
                    'w-full text-left p-3 rounded-2xl transition duration-200 ease-apple-spring',
                    activeAbnormalId === item.pigId
                      ? 'bg-[#1D1D1F] text-white shadow-lg shadow-black/15'
                      : 'bg-white/70 hover:bg-white text-[#1D1D1F]',
                  )
                "
                @click="selectAbnormalPig(item)"
              >
                <div class="flex items-center justify-between">
                  <span class="text-sm font-bold tabular-nums">{{ item.pigId }}</span>
                  <span
                    class="text-xs tabular-nums font-semibold"
                    :class="activeAbnormalId === item.pigId ? 'text-rose-300' : 'text-[#D70015]'"
                  >
                    {{ item.reading }}
                  </span>
                </div>
                <div class="flex items-center justify-between mt-1 text-xs">
                  <span :class="activeAbnormalId === item.pigId ? 'text-white/85' : 'text-[#3C3C43]'">
                    {{ item.issue }}
                  </span>
                  <span :class="activeAbnormalId === item.pigId ? 'text-white/60' : 'text-[#6E6E73]'">
                    {{ item.area }}
                  </span>
                </div>
              </button>
            </div>
          </div>

          <button
            type="button"
            class="w-full mt-4 inline-flex items-center justify-center gap-1.5 py-2.5 text-sm font-semibold text-[#047857] hover:text-[#065F46] transition-colors"
            @click="router.push('/alerts')"
          >
            <span>查看全部告警</span>
            <ArrowUpRight class="w-4 h-4" />
          </button>
        </div>
      </div>
    </section>

    <!-- =========================================================
         ACT 02 · 微环境双轴流光折线 & VisionOS 空间实况视窗
         ========================================================= -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div v-spring-tilt="{ maxTilt: 2.2, lift: 3 }" class="lg:col-span-7 xl:col-span-8 apple-glass p-6 sm:p-7 flex flex-col h-[370px]">
        <div class="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-3 shrink-0">
          <div>
            <h2 class="section-title">舍内空气质量</h2>
            <p class="section-note mt-0.5">近 24 小时氨气与二氧化碳浓度</p>
          </div>
          <div class="flex items-center gap-4 section-note">
            <span class="inline-flex items-center gap-1.5">
              <span class="w-2 h-2 rounded-full bg-emerald-500"></span>
              氨气 NH3
            </span>
            <span class="inline-flex items-center gap-1.5">
              <span class="w-2 h-2 rounded-full bg-[#0071E3]"></span>
              二氧化碳 CO2
            </span>
          </div>
        </div>
        <div ref="gasChartRef" class="flex-1 w-full min-h-0 relative z-10"></div>
      </div>

      <!-- VisionOS 空间圆舱实况监控窗 -->
      <div
        v-spring-tilt="{ maxTilt: 3, lift: 4 }"
        class="lg:col-span-5 xl:col-span-4 apple-glass-dark p-4 flex flex-col justify-between h-[370px] overflow-hidden relative group"
      >
        <video
          autoplay
          loop
          muted
          playsinline
          :poster="assetUrl('screenshot_mid.jpg')"
          class="absolute inset-0 w-full h-full object-cover opacity-80 group-hover:scale-105 transition-transform duration-700"
          :src="assetUrl('4abdf5306f1a7165dc7eca7ed3f39f3e.mp4')"
        ></video>
        <div class="absolute inset-0 bg-gradient-to-t from-black/80 via-black/15 to-black/45 pointer-events-none"></div>

        <div class="relative z-10 flex items-center justify-between">
          <div class="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-black/55 backdrop-blur-md text-sm font-semibold text-white">
            <Video class="w-4 h-4 text-white/80" />
            <span>04 栋保育舍</span>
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

        <div class="relative z-10 rounded-2xl bg-white/15 backdrop-blur-xl border border-white/25 p-4">
          <div class="flex items-center justify-between text-xs text-white mb-2">
            <span class="font-medium text-white/85">耳根红外体温偏移</span>
            <span class="font-bold text-[#34C759] tabular-nums">+0.2°C 稳定</span>
          </div>
          <div class="h-8 w-full">
            <svg class="w-full h-full" viewBox="0 0 100 20" preserveAspectRatio="none">
              <polyline
                fill="none"
                points="0,15 10,12 20,17 30,6 40,10 50,4 60,14 70,8 80,12 90,6 100,9"
                stroke="#34C759"
                stroke-width="2.2"
                stroke-linecap="round"
              ></polyline>
            </svg>
          </div>
        </div>
      </div>
    </section>

    <!-- =========================================================
         ACT 03 · 关键生产指标（单一玻璃面板 + 1px 分隔，不再卡片套卡片）
         ========================================================= -->
    <section class="grid grid-cols-1 lg:grid-cols-12 gap-6 pb-4">
      <div class="lg:col-span-8 apple-glass p-6 sm:p-7">
        <div class="flex items-end justify-between gap-3 mb-5">
          <div>
            <h2 class="section-title">关键生产指标</h2>
            <p class="section-note mt-0.5">今日 00:00 起累计，较昨日同期对比</p>
          </div>
        </div>

        <dl class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-x-8 border-t border-black/[0.06]">
          <div
            v-for="kpi in kpiCells"
            :key="kpi.label"
            class="py-5 flex flex-col gap-2 border-b border-black/[0.06]"
          >
            <dt class="flex items-center gap-2 section-note font-semibold">
              <component :is="kpi.icon" class="w-4 h-4" :style="{ color: kpi.color }" />
              <span>{{ kpi.label }}</span>
            </dt>
            <dd class="flex items-baseline gap-2">
              <span class="text-[1.75rem] leading-none font-bold tracking-[-0.03em] text-[#1D1D1F] tabular-nums">{{ kpi.value }}</span>
              <span
                v-if="kpi.trend"
                class="inline-flex items-center gap-0.5 text-sm font-semibold tabular-nums"
                :class="kpi.trendGood ? 'text-[#047857]' : 'text-[#B45309]'"
              >
                <ArrowUpRight v-if="kpi.trendUp" class="w-3.5 h-3.5" />
                <ArrowDownRight v-else class="w-3.5 h-3.5" />
                {{ kpi.trend }}
              </span>
            </dd>
            <p class="section-note">{{ kpi.note }}</p>
            <svg class="w-full h-7 chart-line mt-1" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true">
              <path :d="kpi.path" fill="none" :stroke="kpi.color" stroke-linecap="round" stroke-width="2.2"></path>
            </svg>
          </div>
        </dl>
      </div>

      <!-- 最新动态：列表 + 分隔线 -->
      <div class="lg:col-span-4 apple-glass p-6 flex flex-col">
        <h2 class="section-title">最新动态</h2>
        <p class="section-note mt-0.5 mb-3">点击条目可直接跳转处理</p>

        <ul class="flex-1 divide-y divide-black/[0.06]">
          <li>
            <button
              type="button"
              class="w-full flex items-start gap-3 py-3.5 text-left group"
              @click="router.push('/alerts')"
            >
              <span class="w-8 h-8 rounded-xl bg-[#FF3B30]/10 text-[#D70015] flex items-center justify-center shrink-0">
                <AlertTriangle class="w-4 h-4" />
              </span>
              <span class="flex-1 min-w-0">
                <span class="flex items-center justify-between gap-2">
                  <span class="text-sm font-semibold text-[#1D1D1F] truncate group-hover:text-[#047857] transition-colors">
                    {{ liveAlertHeadline?.title || '02 扇区水压异常下降' }}
                  </span>
                  <span class="section-note shrink-0">{{ liveAlertHeadline?.time || '2 分钟前' }}</span>
                </span>
                <span class="block section-note mt-0.5 line-clamp-2">
                  {{ liveAlertHeadline?.desc || '主管道压力波动，系统已启动稳压自检' }}
                </span>
              </span>
            </button>
          </li>
          <li>
            <button
              type="button"
              class="w-full flex items-start gap-3 py-3.5 text-left group"
              @click="router.push('/remote-control')"
            >
              <span class="w-8 h-8 rounded-xl bg-emerald-500/10 text-[#047857] flex items-center justify-center shrink-0">
                <Info class="w-4 h-4" />
              </span>
              <span class="flex-1 min-w-0">
                <span class="flex items-center justify-between gap-2">
                  <span class="text-sm font-semibold text-[#1D1D1F] group-hover:text-[#047857] transition-colors">自动投喂已开始</span>
                  <span class="section-note shrink-0">15 分钟前</span>
                </span>
                <span class="block section-note mt-0.5">全部保育舍按计划同步下料</span>
              </span>
            </button>
          </li>
          <li>
            <button
              type="button"
              class="w-full flex items-start gap-3 py-3.5 text-left group"
              @click="router.push('/daily-briefing')"
            >
              <span class="w-8 h-8 rounded-xl bg-[#0071E3]/10 text-[#0059B3] flex items-center justify-center shrink-0">
                <CheckCircle2 class="w-4 h-4" />
              </span>
              <span class="flex-1 min-w-0">
                <span class="flex items-center justify-between gap-2">
                  <span class="text-sm font-semibold text-[#1D1D1F] group-hover:text-[#047857] transition-colors">视觉巡检完成</span>
                  <span class="section-note shrink-0">1 小时前</span>
                </span>
                <span class="block section-note mt-0.5">07 栋育肥舍估重与红外巡检未发现异常</span>
              </span>
            </button>
          </li>
        </ul>

        <button
          type="button"
          class="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#047857] hover:text-[#065F46] transition-colors self-start"
          @click="router.push('/alerts')"
        >
          <span>查看完整记录</span>
          <ArrowUpRight class="w-4 h-4" />
        </button>
      </div>
    </section>
  </div>
</template>
