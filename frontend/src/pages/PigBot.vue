<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, nextTick } from 'vue';
import { useRoute } from 'vue-router';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import {
  AlertTriangle,
  ArrowUp,
  Bot,
  BrainCircuit,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  ImagePlus,
  Layers,
  Loader2,
  Mic,
  MicOff,
  RotateCcw,
  Sparkles,
  Terminal,
  Volume2,
  Wrench,
  X,
} from 'lucide-vue-next';
import { apiService, type Alert } from '../api';
import {
  ALERT_RECEIVED_EVENT,
  buildPigBotAlertCacheKey,
  consumePendingPigBotAlerts,
  markPigBotAlertAsConsumed,
} from '../services/alertVoice';
import AnatomyPig3D, { type PigPartId } from '../components/AnatomyPig3D.vue';
import { cn } from '../utils';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  image?: string;
  audio?: boolean;
  timestamp: string;
  isTyping?: boolean;
}

interface TraceLog {
  id: string;
  type: 'thought' | 'action' | 'observation' | 'final_answer' | 'error' | 'connected';
  agent?: string | null;
  status?: string | null;
  content: string;
  timestamp: string;
  title?: string;
  isFolded: boolean;
  raw?: any;
}

const QUICK_PROMPTS: { text: string; part: PigPartId }[] = [
  { text: 'PIG-001 耳温持续 40.5°C 高热该如何处置？', part: 'head' },
  { text: '排查二号舍生猪呼吸急促与氨气应激方案', part: 'thorax' },
  { text: '生猪后肢行走步态跛行的兽医鉴别诊断', part: 'limbs' },
  { text: '两头乌育肥期采食下降与料肉比优化建议', part: 'abdomen' },
];

const route = useRoute();
const messages = ref<ChatMessage[]>([]);
const inputMessage = ref('');
const isSending = ref(false);
const avatarFailed = ref(false);

const sideMode = ref<'anatomy' | 'trace'>('anatomy');
const modelExploded = ref(true);
const modelPart = ref<PigPartId>('head');
const modelAlertParts = ref<PigPartId[]>([]);

const traceLogs = ref<TraceLog[]>([]);
let traceCleanup: (() => void) | null = null;

const chatContainer = ref<HTMLElement | null>(null);
const traceScrollContainer = ref<HTMLElement | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);

const pendingImage = ref<string | null>(null);
const isRecording = ref(false);
const pendingAudioBlob = ref<Blob | null>(null);
const audioPreviewUrl = ref<string | null>(null);

let mediaRecorder: MediaRecorder | null = null;
let audioChunks: Blob[] = [];
const handledAlertKeys = new Set<string>();

function inferPartFromText(text: string): PigPartId | null {
  if (/高热|发热|体温|耳/.test(text)) return 'head';
  if (/呼吸|咳嗽|氨气|喘|胸/.test(text)) return 'thorax';
  if (/跛|腿|蹄|步态|伤/.test(text)) return 'limbs';
  if (/采食|进食|饮水|料肉比|腹|消化/.test(text)) return 'abdomen';
  if (/攻击|咬尾|臀|火腿/.test(text)) return 'caudal';
  if (/背膘|体重|出栏|生长/.test(text)) return 'dorsal';
  return null;
}

const removePendingImage = () => {
  pendingImage.value = null;
};

const removePendingAudio = () => {
  pendingAudioBlob.value = null;
  if (audioPreviewUrl.value) {
    URL.revokeObjectURL(audioPreviewUrl.value);
    audioPreviewUrl.value = null;
  }
};

const formatClockTime = () =>
  new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });

const getRiskLabel = (risk: Alert['risk']) => {
  switch (risk) {
    case 'Critical':
      return '紧急';
    case 'High':
      return '高';
    case 'Medium':
      return '中';
    case 'Low':
      return '低';
    default:
      return risk;
  }
};

const buildAlertChatContent = (alert: Alert) => {
  const announcement =
    alert.message?.trim() ||
    `猪只 **${alert.pigId}** 在 **${alert.area}** 区域出现 **${alert.type}**，风险等级 **${getRiskLabel(alert.risk)}**。`;

  return [
    '🚨 **现场实时病灶预警已同步：**',
    '',
    announcement,
    '',
    `- 报警编号：\`#${String(alert.id).padStart(4, '0')}\``,
    `- 触发时间：${alert.timestamp}`,
    '',
    '右侧 3D 解剖模特已同步标红对应部位，您可以直接向我询问处置预案。',
  ].join('\n');
};

const appendAlertMessage = (alert: Alert, cacheKey = buildPigBotAlertCacheKey(alert)) => {
  if (handledAlertKeys.has(cacheKey)) {
    return false;
  }

  handledAlertKeys.add(cacheKey);
  const detected = inferPartFromText(`${alert.type} ${alert.message || ''}`) || 'head';
  modelPart.value = detected;
  modelAlertParts.value = [detected];

  messages.value.push({
    id: `alert_${cacheKey}`,
    role: 'assistant',
    content: buildAlertChatContent(alert),
    timestamp: formatClockTime(),
  });
  return true;
};

const handleRealtimeAlert = (event: Event) => {
  const incoming = (event as CustomEvent<Alert>).detail;
  if (!incoming) return;

  const alertKey = buildPigBotAlertCacheKey(incoming);
  if (appendAlertMessage(incoming, alertKey)) {
    markPigBotAlertAsConsumed(alertKey);
    void scrollToBottom();
  }
};

const initWelcomeMessage = () => {
  messages.value = [
    {
      id: Date.now().toString(),
      role: 'assistant',
      content:
        '您好！我是两头乌数字牧场的空间智能专家 **PigBOT**。\n您可以**点击右侧 3D 两头乌任意解剖部位提问**，或直接发送文字、体态照片与语音消息进行多模态会诊。',
      timestamp: formatClockTime(),
    },
  ];
};

const resetConversation = () => {
  if (isSending.value) return;
  traceLogs.value = [];
  modelAlertParts.value = [];
  initWelcomeMessage();
};

onMounted(() => {
  initWelcomeMessage();
  window.addEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);

  const qPigId = typeof route.query.pigId === 'string' ? route.query.pigId : '';
  const qOrgan = typeof route.query.organ === 'string' ? route.query.organ : '';
  const qIssue = typeof route.query.issue === 'string' ? route.query.issue : '';
  if (qPigId || qOrgan) {
    inputMessage.value = `请针对个体 ${qPigId || '当前病猪'} 的「${qOrgan || '目标脏器'}」异常（${qIssue || '临床预警'}）给出兽医鉴别诊断与精确给药/环控处方建议。`;
  }

  let appendedCachedAlert = false;
  consumePendingPigBotAlerts().forEach(({ alert, cacheKey }) => {
    appendedCachedAlert = appendAlertMessage(alert, cacheKey) || appendedCachedAlert;
  });

  if (appendedCachedAlert) {
    void scrollToBottom();
  }
});

onBeforeUnmount(() => {
  window.removeEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
  if (traceCleanup) {
    traceCleanup();
    traceCleanup = null;
  }
  removePendingAudio();
});

const renderMarkdown = (content: string) => {
  if (!content) return '';
  return DOMPurify.sanitize(marked.parse(content, { breaks: true, gfm: true }) as string);
};

const scrollToBottom = async () => {
  await nextTick();
  if (chatContainer.value) {
    chatContainer.value.scrollTop = chatContainer.value.scrollHeight;
  }
};

const applyQuickPrompt = (item: { text: string; part: PigPartId }) => {
  if (isSending.value) return;
  modelPart.value = item.part;
  modelAlertParts.value = [item.part];
  inputMessage.value = item.text;
  void handleSend();
};

const handle3DPartAsk = (partId: PigPartId) => {
  modelPart.value = partId;
  const partMapText: Record<PigPartId, string> = {
    head: '请帮我检查生猪颅脑与耳温监测区的常见高热病因及处置建议',
    thorax: '请分析生猪胸腔心肺呼吸急促与舍内氨气的关联防治方案',
    dorsal: '请评估金华两头乌背膘厚度与出栏增重曲线的饲喂优化策略',
    abdomen: '请排查生猪腹腔消化代谢与采食频率下降的可能原因',
    limbs: '请给出针对生猪四肢蹄部跛行与关节损伤的现场护理指南',
    caudal: '请分析生猪尾臀应激、咬尾与异常攻击行为的干预措施',
  };
  inputMessage.value = partMapText[partId];
};

const handleKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    void handleSend();
  }
};

const canSend = computed(() => {
  return Boolean((inputMessage.value.trim() || pendingImage.value || pendingAudioBlob.value) && !isSending.value);
});

const handleSend = async () => {
  const text = inputMessage.value.trim();
  const imageToUpload = pendingImage.value;
  const audioToUpload = pendingAudioBlob.value;

  if (!text && !imageToUpload && !audioToUpload) return;
  if (isSending.value) return;

  const inferred = inferPartFromText(text);
  if (inferred) {
    modelPart.value = inferred;
    modelAlertParts.value = [inferred];
  }

  const newUserMsgId = Date.now().toString();
  const timeStr = formatClockTime();

  messages.value.push({
    id: newUserMsgId,
    role: 'user',
    content: text || (audioToUpload ? '[多模态语音问诊]' : '[生猪体态照片查验]'),
    image: imageToUpload || undefined,
    audio: !!audioToUpload,
    timestamp: timeStr,
  });

  inputMessage.value = '';
  pendingImage.value = null;
  removePendingAudio();
  isSending.value = true;
  await scrollToBottom();

  const typingMsgId = 'typing_' + Date.now();
  messages.value.push({
    id: typingMsgId,
    role: 'assistant',
    content: '',
    timestamp: timeStr,
    isTyping: true,
  });
  await scrollToBottom();

  const traceId = `tr_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
  traceLogs.value = [];
  sideMode.value = 'trace';

  if (traceCleanup) traceCleanup();
  const currentCleanup = await apiService.streamAgentTrace(traceId, (rawEvent: any) => {
    const logId = `log_${Date.now()}_${Math.random()}`;
    const timestamp = new Date().toLocaleTimeString('zh-CN', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });

    let content = '';
    let title = '';

    if (rawEvent.type === 'action') {
      content = `调用工具: ${rawEvent.data?.tool}\n参数: ${rawEvent.data?.input}`;
      title = rawEvent.data?.thought || '调用专业工具';
    } else if (rawEvent.type === 'observation') {
      content =
        typeof rawEvent.data?.output === 'string'
          ? rawEvent.data.output
          : JSON.stringify(rawEvent.data?.output);
      title = '观测返回结果';
    } else if (rawEvent.type === 'final_answer') {
      content = rawEvent.data?.answer || '';
      title = '得出专家结论';

      const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
      if (assistantMsg) {
        assistantMsg.isTyping = false;
        assistantMsg.content = content;
      }
    } else if (rawEvent.type === 'final_answer_chunk') {
      const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
      if (assistantMsg) {
        assistantMsg.isTyping = false;
        assistantMsg.content += rawEvent.data?.text || '';
        void scrollToBottom();
      }
      return;
    } else if (rawEvent.type === 'connected') {
      content = '已建立多智能体协调通道，正在识别问诊意图…';
      title = '链路就绪';
    } else if (rawEvent.type === 'error') {
      content = rawEvent.data?.message || '推理异常';
      title = '推理异常';
    } else if (rawEvent.type === 'thought') {
      content = rawEvent.data?.content || '';
      title = '深度思考';
    } else if (rawEvent.type === 'heartbeat') {
      return;
    }

    if (content || rawEvent.type === 'action') {
      if (rawEvent.agent) {
        traceLogs.value.forEach((log) => {
          if (log.agent && log.agent.toUpperCase() === String(rawEvent.agent).toUpperCase()) {
            log.status = null;
          }
        });
      }

      traceLogs.value.push({
        id: logId,
        type: rawEvent.type,
        agent: rawEvent.agent,
        status: rawEvent.status,
        content,
        raw: rawEvent.data || {},
        title,
        isFolded: true,
        timestamp,
      });

      nextTick(() => {
        if (traceScrollContainer.value) {
          traceScrollContainer.value.scrollTop = traceScrollContainer.value.scrollHeight;
        }
      });
    }
  });
  traceCleanup = currentCleanup;

  try {
    const apiMessages = messages.value
      .filter((m) => !m.isTyping)
      .map((m) => ({
        role: m.role,
        content: m.content,
      }));

    const recentMessages = apiMessages.slice(-10);
    const urlsToSends = imageToUpload ? [imageToUpload] : [];

    const response = await apiService.chatWithPigBot(recentMessages, urlsToSends, audioToUpload, {
      trace_id: traceId,
    });

    const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
    if (assistantMsg) {
      assistantMsg.isTyping = false;
      if (!assistantMsg.content) {
        assistantMsg.content = response.reply || response.content || '分析完毕。';
      }
      if (response.image) {
        assistantMsg.image = `data:image/png;base64,${response.image}`;
      }
    }
  } catch (error: any) {
    console.error('Chat Error:', error);
    messages.value = messages.value.filter((m) => m.id !== typingMsgId);
    messages.value.push({
      id: Date.now().toString(),
      role: 'assistant',
      content: `通讯波动，暂时无法连接智能体中枢（${error.message}），请稍后重试。`,
      timestamp: formatClockTime(),
    });
  } finally {
    isSending.value = false;
    setTimeout(() => {
      if (currentCleanup) {
        currentCleanup();
        if (traceCleanup === currentCleanup) {
          traceCleanup = null;
        }
      }
    }, 2000);
    await scrollToBottom();
  }
};

const triggerFileUpload = () => {
  fileInput.value?.click();
};

const handleFileChange = (e: Event) => {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = (event) => {
    pendingImage.value = event.target?.result as string;
  };
  reader.readAsDataURL(file);

  if (fileInput.value) fileInput.value.value = '';
};

const handleMicClick = () => {
  if (isRecording.value) {
    stopRecording();
  } else {
    void startRecording();
  }
};

const startRecording = async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    mediaRecorder = new MediaRecorder(stream);
    audioChunks = [];

    mediaRecorder.ondataavailable = (event) => {
      audioChunks.push(event.data);
    };

    mediaRecorder.onstop = () => {
      const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
      pendingAudioBlob.value = audioBlob;
      audioPreviewUrl.value = URL.createObjectURL(audioBlob);
      stream.getTracks().forEach((track) => track.stop());
    };

    mediaRecorder.start();
    isRecording.value = true;
  } catch (err) {
    console.error('麦克风权限开启失败:', err);
    alert('需开启麦克风权限才能使用语音功能');
  }
};

const stopRecording = () => {
  if (mediaRecorder && isRecording.value) {
    mediaRecorder.stop();
    isRecording.value = false;
  }
};
</script>

<template>
  <div class="h-[calc(100dvh-7.5rem)] min-h-[560px] grid grid-cols-1 lg:grid-cols-12 gap-6">
    <!-- 左翼 7 列：Apple Intelligence 虹彩多模态问诊舱 -->
    <section class="lg:col-span-7 xl:col-span-8 apple-glass !rounded-[34px] flex flex-col overflow-hidden min-h-[480px]">
      <!-- 顶栏 -->
      <header class="px-6 py-4 border-b border-black/[0.06] flex items-center justify-between gap-3 shrink-0">
        <div class="flex items-center gap-3.5 min-w-0">
          <div class="relative shrink-0">
            <img
              v-if="!avatarFailed"
              src="/pigbot-avatar.jpeg"
              alt="PigBOT"
              class="w-11 h-11 rounded-2xl object-cover shadow-md border border-white"
              @error="avatarFailed = true"
            />
            <div
              v-else
              class="w-11 h-11 rounded-2xl bg-[#1D1D1F] text-white flex items-center justify-center shadow-md"
            >
              <Bot class="w-5 h-5" />
            </div>
            <span class="absolute -bottom-0.5 -right-0.5 w-3.5 h-3.5 rounded-full bg-[#34C759] ring-2 ring-white"></span>
          </div>

          <div class="min-w-0">
            <div class="flex items-center gap-2">
              <h1 class="text-base font-bold text-[#1D1D1F] truncate">PigBOT · 空间兽医智能体</h1>
              <span class="hidden sm:inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-gradient-to-r from-emerald-500/15 via-sky-500/15 to-indigo-500/15 text-[10px] font-bold text-[#1D1D1F]">
                <Sparkles class="w-3 h-3 text-emerald-600" />
                Multimodal Intelligence
              </span>
            </div>
            <p class="text-xs text-[#6E6E73] truncate">
              支持图片视觉辨识、语音流录入、耳标数据检索与 3D 病灶部位点选会诊
            </p>
          </div>
        </div>

        <button
          type="button"
          :disabled="isSending"
          class="apple-pill !py-1.5 !px-3.5 cursor-pointer disabled:opacity-40 shrink-0"
          @click="resetConversation"
        >
          <RotateCcw class="w-3.5 h-3.5" />
          <span class="hidden sm:inline">新会话</span>
        </button>
      </header>

      <!-- iMessage 级立体气泡对话流 -->
      <div
        ref="chatContainer"
        class="flex-1 overflow-y-auto px-5 sm:px-7 py-6 space-y-5 scroll-smooth custom-scrollbar"
      >
        <div
          v-for="msg in messages"
          :key="msg.id"
          class="flex flex-col"
          :class="msg.role === 'user' ? 'items-end' : 'items-start'"
        >
          <span class="text-[10px] font-semibold text-[#86868B] mb-1 px-2 tabular-nums">
            {{ msg.role === 'assistant' ? 'PigBOT' : '你' }} · {{ msg.timestamp }}
          </span>

          <div
            :class="
              cn(
                'max-w-[85%] sm:max-w-[76%] px-4.5 py-3 text-sm leading-relaxed transition-all',
                msg.role === 'user'
                  ? 'bg-gradient-to-b from-[#007AFF] to-[#0062CC] text-white rounded-[24px] rounded-br-[6px] shadow-lg shadow-blue-500/20'
                  : 'bg-white/92 text-[#1D1D1F] rounded-[24px] rounded-bl-[6px] shadow-md border border-white',
              )
            "
          >
            <template v-if="!msg.isTyping">
              <div
                v-if="msg.audio"
                class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-bold mb-2"
                :class="msg.role === 'user' ? 'bg-white/20 text-white' : 'bg-emerald-500/12 text-emerald-700'"
              >
                <Volume2 class="w-3.5 h-3.5" />
                <span>语音流附件</span>
              </div>

              <div
                class="chat-markdown prose prose-sm max-w-none break-words"
                :class="msg.role === 'user' ? 'prose-invert text-white' : 'prose-slate'"
                v-html="renderMarkdown(msg.content)"
              ></div>

              <div
                v-if="msg.image"
                class="mt-2.5 rounded-2xl overflow-hidden border border-black/10 max-w-xs"
              >
                <img :src="msg.image" class="w-full h-auto object-cover" alt="问诊上传图像" />
              </div>
            </template>

            <div v-else class="flex items-center gap-1.5 py-1.5 px-1">
              <span class="w-2 h-2 rounded-full bg-emerald-500 animate-bounce"></span>
              <span class="w-2 h-2 rounded-full bg-[#007AFF] animate-bounce [animation-delay:150ms]"></span>
              <span class="w-2 h-2 rounded-full bg-indigo-500 animate-bounce [animation-delay:300ms]"></span>
            </div>
          </div>
        </div>

        <!-- 快捷胶囊建议 -->
        <div v-if="messages.length <= 1 && !isSending" class="pt-3">
          <p class="text-xs font-bold text-[#6E6E73] mb-2.5 px-1">一键发起典型病灶会诊：</p>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <button
              v-for="item in QUICK_PROMPTS"
              :key="item.text"
              type="button"
              class="text-left p-3.5 rounded-2xl bg-white/75 hover:bg-white border border-white shadow-sm text-xs font-semibold text-[#1D1D1F] transition-all hover:scale-[1.01]"
              @click="applyQuickPrompt(item)"
            >
              {{ item.text }}
            </button>
          </div>
        </div>
      </div>

      <!-- Apple Intelligence 虹彩流光胶囊输入舱 -->
      <footer class="p-4 sm:p-5 pt-2 shrink-0 space-y-2.5">
        <input
          ref="fileInput"
          type="file"
          class="hidden"
          accept="image/*"
          @change="handleFileChange"
        />

        <!-- 附件预览胶囊 -->
        <div v-if="pendingImage || audioPreviewUrl" class="flex flex-wrap items-center gap-3 px-1">
          <div v-if="pendingImage" class="relative w-16 h-16 rounded-2xl overflow-hidden shadow-md border-2 border-white">
            <img :src="pendingImage" class="w-full h-full object-cover" alt="预览" />
            <button
              type="button"
              aria-label="移除图片"
              class="absolute top-1 right-1 w-5 h-5 rounded-full bg-black/70 text-white flex items-center justify-center"
              @click="removePendingImage"
            >
              <X class="w-3 h-3" />
            </button>
          </div>

          <div
            v-if="audioPreviewUrl"
            class="apple-pill !py-1.5 !pl-3 !pr-2"
          >
            <Mic class="w-3.5 h-3.5 text-[#FF3B30]" />
            <audio :src="audioPreviewUrl" controls class="h-7 w-36" />
            <button
              type="button"
              aria-label="移除语音"
              class="w-6 h-6 rounded-full hover:bg-black/10 flex items-center justify-center"
              @click="removePendingAudio"
            >
              <X class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <div class="rounded-[26px] bg-white/90 shadow-lg px-3 py-2 flex items-end gap-2 apple-intelligence-ring">
          <button
            type="button"
            aria-label="上传照片"
            title="上传体态照片"
            class="w-9 h-9 rounded-full hover:bg-black/[0.06] flex items-center justify-center text-[#515154] hover:text-[#1D1D1F] transition-colors shrink-0 mb-0.5"
            @click="triggerFileUpload"
          >
            <ImagePlus class="w-4.5 h-4.5" />
          </button>

          <button
            type="button"
            :aria-label="isRecording ? '停止录音' : '语音输入'"
            :class="
              cn(
                'w-9 h-9 rounded-full flex items-center justify-center transition-all shrink-0 mb-0.5',
                isRecording
                  ? 'bg-[#FF3B30] text-white animate-pulse shadow-md shadow-red-500/30'
                  : 'hover:bg-black/[0.06] text-[#515154] hover:text-[#1D1D1F]',
              )
            "
            @click="handleMicClick"
          >
            <MicOff v-if="isRecording" class="w-4 h-4" />
            <Mic v-else class="w-4 h-4" />
          </button>

          <textarea
            v-model="inputMessage"
            rows="1"
            :placeholder="
              isRecording
                ? '正在倾听语音，再次点击麦克风完成录制…'
                : '向 PigBOT 描述症状、耳标号，或点击右侧 3D 部位提问…'
            "
            class="flex-1 bg-transparent border-none outline-none resize-none py-2 px-1 text-sm text-[#1D1D1F] placeholder:text-[#86868B] max-h-28"
            @keydown="handleKeydown"
          ></textarea>

          <button
            type="button"
            aria-label="发送"
            :disabled="!canSend"
            class="w-9 h-9 rounded-full bg-[#1D1D1F] hover:bg-black text-white flex items-center justify-center shadow-md transition-all disabled:opacity-30 shrink-0 mb-0.5"
            @click="handleSend"
          >
            <Loader2 v-if="isSending" class="w-4 h-4 animate-spin" />
            <ArrowUp v-else class="w-4 h-4" />
          </button>
        </div>
      </footer>
    </section>

    <!-- 右翼 5 列：3D 两头乌交互问诊模特 / ReAct 深度工作流双模态舱 -->
    <aside class="lg:col-span-5 xl:col-span-4 apple-glass !rounded-[34px] p-5 flex flex-col justify-between overflow-hidden">
      <!-- 顶部胶囊切换器 -->
      <div class="flex items-center justify-between gap-2 pb-3 border-b border-black/[0.06] shrink-0">
        <div class="inline-flex bg-black/[0.05] p-1 rounded-full">
          <button
            type="button"
            :class="
              cn(
                'px-3.5 py-1.5 rounded-full text-xs font-bold transition-all',
                sideMode === 'anatomy' ? 'bg-white text-[#1D1D1F] shadow-sm' : 'text-[#6E6E73]',
              )
            "
            @click="sideMode = 'anatomy'"
          >
            3D 点选问诊模特
          </button>
          <button
            type="button"
            :class="
              cn(
                'px-3.5 py-1.5 rounded-full text-xs font-bold transition-all',
                sideMode === 'trace' ? 'bg-white text-[#1D1D1F] shadow-sm' : 'text-[#6E6E73]',
              )
            "
            @click="sideMode = 'trace'"
          >
            ReAct 推理链 ({{ traceLogs.length }})
          </button>
        </div>

        <button
          v-if="sideMode === 'anatomy'"
          type="button"
          class="apple-pill !py-1 !px-3 text-[11px] cursor-pointer"
          @click="modelExploded = !modelExploded"
        >
          <Layers class="w-3 h-3" />
          <span>{{ modelExploded ? '复原' : '拆解' }}</span>
        </button>
      </div>

      <!-- 模式 A：点击 3D 两头乌任意部位自动填入针对性兽医问题！ -->
      <div v-if="sideMode === 'anatomy'" class="flex-1 flex flex-col justify-between pt-3 min-h-[320px]">
        <div class="flex-1 rounded-3xl bg-white/45 border border-white overflow-hidden">
          <AnatomyPig3D
            compact
            :exploded="modelExploded"
            :selected-part="modelPart"
            :alert-parts="modelAlertParts"
            @select-part="handle3DPartAsk"
          />
        </div>

        <p class="text-[11px] text-[#6E6E73] text-center pt-3">
          直接点击 3D 两头乌身上的任意解剖部位，即可自动生成该部位专项问诊指令
        </p>
      </div>

      <!-- 模式 B：多智能体 ReAct 实时推理轨迹流 -->
      <div
        v-else
        ref="traceScrollContainer"
        class="flex-1 overflow-y-auto pt-4 space-y-3 pr-1 custom-scrollbar"
      >
        <div
          v-if="traceLogs.length === 0"
          class="h-full min-h-[240px] flex flex-col items-center justify-center text-center px-6"
        >
          <Terminal class="w-8 h-8 text-[#86868B] mb-2 opacity-50" />
          <p class="text-xs font-bold text-[#1D1D1F]">多智能体推理轨迹待命</p>
          <p class="text-[11px] text-[#6E6E73] mt-1">发送消息后在此实时展示意图路由与工具观测过程</p>
        </div>

        <div
          v-for="log in traceLogs"
          :key="log.id"
          class="rounded-2xl bg-white/80 border border-white p-3.5 shadow-sm space-y-2"
        >
          <div class="flex items-center justify-between text-[11px]">
            <div class="flex items-center gap-1.5">
              <Wrench v-if="log.type === 'action'" class="w-3.5 h-3.5 text-[#007AFF]" />
              <Eye v-else-if="log.type === 'observation'" class="w-3.5 h-3.5 text-[#FF9F0A]" />
              <CheckCircle2 v-else-if="log.type === 'final_answer'" class="w-3.5 h-3.5 text-[#34C759]" />
              <AlertTriangle v-else-if="log.type === 'error'" class="w-3.5 h-3.5 text-[#FF3B30]" />
              <BrainCircuit v-else class="w-3.5 h-3.5 text-emerald-600" />
              <span class="font-bold text-[#1D1D1F]">{{ log.agent || log.title }}</span>
            </div>
            <span class="font-mono text-[#86868B] tabular-nums">{{ log.timestamp }}</span>
          </div>

          <div
            v-if="log.type === 'thought' || log.raw?.thought"
            class="text-xs text-[#515154] leading-relaxed"
            v-html="renderMarkdown(log.type === 'thought' ? log.content : log.raw?.thought || '')"
          ></div>

          <div v-if="log.type === 'action'" class="space-y-1.5">
            <div class="flex items-center justify-between bg-black/[0.04] px-3 py-1.5 rounded-xl">
              <span class="text-xs font-mono font-bold text-[#1D1D1F] truncate">{{ log.raw?.tool }}</span>
              <button
                type="button"
                class="text-[11px] font-bold text-[#007AFF] inline-flex items-center gap-0.5"
                @click="log.isFolded = !log.isFolded"
              >
                <span>{{ log.isFolded ? '参数' : '收起' }}</span>
                <ChevronDown v-if="log.isFolded" class="w-3 h-3" />
                <ChevronUp v-else class="w-3 h-3" />
              </button>
            </div>
            <pre
              v-if="!log.isFolded"
              class="rounded-xl bg-[#1D1D1F] text-emerald-300 p-2.5 text-[11px] font-mono overflow-x-auto whitespace-pre-wrap"
            ><code>{{ log.raw?.input }}</code></pre>
          </div>

          <div v-if="log.type === 'observation'" class="rounded-xl bg-amber-500/10 p-2.5">
            <div class="flex items-center justify-between text-[11px] mb-1">
              <span class="font-bold text-amber-800">观测结果</span>
              <button type="button" class="font-bold text-amber-700" @click="log.isFolded = !log.isFolded">
                {{ log.isFolded ? '展开' : '收起' }}
              </button>
            </div>
            <p v-if="!log.isFolded" class="text-xs text-[#1D1D1F] font-mono whitespace-pre-wrap">{{ log.content }}</p>
          </div>

          <p
            v-if="log.type === 'final_answer' || log.type === 'connected' || log.type === 'error'"
            :class="log.type === 'error' ? 'text-[#FF3B30] font-semibold' : 'text-[#515154]'"
            class="text-xs leading-relaxed"
          >
            {{ log.content }}
          </p>
        </div>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.chat-markdown :deep(p) {
  margin-top: 0.25rem;
  margin-bottom: 0.25rem;
}
.chat-markdown :deep(p:first-child) {
  margin-top: 0;
}
.chat-markdown :deep(p:last-child) {
  margin-bottom: 0;
}
</style>
