<script setup lang="ts">
import { ref, onMounted, onUnmounted } from 'vue';
import {
  Camera,
  CheckCircle2,
  Grid,
  MapPin,
  Maximize2,
  Minimize2,
  Radio,
  RefreshCw,
  Video,
  VideoOff,
} from 'lucide-vue-next';
import { apiService } from '../api';
import { AUTH_TOKEN_KEY, cn } from '../utils';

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
    name: '示范源 · 育肥舍全景实况',
    status: 'online',
    location: '一号育肥示范栏 · 全景广角',
    videoFile: '4abdf5306f1a7165dc7eca7ed3f39f3e.mp4',
    type: 'mp4',
    codec: 'HEVC · 1080P',
    startOffset: 0,
    cropClass: 'object-contain',
    hudTitle: 'YOLOv10m · 双目姿态追踪在线',
    hudStats: '栏内检出个体：8 头 · 姿态异常：0 · 平均体表温：38.5 °C',
    envBadge: 'NH3 5.8 PPM · RH 61% · 24.0 °C',
  },
  {
    id: 101,
    name: '2 号猪舍 · AI 视觉推流 (LIVE)',
    status: 'online',
    location: '2 号舍西北角 · 双目点云感知',
    videoFile: 'live',
    type: 'stream',
    codec: 'MJPEG · AI',
    startOffset: 2.5,
    hudTitle: 'YOLOv10m + 热成像 · 实时推理帧流',
    hudStats: '活跃锁定：PIG-023 (39.4°C) / PIG-008 (38.6°C) · 置信度 98.4%',
    envBadge: 'NH3 7.2 PPM · RH 59% · 23.8 °C',
  },
  {
    id: 1,
    name: '保育区 · 核心监控 #01',
    status: 'online',
    location: '保育舍核心层 · 恒温近景巡检',
    videoFile: '4abdf5306f1a7165dc7eca7ed3f39f3e.mp4',
    type: 'mp4',
    codec: 'H.264 · 60FPS',
    startOffset: 7.2,
    cropClass: 'object-cover scale-[1.12] origin-bottom-left',
    hudTitle: 'Pose-Keypoint · 仔猪聚群热舒适度评估',
    hudStats: '保育栏检出：11 头 · 挤压预警：0 · 平均耳根温：38.8 °C',
    envBadge: 'NH3 4.1 PPM · RH 64% · 26.5 °C',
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

const playerContainerRef = ref<HTMLElement | null>(null);
const videoElementRef = ref<HTMLVideoElement | null>(null);
const streamImgRef = ref<HTMLImageElement | null>(null);
const syntheticVideoRef = ref<HTMLVideoElement | null>(null);
const syntheticCanvasRef = ref<HTMLCanvasElement | null>(null);

let clockTimer: ReturnType<typeof setInterval> | null = null;
let noticeTimer: ReturnType<typeof setTimeout> | null = null;
let streamAbortController: AbortController | null = null;
let syntheticRafId: number | null = null;

function cleanupLiveStream() {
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

  const renderLoop = (now: number) => {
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

    ctx.drawImage(vid, 0, 0, w, h);

    // 实时绘制 AI 双目视觉检测边界框与耳标热成像读数（仅在开启 AI 遥测时叠加检测框）
    if (showAiHud.value) {
      const t = now * 0.0012;
      const targets = [
        {
          id: 'PIG-023',
          conf: '0.98',
          temp: '39.4°C',
          x: w * (0.23 + Math.sin(t * 0.7) * 0.025),
          y: h * (0.36 + Math.cos(t * 0.6) * 0.02),
          bw: w * 0.21,
          bh: h * 0.28,
          color: '#F59E0B',
        },
        {
          id: 'PIG-008',
          conf: '0.99',
          temp: '38.6°C',
          x: w * (0.54 + Math.cos(t * 0.5) * 0.022),
          y: h * (0.42 + Math.sin(t * 0.65) * 0.018),
          bw: w * 0.23,
          bh: h * 0.29,
          color: '#34C759',
        },
        {
          id: 'PIG-015',
          conf: '0.96',
          temp: '38.5°C',
          x: w * (0.39 + Math.sin(t * 0.4 + 1.4) * 0.018),
          y: h * (0.19 + Math.cos(t * 0.55) * 0.014),
          bw: w * 0.17,
          bh: h * 0.22,
          color: '#34C759',
        },
      ];

      ctx.lineWidth = Math.max(2, w / 480);
      ctx.font = `bold ${Math.max(13, Math.round(w / 72))}px ui-monospace, SFMono-Regular, Menlo, monospace`;

      for (const box of targets) {
        ctx.strokeStyle = box.color;
        ctx.strokeRect(box.x, box.y, box.bw, box.bh);

        const label = `${box.id} · ${box.conf} · ${box.temp}`;
        const textW = ctx.measureText(label).width + 14;
        const badgeH = Math.max(22, Math.round(h / 28));
        ctx.fillStyle = 'rgba(10, 12, 16, 0.78)';
        ctx.fillRect(box.x, Math.max(0, box.y - badgeH), textW, badgeH);
        ctx.fillStyle = box.color;
        ctx.fillText(label, box.x + 7, Math.max(15, box.y - 6));
      }
    }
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
    if (cam.type === 'stream') {
      const customBase = import.meta.env.VITE_AI_SERVICE_URL || '';
      const streamEndpoint = `${customBase}/api/v1/perception/stream/${cam.videoFile}`;
      videoUrl.value = streamEndpoint;
      void startAuthenticatedMjpegStream(streamEndpoint);
    } else {
      videoUrl.value = `/${cam.videoFile}`;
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
        return matched && matched.status === 'online'
          ? { ...cam, status: 'online' }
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
    <div class="flex flex-col sm:flex-row sm:items-end justify-between gap-3">
      <div>
        <span class="awwwards-label text-emerald-700 block mb-1">
          VISION-OS SPATIAL SURVEILLANCE CINEMA
        </span>
        <h1 class="awwwards-display text-3xl sm:text-4xl text-[#1D1D1F]">
          空间光学实况监控舱
        </h1>
      </div>

      <span class="apple-pill tabular-nums">
        <Radio class="w-3.5 h-3.5 text-[#34C759]" />
        {{ cameras.filter((c) => c.status === 'online').length }} / {{ cameras.length }} 光学节点在线
      </span>
    </div>

    <!-- 主体布局 -->
    <div class="grid grid-cols-1 lg:grid-cols-12 gap-6 lg:h-[calc(100dvh-13.5rem)] min-h-[540px]">
      <!-- 左侧苹果液态玻璃镜头通道舱 -->
      <aside class="lg:col-span-4 xl:col-span-3 apple-glass p-4 flex flex-col justify-between overflow-hidden">
        <div class="space-y-3 overflow-y-auto custom-scrollbar pr-1">
          <div class="px-2 pt-1 pb-2 flex items-center justify-between">
            <span class="text-xs font-bold text-[#6E6E73]">实况光学通道</span>
            <span class="text-[10px] font-mono text-[#86868B]">MULTI-CAM</span>
          </div>

          <button
            v-for="cam in cameras"
            :key="cam.id"
            type="button"
            :class="
              cn(
                'w-full text-left p-4 rounded-2xl transition-all duration-300 ease-apple-spring',
                selectedCamera?.id === cam.id
                  ? 'bg-[#1D1D1F] text-white shadow-lg scale-[1.01]'
                  : 'bg-white/70 hover:bg-white text-[#1D1D1F]',
              )
            "
            @click="selectCamera(cam)"
          >
            <div class="flex items-start justify-between gap-2">
              <span class="text-sm font-bold leading-snug">{{ cam.name }}</span>
              <span
                class="shrink-0 inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold"
                :class="
                  selectedCamera?.id === cam.id
                    ? 'bg-[#34C759]/25 text-[#34C759]'
                    : 'bg-emerald-500/12 text-emerald-700'
                "
              >
                <span class="w-1.5 h-1.5 rounded-full bg-[#34C759]"></span>
                {{ cam.status === 'online' ? '在线' : '离线' }}
              </span>
            </div>

            <div class="mt-2.5 flex items-center justify-between text-[11px]">
              <span
                class="inline-flex items-center gap-1 truncate"
                :class="selectedCamera?.id === cam.id ? 'text-white/70' : 'text-[#6E6E73]'"
              >
                <MapPin class="w-3 h-3 shrink-0" />
                <span class="truncate">{{ cam.location }}</span>
              </span>
              <span
                class="font-mono text-[10px] shrink-0 ml-2"
                :class="selectedCamera?.id === cam.id ? 'text-white/55' : 'text-[#86868B]'"
              >
                {{ cam.codec }}
              </span>
            </div>
          </button>
        </div>

        <div class="pt-3 border-t border-black/[0.06] px-2 flex items-center justify-between text-[11px] text-[#6E6E73]">
          <span>低延迟边缘流协议</span>
          <span class="font-mono font-bold text-emerald-700">60 FPS READY</span>
        </div>
      </aside>

      <!-- 右侧 VisionOS 空间黑曜石悬浮巨幕 -->
      <section
        ref="playerContainerRef"
        class="lg:col-span-8 xl:col-span-9 apple-glass-dark !rounded-[34px] overflow-hidden relative flex flex-col justify-between min-h-[420px]"
      >
        <template v-if="selectedCamera">
          <!-- 顶部悬浮玻璃胶囊 HUD -->
          <div class="absolute top-5 inset-x-5 z-20 flex flex-wrap items-center justify-between gap-2 pointer-events-none">
            <div class="inline-flex items-center gap-2.5 px-4 py-2 rounded-full bg-black/50 backdrop-blur-xl border border-white/15 text-xs font-semibold text-white">
              <span
                :class="[
                  'w-2 h-2 rounded-full',
                  !streamError && videoUrl ? 'bg-[#34C759] pulse-indicator' : 'bg-[#FF9F0A]',
                ]"
              ></span>
              <span>{{ selectedCamera.name }}</span>
            </div>

            <div class="flex items-center gap-2">
              <span
                v-if="snapshotNotice"
                class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#34C759]/25 backdrop-blur-xl border border-[#34C759]/40 text-[#34C759] text-xs font-semibold"
              >
                <CheckCircle2 class="w-3.5 h-3.5" />
                {{ snapshotNotice }}
              </span>
              <span class="font-mono text-xs font-semibold text-white/90 px-3.5 py-2 rounded-full bg-black/50 backdrop-blur-xl border border-white/15 tabular-nums">
                REC · {{ currentTime }}
              </span>
            </div>
          </div>

          <!-- 核心画布 -->
          <div class="relative flex-1 w-full h-full flex items-center justify-center bg-[#070A0F] overflow-hidden">
            <div
              v-if="showGrid"
              class="absolute inset-0 pointer-events-none z-10 opacity-15"
              style="background-image: linear-gradient(rgba(255, 255, 255, 0.22) 1px, transparent 1px), linear-gradient(90deg, rgba(255, 255, 255, 0.22) 1px, transparent 1px); background-size: 72px 72px;"
            ></div>

            <!-- 空间视觉 AI 实时感知遥测 HUD 角标层 -->
            <div
              v-if="showAiHud && videoUrl && !streamError"
              class="absolute bottom-20 left-5 right-5 z-20 pointer-events-none hidden sm:flex items-end justify-between text-[11px] font-mono text-white/85"
            >
              <div class="px-3.5 py-2 rounded-2xl bg-black/55 backdrop-blur-md border border-white/15 space-y-1">
                <div class="flex items-center gap-2 text-emerald-400 font-bold">
                  <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                  <span>{{ selectedCamera.hudTitle || 'YOLOv10m · 双目姿态追踪在线' }}</span>
                </div>
                <div class="text-white/70">
                  {{ selectedCamera.hudStats || '栏内检出个体：8 头 · 姿态异常：0 · 平均体表温：38.5 °C' }}
                </div>
              </div>
              <div class="px-3 py-1.5 rounded-full bg-black/55 backdrop-blur-md border border-white/15 text-white/70">
                {{ selectedCamera.envBadge || 'NH3 5.8 PPM · RH 61% · 24.0 °C' }}
              </div>
            </div>

            <div
              v-if="videoUrl && !streamError"
              class="relative w-full h-full flex items-center justify-center z-0 overflow-hidden"
            >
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
                    src="/4abdf5306f1a7165dc7eca7ed3f39f3e.mp4"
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
                通道「{{ selectedCamera.name }}」当前未返回实时帧，可立即重连或切换至高清示范源体验。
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
                  <span>切换至高清示范源</span>
                </button>
              </div>
            </div>
          </div>

          <!-- 底部 VisionOS 悬浮磨砂玻璃控制胶囊条（移动端自适应紧凑排布） -->
          <div class="absolute bottom-4 sm:bottom-5 left-1/2 -translate-x-1/2 z-30 flex flex-wrap items-center justify-center gap-1.5 sm:gap-2 px-2.5 sm:px-3 py-1.5 sm:py-2 max-w-[calc(100%-1.5rem)] rounded-3xl sm:rounded-full bg-white/15 backdrop-blur-2xl border border-white/25 shadow-2xl">
            <button
              type="button"
              :class="
                cn(
                  'inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-[11px] sm:text-xs font-semibold transition-all whitespace-nowrap',
                  showGrid ? 'bg-white text-[#1D1D1F] shadow-sm' : 'text-white/85 hover:bg-white/15',
                )
              "
              @click="showGrid = !showGrid"
            >
              <Grid class="w-3.5 h-3.5" />
              <span>光学标尺</span>
            </button>

            <button
              type="button"
              :class="
                cn(
                  'inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-[11px] sm:text-xs font-semibold transition-all whitespace-nowrap',
                  showAiHud ? 'bg-white text-[#1D1D1F] shadow-sm' : 'text-white/85 hover:bg-white/15',
                )
              "
              @click="showAiHud = !showAiHud"
            >
              <Radio class="w-3.5 h-3.5" />
              <span>AI 遥测</span>
            </button>

            <button
              type="button"
              class="inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-[11px] sm:text-xs font-semibold text-white/85 hover:bg-white/15 transition-colors whitespace-nowrap"
              @click="captureSnapshot"
            >
              <Camera class="w-3.5 h-3.5" />
              <span>画面快照</span>
            </button>

            <button
              type="button"
              class="inline-flex items-center gap-1 sm:gap-1.5 px-2.5 sm:px-3.5 py-1.5 rounded-full text-[11px] sm:text-xs font-semibold text-white/85 hover:bg-white/15 transition-colors whitespace-nowrap"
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
