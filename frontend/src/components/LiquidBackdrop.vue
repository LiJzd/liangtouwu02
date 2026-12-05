<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useRoute } from 'vue-router';

const route = useRoute();
const canvasRef = ref<HTMLCanvasElement | null>(null);
const cursorRef = ref<HTMLDivElement | null>(null);
const cursorLabel = ref('');
const cursorActive = ref(false);
const showCustomCursor = ref(false);

/**
 * 换幕即换色（Role-Based Color Rhythm）：
 * 不同功能幕拥有专属的柔和散景流体光球色谱，切换路由时平滑插值过渡。
 */
const PALETTES: Record<string, { base: string; orbs: string[] }> = {
  '/login': {
    base: '#EEF3F7',
    orbs: ['#A7F3D0', '#BAE6FD', '#DDD6FE', '#FEF3C7'],
  },
  '/dashboard': {
    base: '#F1F5F8',
    orbs: ['#A7F3D0', '#BFDBFE', '#E0E7FF', '#D1FAE5'],
  },
  '/monitor': {
    base: '#EAEFF5',
    orbs: ['#BAE6FD', '#99F6E4', '#CBD5E1', '#E0F2FE'],
  },
  '/growth-curve': {
    base: '#F2F6F5',
    orbs: ['#A7F3D0', '#FDE68A', '#BAE6FD', '#D1FAE5'],
  },
  '/daily-briefing': {
    base: '#F5F5F7',
    orbs: ['#E2E8F0', '#D1FAE5', '#FEF3C7', '#DBEAFE'],
  },
  '/alerts': {
    base: '#F4F4F7',
    orbs: ['#FECDD3', '#FDE68A', '#BAE6FD', '#E2E8F0'],
  },
  '/remote-control': {
    base: '#EFF5F7',
    orbs: ['#99F6E4', '#BAE6FD', '#A7F3D0', '#E0F2FE'],
  },
  '/pig-bot': {
    base: '#F1F4F9',
    orbs: ['#A7F3D0', '#BAE6FD', '#C7D2FE', '#FDE68A'],
  },
};

const activePalette = computed(() => {
  return PALETTES[route.path] || PALETTES['/dashboard'];
});

let rafId: number | null = null;
let mx = 0.5;
let my = 0.5;
let cx = -100;
let cy = -100;
let tx = -100;
let ty = -100;

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '');
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

onMounted(() => {
  if (typeof window === 'undefined' || /jsdom/i.test(navigator.userAgent || '')) return;

  const isFinePointer = window.matchMedia?.('(pointer: fine)').matches && window.innerWidth >= 900;
  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  showCustomCursor.value = Boolean(isFinePointer && !reducedMotion);

  const canvas = canvasRef.value;
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  let w = window.innerWidth;
  let h = window.innerHeight;

  const resize = () => {
    w = window.innerWidth;
    h = window.innerHeight;
    // 背景散景光斑无需高分辨率，0.5 倍采样天然柔滑且极省 GPU
    canvas.width = Math.max(320, Math.round(w * 0.5));
    canvas.height = Math.max(240, Math.round(h * 0.5));
  };

  resize();
  window.addEventListener('resize', resize, { passive: true });

  const onPointerMove = (e: PointerEvent) => {
    mx = e.clientX / Math.max(1, w);
    my = e.clientY / Math.max(1, h);
    tx = e.clientX;
    ty = e.clientY;

    const target = e.target as HTMLElement | null;
    const cursorEl = target?.closest?.('[data-cursor]') as HTMLElement | null;
    if (cursorEl) {
      const mode = cursorEl.getAttribute('data-cursor') || '';
      cursorActive.value = true;
      cursorLabel.value =
        mode === 'drag'
          ? '360° DRAG'
          : mode === 'explore'
            ? 'EXPLORE'
            : mode === 'inspect'
              ? 'INSPECT'
              : '';
    } else {
      cursorActive.value = false;
      cursorLabel.value = '';
    }
  };

  window.addEventListener('pointermove', onPointerMove, { passive: true });

  const draw = (now: number) => {
    // 当处于 /anatomy 全屏不透明深空剧场时，跳过底层 2D 散景渐变重绘以释放 100% GPU 带宽
    if (!route.path.startsWith('/anatomy')) {
      const t = now * 0.00045;
      const cw = canvas.width;
      const ch = canvas.height;
      const pal = activePalette.value;

      ctx.fillStyle = pal.base;
      ctx.fillRect(0, 0, cw, ch);

      for (let i = 0; i < pal.orbs.length; i++) {
        const ox =
          cw * (0.5 + Math.sin(t * (0.7 + i * 0.18) + i * 1.7) * 0.34 + (mx - 0.5) * 0.08);
        const oy =
          ch * (0.5 + Math.cos(t * (0.58 + i * 0.15) + i * 2.2) * 0.3 + (my - 0.5) * 0.08);
        const radius = Math.max(cw, ch) * (0.38 + (i % 2) * 0.1);
        const grad = ctx.createRadialGradient(ox, oy, 2, ox, oy, radius);
        grad.addColorStop(0, hexToRgba(pal.orbs[i], 0.52));
        grad.addColorStop(0.6, hexToRgba(pal.orbs[i], 0.16));
        grad.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(ox, oy, radius, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // 语义化流体光标平滑阻尼跟随
    if (showCustomCursor.value && cursorRef.value) {
      cx += (tx - cx) * 0.22;
      cy += (ty - cy) * 0.22;
      cursorRef.value.style.transform = `translate3d(${cx.toFixed(1)}px, ${cy.toFixed(1)}px, 0) translate(-50%, -50%)`;
    }

    if (!reducedMotion) {
      rafId = requestAnimationFrame(draw);
    }
  };

  rafId = requestAnimationFrame(draw);

  (canvas as any).__cleanup = () => {
    window.removeEventListener('resize', resize);
    window.removeEventListener('pointermove', onPointerMove);
    if (rafId !== null) cancelAnimationFrame(rafId);
  };
});

watch(
  () => route.path,
  () => {
    cursorActive.value = false;
    cursorLabel.value = '';
  },
);

onBeforeUnmount(() => {
  (canvasRef.value as any)?.__cleanup?.();
});
</script>

<template>
  <div class="pointer-events-none fixed inset-0 z-0 overflow-hidden" aria-hidden="true">
    <!-- 动态散景光球流动画布 -->
    <canvas ref="canvasRef" class="w-full h-full block opacity-90"></canvas>

    <!-- 极细微光学胶片颗粒层（抑制大面积散景色彩断层） -->
    <div
      class="absolute inset-0 opacity-[0.025]"
      style="background-image: radial-gradient(#0f172a 0.75px, transparent 0.75px); background-size: 18px 18px;"
    ></div>

    <!-- Awwwards 级语义化阻尼跟随光标胶囊 -->
    <div
      v-if="showCustomCursor"
      ref="cursorRef"
      class="fixed top-0 left-0 z-[120] pointer-events-none transition-[width,height,background-color,border-color] duration-300 ease-apple-spring flex items-center justify-center rounded-full"
      :class="
        cursorLabel
          ? 'px-3.5 h-8 bg-ink-950/90 text-white border border-white/25 shadow-xl'
          : cursorActive
            ? 'w-9 h-9 bg-emerald-500/15 border border-emerald-500/40'
            : 'w-4 h-4 bg-slate-900/10 border border-slate-900/20'
      "
    >
      <span v-if="cursorLabel" class="text-[10px] font-mono font-bold tracking-widest whitespace-nowrap">
        {{ cursorLabel }}
      </span>
    </div>
  </div>
</template>
