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
import {
  computeStreamDelay,
  ensureMinDelay,
  isTestRuntime,
  randomBetween,
} from '../services/demoPacing';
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
  // 剥离标题与正文中的装饰性彩色 Emoji，保持定稿纯净学术排版质感
  const cleaned = activeMarkdown.value.replace(
    /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]\uFE0F?\s*/gu,
    '',
  );
  return DOMPurify.sanitize(marked.parse(cleaned, { gfm: true, breaks: true }) as string);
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
  const startedAt = Date.now();
  try {
    const res = await apiService.getBriefingHistory(15);
    await ensureMinDelay(startedAt, 480, 720);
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
    await ensureMinDelay(startedAt, 420, 650);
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
        delay = randomBetween(820, 1320);
      }
    } else if (contentQueue.value.length > 0) {
      let step = 1;
      if (contentQueue.value.length > 1) {
        const first = contentQueue.value[0];
        if (!/[\n。！？；：，、]/.test(first)) {
          step = 2;
        }
      }
      const chunkStep = contentQueue.value.splice(0, step).join('');
      if (chunkStep) {
        bufferedContent.value += chunkStep;
        if (streamingDraft.value) {
          streamingDraft.value.content = bufferedContent.value;
        }
      }
      delay = computeStreamDelay(chunkStep, { baseMin: 28, baseMax: 54, stallChance: 0.08 });
    } else {
      delay = 100;
    }

    displayTimeout = setTimeout(processNext, delay);
  };

  const initialDelay = isSkipping.value || isTestRuntime() ? 0 : randomBetween(850, 1250);
  if (initialDelay > 0) {
    displayTimeout = setTimeout(processNext, initialDelay);
  } else {
    processNext();
  }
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
  const now = new Date();
  const todayStr = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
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
    <!-- 页面标题区 -->
    <header class="page-header">
      <div>
        <h1 class="page-title">每日健康简报</h1>
        <p class="page-subtitle">AI 汇总全场体温、采食、饮水与舍内环境，给出当天的处置建议。</p>
      </div>

      <div class="flex flex-wrap items-center gap-2.5">
        <p
          v-if="isStreaming || streamStatus"
          class="inline-flex items-center gap-2 section-note"
          role="status"
        >
          <span v-if="isStreaming" class="w-2 h-2 rounded-full bg-[#2563EB] animate-pulse"></span>
          <span>{{ streamStatus }}</span>
        </p>

        <p
          v-if="streamError"
          class="inline-flex items-center gap-1.5 text-sm font-semibold text-[#DC2626]"
          role="alert"
        >
          <AlertCircle class="w-4 h-4" />
          <span>{{ streamError }}</span>
        </p>

        <button
          v-if="isStreaming && !isSkipping"
          type="button"
          class="apple-pill"
          @click="skipAnimation"
        >
          <FastForward class="w-4 h-4" />
          <span>立即显示全文</span>
        </button>

        <button
          v-magnetic="5"
          type="button"
          :disabled="triggering"
          class="apple-btn-primary disabled:opacity-55"
          @click="triggerNew"
        >
          <Loader2 v-if="triggering" class="w-4 h-4 animate-spin" />
          <Sparkles v-else class="w-4 h-4 text-[#7DD3FC]" />
          <span>{{ triggering ? '正在生成…' : '生成今日简报' }}</span>
        </button>
      </div>
    </header>

    <!-- 主体三栏：时间胶片归档 + 杂志阅读画卷 + 黑曜石思维链 -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:h-[calc(100dvh-14.5rem)] min-h-[540px]">
      <!-- 左侧时间轴胶囊栈 -->
      <aside class="lg:col-span-3 apple-glass p-4 flex flex-col overflow-hidden">
        <div class="px-2 pt-1 pb-3 flex items-center justify-between shrink-0">
          <h2 class="section-note font-semibold flex items-center gap-1.5">
            <History class="w-4 h-4" /> 往期简报
          </h2>
          <span class="section-note tabular-nums">{{ history.length }} 期</span>
        </div>

        <div class="flex-1 overflow-y-auto space-y-2 pr-1 custom-scrollbar">
          <div v-if="loading" class="py-16 flex justify-center">
            <Loader2 class="w-6 h-6 animate-spin text-[#2563EB]" />
          </div>

          <button
            v-for="item in history"
            :key="item.id"
            type="button"
            :aria-pressed="selectedBriefing?.id === item.id"
            :class="cn(
                'w-full text-left p-3.5 rounded-2xl transition duration-200 ease-apple-spring',
                selectedBriefing?.id === item.id
                  ? 'bg-[#0B0E14] text-white shadow-md'
                  : 'bg-[#F8F9FB] hover:bg-white border border-black/[0.05] text-[#0B0E14]',
              )
            "
            @click="handleSelect(item)"
          >
            <div class="flex items-center justify-between mb-1">
              <span class="font-mono text-sm font-bold tabular-nums">{{ item.briefingDate }}</span>
              <FileText class="w-3.5 h-3.5 opacity-60" />
            </div>
            <p
              class="text-xs line-clamp-2 leading-relaxed"
              :class="selectedBriefing?.id === item.id ? 'text-white/75' : 'text-[#525B6A]'"
            >
              {{ item.summary || '全场综合诊断简报' }}
            </p>
          </button>
        </div>
      </aside>

      <!-- 阅读器与深黑推理舱 -->
      <div class="lg:col-span-9 flex flex-col xl:flex-row gap-6 min-h-0 overflow-hidden">
        <section class="flex-1 apple-glass !rounded-[26px] flex flex-col min-h-[420px] overflow-hidden">
          <div class="px-6 py-4 border-b border-black/[0.06] flex items-center justify-between shrink-0">
            <div class="flex items-center gap-2.5 min-w-0">
              <span
                v-if="isViewingStreamingDraft"
                class="w-2 h-2 rounded-full bg-[#2563EB] pulse-indicator shrink-0"
              ></span>
              <h2 class="section-title tabular-nums truncate">
                {{ selectedBriefing?.briefingDate ? `${selectedBriefing.briefingDate} 简报` : '简报正文' }}
              </h2>
            </div>

            <div class="flex items-center gap-2 shrink-0">
              <button
                v-if="activeMarkdown"
                type="button"
                class="apple-pill !py-1.5 !px-3"
                @click="copyReport"
              >
                <Check v-if="copied" class="w-4 h-4 text-[#2563EB]" />
                <Copy v-else class="w-4 h-4" />
                <span class="hidden sm:inline">{{ copied ? '已复制' : '复制' }}</span>
              </button>

              <button
                v-if="activeMarkdown"
                type="button"
                class="apple-pill !py-1.5 !px-3"
                @click="downloadReport"
              >
                <Download class="w-4 h-4" />
                <span class="hidden sm:inline">导出</span>
              </button>

              <button
                type="button"
                class="apple-pill !py-1.5 !px-3"
                :aria-pressed="showTraceDrawer"
                @click="showTraceDrawer = !showTraceDrawer"
              >
                <PanelRightClose v-if="showTraceDrawer" class="w-4 h-4" />
                <PanelRightOpen v-else class="w-4 h-4" />
                <span class="hidden sm:inline">推理过程</span>
              </button>
            </div>
          </div>

          <div class="flex-1 overflow-y-auto p-7 sm:p-10 custom-scrollbar">
            <div v-if="isViewingStreamingDraft || selectedBriefing?.content" class="max-w-3xl mx-auto">
              <article class="editorial-markdown prose prose-slate prose-sm max-w-none" v-html="sanitizedHtml"></article>
              <span
                v-if="isViewingStreamingDraft && !isSkipping"
                class="inline-block w-1.5 h-4 bg-[#2563EB] animate-pulse ml-1 align-middle rounded-sm"
              ></span>
            </div>

            <div v-else class="h-full min-h-[300px] flex flex-col items-center justify-center text-center px-6">
              <div class="w-16 h-16 rounded-3xl bg-[#F8F9FB] border border-black/[0.06] flex items-center justify-center text-[#0B0E14] mb-4">
                <FileText class="w-7 h-7" />
              </div>
              <h3 class="section-title">还没有选择简报</h3>
              <p class="section-note mt-2 max-w-sm">
                从左侧打开往期简报，或让 AI 现在生成今天的简报。
              </p>
              <div class="mt-6 flex flex-wrap items-center justify-center gap-3">
                <button
                  v-if="history.length > 0"
                  type="button"
                  class="apple-pill !py-2.5 !px-5"
                  @click="handleSelect(history[0])"
                >
                  打开最新一期（{{ history[0].briefingDate }}）
                </button>
              </div>
            </div>
          </div>
        </section>

        <!-- 右侧纯深黑实时思维链 -->
        <aside
          v-if="showTraceDrawer || isStreaming || displayTraceLogs.length > 0"
          v-show="showTraceDrawer || isStreaming"
          class="w-full xl:w-72 apple-glass-dark !bg-[#050608] p-4 flex flex-col overflow-hidden shrink-0 max-h-72 xl:max-h-none"
        >
          <div class="pb-3 border-b border-white/10 flex items-center gap-2 shrink-0">
            <BrainCircuit :class="['w-4 h-4', isStreaming ? 'text-[#7DD3FC] animate-pulse' : 'text-white/60']" />
            <h2 class="text-sm font-bold text-white">推理过程</h2>
          </div>

          <div ref="traceContainerRef" id="trace-container" class="flex-1 overflow-y-auto pt-3 space-y-3 custom-scrollbar-dark">
            <div v-if="displayTraceLogs.length === 0 && !isStreaming" class="py-12 text-center text-sm text-white/55">
              生成简报时，AI 的每一步分析会显示在这里
            </div>

            <div
              v-for="log in displayTraceLogs"
              :key="log.id"
              class="rounded-2xl bg-white/[0.05] border border-white/[0.08] p-3 space-y-1"
            >
              <div class="flex items-center justify-between text-xs">
                <span class="font-mono tabular-nums text-white/55">{{ log.timestamp }}</span>
                <span class="text-[#7DD3FC] font-semibold">
                  {{ log.status === 'info' ? '分析' : '完成' }}
                </span>
              </div>
              <p class="text-sm text-white/90 leading-relaxed">{{ log.message }}</p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  </div>
</template>

<style scoped>
.editorial-markdown :deep(h1) {
  @apply text-2xl font-extrabold text-[#0B0E14] tracking-tight pb-4 mb-6 border-b border-black/[0.08];
}
.editorial-markdown :deep(h2) {
  @apply text-base font-bold text-[#0B0E14] mt-7 mb-3 pl-3.5 pr-4 py-2 rounded-r-xl bg-[#F8F9FB] border-y border-r border-black/[0.05] border-l-2 border-l-[#2563EB];
}
.editorial-markdown :deep(strong) {
  @apply text-[#0B0E14] font-bold;
}
.editorial-markdown :deep(blockquote) {
  @apply bg-[#F8F9FB] border-l-2 border-[#2563EB] py-3 px-5 not-italic text-[#525B6A] text-xs rounded-r-xl my-4;
}
</style>
