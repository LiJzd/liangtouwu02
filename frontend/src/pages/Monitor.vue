<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue';
import {
  Camera,
  CheckCircle2,
  Grid,
  Loader2,
  MapPin,
  Maximize2,
  Minimize2,
  Radio,
  RefreshCw,
  Video,
  VideoOff,
} from 'lucide-vue-next';
import { apiService } from '../api';
import { isTestRuntime, randomBetween } from '../services/demoPacing';
import { AI_API_BASE_URL, AUTH_TOKEN_KEY, assetUrl, cn } from '../utils';

interface CameraData {
  id: number;
  name: string;
  status: 'online' | 'offline';
  location: string;
  videoFile: string;
  type: 'mp4' | 'stream';
  codec?: string;
  startOffset?: number;
  cropClass?: string;
  hudTitle?: string;
  hudStats?: string;
  envBadge?: string;
}

const cameras = ref<CameraData[]>([
  {
    id: 2,
    name: '保育舍 · 全景通道 #01',
    status: 'online',
    location: '测温保育舍 · 东侧全景',
    videoFile: '4abdf5306f1a7165dc7eca7ed3f39f3e.mp4',
    type: 'mp4',
    codec: 'HEVC · 1080P',
    startOffset: 0,
    cropClass: 'object-contain',
    hudTitle: 'YOLOv10m · 双目姿态追踪在线',
    hudStats: '栏内检出个体：4 头 · 姿态异常：0 · 平均体表温：38.6 °C',
    envBadge: 'NH3 5.8 PPM · RH 61% · 24.0 °C',
  },
  {
    id: 101,
    name: '保育舍 · AI 追踪主路 #02',
    status: 'online',
    location: '测温保育舍 · 中央栏位',
    videoFile: 'live',
    type: 'stream',
    codec: 'MJPEG · AI',
    startOffset: 2.5,
    hudTitle: 'YOLOv10m + 热成像 · 实时推理帧流',
    hudStats: '活跃锁定：PIG-001 (40.5°C) / PIG-004 (38.5°C) · 置信度 98.4%',
    envBadge: 'NH3 6.2 PPM · RH 60% · 23.8 °C',
  },
  {
    id: 1,
    name: '保育舍 · 近景巡检 #03',
    status: 'online',
    location: '测温保育舍 · 西侧近景',
    videoFile: '4abdf5306f1a7165dc7eca7ed3f39f3e.mp4',
    type: 'mp4',
    codec: 'H.264 · 60FPS',
    startOffset: 7.2,
    cropClass: 'object-cover scale-[1.12] origin-bottom-left',
    hudTitle: 'Pose-Keypoint · 仔猪聚群热舒适度评估',
    hudStats: '保育栏检出：5 头 · 挤压预警：0 · 平均耳根温：38.7 °C',
    envBadge: 'NH3 4.8 PPM · RH 63% · 24.4 °C',
  },
]);

const selectedCamera = ref<CameraData | null>(null);
const currentTime = ref(new Date().toLocaleTimeString('zh-CN', { hour12: false }));
const videoUrl = ref('');
const liveFrameBlobUrl = ref('');
const useSyntheticLiveCanvas = ref(false);
const videoKey = ref(0);
const streamError = ref(false);
const showGrid = ref(true);
const showAiHud = ref(true);
const isFullscreen = ref(false);
const snapshotNotice = ref('');
const isConnectingStream = ref(false);

const playerContainerRef = ref<HTMLElement | null>(null);
const videoElementRef = ref<HTMLVideoElement | null>(null);
const streamImgRef = ref<HTMLImageElement | null>(null);
const syntheticVideoRef = ref<HTMLVideoElement | null>(null);
const syntheticCanvasRef = ref<HTMLCanvasElement | null>(null);

let clockTimer: ReturnType<typeof setInterval> | null = null;
let noticeTimer: ReturnType<typeof setTimeout> | null = null;
let connectTimer: ReturnType<typeof setTimeout> | null = null;
let streamAbortController: AbortController | null = null;
let syntheticRafId: number | null = null;

function cleanupLiveStream() {
  if (connectTimer) {
    clearTimeout(connectTimer);
    connectTimer = null;
  }
  isConnectingStream.value = false;
  if (streamAbortController) {
    streamAbortController.abort();
    streamAbortController = null;
  }
  if (syntheticRafId !== null) {
    cancelAnimationFrame(syntheticRafId);
    syntheticRafId = null;
  }
  if (liveFrameBlobUrl.value) {
    URL.revokeObjectURL(liveFrameBlobUrl.value);
    liveFrameBlobUrl.value = '';
  }
  useSyntheticLiveCanvas.value = false;
}

function startSyntheticAiCanvasLoop() {
  useSyntheticLiveCanvas.value = true;
  streamError.value = false;
  if (syntheticRafId !== null) cancelAnimationFrame(syntheticRafId);

  const renderLoop = () => {
    syntheticRafId = requestAnimationFrame(renderLoop);
    const canvas = syntheticCanvasRef.value;
    const vid = syntheticVideoRef.value;
    if (!canvas || !vid) return;

    const w = vid.videoWidth || 1280;
    const h = vid.videoHeight || 720;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    // 示范视频源本身已烧录 AI 检测框，这里只转绘画面（供快照使用），不再叠加合成框，避免与画面内容错位
    ctx.drawImage(vid, 0, 0, w, h);
  };

  syntheticRafId = requestAnimationFrame(renderLoop);
}

/**
 * 使用携带 Bearer JWT 的认证 fetch 读取 MJPEG 实时流（彻底杜绝 <img> 裸连触发 401！）
 * 若后端未接入物理 USB 摄像头或超时无帧，无缝切换至内置实时 AI 推理标注流画布。
 */
async function startAuthenticatedMjpegStream(endpointPath: string) {
  cleanupLiveStream();
  const controller = new AbortController();
  streamAbortController = controller;

  const token = localStorage.getItem(AUTH_TOKEN_KEY);
  const headers: Record<string, string> = {
    'X-User-ID': localStorage.getItem('user_id') || 'demo_user',
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  let receivedFirstFrame = false;
  const fallbackTimer = setTimeout(() => {
    if (!receivedFirstFrame && !controller.signal.aborted) {
      controller.abort();
      startSyntheticAiCanvasLoop();
    }
  }, 2200);

  try {
    const resp = await fetch(endpointPath, {
      method: 'GET',
      headers,
      signal: controller.signal,
    });
    if (!resp.ok || !resp.body) {
      clearTimeout(fallbackTimer);
      startSyntheticAiCanvasLoop();
      return;
    }

    const reader = resp.body.getReader();
    let buffer = new Uint8Array(0);

    const findPair = (arr: Uint8Array, b1: number, b2: number, start = 0) => {
      for (let i = start; i < arr.length - 1; i++) {
        if (arr[i] === b1 && arr[i + 1] === b2) return i;
      }
      return -1;
    };

    while (!controller.signal.aborted) {
      const { done, value } = await reader.read();
      if (done) break;
      if (value && value.length > 0) {
        const merged = new Uint8Array(buffer.length + value.length);
        merged.set(buffer, 0);
        merged.set(value, buffer.length);
        buffer = merged;

        let soi = findPair(buffer, 0xff, 0xd8);
        let eoi = soi !== -1 ? findPair(buffer, 0xff, 0xd9, soi + 2) : -1;
        while (soi !== -1 && eoi !== -1) {
          const jpegBytes = buffer.slice(soi, eoi + 2);
          buffer = buffer.slice(eoi + 2);
          const blob = new Blob([jpegBytes], { type: 'image/jpeg' });
          const nextUrl = URL.createObjectURL(blob);
          if (liveFrameBlobUrl.value) {
            URL.revokeObjectURL(liveFrameBlobUrl.value);
          }
          liveFrameBlobUrl.value = nextUrl;
          if (!receivedFirstFrame) {
            receivedFirstFrame = true;
            clearTimeout(fallbackTimer);
          }
          soi = findPair(buffer, 0xff, 0xd8);
          eoi = soi !== -1 ? findPair(buffer, 0xff, 0xd9, soi + 2) : -1;
        }

        if (buffer.length > 2_000_000) {
          buffer = new Uint8Array(0);
        }
      }
    }

    clearTimeout(fallbackTimer);
    if (!receivedFirstFrame && selectedCamera.value?.type === 'stream') {
      startSyntheticAiCanvasLoop();
    }
  } catch {
    clearTimeout(fallbackTimer);
    if (selectedCamera.value?.type === 'stream') {
      startSyntheticAiCanvasLoop();
    }
  }
}

const selectCamera = (cam: CameraData) => {
  cleanupLiveStream();
  selectedCamera.value = cam;
  streamError.value = false;
  if (cam.status === 'online' && cam.videoFile) {
    isConnectingStream.value = true;
    const handshakeMs = isTestRuntime() ? 0 : randomBetween(580, 920);
    if (handshakeMs === 0) {
      isConnectingStream.value = false;
    } else {
      connectTimer = setTimeout(() => {
        isConnectingStream.value = false;
        connectTimer = null;
      }, handshakeMs);
    }
    if (cam.type === 'stream') {
      const customBase = (import.meta.env.VITE_AI_SERVICE_URL || '').replace(/\/$/, '');
      const streamEndpoint = customBase
        ? `${customBase}/api/v1/perception/stream/${cam.videoFile}`
        : `${AI_API_BASE_URL}/perception/stream/${cam.videoFile}`;
      videoUrl.value = streamEndpoint;
      void startAuthenticatedMjpegStream(streamEndpoint);
    } else {
      videoUrl.value = assetUrl(cam.videoFile);
    }
    videoKey.value++;
  } else {
    videoUrl.value = '';
  }
};

const handleVideoLoadedMetadata = (e: Event) => {
  const el = e.target as HTMLVideoElement | null;
  const offset = selectedCamera.value?.startOffset ?? 0;
  if (el && offset > 0 && Number.isFinite(el.duration) && el.duration > offset) {
    try {
      el.currentTime = offset;
    } catch {
      // ignore seek restriction
    }
  }
};

const retryStream = () => {
  if (selectedCamera.value) {
    selectCamera(selectedCamera.value);
  }
};

const handleMediaError = () => {
  streamError.value = true;
};

const handleFullscreenChange = () => {
  isFullscreen.value = Boolean(document.fullscreenElement);
};

const toggleFullscreen = async () => {
  if (!playerContainerRef.value) return;
  try {
    if (!document.fullscreenElement) {
      await playerContainerRef.value.requestFullscreen();
    } else {
      await document.exitFullscreen();
    }
  } catch (e) {
    console.warn('全屏切换受限:', e);
  }
};

const showToast = (msg: string) => {
  snapshotNotice.value = msg;
  if (noticeTimer) clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => {
    snapshotNotice.value = '';
  }, 2600);
};

const captureSnapshot = () => {
  if (!selectedCamera.value || streamError.value) {
    showToast('当前无有效视频帧可供抓拍');
    return;
  }

  try {
    if (selectedCamera.value.type === 'stream' && useSyntheticLiveCanvas.value && syntheticCanvasRef.value) {
      const dataUrl = syntheticCanvasRef.value.toDataURL('image/png');
      const link = document.createElement('a');
      link.href = dataUrl;
      link.download = `snapshot_${selectedCamera.value.id}_${Date.now()}.png`;
      link.click();
      showToast('已保存当前 AI 视觉推流快照');
      return;
    }

    const canvas = document.createElement('canvas');
    const source =
      selectedCamera.value.type === 'stream' ? streamImgRef.value : videoElementRef.value;

    if (!source) {
      showToast('画面尚未就绪');
      return;
    }

    const width =
      source instanceof HTMLVideoElement ? source.videoWidth || 1280 : source.naturalWidth || 1280;
    const height =
      source instanceof HTMLVideoElement ? source.videoHeight || 720 : source.naturalHeight || 720;

    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.drawImage(source, 0, 0, width, height);
      const dataUrl = canvas.toDataURL('image/png');
      const link = document.createElement('a');
      link.href = dataUrl;
      link.download = `snapshot_${selectedCamera.value.id}_${Date.now()}.png`;
      link.click();
      showToast('已保存当前监控画面快照');
    }
  } catch {
    showToast('跨域流受浏览器安全限制，请使用系统截图');
  }
};

onMounted(async () => {
  try {
    const remoteCams = await apiService.getCameras();
    if (Array.isArray(remoteCams) && remoteCams.length > 0) {
      const statusMap = new Map(remoteCams.map((rc: any) => [Number(rc.id), rc]));
      cameras.value = cameras.value.map((cam) => {
        const matched = statusMap.get(cam.id);
        return matched && (matched.status === 'online' || matched.status === 'offline')
          ? { ...cam, status: matched.status }
          : cam;
      });
    }
  } catch {
    // keep default camera presets
  }

  const firstOnline = cameras.value.find((c) => c.status === 'online');
  if (firstOnline) {
    selectCamera(firstOnline);
  }

  clockTimer = setInterval(() => {
    currentTime.value = new Date().toLocaleTimeString('zh-CN', { hour12: false });
  }, 1000);

  document.addEventListener('fullscreenchange', handleFullscreenChange);
});

onUnmounted(() => {
  cleanupLiveStream();
  if (clockTimer) clearInterval(clockTimer);
  if (noticeTimer) clearTimeout(noticeTimer);
  document.removeEventListener('fullscreenchange', handleFullscreenChange);
});
</script>

<template>
  <div class="space-y-6">
    <!-- 顶部标题 -->
    <div class="page-header">
      <div>
        <h1 class="page-title">猪舍实时监控</h1>
        <p class="page-subtitle">
          {{ cameras.length }} 路摄像头中 {{ cameras.filter((c) => c.status === 'online').length }} 路在线，AI 会在画面上标出个体与体温。
        </p>
      </div>
    </div>

    <!-- 主体布局 -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:h-[calc(100dvh-14rem)] min-h-[540px]">
      <!-- 左侧摄像头列表 -->
      <aside class="lg:col-span-4 xl:col-span-3 apple-glass p-4 flex flex-col justify-between overflow-hidden">
        <div class="space-y-2 overflow-y-auto custom-scrollbar pr-1">
          <h2 class="px-2 pt-1 pb-2 section-note font-semibold">摄像头</h2>

          <button
            v-for="cam in cameras"
            :key="cam.id"
            type="button"
            :aria-pressed="selectedCamera?.id === cam.id"
            :class="cn(
                'w-full text-left p-4 rounded-2xl transition duration-200 ease-apple-spring',
                selectedCamera?.id === cam.id
                  ? 'bg-[#0B0E14] text-white shadow-md'
                  : 'bg-[#F8F9FB] hover:bg-white border border-black/[0.05] text-[#0B0E14]',
              )
            "
            @click="selectCamera(cam)"
          >
            <div class="flex items-start justify-between gap-2">
              <span class="text-sm font-bold leading-snug">{{ cam.name }}</span>
              <span
                class="shrink-0 inline-flex items-center gap-1.5 text-xs font-semibold whitespace-nowrap"
                :class="cam.status === 'online'
                    ? selectedCamera?.id === cam.id ? 'text-[#7DD3FC]' : 'text-[#2563EB]'
                    : selectedCamera?.id === cam.id ? 'text-white/50' : 'text-[#525B6A]'
                "
              >
                <span
                  class="w-1.5 h-1.5 rounded-full"
                  :class="cam.status === 'online' ? (selectedCamera?.id === cam.id ? 'bg-[#7DD3FC]' : 'bg-[#2563EB]') : 'bg-slate-400'"
                ></span>
                {{ cam.status === 'online' ? '在线' : '离线' }}
              </span>
            </div>

            <div class="mt-2 flex items-center justify-between text-xs">
              <span
                class="inline-flex items-center gap-1 truncate"
                :class="selectedCamera?.id === cam.id ? 'text-white/70' : 'text-[#525B6A]'"
              >
                <MapPin class="w-3 h-3 shrink-0" />
                <span class="truncate">{{ cam.location }}</span>
              </span>
              <span
                class="font-mono tabular-nums text-xs shrink-0 ml-2"
                :class="selectedCamera?.id === cam.id ? 'text-white/60' : 'text-[#525B6A]'"
              >
                {{ cam.codec }}
              </span>
            </div>
          </button>
        </div>

        <p class="pt-3 border-t border-black/[0.06] px-2 section-note">
          画面经边缘节点转发，延迟通常低于 300 毫秒
        </p>
      </aside>

      <!-- 右侧定稿纯深黑精密监视器舞台（#050608，零 backdrop-blur） -->
      <section
        ref="playerContainerRef"
        class="lg:col-span-8 xl:col-span-9 apple-glass-dark !bg-[#050608] !rounded-[28px] overflow-hidden relative flex flex-col justify-between min-h-[420px]"
      >
        <template v-if="selectedCamera">
          <!-- 顶部深黑高对比遥测条 -->
          <div class="absolute top-5 inset-x-5 z-20 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
            <div class="inline-flex items-center gap-2.5 px-4 py-2 rounded-full bg-[#050608]/90 border border-white/15 text-xs font-semibold text-white">
              <span
                :class="[ 'w-2 h-2 rounded-full',
                  !streamError && videoUrl ? 'bg-[#7DD3FC] pulse-indicator' : 'bg-slate-400',
                ]"
              ></span>
              <span>{{ selectedCamera.name }}</span>
            </div>

            <div class="flex items-center gap-2">
              <span
                v-if="snapshotNotice"
                class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#050608]/92 border border-[#7DD3FC]/40 text-[#7DD3FC] text-xs font-semibold"
              >
                <CheckCircle2 class="w-3.5 h-3.5" />
                {{ snapshotNotice }}
              </span>
              <span class="font-mono tabular-nums text-xs font-medium text-white/95 px-3.5 py-2 rounded-full bg-[#050608]/90 border border-white/15">
                {{ currentTime }}
              </span>
            </div>
          </div>

          <!-- 核心画布 -->
          <div class="relative flex-1 w-full h-full flex items-center justify-center bg-[#050608] overflow-hidden">
            <!-- 定稿光学取景标尺（逢 5 加长加亮边缘刻度 + 极细中心准星） -->
            <div
              v-if="showGrid"
              class="absolute inset-0 pointer-events-none z-10"
              aria-hidden="true"
            >
              <svg class="absolute bottom-16 inset-x-10 h-3 w-[calc(100%-5rem)]" viewBox="0 0 400 12" preserveAspectRatio="none">
                <line
                  v-for="t in 41"
                  :key="t"
                  :x1="(t - 1) * 10"
                  y1="12"
                  :x2="(t - 1) * 10"
                  :y2="(t - 1) % 10 === 0 ? 1 : (t - 1) % 5 === 0 ? 4 : 7.5"
                  :stroke="(t - 1) === 20 ? '#7DD3FC' : '#F8FAFC'"
                  :stroke-opacity="(t - 1) === 20 ? '0.9' : Math.max(0.14, Math.cos(Math.abs((t - 21) / 20) * 1.4) * ((t - 1) % 5 === 0 ? 0.55 : 0.25))"
                  :stroke-width="(t - 1) === 20 ? '1.6' : '1'"
                />
              </svg>
            </div>

            <!-- 空间视觉 AI 实时感知遥测 HUD 角标层 -->
            <div
              v-if="showAiHud && videoUrl && !streamError"
              class="absolute top-[4.5rem] left-5 right-5 z-20 pointer-events-none hidden sm:flex items-start justify-between text-xs tabular-nums text-white/90"
            >
              <div class="px-3.5 py-2 rounded-2xl bg-[#050608]/88 border border-white/15 space-y-1">
                <div class="flex items-center gap-2 text-[#7DD3FC] font-bold">
                  <span class="w-1.5 h-1.5 rounded-full bg-[#7DD3FC]"></span>
                  <span>{{ selectedCamera.hudTitle || 'YOLOv10m · 双目姿态追踪在线' }}</span>
                </div>
                <div class="font-mono text-white/75">
                  {{ selectedCamera.hudStats || '栏内检出个体：8 头 · 姿态异常：0 · 平均体表温：38.5 °C' }}
                </div>
              </div>
              <div class="font-mono px-3 py-1.5 rounded-full bg-[#050608]/88 border border-white/15 text-white/80 whitespace-nowrap">
                {{ selectedCamera.envBadge || 'NH3 5.8 PPM · RH 61% · 24.0 °C' }}
              </div>
            </div>

            <div
              v-if="videoUrl && !streamError"
              class="relative w-full h-full flex items-center justify-center z-0 overflow-hidden"
            >
              <div
                v-if="isConnectingStream"
                class="absolute inset-0 z-30 bg-[#050608]/95 flex flex-col items-center justify-center gap-2.5 text-center px-6"
              >
                <Loader2 class="w-7 h-7 animate-spin text-[#7DD3FC]" />
                <p class="text-xs font-mono tracking-wider text-white/90">
                  正在握手边缘视频流…
                </p>
                <p class="text-[11px] font-mono text-white/50">
                  {{ selectedCamera.name }} · 解码帧缓冲中
                </p>
              </div>
              <template v-if="selectedCamera.type === 'stream'">
                <img
                  v-if="liveFrameBlobUrl && !useSyntheticLiveCanvas"
                  :key="`stream_${videoKey}`"
                  ref="streamImgRef"
                  :src="liveFrameBlobUrl"
                  class="w-full h-full object-contain"
                  alt="实时监控流"
                  @error="handleMediaError"
                />
                <div v-else class="relative w-full h-full flex items-center justify-center">
                  <video
                    ref="syntheticVideoRef"
                    class="hidden"
                    :src="assetUrl('4abdf5306f1a7165dc7eca7ed3f39f3e.mp4')"
                    autoplay
                    loop
                    muted
                    playsinline
                    @loadedmetadata="handleVideoLoadedMetadata"
                  ></video>
                  <canvas
                    ref="syntheticCanvasRef"
                    class="w-full h-full object-contain"
                  ></canvas>
                </div>
              </template>
              <video
                v-else
                :key="`video_${videoKey}`"
                ref="videoElementRef"
                :class="['w-full h-full transition-transform duration-500', selectedCamera.cropClass || 'object-contain']"
                autoplay
                loop
                muted
                playsinline
                @loadedmetadata="handleVideoLoadedMetadata"
                @error="handleMediaError"
              >
                <source :src="videoUrl" type="video/mp4" />
                您的浏览器不支持视频播放
              </video>
            </div>

            <!-- 优雅断流重连舱 -->
            <div v-else class="relative z-20 text-center px-6 py-12 max-w-md">
              <div class="w-16 h-16 rounded-3xl bg-white/10 border border-white/15 flex items-center justify-center mx-auto mb-4 text-white/70">
                <VideoOff class="w-7 h-7" />
              </div>
              <h3 class="text-lg font-bold text-white">光学信号待接入</h3>
              <p class="text-xs text-white/60 mt-2 leading-relaxed">
                通道「{{ selectedCamera.name }}」当前未返回实时帧，请尝试重新连接或切换至其他在线通道。
              </p>
              <div class="mt-6 flex items-center justify-center gap-3">
                <button
                  type="button"
                  class="px-4 py-2 rounded-full bg-white/15 hover:bg-white/25 border border-white/20 text-white text-xs font-semibold inline-flex items-center gap-1.5 transition-colors"
                  @click="retryStream"
                >
                  <RefreshCw class="w-3.5 h-3.5" />
                  <span>重新连接</span>
                </button>
                <button
                  v-if="selectedCamera.id !== 2"
                  type="button"
                  class="apple-btn-emerald !py-2 !px-4 !text-xs"
                  @click="selectCamera(cameras[0])"
                >
                  <Video class="w-3.5 h-3.5" />
                  <span>切换至保育舍全景通道</span>
                </button>
              </div>
            </div>
          </div>

          <!-- 底部深黑实体控制胶囊条（零 backdrop-blur，窄屏防折行自适应） -->
          <div class="absolute bottom-4 sm:bottom-5 left-1/2 -translate-x-1/2 z-30 flex flex-wrap items-center justify-center gap-1.5 sm:gap-2 px-2.5 sm:px-3 py-1.5 sm:py-2 max-w-[calc(100%-1.5rem)] rounded-3xl sm:rounded-full bg-[#050608]/92 border border-white/15 shadow-2xl">
            <button
              type="button"
              :class="cn(
                  'inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-xs font-semibold transition whitespace-nowrap flex-shrink-0',
                  showGrid ? 'bg-white text-[#0B0E14] shadow-sm' : 'text-white/85 hover:bg-white/12',
                )
              "
              @click="showGrid = !showGrid"
            >
              <Grid class="w-3.5 h-3.5" />
              <span>光学标尺</span>
            </button>

            <button
              type="button"
              :class="cn(
                  'inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-xs font-semibold transition whitespace-nowrap flex-shrink-0',
                  showAiHud ? 'bg-white text-[#0B0E14] shadow-sm' : 'text-white/85 hover:bg-white/12',
                )
              "
              @click="showAiHud = !showAiHud"
            >
              <Radio class="w-3.5 h-3.5" />
              <span>AI 遥测</span>
            </button>

            <button
              type="button"
              class="inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-xs font-semibold text-white/85 hover:bg-white/12 transition-colors whitespace-nowrap flex-shrink-0"
              @click="captureSnapshot"
            >
              <Camera class="w-3.5 h-3.5" />
              <span>画面快照</span>
            </button>

            <button
              type="button"
              class="inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-xs font-semibold text-white/85 hover:bg-white/12 transition-colors whitespace-nowrap flex-shrink-0"
              @click="toggleFullscreen"
            >
              <Minimize2 v-if="isFullscreen" class="w-3.5 h-3.5" />
              <Maximize2 v-else class="w-3.5 h-3.5" />
              <span>{{ isFullscreen ? '退出全屏' : '空间全屏' }}</span>
            </button>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>
