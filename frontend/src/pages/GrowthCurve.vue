<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue';
import * as echarts from 'echarts';
import DOMPurify from 'dompurify';
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  BrainCircuit,
  Calendar,
  ChevronRight,
  FastForward,
  FileText,
  Filter,
  History,
  Layers,
  Loader2,
  MapPin,
  RefreshCw,
  Scale,
  Search,
  Sparkles,
  TrendingUp,
  Zap,
} from 'lucide-vue-next';
import { apiService, type InspectionStreamEvent } from '../api';
import {
  computeStreamDelay,
  ensureMinDelay,
  isTestRuntime,
  randomBetween,
} from '../services/demoPacing';
import AnatomyPig3D, { type PigPartId } from '../components/AnatomyPig3D.vue';
import { cn } from '../utils';

interface PigInfo {
  pigId: string;
  breed: string;
  area: string;
  current_weight_kg: number;
  current_month: number;
}

interface HistoricalPoint {
  month: number;
  weight: number;
}

interface CurvePoint {
  month: number;
  weight: number;
  status: string;
}

interface TraceLog {
  id: string;
  type: 'thought' | 'action' | 'observation' | 'final_answer' | 'error' | 'connected';
  agent?: string;
  status?: string;
  content: string;
  timestamp: string;
  title?: string;
  isFolded: boolean;
  raw?: any;
}

const isLoadingPigs = ref(true);
const pigsList = ref<PigInfo[]>([]);
const pigsError = ref('');

// 300ms 防抖搜索与猪舍过滤
const searchInput = ref('');
const debouncedKeyword = ref('');
const selectedAreaFilter = ref('全部区域');
let searchDebounceTimer: ReturnType<typeof setTimeout> | null = null;

watch(searchInput, (val) => {
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
  searchDebounceTimer = setTimeout(() => {
    debouncedKeyword.value = val.trim().toLowerCase();
  }, 300);
});

const areaOptions = computed(() => {
  const houses = new Set<string>();
  pigsList.value.forEach((p) => {
    const house = p.area.split('-')[0] || p.area;
    if (house) houses.add(house);
  });
  return ['全部区域', ...Array.from(houses)];
});

const filteredPigsList = computed(() => {
  const rawKw = debouncedKeyword.value;
  const compactKw = rawKw.replace(/-/g, '');
  return pigsList.value.filter((pig) => {
    const lowerId = pig.pigId.toLowerCase();
    const compactId = lowerId.replace(/-/g, '');
    const matchKeyword =
      !rawKw ||
      lowerId.includes(rawKw) ||
      compactId.includes(compactKw) ||
      pig.area.toLowerCase().includes(rawKw);
    const matchArea =
      selectedAreaFilter.value === '全部区域' || pig.area.startsWith(selectedAreaFilter.value);
    return matchKeyword && matchArea;
  });
});

const selectedPig = ref<PigInfo | null>(null);
const pigExploded = ref(false);
const activeAnatomyPart = ref<PigPartId>('dorsal');

const pigGrowthScale = computed(() => {
  if (!selectedPig.value) return 1.0;
  // 2~9月龄平滑映射至 0.80 ~ 1.12 体态尺寸
  return 0.76 + Math.min(9, Math.max(2, selectedPig.value.current_month)) * 0.04;
});

const isGeneratingReport = ref(false);
const streamStatus = ref('');
const reportContent = ref('');
const bufferedReportContent = ref('');
const reportError = ref('');
const isChartPending = ref(false);

const directHistoricalPoints = ref<HistoricalPoint[]>([]);
const directCurvePoints = ref<CurvePoint[]>([]);
const pendingHistoricalPoints = ref<HistoricalPoint[]>([]);
const pendingCurvePoints = ref<CurvePoint[]>([]);

const traceQueue = ref<TraceLog[]>([]);
const contentQueue = ref<string[]>([]);
const isTraceDone = ref(false);
const isSkipping = ref(false);
let displayTimeout: ReturnType<typeof setTimeout> | null = null;
let chartPendingTimer: ReturnType<typeof setTimeout> | null = null;
let traceCleanupTimer: ReturnType<typeof setTimeout> | null = null;
let curveFlushTimer: ReturnType<typeof setTimeout> | null = null;

const traceLogs = ref<TraceLog[]>([]);
const displayTraceLogs = ref<TraceLog[]>([]);
const rightPanelView = ref<'report' | 'trace'>('report');
let traceCleanup: (() => void) | null = null;

const growthChartRef = ref<HTMLElement | null>(null);
const gainChartRef = ref<HTMLElement | null>(null);
let growthChart: echarts.ECharts | null = null;
let gainChart: echarts.ECharts | null = null;

const activeTab = ref<'growth' | 'gain'>('growth');

const TABS = [
  { key: 'growth', label: '体重曲线', icon: TrendingUp },
  { key: 'gain', label: '日增重', icon: Zap },
] as const;

const isCurrentPig = (pigId: string) => selectedPig.value?.pigId === pigId;

const parseHistoricalPoints = (markdown: string): HistoricalPoint[] => {
  const points = new Map<number, HistoricalPoint>();
  const lines = (markdown || '').replace(/\r/g, '').split('\n');

  let inHistoricalSection = false;
  let weightColIndex = 1;
  let hasFoundHeader = false;

  for (const rawLine of lines) {
    const line = rawLine.trim();

    if (
      line.includes('历史实测数据') ||
      (line.toLowerCase().includes('historical') && line.includes('数据'))
    ) {
      inHistoricalSection = true;
      hasFoundHeader = false;
      continue;
    }
    if (
      inHistoricalSection &&
      (line.includes('预测生长曲线') || line.toLowerCase().includes('monthly'))
    ) {
      break;
    }

    if (!inHistoricalSection) continue;
    if (!line.startsWith('|') || line.includes('---')) continue;

    const cells = line
      .split('|')
      .map((cell) => cell.trim())
      .filter(Boolean);

    if (cells.length < 2) continue;

    if (!hasFoundHeader) {
      const headerText = cells.join(' ').toLowerCase();
      if (
        !cells.some((c) => /^\d+(\.\d+)?$/.test(c)) ||
        headerText.includes('体重') ||
        headerText.includes('kg') ||
        headerText.includes('weight')
      ) {
        const idx = cells.findIndex(
          (c) => c.includes('体重') || c.includes('kg') || c.toLowerCase().includes('weight'),
        );
        if (idx !== -1) {
          weightColIndex = idx;
        } else if (cells.length >= 3) {
          weightColIndex = cells.length - 1;
        }
        hasFoundHeader = true;
        if (!cells.some((c) => /\d/.test(c.replace(/[^\d.]/g, '')))) continue;
      }
      hasFoundHeader = true;
    }

    const monthStr = cells[0].replace(/[^\d]/g, '');
    const month = Number(monthStr);
    const targetCell = cells[Math.min(weightColIndex, cells.length - 1)] || '';
    const weight = Number(targetCell.replace(/[^\d.]/g, ''));

    if (!Number.isFinite(month) || month < 0 || !Number.isFinite(weight) || weight <= 0) continue;
    points.set(month, { month, weight });
  }

  return Array.from(points.values()).sort((a, b) => a.month - b.month);
};

const parseCurvePointsFromReport = (markdown: string): CurvePoint[] => {
  const points = new Map<number, CurvePoint>();
  const lines = (markdown || '').replace(/\r/g, '').split('\n');

  let inPredictionSection = false;
  let weightColIndex = 1;
  let hasFoundHeader = false;

  for (const rawLine of lines) {
    const line = rawLine.trim();

    if (
      line.includes('预测生长曲线') ||
      (line.toLowerCase().includes('monthly') && line.includes('数据'))
    ) {
      inPredictionSection = true;
      hasFoundHeader = false;
      continue;
    }

    if (!inPredictionSection) continue;
    if (!line.startsWith('|') || line.includes('---')) continue;

    const cells = line
      .split('|')
      .map((cell) => cell.trim())
      .filter(Boolean);

    if (cells.length < 2) continue;

    if (!hasFoundHeader) {
      const idx = cells.findIndex(
        (c) => c.includes('体重') || c.includes('kg') || c.toLowerCase().includes('weight'),
      );
      if (idx !== -1) weightColIndex = idx;
      hasFoundHeader = true;
      if (!cells.some((c) => /\d/.test(c.replace(/[^\d.]/g, '')))) continue;
    }

    const month = Number(cells[0].replace(/[^\d]/g, ''));
    const targetCell = cells[Math.min(weightColIndex, cells.length - 1)] || '';
    const weight = Number(targetCell.replace(/[^\d.]/g, ''));

    if (!Number.isFinite(month) || month < 0 || !Number.isFinite(weight) || weight <= 0) continue;
    points.set(month, { month, weight, status: cells[weightColIndex + 1] || cells[2] || '' });
  }

  return Array.from(points.values()).sort((a, b) => a.month - b.month);
};

const historicalPoints = computed(() => {
  if (directHistoricalPoints.value.length > 0) return directHistoricalPoints.value;
  return parseHistoricalPoints(reportContent.value || bufferedReportContent.value);
});

const curvePoints = computed(() => {
  if (directCurvePoints.value.length > 0) return directCurvePoints.value;
  return parseCurvePointsFromReport(reportContent.value || bufferedReportContent.value);
});

const curveError = computed(() => {
  const fullText = reportContent.value.trim() || bufferedReportContent.value.trim();
  if (reportError.value && !fullText && !curvePoints.value.length) return reportError.value;
  if (
    !isGeneratingReport.value &&
    contentQueue.value.length === 0 &&
    fullText &&
    !curvePoints.value.length
  ) {
    return 'AI 报告中未找到可解析的生长曲线数据。';
  }
  return '';
});

const stats = computed(() => {
  const pig = selectedPig.value;
  const hist = historicalPoints.value;
  const pred = curvePoints.value;

  if (!pig) return null;

  let avgDailyGain = '--';
  if (hist.length >= 2) {
    const totalGain = hist[hist.length - 1].weight - hist[0].weight;
    const totalDays = (hist.length - 1) * 30;
    avgDailyGain = (totalGain / totalDays).toFixed(2);
  }

  let predGain = '--';
  let predDuration = '--';
  if (pred.length >= 2) {
    predGain = (pred[pred.length - 1].weight - pred[0].weight).toFixed(1);
    predDuration = String(Math.max(pred[pred.length - 1].month - pred[0].month, 0));
  }

  return {
    currentWeight: pig.current_weight_kg,
    predGain,
    predDuration,
    avgDailyGain,
  };
});

const loadPigs = async () => {
  isLoadingPigs.value = true;
  pigsError.value = '';
  pigsList.value = [];
  const startedAt = Date.now();
  try {
    const res = await apiService.getPigsList();
    if (!res || res.code !== 200 || !Array.isArray(res.data)) {
      throw new Error(res?.message || '获取猪只列表失败');
    }
    await ensureMinDelay(startedAt, 550, 850);
    pigsList.value = res.data;
  } catch (error: any) {
    await ensureMinDelay(startedAt, 450, 700);
    pigsError.value = error?.message || '获取猪只列表失败';
  } finally {
    isLoadingPigs.value = false;
  }
};

const flushPendingCurveData = () => {
  if (curveFlushTimer) {
    clearTimeout(curveFlushTimer);
    curveFlushTimer = null;
  }
  if (pendingHistoricalPoints.value.length > 0) {
    directHistoricalPoints.value = pendingHistoricalPoints.value;
    pendingHistoricalPoints.value = [];
  }
  if (pendingCurvePoints.value.length > 0) {
    directCurvePoints.value = pendingCurvePoints.value;
    pendingCurvePoints.value = [];
  }
};

const skipAnimation = () => {
  isSkipping.value = true;
  flushPendingCurveData();
  while (traceQueue.value.length > 0) {
    const t = traceQueue.value.shift();
    if (t) displayTraceLogs.value.push(t);
  }
  if (contentQueue.value.length > 0) {
    bufferedReportContent.value += contentQueue.value.join('');
    contentQueue.value = [];
  }
  isTraceDone.value = true;
  rightPanelView.value = 'report';
  if (displayTimeout) {
    clearTimeout(displayTimeout);
    displayTimeout = null;
  }
  void renderActiveChart();
};

const startDisplayEngine = () => {
  if (displayTimeout) clearTimeout(displayTimeout);
  if (curveFlushTimer) {
    clearTimeout(curveFlushTimer);
    curveFlushTimer = null;
  }
  isTraceDone.value = false;
  isSkipping.value = false;

  const processNext = () => {
    const nextDelay = isSkipping.value ? 0 : null;

    if (traceQueue.value.length > 0) {
      const nextTrace = traceQueue.value.shift();
      if (nextTrace) {
        displayTraceLogs.value.push(nextTrace);
        if (!bufferedReportContent.value) {
          rightPanelView.value = 'trace';
        }
        nextTick(() => {
          const panel = document.querySelector('.trace-container');
          if (panel) panel.scrollTop = panel.scrollHeight;
        });
      }
      const delay = nextDelay !== null ? nextDelay : randomBetween(780, 1280);
      displayTimeout = setTimeout(processNext, delay);
      return;
    }

    if (!isTraceDone.value && traceQueue.value.length === 0 && !isGeneratingReport.value) {
      isTraceDone.value = true;
    }

    const canStartContent =
      isTraceDone.value || (traceQueue.value.length === 0 && contentQueue.value.length > 5);
    if (canStartContent) {
      flushPendingCurveData();
      if (contentQueue.value.length > 0) {
        isTraceDone.value = true;
        if (bufferedReportContent.value.length === 0) {
          rightPanelView.value = 'report';
        }
        let step = 1;
        if (contentQueue.value.length > 1) {
          const first = contentQueue.value[0];
          if (!/[\n。！？；：，、]/.test(first)) {
            step = 2;
          }
        }
        const chunk = contentQueue.value.splice(0, step).join('');
        bufferedReportContent.value += chunk;

        const charDelay =
          nextDelay !== null
            ? nextDelay
            : computeStreamDelay(chunk, { baseMin: 26, baseMax: 52, stallChance: 0.08 });
        displayTimeout = setTimeout(processNext, charDelay);
      } else if (!isGeneratingReport.value) {
        displayTimeout = null;
        isChartPending.value = true;
        nextTick(() => {
          void renderActiveChart();
          if (chartPendingTimer) clearTimeout(chartPendingTimer);
          chartPendingTimer = setTimeout(() => {
            isChartPending.value = false;
            chartPendingTimer = null;
          }, 350);
        });
      } else {
        displayTimeout = setTimeout(processNext, 120);
      }
    } else {
      displayTimeout = setTimeout(processNext, 120);
    }
  };

  const initialDelay = isTestRuntime() ? 0 : randomBetween(850, 1250);
  if (initialDelay > 0) {
    displayTimeout = setTimeout(processNext, initialDelay);
  } else {
    processNext();
  }
};

const handleStreamEvent = (pigId: string, event: InspectionStreamEvent) => {
  if (!isCurrentPig(pigId)) return;
  if (event.event === 'status') {
    streamStatus.value = event.data?.message || '';
    return;
  }

  if (event.event === 'chunk') {
    const text = event.data?.text || '';
    reportContent.value += text;

    if (isSkipping.value) {
      bufferedReportContent.value += text;
      rightPanelView.value = 'report';
      return;
    }

    for (const char of text) {
      contentQueue.value.push(char);
    }
    return;
  }

  if (event.event === 'trace') {
    const logId = `log_${Date.now()}_${Math.random()}`;
    const timestamp = new Date().toLocaleTimeString('zh-CN', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
    const log: TraceLog = {
      id: logId,
      type: event.data?.level === 'DEBUG' ? 'thought' : 'observation',
      agent: event.data?.agent,
      status: '实时分析',
      content: event.data?.message || '',
      title: event.data?.level === 'DEBUG' ? 'AI 推理' : '感知结果',
      isFolded: true,
      timestamp,
    };
    traceQueue.value.push(log);
    return;
  }

  if (event.event === 'curve_data') {
    const data = event.data as { historical: HistoricalPoint[]; forecast: CurvePoint[] };
    if (isSkipping.value) {
      if (data.historical) directHistoricalPoints.value = data.historical;
      if (data.forecast) directCurvePoints.value = data.forecast;
    } else {
      if (data.historical) pendingHistoricalPoints.value = data.historical;
      if (data.forecast) pendingCurvePoints.value = data.forecast;
      if (!curveFlushTimer && !isTestRuntime()) {
        curveFlushTimer = setTimeout(() => {
          if (displayTraceLogs.value.length === 0 && traceQueue.value.length === 0) {
            flushPendingCurveData();
          }
          curveFlushTimer = null;
        }, 1250);
      } else if (isTestRuntime()) {
        flushPendingCurveData();
      }
    }
    return;
  }

  if (event.event === 'error') {
    reportError.value = event.data?.detail || event.data?.message || '生成 AI 报告失败';
    return;
  }
  if (event.event === 'done') {
    streamStatus.value = event.data?.message || 'AI 报告生成完成';
  }
};

const requestReportFallback = async (pigId: string, traceId?: string) => {
  const res = await apiService.generatePigInspectionReport(pigId, traceId);
  if (!isCurrentPig(pigId)) return;
  if (res && res.code === 200) {
    const reportText = res.report || '';
    reportContent.value = reportText;
    for (const char of reportText) {
      contentQueue.value.push(char);
    }
    reportError.value = '';
    streamStatus.value = 'AI 报告生成完成';
    return;
  }
  reportError.value = res?.detail || res?.message || '生成 AI 报告失败';
};

const loadReport = async (pigId: string) => {
  isGeneratingReport.value = true;
  streamStatus.value = '正在请求 AI 生长曲线报告…';
  reportContent.value = '';
  bufferedReportContent.value = '';
  reportError.value = '';
  directHistoricalPoints.value = [];
  directCurvePoints.value = [];
  pendingHistoricalPoints.value = [];
  pendingCurvePoints.value = [];
  traceLogs.value = [];
  displayTraceLogs.value = [];
  traceQueue.value = [];
  contentQueue.value = [];
  rightPanelView.value = 'report';

  startDisplayEngine();

  const traceId = `tr_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;

  if (traceCleanup) {
    traceCleanup();
    traceCleanup = null;
  }

  try {
    await apiService.streamPigInspectionReport(
      pigId,
      (event) => handleStreamEvent(pigId, event),
      traceId,
    );
    if (isCurrentPig(pigId) && reportError.value && !contentQueue.value.length) {
      await requestReportFallback(pigId, traceId);
    }
  } catch (error: any) {
    if (!isCurrentPig(pigId)) return;
    try {
      await requestReportFallback(pigId, traceId);
    } catch (fallbackError: any) {
      if (isCurrentPig(pigId)) {
        reportError.value = fallbackError?.message || error?.message || '加载 AI 报告失败';
      }
    }
  } finally {
    if (isCurrentPig(pigId)) isGeneratingReport.value = false;
    if (traceCleanupTimer) clearTimeout(traceCleanupTimer);
    traceCleanupTimer = setTimeout(() => {
      if (traceCleanup) {
        traceCleanup();
        traceCleanup = null;
      }
      traceCleanupTimer = null;
    }, 10000);
  }
};

const viewGrowthCurve = async (pig: PigInfo) => {
  selectedPig.value = pig;
  pigExploded.value = false;
  activeAnatomyPart.value = 'dorsal';
  streamStatus.value = '';
  reportContent.value = '';
  reportError.value = '';
  activeTab.value = 'growth';
  await loadReport(pig.pigId);
};

const backToList = () => {
  selectedPig.value = null;
  streamStatus.value = '';
  reportContent.value = '';
  bufferedReportContent.value = '';
  reportError.value = '';
  isGeneratingReport.value = false;
  traceLogs.value = [];
  displayTraceLogs.value = [];
  if (displayTimeout) {
    clearTimeout(displayTimeout);
    displayTimeout = null;
  }
  if (curveFlushTimer) {
    clearTimeout(curveFlushTimer);
    curveFlushTimer = null;
  }
  pendingHistoricalPoints.value = [];
  pendingCurvePoints.value = [];
  if (chartPendingTimer) {
    clearTimeout(chartPendingTimer);
    chartPendingTimer = null;
  }
  if (traceCleanupTimer) {
    clearTimeout(traceCleanupTimer);
    traceCleanupTimer = null;
  }
  if (traceCleanup) {
    traceCleanup();
    traceCleanup = null;
  }
  growthChart?.clear();
  gainChart?.clear();
};

const escapeHtml = (text: string) =>
  text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');

const renderInline = (line: string) =>
  line
    .replace(
      /`([^`]+)`/g,
      '<code class="px-1.5 py-0.5 rounded-md bg-black/[0.05] text-[#0B0E14] font-mono text-xs">$1</code>',
    )
    .replace(/\*\*([^*]+)\*\*/g, '<strong class="font-bold text-[#0B0E14]">$1</strong>')
    .replace(/\*([^*]+)\*/g, '<em class="text-[#525B6A] italic">$1</em>');

const markdownToHtml = (markdown: string) => {
  const rawLines = (markdown || '').replace(/\r/g, '').split('\n');
  const html: string[] = [];
  let index = 0;

  while (index < rawLines.length) {
    const line = rawLines[index].trim();
    if (!line || /^#{1,6}$/.test(line) || /^\|[\s\-:|]*$/.test(line)) {
      index += 1;
      continue;
    }

    if (line.startsWith('### ')) {
      html.push(
        `<h3 class="text-sm font-bold text-[#0B0E14] mt-5 mb-2 flex items-center gap-2"><span class="w-1 h-3.5 rounded-full bg-[#2563EB] inline-block"></span>${renderInline(escapeHtml(line.slice(4)))}</h3>`,
      );
      index += 1;
      continue;
    }
    if (line.startsWith('## ')) {
      html.push(
        `<h2 class="text-base font-bold text-[#0B0E14] mt-6 mb-3 border-b border-black/[0.06] pb-2">${renderInline(escapeHtml(line.slice(3)))}</h2>`,
      );
      index += 1;
      continue;
    }
    if (line.startsWith('# ')) {
      html.push(
        `<h1 class="text-lg font-bold text-[#0B0E14] mt-2 mb-3">${renderInline(escapeHtml(line.slice(2)))}</h1>`,
      );
      index += 1;
      continue;
    }
    if (line.startsWith('> ')) {
      html.push(
        `<blockquote class="border-l-2 border-[#2563EB] bg-[#F8F9FB] p-3.5 rounded-r-xl my-3 text-[#525B6A] text-xs">${renderInline(escapeHtml(line.slice(2)))}</blockquote>`,
      );
      index += 1;
      continue;
    }
    if (line.startsWith('- ')) {
      const items: string[] = [];
      while (index < rawLines.length && rawLines[index].trim().startsWith('- ')) {
        const item = rawLines[index].trim().slice(2);
        items.push(`<li class="mb-1.5 text-[#515154]">${renderInline(escapeHtml(item))}</li>`);
        index += 1;
      }
      html.push(`<ul class="list-disc pl-5 my-3 text-xs space-y-1">${items.join('')}</ul>`);
      continue;
    }
    if (line.startsWith('|')) {
      const sections: string[] = [];
      let rowIndex = 0;
      while (index < rawLines.length && rawLines[index].trim().startsWith('|')) {
        const row = rawLines[index].trim();
        if (row.includes('---')) {
          index += 1;
          continue;
        }
        const cells = row
          .split('|')
          .map((cell) => cell.trim())
          .filter(Boolean);
        if (!cells.length) {
          index += 1;
          continue;
        }
        if (rowIndex === 0) {
          sections.push(
            `<thead><tr>${cells.map((cell) => `<th class="px-3 py-2 text-left text-xs font-bold text-[#1D1D1F] border-b border-black/[0.06] bg-white/70">${renderInline(escapeHtml(cell))}</th>`).join('')}</tr></thead><tbody>`,
          );
        } else {
          sections.push(
            `<tr class="border-b border-black/[0.04] last:border-0">${cells.map((cell) => `<td class="px-3 py-2 text-xs text-[#515154] tabular-nums">${renderInline(escapeHtml(cell))}</td>`).join('')}</tr>`,
          );
        }
        rowIndex += 1;
        index += 1;
      }
      if (sections.length) {
        html.push(
          `<div class="my-4 overflow-x-auto rounded-2xl border border-black/[0.06] bg-white/60"><table class="w-full border-collapse">${sections.join('')}</tbody></table></div>`,
        );
      }
      continue;
    }

    html.push(
      `<p class="text-[#515154] text-xs leading-relaxed my-2.5">${renderInline(escapeHtml(line))}</p>`,
    );
    index += 1;
  }
  return html.join('');
};

const reportHtml = computed(() =>
  DOMPurify.sanitize(markdownToHtml(bufferedReportContent.value)),
);

const renderGrowthChart = () => {
  if (!growthChartRef.value) return;
  growthChart =
    echarts.getInstanceByDom(growthChartRef.value) || echarts.init(growthChartRef.value);

  const hist = historicalPoints.value;
  const pred = curvePoints.value;
  if (!hist.length && !pred.length) {
    growthChart.clear();
    return;
  }

  const allMonths = [...new Set([...hist.map((p) => p.month), ...pred.map((p) => p.month)])].sort(
    (a, b) => a - b,
  );
  const histWeightMap = new Map(hist.map((p) => [p.month, p.weight]));
  const predWeightMap = new Map(pred.map((p) => [p.month, p.weight]));

  const histData = allMonths.map((m) => (histWeightMap.has(m) ? histWeightMap.get(m)! : null));
  const predData = allMonths.map((m) => (predWeightMap.has(m) ? predWeightMap.get(m)! : null));

  growthChart.setOption(
    {
      animation: true,
      animationDuration: 1400,
      grid: { top: 44, right: 20, bottom: 30, left: 48 },
      legend: {
        data: ['历史实测', 'Gompertz 预测'],
        top: 6,
        textStyle: { color: '#525B6A', fontSize: 12 },
        icon: 'circle',
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(255,255,255,0.98)',
        borderColor: 'rgba(11,14,20,0.08)',
        textStyle: {
          color: '#0B0E14',
          fontSize: 12,
          fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, sans-serif',
        },
        padding: [10, 14],
        extraCssText: 'border-radius: 14px; box-shadow: 0 12px 28px rgba(11,14,20,0.08);',
      },
      xAxis: {
        type: 'category',
        data: allMonths.map((m) => `${m}月`),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: {
          color: '#525B6A',
          fontSize: 11,
          fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, sans-serif',
        },
        boundaryGap: false,
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          color: '#525B6A',
          fontSize: 11,
          formatter: '{value} kg',
          fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, monospace',
        },
        splitLine: { lineStyle: { color: 'rgba(11,14,20,0.06)', type: 'dashed' } },
      },
      series: [
        {
          name: '历史实测',
          type: 'line',
          smooth: 0.35,
          data: histData,
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 7,
          lineStyle: { width: 2.8, color: '#0B0E14' },
          itemStyle: { color: '#0B0E14', borderWidth: 2, borderColor: '#FFFFFF' },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(11,14,20,0.08)' },
              { offset: 1, color: 'rgba(255,255,255,0)' },
            ]),
          },
        },
        {
          name: 'Gompertz 预测',
          type: 'line',
          smooth: 0.38,
          data: predData,
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 7,
          lineStyle: { width: 2.5, color: '#2563EB', type: 'dashed' },
          itemStyle: { color: '#2563EB', borderWidth: 2, borderColor: '#FFFFFF' },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(125,211,252,0.22)' },
              { offset: 1, color: 'rgba(255,255,255,0)' },
            ]),
          },
        },
      ],
    },
    true,
  );
};

const renderGainChart = () => {
  if (!gainChartRef.value) return;
  gainChart = echarts.getInstanceByDom(gainChartRef.value) || echarts.init(gainChartRef.value);
  const hist = historicalPoints.value;
  if (hist.length < 2) {
    gainChart.clear();
    return;
  }

  const gains = hist.slice(1).map((p, i) => {
    const gain = (p.weight - hist[i].weight) / 30;
    return Math.max(parseFloat(gain.toFixed(3)), 0);
  });
  const months = hist.slice(1).map((p) => `${p.month}月`);
  const avgGain = gains.reduce((s, v) => s + v, 0) / gains.length;

  gainChart.setOption(
    {
      animation: true,
      animationDuration: 800,
      grid: { top: 44, right: 20, bottom: 30, left: 48 },
      legend: {
        data: [
          { name: '日增重(kg/天)', itemStyle: { color: '#2563EB' } },
          { name: '均值基准', itemStyle: { color: '#0B0E14' } },
        ],
        top: 6,
        textStyle: { color: '#525B6A', fontSize: 12 },
        icon: 'circle',
      },
      tooltip: {
        trigger: 'axis',
        backgroundColor: 'rgba(255,255,255,0.98)',
        borderColor: 'rgba(11,14,20,0.08)',
        extraCssText: 'border-radius: 14px; box-shadow: 0 12px 28px rgba(11,14,20,0.08);',
      },
      xAxis: {
        type: 'category',
        data: months,
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: '#525B6A', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        axisLabel: {
          color: '#525B6A',
          fontSize: 11,
          formatter: (v: number) => v.toFixed(2),
          fontFamily: '"SF Mono", "JetBrains Mono", ui-monospace, monospace',
        },
        splitLine: { lineStyle: { color: 'rgba(11,14,20,0.06)', type: 'dashed' } },
      },
      series: [
        {
          name: '日增重(kg/天)',
          type: 'bar',
          data: gains,
          barMaxWidth: 32,
          itemStyle: {
            color: (params: any) => (gains[params.dataIndex] >= avgGain ? '#2563EB' : '#94A3B8'),
            borderRadius: [6, 6, 0, 0],
          },
        },
        {
          name: '均值基准',
          type: 'line',
          data: gains.map(() => parseFloat(avgGain.toFixed(3))),
          symbol: 'none',
          lineStyle: { width: 1.5, color: '#0B0E14', type: 'dashed' },
        },
      ],
    },
    true,
  );
};

const renderActiveChart = async () => {
  await nextTick();
  if (activeTab.value === 'growth') {
    renderGrowthChart();
    growthChart?.resize();
  } else if (activeTab.value === 'gain') {
    renderGainChart();
    gainChart?.resize();
  }
};

const switchTab = (tab: 'growth' | 'gain') => {
  if (activeTab.value === tab) {
    void renderActiveChart();
    return;
  }
  activeTab.value = tab;
};

const resizeAllCharts = () => {
  growthChart?.resize();
  gainChart?.resize();
};

watch(
  [historicalPoints, curvePoints],
  async () => {
    if (selectedPig.value && (historicalPoints.value.length > 0 || curvePoints.value.length > 0)) {
      await nextTick();
      void renderActiveChart();
    }
  },
  { deep: true },
);

watch(activeTab, async () => {
  await nextTick();
  void renderActiveChart();
});

onMounted(async () => {
  await loadPigs();
  window.addEventListener('resize', resizeAllCharts);
});

onUnmounted(() => {
  if (displayTimeout) clearTimeout(displayTimeout);
  if (curveFlushTimer) clearTimeout(curveFlushTimer);
  if (chartPendingTimer) clearTimeout(chartPendingTimer);
  if (traceCleanupTimer) clearTimeout(traceCleanupTimer);
  if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
  if (traceCleanup) traceCleanup();
  window.removeEventListener('resize', resizeAllCharts);
  growthChart?.dispose();
  gainChart?.dispose();
  growthChart = gainChart = null;
});
</script>

<template>
  <div class="space-y-6 pb-8">
    <!-- 顶部标题栏 -->
    <div class="page-header">
      <div class="flex items-start gap-3.5">
        <button
          v-if="selectedPig"
          type="button"
          aria-label="返回列表"
          class="mt-1 w-10 h-10 rounded-full apple-glass flex items-center justify-center text-[#1D1D1F] hover:scale-105 transition-transform shrink-0"
          @click="backToList"
        >
          <ArrowLeft class="w-4 h-4" />
        </button>

        <div>
          <h1 class="page-title">
            {{ selectedPig ? `${selectedPig.pigId} 生长档案` : '个体生长档案' }}
          </h1>
          <p class="page-subtitle">
            {{
              selectedPig
                ? `${selectedPig.area} · ${selectedPig.current_month} 月龄。实测体重与 Gompertz 模型预测对照，推算出栏时间。`
                : '选择一头猪，查看它的体重曲线、日增重和 AI 生长建议。'
            }}
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2.5">
        <button
          v-if="!selectedPig"
          type="button"
          class="apple-pill cursor-pointer"
          @click="loadPigs"
        >
          <RefreshCw :class="['w-3.5 h-3.5', isLoadingPigs && 'animate-spin']" />
          <span>刷新列表</span>
        </button>

        <button
          v-if="selectedPig && (isGeneratingReport || traceQueue.length > 0 || contentQueue.length > 0) && !isSkipping"
          type="button"
          class="apple-btn-emerald !py-2 !px-4 !text-sm"
          @click="skipAnimation"
        >
          <FastForward class="w-4 h-4" />
          <span>立即显示结果</span>
        </button>
      </div>
    </div>

    <!-- 视图一：100 头两头乌高性能光学卡片网格 -->
    <template v-if="!selectedPig">
      <!-- 精密悬浮胶囊搜索栏 -->
      <div class="apple-glass !rounded-3xl sm:!rounded-full px-4 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div class="flex flex-col sm:flex-row sm:items-center gap-3 flex-1">
          <div class="relative flex-1 max-w-sm">
            <Search class="w-4 h-4 text-[#525B6A] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              v-model="searchInput"
              type="search"
              placeholder="搜索耳标，如 PIG001，或输入猪舍"
              class="w-full pl-10 pr-4 py-2 rounded-full bg-[#F8F9FB] focus:bg-white text-sm text-[#0B0E14] placeholder:text-[#7B8494] outline-none border border-black/[0.06] focus:border-[#2563EB] transition"
            />
          </div>

          <div class="relative w-full sm:w-40">
            <Filter class="w-3.5 h-3.5 text-[#525B6A] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <select
              v-model="selectedAreaFilter"
              aria-label="按猪舍筛选"
              class="w-full pl-8 pr-6 py-1.5 rounded-full bg-[#F8F9FB] text-xs font-semibold text-[#0B0E14] outline-none border border-black/[0.06] cursor-pointer"
            >
              <option v-for="area in areaOptions" :key="area" :value="area">{{ area }}</option>
            </select>
          </div>
        </div>

        <span class="section-note px-2 font-mono tabular-nums whitespace-nowrap">
          共 <strong class="text-[#0B0E14]">{{ filteredPigsList.length }}</strong> 头
        </span>
      </div>

      <div v-if="isLoadingPigs" class="apple-glass py-24 flex flex-col items-center justify-center">
        <Loader2 class="w-8 h-8 animate-spin text-[#2563EB]" />
        <p class="text-xs font-semibold text-[#525B6A] mt-3">正在同步在栏电子耳标数据流…</p>
      </div>

      <div v-else-if="pigsError" class="apple-glass py-20 flex flex-col items-center justify-center text-center">
        <AlertCircle class="w-10 h-10 text-[#DC2626] mb-3" />
        <p class="text-sm font-bold text-[#0B0E14]">{{ pigsError }}</p>
        <button type="button" class="mt-4 apple-btn-primary !py-2 !px-5 !text-xs" @click="loadPigs">
          重新加载
        </button>
      </div>

      <!-- 120Hz 高帧率轻量光学玻璃卡片网格（无 backdrop-filter，启用 content-visibility: auto） -->
      <div v-else class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-5">
        <button
          v-for="pig in filteredPigsList"
          :key="pig.pigId"
          type="button"
          class="perf-card-item apple-glass-lite p-5 text-left flex flex-col justify-between group"
          @click="viewGrowthCurve(pig)"
        >
          <div class="flex items-start justify-between">
            <div>
              <span class="font-mono text-lg font-bold text-[#0B0E14] tabular-nums tracking-[-0.02em]">
                {{ pig.pigId }}
              </span>
              <p class="section-note mt-0.5 flex items-center gap-1">
                <MapPin class="w-3.5 h-3.5" />
                <span>{{ pig.area }}</span>
              </p>
            </div>

            <div class="w-8 h-8 rounded-full bg-black/[0.04] group-hover:bg-[#0B0E14] group-hover:text-white text-[#525B6A] flex items-center justify-center transition-colors">
              <ChevronRight class="w-4 h-4" />
            </div>
          </div>

          <dl class="grid grid-cols-2 mt-5 pt-4 border-t border-black/[0.06]">
            <div>
              <dt class="section-note">月龄</dt>
              <dd class="font-mono text-xl font-bold text-[#0B0E14] tabular-nums">
                {{ pig.current_month }}<span class="font-sans ml-0.5 text-sm font-medium text-[#525B6A]">月</span>
              </dd>
            </div>
            <div class="pl-4 border-l border-black/[0.06]">
              <dt class="section-note">体重</dt>
              <dd class="font-mono text-xl font-bold text-[#2563EB] tabular-nums">
                {{ pig.current_weight_kg }}<span class="font-sans ml-0.5 text-sm font-medium text-[#525B6A]">kg</span>
              </dd>
            </div>
          </dl>
        </button>
      </div>
    </template>

    <!-- 视图二：单猪 3D 体态预览 + 双轨曲线 + AI 诊断报告 -->
    <template v-else>
      <!-- 顶部：左侧 3D 两头乌月龄体态全息预览 + 右侧 4 项核心指标 -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <div class="lg:col-span-5 apple-glass-dark !bg-[#050608] !rounded-[24px] p-4 flex flex-col justify-between min-h-[248px] relative overflow-hidden">
          <div class="relative z-20 flex items-center justify-between gap-2">
            <p class="text-sm font-semibold text-slate-100"><span class="font-mono tabular-nums">{{ selectedPig.current_month }}</span> 月龄体型</p>
            <button
              type="button"
              class="px-3 py-1.5 rounded-full bg-white/[0.08] hover:bg-white/[0.15] border border-white/10 text-xs font-semibold text-white inline-flex items-center gap-1.5 transition-colors whitespace-nowrap"
              @click="pigExploded = !pigExploded"
            >
              <Layers class="w-3.5 h-3.5 text-[#7DD3FC]" />
              <span>{{ pigExploded ? '还原整体' : '拆解查看背膘' }}</span>
            </button>
          </div>

          <div class="w-full h-48">
            <AnatomyPig3D
              compact
              dark-theater
              hide-internal-tooltip
              :exploded="pigExploded"
              :selected-part="activeAnatomyPart"
              :growth-scale="pigGrowthScale"
              @select-part="(p) => (activeAnatomyPart = p)"
            />
          </div>
        </div>

        <div class="lg:col-span-7 apple-glass p-6">
          <h2 class="section-title">生长概况</h2>
          <dl class="mt-4 grid grid-cols-2 gap-x-8 border-t border-black/[0.06]">
            <div class="py-4 border-b border-black/[0.06]">
              <dt class="section-note font-semibold flex items-center gap-1.5">
                <Scale class="w-4 h-4 text-[#525B6A]" /> 当前体重
              </dt>
              <dd class="mt-1.5 font-mono text-[1.75rem] leading-none font-bold tracking-[-0.03em] text-[#0B0E14] tabular-nums">
                {{ stats?.currentWeight ?? '--' }}<span class="font-sans ml-1 text-sm font-medium text-[#525B6A]">kg</span>
              </dd>
            </div>
            <div class="py-4 border-b border-black/[0.06]">
              <dt class="section-note font-semibold flex items-center gap-1.5">
                <TrendingUp class="w-4 h-4 text-[#2563EB]" /> 预计还会增重
              </dt>
              <dd class="mt-1.5 font-mono text-[1.75rem] leading-none font-bold tracking-[-0.03em] text-[#2563EB] tabular-nums">
                {{ stats?.predGain ?? '--' }}<span class="font-sans ml-1 text-sm font-medium text-[#525B6A]">kg</span>
              </dd>
            </div>
            <div class="py-4">
              <dt class="section-note font-semibold flex items-center gap-1.5">
                <Calendar class="w-4 h-4 text-[#525B6A]" /> 距离出栏
              </dt>
              <dd class="mt-1.5 font-mono text-[1.75rem] leading-none font-bold tracking-[-0.03em] text-[#0B0E14] tabular-nums">
                {{ stats?.predDuration ?? '--' }}<span class="font-sans ml-1 text-sm font-medium text-[#525B6A]">个月</span>
              </dd>
            </div>
            <div class="py-4">
              <dt class="section-note font-semibold flex items-center gap-1.5">
                <Zap class="w-4 h-4 text-[#525B6A]" /> 平均日增重
              </dt>
              <dd class="mt-1.5 font-mono text-[1.75rem] leading-none font-bold tracking-[-0.03em] text-[#0B0E14] tabular-nums">
                <template v-if="isGeneratingReport && !historicalPoints.length">
                  <span class="font-sans text-sm font-medium text-[#525B6A]">计算中…</span>
                </template>
                <template v-else>
                  {{ stats?.avgDailyGain ?? '--' }}<span class="font-sans ml-1 text-sm font-medium text-[#525B6A]">kg/天</span>
                </template>
              </dd>
            </div>
          </dl>
        </div>
      </div>

      <!-- 主体双栏：ECharts 图表舱 + AI 诊断报告舱 -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 min-h-[480px]">
        <div class="lg:col-span-7 apple-glass p-5 sm:p-6 flex flex-col">
          <div class="flex flex-wrap items-center justify-between gap-3 mb-3">
            <div class="segmented" role="group" aria-label="切换图表">
              <button
                v-for="tab in TABS"
                :key="tab.key"
                type="button"
                :aria-pressed="activeTab === tab.key"
                @click="switchTab(tab.key)"
              >
                <component :is="tab.icon" class="w-3.5 h-3.5" />
                <span>{{ tab.label }}</span>
              </button>
            </div>
          </div>

          <div class="relative flex-1 min-h-[360px]">
            <div
              v-if="(isGeneratingReport || isChartPending) && !curvePoints.length && !historicalPoints.length && !curveError"
              class="absolute inset-0 z-10 rounded-2xl bg-white/90 flex flex-col items-center justify-center"
            >
              <Loader2 class="w-8 h-8 animate-spin text-[#2563EB] mb-2" />
              <p class="text-xs font-semibold text-[#525B6A]">AI 正在拟合生长推演轨道…</p>
            </div>

            <div
              v-else-if="activeTab === 'growth' && curveError && !isGeneratingReport && contentQueue.length === 0"
              class="absolute inset-0 z-10 flex flex-col items-center justify-center px-6 text-center"
            >
              <AlertCircle class="w-9 h-9 text-[#DC2626] mb-2" />
              <p class="text-xs font-bold text-[#DC2626]">{{ curveError }}</p>
            </div>

            <div
              v-else-if="activeTab === 'gain' && historicalPoints.length < 2 && !isGeneratingReport"
              class="absolute inset-0 z-10 flex flex-col items-center justify-center px-6 text-center"
            >
              <History class="w-9 h-9 text-[#525B6A] mb-2" />
              <p class="text-xs font-semibold text-[#525B6A]">需要至少 2 个月历史记录才能计算日增重</p>
            </div>

            <div ref="growthChartRef" class="w-full h-full min-h-[350px]" :class="{ hidden: activeTab !== 'growth' }"></div>
            <div ref="gainChartRef" class="w-full h-full min-h-[350px]" :class="{ hidden: activeTab !== 'gain' }"></div>
          </div>
        </div>

        <div class="lg:col-span-5 apple-glass p-5 sm:p-6 flex flex-col max-h-[560px] lg:max-h-none overflow-hidden">
          <div class="flex items-center justify-between gap-3 pb-3.5 border-b border-black/[0.06] shrink-0">
            <h2 class="section-title flex items-center gap-2">
              <Sparkles class="w-4 h-4 text-[#2563EB]" />
              AI 生长建议
            </h2>

            <div v-if="displayTraceLogs.length > 0" class="segmented" role="group" aria-label="切换报告视图">
              <button
                type="button"
                :aria-pressed="rightPanelView === 'report'"
                @click="rightPanelView = 'report'"
              >
                报告
              </button>
              <button
                type="button"
                :aria-pressed="rightPanelView === 'trace'"
                @click="rightPanelView = 'trace'"
              >
                推理过程 {{ displayTraceLogs.length }}
              </button>
            </div>
          </div>

          <div class="flex-1 overflow-y-auto custom-scrollbar pt-4 pr-1">
            <div
              v-if="(rightPanelView === 'trace' && displayTraceLogs.length > 0) || (!reportHtml && displayTraceLogs.length > 0)"
              class="trace-container space-y-2.5"
            >
              <div
                v-for="log in displayTraceLogs"
                :key="log.id"
                class="rounded-2xl bg-[#F8F9FB] border border-black/[0.05] p-3.5 space-y-1"
              >
                <div class="flex items-center justify-between text-xs">
                  <span class="font-bold text-[#0B0E14] flex items-center gap-1.5">
                    <BrainCircuit class="w-3.5 h-3.5 text-[#2563EB]" />
                    {{ log.agent || log.title || 'AI 推理' }}
                  </span>
                  <span class="font-mono tabular-nums text-[#525B6A]">{{ log.timestamp }}</span>
                </div>
                <p class="text-xs text-[#525B6A] leading-relaxed whitespace-pre-wrap">{{ log.content }}</p>
              </div>
            </div>

            <div v-else-if="reportHtml" v-html="reportHtml"></div>

            <div v-else-if="isGeneratingReport" class="h-full min-h-[240px] flex flex-col items-center justify-center">
              <Loader2 class="w-7 h-7 animate-spin text-[#2563EB] mb-2" />
              <p class="text-xs font-semibold text-[#525B6A]">{{ streamStatus || 'AI 正在生成分析…' }}</p>
            </div>

            <div v-else class="h-full min-h-[240px] flex flex-col items-center justify-center text-[#525B6A]">
              <FileText class="w-9 h-9 mb-2 opacity-50" />
              <p class="text-xs font-semibold">暂无分析报告</p>
            </div>

            <div
              v-if="reportError && reportHtml"
              class="mt-4 rounded-2xl bg-[#DC2626]/10 p-3 text-xs font-semibold text-[#DC2626] flex items-center gap-2"
            >
              <Activity class="w-4 h-4 shrink-0" />
              <span>{{ reportError }}</span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>
