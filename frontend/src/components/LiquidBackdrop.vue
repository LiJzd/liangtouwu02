<script setup lang="ts">
/**
 * LiquidBackdrop.vue — 定稿（Dinggao）WebGL2 单色光学底台与微焦散底场
 * ===================================================================
 * - 彻底废除原彩色散景光球（薄荷绿/粉紫/鹅黄），锁定冷白舞台 #F8F9FB；
 * - WebGL2 (#version 300 es) 渲染极克制的单焦点微焦散透射光斑（冰蓝 #7DD3FC -> 钴蓝 #2563EB，峰值 < 0.045）与防色带胶片微噪；
 * - 指针采用帧率无关指数阻尼跟随，静置 2.2s 后无缝切入 5.2s 谐波呼吸巡航；提供优雅 2D Canvas 兜底。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useRoute } from 'vue-router';
import { expDamp } from '../composables/useSpringTilt';

const route = useRoute();
const canvasRef = ref<HTMLCanvasElement | null>(null);
const cursorRef = ref<HTMLDivElement | null>(null);
const cursorLabel = ref('');
const cursorActive = ref(false);
const showCustomCursor = ref(false);

const VS_SOURCE = `#version 300 es
precision highp float;
const vec2 POS[3] = vec2[3](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
out vec2 vUv;
void main() {
  vec2 p = POS[gl_VertexID];
  vUv = p * 0.5 + 0.5;
  gl_Position = vec4(p, 0.0, 1.0);
}
`;

const FS_SOURCE = `#version 300 es
precision highp float;
in vec2 vUv;
out vec4 fragColor;

uniform vec2 uRes;
uniform vec2 uFocus; // 0..1 归一化焦点位置（左上为 0,0）
uniform float uSpeed;

void main() {
  vec2 px = vec2(vUv.x * uRes.x, (1.0 - vUv.y) * uRes.y);
  vec2 focusPx = uFocus * uRes;

  // 冷白光学台基色 #F8F9FB -> 中心微亮 #FFFFFF
  vec2 centerRel = (px - uRes * 0.5) / max(uRes.x, uRes.y);
  float vignette = clamp(length(centerRel) * 1.25, 0.0, 1.0);
  vec3 col = mix(vec3(1.0, 1.0, 1.0), vec3(0.968, 0.976, 0.986), vignette);

  // 唯一焦点极淡冷色焦散透射影（冰蓝 #7DD3FC -> 钴蓝 #2563EB，严格收敛不刺眼）
  vec2 diff = (px - focusPx) / max(min(uRes.x, uRes.y), 1.0);
  float distSq = dot(diff, diff);
  float caustHalo = exp(-distSq * 4.6);
  float caustArc = exp(-abs(sqrt(distSq) - 0.19) * 16.0) * 0.35;

  vec3 iceBlue = vec3(0.490, 0.827, 0.988);
  vec3 cobaltBlue = vec3(0.145, 0.388, 0.922);
  vec3 tint = mix(iceBlue, cobaltBlue, clamp(distSq * 2.2, 0.0, 1.0));

  col = mix(col, mix(col, tint, 0.048 + uSpeed * 0.015), caustHalo);
  col = mix(col, mix(col, iceBlue, 0.036), caustArc);

  // 极细微防断层光学纹理
  float grain = fract(sin(dot(px, vec2(12.9898, 78.233))) * 43758.5453) - 0.5;
  col += grain * 0.0035;

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

onMounted(() => {
  if (typeof window === 'undefined' || /jsdom/i.test(navigator.userAgent || '')) return;

  const isFinePointer = window.matchMedia?.('(pointer: fine)').matches && window.innerWidth >= 900;
  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  showCustomCursor.value = Boolean(isFinePointer && !reducedMotion);

  const canvas = canvasRef.value;
  if (!canvas) return;

  let w = Math.max(320, window.innerWidth);
  let h = Math.max(240, window.innerHeight);

  const gl = canvas.getContext('webgl2', {
    antialias: false,
    alpha: false,
    depth: false,
    stencil: false,
    powerPreference: 'low-power',
  });

  let glProg: WebGLProgram | null = null;
  let glVao: WebGLVertexArrayObject | null = null;
  let uResLoc: WebGLUniformLocation | null = null;
  let uFocusLoc: WebGLUniformLocation | null = null;
  let uSpeedLoc: WebGLUniformLocation | null = null;
  let ctx2d: CanvasRenderingContext2D | null = null;

  if (gl) {
    const compile = (type: number, src: string) => {
      const sh = gl.createShader(type);
      if (!sh) return null;
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
        gl.deleteShader(sh);
        return null;
      }
      return sh;
    };
    const vs = compile(gl.VERTEX_SHADER, VS_SOURCE);
    const fs = compile(gl.FRAGMENT_SHADER, FS_SOURCE);
    if (vs && fs) {
      const prog = gl.createProgram();
      if (prog) {
        gl.attachShader(prog, vs);
        gl.attachShader(prog, fs);
        gl.linkProgram(prog);
        if (gl.getProgramParameter(prog, gl.LINK_STATUS)) {
          glProg = prog;
          glVao = gl.createVertexArray();
          uResLoc = gl.getUniformLocation(prog, 'uRes');
          uFocusLoc = gl.getUniformLocation(prog, 'uFocus');
          uSpeedLoc = gl.getUniformLocation(prog, 'uSpeed');
        }
      }
      gl.deleteShader(vs);
      gl.deleteShader(fs);
    }
  }

  if (!glProg) {
    ctx2d = canvas.getContext('2d');
  }

  const resize = () => {
    w = Math.max(320, window.innerWidth);
    h = Math.max(240, window.innerHeight);
    const scale = 0.6;
    canvas.width = Math.max(320, Math.round(w * scale));
    canvas.height = Math.max(240, Math.round(h * scale));
    if (gl && glProg) {
      gl.viewport(0, 0, canvas.width, canvas.height);
    }
  };

  resize();
  window.addEventListener('resize', resize, { passive: true });

  let targetFx = 0.52;
  let targetFy = 0.36;
  let curFx = 0.52;
  let curFy = 0.36;
  let cx = -100;
  let cy = -100;
  let tx = -100;
  let ty = -100;
  let lastInteractSec = -10;
  let loopPhase = 0.15;
  let lastTime = performance.now();
  let rafId: number | null = null;

  const onPointerMove = (e: PointerEvent) => {
    targetFx = e.clientX / Math.max(1, w);
    targetFy = e.clientY / Math.max(1, h);
    tx = e.clientX;
    ty = e.clientY;
    lastInteractSec = performance.now() * 0.001;

    const target = e.target as HTMLElement | null;
    const cursorEl = target?.closest?.('[data-cursor]') as HTMLElement | null;
    if (cursorEl) {
      const mode = cursorEl.getAttribute('data-cursor') || '';
      cursorActive.value = true;
      cursorLabel.value =
        mode === 'drag'
          ? '360° 拖拽'
          : mode === 'explore'
            ? '探索'
            : mode === 'inspect'
              ? '检视'
              : '';
    } else {
      cursorActive.value = false;
      cursorLabel.value = '';
    }
  };

  window.addEventListener('pointermove', onPointerMove, { passive: true });

  const draw = (now: number) => {
    const dt = Math.min(0.033, Math.max(0.001, (now - lastTime) / 1000));
    lastTime = now;
    const nowSec = now * 0.001;

    // 静置 2.2s 后无缝接入 5.2s 谐波呼吸巡航
    if (!reducedMotion && nowSec - lastInteractSec > 2.2) {
      loopPhase = (loopPhase + dt / 5.2) % 1;
      const p = loopPhase * Math.PI * 2;
      const waveX = (Math.sin(p) + 0.14 * Math.sin(3 * p)) / 1.05;
      const waveY = Math.cos(p) * 0.85;
      targetFx = 0.5 + waveX * 0.18;
      targetFy = 0.38 + waveY * 0.12;
    }

    const prevFx = curFx;
    const prevFy = curFy;
    curFx = expDamp(curFx, targetFx, 7.5, dt);
    curFy = expDamp(curFy, targetFy, 7.5, dt);
    const speed = Math.min(1, Math.hypot(curFx - prevFx, curFy - prevFy) / Math.max(dt, 0.001));

    // /anatomy 为独立纯深黑剧场，跳过底层重绘以零占 GPU
    if (!route.path.startsWith('/anatomy')) {
      if (gl && glProg && glVao) {
        gl.useProgram(glProg);
        gl.bindVertexArray(glVao);
        gl.uniform2f(uResLoc, canvas.width, canvas.height);
        gl.uniform2f(uFocusLoc, curFx, curFy);
        gl.uniform1f(uSpeedLoc, speed);
        gl.drawArrays(gl.TRIANGLES, 0, 3);
      } else if (ctx2d) {
        const cw = canvas.width;
        const ch = canvas.height;
        ctx2d.fillStyle = '#F8F9FB';
        ctx2d.fillRect(0, 0, cw, ch);
        const r = Math.min(cw, ch) * 0.45;
        const g = ctx2d.createRadialGradient(curFx * cw, curFy * ch, 2, curFx * cw, curFy * ch, r);
        g.addColorStop(0, 'rgba(125, 211, 252, 0.11)');
        g.addColorStop(0.55, 'rgba(37, 99, 235, 0.035)');
        g.addColorStop(1, 'rgba(248, 249, 251, 0)');
        ctx2d.fillStyle = g;
        ctx2d.fillRect(0, 0, cw, ch);
      }
    }

    if (showCustomCursor.value && cursorRef.value) {
      cx = expDamp(cx, tx, 20, dt);
      cy = expDamp(cy, ty, 20, dt);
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
    if (gl && glProg) {
      if (glVao) gl.deleteVertexArray(glVao);
      gl.deleteProgram(glProg);
    }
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
    <canvas ref="canvasRef" class="w-full h-full block"></canvas>

    <!-- 语义化指数阻尼跟随微光标（仅在标有 data-cursor 的 3D 交互区显形增强） -->
    <div
      v-if="showCustomCursor && (cursorActive || cursorLabel)"
      ref="cursorRef"
      class="fixed top-0 left-0 z-[120] pointer-events-none transition-[width,height,background-color,border-color] duration-200 ease-apple-spring flex items-center justify-center rounded-full"
      :class="
        cursorLabel
          ? 'px-3 h-7 bg-[#050608]/92 text-white border border-white/20 shadow-lg'
          : 'w-7 h-7 bg-[#2563EB]/10 border border-[#2563EB]/35'
      "
    >
      <span v-if="cursorLabel" class="text-[11px] font-mono font-medium tracking-wider whitespace-nowrap">
        {{ cursorLabel }}
      </span>
    </div>
  </div>
</template>
