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
import { cn } from '../utils';

interface CameraData {
  id: number;
  name: string;
  status: 'online' | 'offline';
  location: string;
  videoFile: string;
  type: 'mp4' | 'stream';
  codec?: string;
}

const cameras = ref<CameraData[]>([
  {
    id: 2,
    name: '示范源 · 育肥舍全景实况',
    status: 'online',
    location: '模拟场景 · 育肥示范栏',
    videoFile: '4abdf5306f1a7165dc7eca7ed3f39f3e.mp4',
    type: 'mp4',
    codec: 'HEVC · 1080P',
  },
  {
    id: 101,
    name: '2 号猪舍 · AI 视觉推流 (LIVE)',
    status: 'online',
    location: '2 号舍西北角 · 双目点云感知',
    videoFile: 'live',
    type: 'stream',
    codec: 'MJPEG · AI',
  },
  {
    id: 1,
    name: '保育区 · 核心监控 #01',
    status: 'online',
    location: '保育舍核心层 · 恒温巡检',
    videoFile: '4abdf5306f1a7165dc7eca7ed3f39f3e.mp4',
    type: 'mp4',
    codec: 'H.264 · 60FPS',
  },
]);

const selectedCamera = ref<CameraData | null>(null);
const currentTime = ref(new Date().toLocaleTimeString('zh-CN', { hour12: false }));
const videoUrl = ref('');
const videoKey = ref(0);
const streamError = ref(false);
const showGrid = ref(true);
const showAiHud = ref(true);
const isFullscreen = ref(false);
const snapshotNotice = ref('');

const playerContainerRef = ref<HTMLElement | null>(null);
const videoElementRef = ref<HTMLVideoElement | null>(null);
const streamImgRef = ref<HTMLImageElement | null>(null);

let clockTimer: ReturnType<typeof setInterval> | null = null;
let noticeTimer: ReturnType<typeof setTimeout> | null = null;

const selectCamera = (cam: CameraData) => {
  selectedCamera.value = cam;
  streamError.value = false;
  if (cam.status === 'online' && cam.videoFile) {
    if (cam.type === 'stream') {
      const customBase = import.meta.env.VITE_AI_SERVICE_URL || '';
      videoUrl.value = `${customBase}/api/v1/perception/stream/${cam.videoFile}`;
    } else {
      videoUrl.value = `/${cam.videoFile}`;
    }
    videoKey.value++;
  } else {
    videoUrl.value = '';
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

onMounted(() => {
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
                  <span>YOLOv10m · 双目姿态追踪在线</span>
                </div>
                <div class="text-white/70">栏内检出个体：8 头 · 姿态异常：0 · 平均体表温：38.5 °C</div>
              </div>
              <div class="px-3 py-1.5 rounded-full bg-black/55 backdrop-blur-md border border-white/15 text-white/70">
                NH3 5.8 PPM · RH 61% · 24.0 °C
              </div>
            </div>

            <div
              v-if="videoUrl && !streamError"
              class="relative w-full h-full flex items-center justify-center z-0"
            >
              <img
                v-if="selectedCamera.type === 'stream'"
                :key="`stream_${videoKey}`"
                ref="streamImgRef"
                :src="videoUrl"
                crossorigin="anonymous"
                class="w-full h-full object-contain"
                alt="实时监控流"
                @error="handleMediaError"
              />
              <video
                v-else
                :key="`video_${videoKey}`"
                ref="videoElementRef"
                class="w-full h-full object-contain"
                autoplay
                loop
                muted
                playsinline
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

          <!-- 底部 VisionOS 悬浮磨砂玻璃控制胶囊条 -->
          <div class="absolute bottom-5 left-1/2 -translate-x-1/2 z-30 flex items-center gap-2 px-3 py-2 rounded-full bg-white/15 backdrop-blur-2xl border border-white/25 shadow-2xl">
            <button
              type="button"
              :class="
                cn(
                  'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-all',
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
                  'inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold transition-all',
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
              class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold text-white/85 hover:bg-white/15 transition-colors"
              @click="captureSnapshot"
            >
              <Camera class="w-3.5 h-3.5" />
              <span>画面快照</span>
            </button>

            <button
              type="button"
              class="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold text-white/85 hover:bg-white/15 transition-colors"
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
