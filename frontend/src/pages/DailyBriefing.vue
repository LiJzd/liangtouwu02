<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import {
  AlertCircle,
  BrainCircuit,
  Check,
  Copy,
  Download,
  FastForward,
  FileText,
  History,
  Loader2,
  PanelRightClose,
  PanelRightOpen,
  Sparkles,
} from 'lucide-vue-next';
import { apiService, type BriefingStreamEvent } from '../api';
import { cn } from '../utils';

interface TraceLog {
  id: string;
  message: string;
  timestamp: string;
  status: 'info' | 'success' | 'warning' | 'error';
}

const history = ref<any[]>([]);
const selectedBriefing = ref<any>(null);
const streamingDraft = ref<any>(null);
const loading = ref(false);
const triggering = ref(false);

const streamStatus = ref('');
const bufferedContent = ref('');
const contentQueue = ref<string[]>([]);
const traceQueue = ref<any[]>([]);
const displayTraceLogs = ref<TraceLog[]>([]);
const streamError = ref('');
const isStreaming = ref(false);
const isGenerating = ref(false);
const isSkipping = ref(false);
const showTraceDrawer = ref(false);
const copied = ref(false);
const traceContainerRef = ref<HTMLElement | null>(null);

let displayTimeout: ReturnType<typeof setTimeout> | null = null;
let copiedTimer: ReturnType<typeof setTimeout> | null = null;

const isViewingStreamingDraft = computed(() => {
  return Boolean(
    isStreaming.value &&
      streamingDraft.value &&
      selectedBriefing.value?.id === streamingDraft.value.id,
  );
});

const activeMarkdown = computed(() => {
  return isViewingStreamingDraft.value ? bufferedContent.value : selectedBriefing.value?.content || '';
});

const sanitizedHtml = computed(() => {
  if (!activeMarkdown.value) return '';
  return DOMPurify.sanitize(marked.parse(activeMarkdown.value, { gfm: true, breaks: true }) as string);
});

const scrollTraceToBottom = () => {
  void nextTick(() => {
    if (traceContainerRef.value) {
      traceContainerRef.value.scrollTop = traceContainerRef.value.scrollHeight;
    }
  });
};

const loadHistory = async () => {
  loading.value = true;
  try {
    const res = await apiService.getBriefingHistory(15);
    const fetched = Array.isArray(res) ? res : [];
    if (streamingDraft.value && streamingDraft.value.content) {
      const rest = fetched.filter((x) => x.briefingDate !== streamingDraft.value.briefingDate);
      history.value = [streamingDraft.value, ...rest];
    } else {
      history.value = fetched;
    }
    if (!selectedBriefing.value && history.value.length > 0 && !isStreaming.value) {
      selectedBriefing.value = history.value[0];
    }
  } catch (e) {
    console.error('加载简报历史失败', e);
  } finally {
    loading.value = false;
  }
};

const handleSelect = (item: any) => {
  selectedBriefing.value = item;
  if (!isStreaming.value) {
    bufferedContent.value = '';
    streamStatus.value = '';
    streamError.value = '';
  }
};

const startDisplayEngine = () => {
  if (displayTimeout) return;

  const processNext = () => {
    if (!isGenerating.value && contentQueue.value.length === 0 && traceQueue.value.length === 0) {
      streamStatus.value = '分析报告已生成完成';
      if (streamingDraft.value) {
        streamingDraft.value.content = bufferedContent.value;
      }
      displayTimeout = null;
      isStreaming.value = false;
      return;
    }

    let delay = 20;

    if (isSkipping.value) {
      if (traceQueue.value.length > 0) {
        displayTraceLogs.value.push(
          ...traceQueue.value.map((t) => ({
            id: Math.random().toString(36).slice(2, 11),
            message: t.message,
            timestamp: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
            status: (t.level === 'DEBUG' ? 'info' : 'success') as 'info' | 'success',
          })),
        );
        traceQueue.value = [];
        scrollTraceToBottom();
      }
      if (contentQueue.value.length > 0) {
        bufferedContent.value += contentQueue.value.join('');
        if (streamingDraft.value) {
          streamingDraft.value.content = bufferedContent.value;
        }
        contentQueue.value = [];
      }
      delay = 0;
    } else if (traceQueue.value.length > 0) {
      const trace = traceQueue.value.shift();
      if (trace) {
        showTraceDrawer.value = true;
        displayTraceLogs.value.push({
          id: Math.random().toString(36).slice(2, 11),
          message: trace.message,
          timestamp: new Date().toLocaleTimeString('zh-CN', { hour12: false }),
          status: trace.level === 'DEBUG' ? 'info' : 'success',
        });
        scrollTraceToBottom();
        delay = 320;
      }
    } else if (contentQueue.value.length > 0) {
      const chunkStep = contentQueue.value.splice(0, 2).join('');
      if (chunkStep) {
        bufferedContent.value += chunkStep;
        if (streamingDraft.value) {
          streamingDraft.value.content = bufferedContent.value;
        }
      }
      delay = 14;
    } else {
      delay = 80;
    }

    displayTimeout = setTimeout(processNext, delay);
  };

  processNext();
};

const skipAnimation = () => {
  isSkipping.value = true;
  streamStatus.value = '快速渲染中…';
  if (displayTimeout) {
    clearTimeout(displayTimeout);
    displayTimeout = null;
  }
  startDisplayEngine();
};

const triggerNew = async () => {
  if (triggering.value) return;

  const traceId = `briefing_${Date.now()}`;
  const todayStr = new Date().toISOString().split('T')[0];
  triggering.value = true;
  isStreaming.value = true;
  isGenerating.value = true;
  isSkipping.value = false;
  bufferedContent.value = '';
  contentQueue.value = [];
  traceQueue.value = [];
  displayTraceLogs.value = [];
  showTraceDrawer.value = true;
  streamStatus.value = '唤醒驻场诊断推理引擎…';
  streamError.value = '';

  const draft = {
    id: `today_${todayStr}`,
    briefingDate: todayStr,
    summary: `${todayStr} 实时智能诊断研报：核心监测群 100 头多维评估与微环境协同建议。`,
    content: '',
  };
  streamingDraft.value = draft;
  history.value = [draft, ...history.value.filter((h) => h.briefingDate !== todayStr)];
  selectedBriefing.value = draft;

  startDisplayEngine();

  try {
    await apiService.streamBriefing((event: BriefingStreamEvent) => {
      if (event.event === 'status') {
        streamStatus.value = event.data?.message || '';
      } else if ((event as any).event === 'trace') {
        traceQueue.value.push((event as any).data);
      } else if (event.event === 'chunk') {
        const text = event.data?.text || '';
        if (isSkipping.value) {
          bufferedContent.value += text;
          draft.content = bufferedContent.value;
        } else {
          contentQueue.value.push(...text.split(''));
        }
      } else if (event.event === 'done') {
        isGenerating.value = false;
        if (isSkipping.value) {
          draft.content = bufferedContent.value;
        }
      } else if (event.event === 'error') {
        streamError.value = event.data?.detail || event.data?.message || '生成异常';
        isGenerating.value = false;
        isStreaming.value = false;
        draft.content = bufferedContent.value;
      }
    }, traceId);
  } catch (e: any) {
    console.error('流式简报异常:', e);
    streamError.value = e.message || '连接 AI 服务失败';
    isGenerating.value = false;
    isStreaming.value = false;
  } finally {
    triggering.value = false;
  }

  // 后台异步触发持久化入库，绝不阻塞主界面交互按钮
  void apiService
    .triggerBriefing()
    .then((persisted) => {
      if (persisted?.id && streamingDraft.value?.briefingDate === persisted.briefingDate) {
        streamingDraft.value.id = persisted.id;
      }
    })
    .catch(() => {});
};

const copyReport = async () => {
  if (!activeMarkdown.value) return;
  let ok = false;
  try {
    await navigator.clipboard.writeText(activeMarkdown.value);
    ok = true;
  } catch {
    try {
      const ta = document.createElement('textarea');
      ta.value = activeMarkdown.value;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      ok = document.execCommand('copy');
      document.body.removeChild(ta);
    } catch {
      ok = false;
    }
  }
  if (ok) {
    copied.value = true;
    if (copiedTimer) clearTimeout(copiedTimer);
    copiedTimer = setTimeout(() => {
      copied.value = false;
    }, 2000);
  }
};

const downloadReport = () => {
  if (!activeMarkdown.value) return;
  const blob = new Blob([activeMarkdown.value], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `两头乌每日简报_${selectedBriefing.value?.briefingDate || 'latest'}.md`;
  link.click();
  URL.revokeObjectURL(url);
};

onMounted(() => {
  void loadHistory();
});

onUnmounted(() => {
  if (displayTimeout) clearTimeout(displayTimeout);
  if (copiedTimer) clearTimeout(copiedTimer);
});
</script>

<template>
  <div class="space-y-6 pb-6">
    <!-- Apple Editorial 杂志特辑刊头 -->
    <header class="flex flex-col md:flex-row md:items-end justify-between gap-4">
      <div>
        <span class="awwwards-label text-emerald-700 block mb-1">
          EDITORIAL INTELLIGENCE BRIEFING
        </span>
        <h1 class="awwwards-display text-3xl sm:text-4xl text-[#1D1D1F]">
          牧场每日诊断特辑
        </h1>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <div
          v-if="isStreaming || streamStatus"
          class="apple-pill"
        >
          <span v-if="isStreaming" class="w-2 h-2 rounded-full bg-[#34C759] animate-pulse"></span>
          <span>{{ streamStatus }}</span>
        </div>

        <div
          v-if="streamError"
          class="apple-pill !text-[#FF3B30]"
        >
          <AlertCircle class="w-3.5 h-3.5" />
          <span>{{ streamError }}</span>
        </div>

        <button
          v-if="isStreaming && !isSkipping"
          type="button"
          class="apple-pill !bg-[#FF9F0A] !text-white cursor-pointer"
          @click="skipAnimation"
        >
          <FastForward class="w-3.5 h-3.5" />
          <span>加速加载</span>
        </button>

        <button
          v-magnetic="6"
          type="button"
          :disabled="triggering"
          class="apple-btn-primary apple-intelligence-ring disabled:opacity-55"
          @click="triggerNew"
        >
          <Loader2 v-if="triggering" class="w-4 h-4 animate-spin" />
          <Sparkles v-else class="w-4 h-4 text-emerald-400" />
          <span>{{ triggering ? 'AI 正在执行扫描…' : '启动今日智能诊断' }}</span>
        </button>
      </div>
    </header>

    <!-- 主体三栏：时间胶片归档 + 杂志阅读画卷 + 黑曜石思维链 -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:h-[calc(100dvh-14.5rem)] min-h-[540px]">
      <!-- 左侧时间轴胶囊栈 -->
      <aside class="lg:col-span-3 apple-glass p-4 flex flex-col overflow-hidden">
        <div class="px-2 pt-1 pb-3 flex items-center justify-between shrink-0">
          <span class="text-xs font-bold text-[#6E6E73] flex items-center gap-1.5">
            <History class="w-3.5 h-3.5" /> 历史特辑归档
          </span>
          <span class="text-[11px] font-mono text-[#86868B] tabular-nums">{{ history.length }} 期</span>
        </div>

        <div class="flex-1 overflow-y-auto space-y-2 pr-1 custom-scrollbar">
          <div v-if="loading" class="py-16 flex justify-center">
            <Loader2 class="w-6 h-6 animate-spin text-emerald-600" />
          </div>

          <button
            v-for="item in history"
            :key="item.id"
            type="button"
            :class="
              cn(
                'w-full text-left p-3.5 rounded-2xl transition-all duration-300 ease-apple-spring',
                selectedBriefing?.id === item.id
                  ? 'bg-[#1D1D1F] text-white shadow-lg scale-[1.01]'
                  : 'bg-white/65 hover:bg-white text-[#1D1D1F]',
              )
            "
            @click="handleSelect(item)"
          >
            <div class="flex items-center justify-between mb-1">
              <span class="text-sm font-bold tabular-nums">{{ item.briefingDate }}</span>
              <FileText class="w-3.5 h-3.5 opacity-60" />
            </div>
            <p
              class="text-[11px] line-clamp-2 leading-relaxed"
              :class="selectedBriefing?.id === item.id ? 'text-white/75' : 'text-[#6E6E73]'"
            >
              {{ item.summary || '全场综合诊断简报' }}
            </p>
          </button>
        </div>
      </aside>

      <!-- 阅读器与黑曜石推理舱 -->
      <div class="lg:col-span-9 flex flex-col xl:flex-row gap-6 min-h-0 overflow-hidden">
        <section class="flex-1 apple-glass !rounded-[34px] flex flex-col min-h-[420px] overflow-hidden">
          <div class="px-6 py-4 border-b border-black/[0.06] flex items-center justify-between shrink-0">
            <div class="flex items-center gap-2.5">
              <span
                :class="[
                  'w-2.5 h-2.5 rounded-full',
                  isStreaming ? 'bg-[#34C759] pulse-indicator' : 'bg-[#86868B]',
                ]"
              ></span>
              <h2 class="text-sm font-bold text-[#1D1D1F] tabular-nums">
                {{ selectedBriefing?.briefingDate ? `${selectedBriefing.briefingDate} · 驻场研报` : '特辑正文阅读舱' }}
              </h2>
            </div>

            <div class="flex items-center gap-2">
              <button
                v-if="activeMarkdown"
                type="button"
                class="apple-pill !py-1 !px-3 cursor-pointer"
                @click="copyReport"
              >
                <Check v-if="copied" class="w-3.5 h-3.5 text-[#34C759]" />
                <Copy v-else class="w-3.5 h-3.5" />
                <span>{{ copied ? '已复制' : '复制' }}</span>
              </button>

              <button
                v-if="activeMarkdown"
                type="button"
                class="apple-pill !py-1 !px-3 cursor-pointer"
                @click="downloadReport"
              >
                <Download class="w-3.5 h-3.5" />
                <span>导出</span>
              </button>

              <button
                type="button"
                class="apple-pill !py-1 !px-3 cursor-pointer"
                @click="showTraceDrawer = !showTraceDrawer"
              >
                <PanelRightClose v-if="showTraceDrawer" class="w-3.5 h-3.5" />
                <PanelRightOpen v-else class="w-3.5 h-3.5" />
                <span>推理链</span>
              </button>
            </div>
          </div>

          <div class="flex-1 overflow-y-auto p-7 sm:p-10 custom-scrollbar">
            <div v-if="isViewingStreamingDraft || selectedBriefing?.content" class="max-w-3xl mx-auto">
              <article class="editorial-markdown prose prose-slate prose-sm max-w-none" v-html="sanitizedHtml"></article>
              <span
                v-if="isViewingStreamingDraft && !isSkipping"
                class="inline-block w-2 h-5 bg-emerald-500 animate-pulse ml-1 align-middle rounded-full"
              ></span>
            </div>

            <div v-else class="h-full min-h-[300px] flex flex-col items-center justify-center text-center px-6">
              <div class="w-16 h-16 rounded-3xl bg-white/80 shadow-sm flex items-center justify-center text-[#1D1D1F] mb-4">
                <FileText class="w-7 h-7" />
              </div>
              <h3 class="text-xl font-bold text-[#1D1D1F]">开启今日牧场数据叙事</h3>
              <p class="text-xs text-[#6E6E73] mt-2 max-w-sm leading-relaxed">
                从左侧胶片归档调阅历史研报，或立即唤醒驻场 AI 引擎实时撰写今日健康与环控诊断特辑。
              </p>
              <div class="mt-6 flex flex-wrap items-center justify-center gap-3">
                <button
                  v-if="history.length > 0"
                  type="button"
                  class="apple-pill cursor-pointer !py-2.5 !px-5"
                  @click="handleSelect(history[0])"
                >
                  查阅最新一期 ({{ history[0].briefingDate }})
                </button>
                <button
                  type="button"
                  :disabled="triggering"
                  class="apple-btn-emerald !py-2.5 !px-5 !text-xs"
                  @click="triggerNew"
                >
                  生成今日特辑
                </button>
              </div>
            </div>
          </div>
        </section>

        <!-- 右侧黑曜石液态玻璃实时思维链 -->
        <aside
          v-if="showTraceDrawer || isStreaming || displayTraceLogs.length > 0"
          v-show="showTraceDrawer || isStreaming"
          class="w-full xl:w-72 apple-glass-dark p-4 flex flex-col overflow-hidden shrink-0 max-h-72 xl:max-h-none"
        >
          <div class="pb-3 border-b border-white/10 flex items-center justify-between shrink-0">
            <span class="text-xs font-bold text-white flex items-center gap-2">
              <BrainCircuit :class="['w-4 h-4', isStreaming ? 'text-[#34C759] animate-pulse' : 'text-white/60']" />
              Live Reasoning
            </span>
            <span class="text-[10px] font-mono text-white/45">TRACE</span>
          </div>

          <div ref="traceContainerRef" id="trace-container" class="flex-1 overflow-y-auto pt-3 space-y-3 custom-scrollbar-dark">
            <div v-if="displayTraceLogs.length === 0 && !isStreaming" class="py-12 text-center text-xs text-white/45">
              启动诊断后在此实时播报思维链
            </div>

            <div
              v-for="log in displayTraceLogs"
              :key="log.id"
              class="rounded-2xl bg-white/[0.06] border border-white/10 p-3 space-y-1"
            >
              <div class="flex items-center justify-between text-[10px]">
                <span class="font-mono text-white/50 tabular-nums">{{ log.timestamp }}</span>
                <span class="px-2 py-0.5 rounded-full bg-[#34C759]/20 text-[#34C759] font-mono uppercase">
                  {{ log.status }}
                </span>
              </div>
              <p class="text-xs text-white/90 font-mono leading-relaxed">{{ log.message }}</p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.editorial-markdown :deep(h1) {
  @apply text-2xl font-extrabold text-[#1D1D1F] tracking-tight pb-4 mb-6 border-b border-black/[0.08];
}
.editorial-markdown :deep(h2) {
  @apply text-base font-bold text-[#1D1D1F] mt-7 mb-3 px-4 py-2 rounded-2xl bg-white/75 shadow-sm;
}
.editorial-markdown :deep(strong) {
  @apply text-emerald-800 font-bold;
}
.editorial-markdown :deep(blockquote) {
  @apply bg-emerald-500/10 border-l-4 border-emerald-500 py-3 px-5 not-italic text-[#1D1D1F] text-xs rounded-r-2xl my-4;
}
</style>
