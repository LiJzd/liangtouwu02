<script setup lang="ts">
/**
 * DinggaoLiquidDock.vue — 定稿（Dinggao）WebGL2 SDF 液态玻璃悬浮折射导航轨
 * =========================================================================
 * - 物理参照物：BK7 高透光学凸面滑块悬浮于精密逢 5 刻度导轨之上；
 * - 招牌动作：划过折射弯曲 + 二阶欠阻尼弹簧跟随（带速度微拉伸剪切）+ 点击按压轻回弹；
 * - 离屏 Canvas 2D 绘制导轨微刻度与锐利中文导航标签，WebGL2 (#version 300 es) 采样执行真实边缘折射、
 *   1.5~2.4px 收敛微色散（零黄斑/洋红斑）与双层焦散物理阴影；
 * - 顶层透明语义化 <button> 完整保留键盘焦点、屏幕阅读器与点击路由跳转，无 WebGL2 时优雅回退。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';

export interface DockNavItem {
  id: string;
  label: string;
  path: string;
  ai?: boolean;
}

const props = defineProps<{
  items: DockNavItem[];
  activePath: string;
}>();

const emit = defineEmits<{
  (e: 'navigate', path: string): void;
}>();

const containerRef = ref<HTMLElement | null>(null);
const glCanvasRef = ref<HTMLCanvasElement | null>(null);
const btnRefs = ref<HTMLButtonElement[]>([]);
const glReady = ref(false);

const activeIndex = computed(() => {
  const idx = props.items.findIndex((item) => item.path === props.activePath);
  return idx >= 0 ? idx : 0;
});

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

uniform sampler2D uScene;
uniform vec2 uRes;
uniform vec2 uLensPos;
uniform vec2 uLensHalfSize;
uniform float uLensRadius;
uniform vec2 uVelocity;
uniform float uPress;

float sdRoundedBox(vec2 p, vec2 b, float r) {
  vec2 q = abs(p) - b + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}

float lensSDF(vec2 px) {
  vec2 rel = px - uLensPos;
  float speedX = clamp(abs(uVelocity.x) * 0.00016, 0.0, 0.14);
  float pressScale = 1.0 + uPress * 0.045;
  vec2 hs = vec2(
    uLensHalfSize.x * (1.0 + speedX) * pressScale,
    uLensHalfSize.y * (1.0 - speedX * 0.28) * (1.0 - uPress * 0.025)
  );
  float r = min(uLensRadius, min(hs.x, hs.y) - 0.5);
  rel.x -= rel.y * clamp(uVelocity.x * 0.00004, -0.045, 0.045);
  return sdRoundedBox(rel, hs, r);
}

vec2 calcGrad(vec2 px) {
  const float e = 1.0;
  float dx = lensSDF(px + vec2(e, 0.0)) - lensSDF(px - vec2(e, 0.0));
  float dy = lensSDF(px + vec2(0.0, e)) - lensSDF(px - vec2(0.0, e));
  vec2 g = vec2(dx, dy);
  float len = length(g);
  return len > 1e-5 ? g / len : vec2(0.0, -1.0);
}

vec3 sampleScenePx(vec2 px) {
  vec2 uv = clamp(px / uRes, vec2(0.001), vec2(0.999));
  return texture(uScene, uv).rgb;
}

void main() {
  vec2 px = vec2(vUv.x * uRes.x, (1.0 - vUv.y) * uRes.y);
  vec3 baseCol = sampleScenePx(px);
  float d = lensSDF(px);
  float aa = 1.2;

  // 双层物理阴影：中性环境影 + 底部极淡冷色透射焦散
  float dAmb = lensSDF(px + vec2(0.0, -5.0 - uPress * 1.5));
  float ambShadow = exp(-max(dAmb, 0.0) * 0.12) * 0.095 * (1.0 - smoothstep(-1.5, 0.0, d));

  float dCaust = lensSDF(px + vec2(-uVelocity.x * 0.003, -8.5));
  float caustHalo = exp(-max(dCaust, 0.0) * 0.15) * smoothstep(18.0, 0.0, max(dCaust, 0.0));
  float caustCore = exp(-abs(dCaust - 2.8) * 0.42) * 0.11;

  vec3 col = baseCol;
  col = mix(col, vec3(0.043, 0.055, 0.078), ambShadow * 0.82);
  vec3 cobalt = vec3(0.145, 0.388, 0.922);
  vec3 ice = vec3(0.490, 0.827, 0.988);
  col = mix(col, mix(col, cobalt, 0.22), caustHalo * 0.24 * smoothstep(-1.0, 5.0, d));
  col += ice * caustCore * 0.28 * smoothstep(-1.0, 3.5, d);

  float insideMask = 1.0 - smoothstep(-aa, aa * 0.45, d);
  if (insideMask > 0.001) {
    vec2 rel = px - uLensPos;
    vec2 grad = calcGrad(px);
    float edgeDist = max(-d, 0.0);
    float bevel = min(uLensHalfSize.x, uLensHalfSize.y) * 0.68;
    float t = clamp(edgeDist / bevel, 0.0, 1.0);
    float rimCurve = pow(1.0 - t, 2.55);
    float domeSlope = sin((1.0 - t) * 1.5707963);

    // 真实凸面放大 + 边缘光学折射偏移（中心文字保持锐利清晰）
    vec2 centerMag = -rel * (0.065 + uPress * 0.024) * (0.45 + 0.55 * t);
    vec2 edgeRefract = -grad * rimCurve * (13.5 + uPress * 3.0);
    vec2 refractOffset = centerMag + edgeRefract;

    // 克制微色散配方（收敛在 ~1.8px 级，绝无刺眼黄斑或洋红彩虹块）
    float dispStrength = 0.014 + rimCurve * 0.058;
    vec2 offR = refractOffset * (1.0 - dispStrength);
    vec2 offG = refractOffset;
    vec2 offB = refractOffset * (1.0 + dispStrength * 1.14);

    vec3 gSample = sampleScenePx(px + offG);
    vec3 rawDisp = vec3(
      sampleScenePx(px + offR).r,
      gSample.g,
      sampleScenePx(px + offB).b
    );
    vec3 refracted = mix(gSample, rawDisp, 0.62);
    refracted *= vec3(0.986, 0.994, 1.0); // BK7 高透冷白微体色

    vec3 N = normalize(vec3(grad * domeSlope * 1.12, sqrt(max(0.08, 1.0 - domeSlope * domeSlope * 0.7))));
    vec3 V = vec3(0.0, 0.0, 1.0);
    float fresnel = pow(1.0 - max(dot(N, V), 0.0), 3.0);

    vec3 L1 = normalize(vec3(-0.38, -0.82, 0.44));
    vec3 H1 = normalize(L1 + V);
    float specTop = pow(max(dot(N, H1), 0.0), 44.0) * (0.26 + 0.58 * rimCurve);

    float topRimLine = exp(-abs(edgeDist - 1.8) * 0.85) * smoothstep(0.15, -0.85, grad.y);
    float bottomRimLine = exp(-abs(edgeDist - 2.0) * 0.65) * smoothstep(-0.1, 0.92, grad.y);
    vec3 accentEdge = mix(ice, cobalt, smoothstep(-0.2, 0.9, grad.y));

    float innerDarkRing = exp(-abs(edgeDist - 1.0) * 1.25) * 0.11;
    float outerHairline = exp(-abs(d) * 1.5) * 0.16;

    vec3 glassCol = refracted;
    glassCol = mix(glassCol, vec3(0.05, 0.08, 0.14), innerDarkRing);
    glassCol = mix(glassCol, mix(vec3(1.0), accentEdge, 0.38), fresnel * 0.25);
    glassCol += vec3(1.0) * (specTop * 0.72 + topRimLine * 0.55);
    glassCol = mix(glassCol, accentEdge, bottomRimLine * 0.42);

    col = mix(col, glassCol, insideMask);
    col = mix(col, mix(vec3(0.08, 0.12, 0.20), accentEdge, 0.58), outerHairline);
  }

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

let cleanupFn: (() => void) | null = null;
const hoveredIndex = ref<number | null>(null);
const isPressed = ref(false);

interface SlotMetric {
  cx: number;
  width: number;
}

let slots: SlotMetric[] = [];
let measureFn: (() => void) | null = null;

function setBtnRef(el: any, idx: number) {
  if (el) btnRefs.value[idx] = el as HTMLButtonElement;
}

onMounted(async () => {
  if (typeof window === 'undefined' || /jsdom/i.test(navigator.userAgent || '')) return;
  await nextTick();

  const container = containerRef.value;
  const canvas = glCanvasRef.value;
  if (!container || !canvas) return;

  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const gl = canvas.getContext('webgl2', {
    antialias: true,
    alpha: false,
    premultipliedAlpha: false,
    powerPreference: 'high-performance',
  });

  if (!gl) return;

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
  if (!vs || !fs) return;

  const program = gl.createProgram();
  if (!program) return;
  gl.attachShader(program, vs);
  gl.attachShader(program, fs);
  gl.linkProgram(program);
  gl.deleteShader(vs);
  gl.deleteShader(fs);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return;
  }

  const vao = gl.createVertexArray();
  const sceneTex = gl.createTexture();
  gl.bindTexture(gl.TEXTURE_2D, sceneTex);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

  const uniforms = {
    uScene: gl.getUniformLocation(program, 'uScene'),
    uRes: gl.getUniformLocation(program, 'uRes'),
    uLensPos: gl.getUniformLocation(program, 'uLensPos'),
    uLensHalfSize: gl.getUniformLocation(program, 'uLensHalfSize'),
    uLensRadius: gl.getUniformLocation(program, 'uLensRadius'),
    uVelocity: gl.getUniformLocation(program, 'uVelocity'),
    uPress: gl.getUniformLocation(program, 'uPress'),
  };

  const sceneCanvas = document.createElement('canvas');
  const sctx = sceneCanvas.getContext('2d', { alpha: false });
  if (!sctx) return;

  glReady.value = true;

  let width = 680;
  let height = 46;
  let dpr = Math.min(window.devicePixelRatio || 1, 2);

  let lensX = 0;
  let lensVx = 0;
  let lensW = 84;
  let lensVw = 0;
  let press = 0;
  let pressV = 0;
  let initialized = false;

  const measureSlots = () => {
    const rect = container.getBoundingClientRect();
    if (rect.width < 40 || rect.height < 20) return;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = Math.round(rect.width);
    height = Math.round(rect.height);

    const pw = Math.round(width * dpr);
    const ph = Math.round(height * dpr);
    if (canvas.width !== pw || canvas.height !== ph) {
      canvas.width = pw;
      canvas.height = ph;
      sceneCanvas.width = pw;
      sceneCanvas.height = ph;
      gl.viewport(0, 0, pw, ph);
    }

    slots = props.items.map((_, i) => {
      const btn = btnRefs.value[i];
      if (!btn) {
        const seg = width / Math.max(1, props.items.length);
        return { cx: seg * (i + 0.5), width: seg - 8 };
      }
      const br = btn.getBoundingClientRect();
      return {
        cx: br.left - rect.left + br.width * 0.5,
        width: br.width,
      };
    });

    const targetSlot = slots[activeIndex.value] || slots[0];
    if (targetSlot && !initialized) {
      lensX = targetSlot.cx;
      lensW = targetSlot.width;
      initialized = true;
    }
  };

  measureFn = measureSlots;
  measureSlots();

  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(measureSlots) : null;
  ro?.observe(container);
  window.addEventListener('resize', measureSlots, { passive: true });

  const drawScene2D = () => {
    sctx.save();
    sctx.scale(dpr, dpr);

    // 导轨底面：纯净冷白 #F8F9FB -> #FFFFFF 光学底座
    const bgGrad = sctx.createLinearGradient(0, 0, 0, height);
    bgGrad.addColorStop(0, '#FFFFFF');
    bgGrad.addColorStop(1, '#F5F7FA');
    sctx.fillStyle = bgGrad;
    sctx.fillRect(0, 0, width, height);

    // 底部精密逢 5 微游标刻度轨（穿过透镜时产生真实光学弯曲折射！）
    const tickSpacing = 6;
    const totalTicks = Math.floor((width - 28) / tickSpacing);
    const startX = (width - totalTicks * tickSpacing) * 0.5;
    const baseLineY = height - 4.5;

    for (let i = 0; i <= totalTicks; i++) {
      const tx = startX + i * tickSpacing;
      const norm = Math.abs((tx - width * 0.5) / (width * 0.5));
      const edgeFade = Math.pow(Math.cos(Math.min(1, norm) * Math.PI * 0.5), 1.45);
      const isTen = i % 10 === 0;
      const isFive = i % 5 === 0;
      const tickH = isTen ? 5.2 : isFive ? 3.6 : 2.0;

      // 靠近透镜中心唯一焦点轻染钴蓝
      const distLens = Math.abs(tx - lensX);
      const focus = Math.exp(-(distLens * distLens) / 920);
      const baseAlpha = (isTen ? 0.24 : isFive ? 0.16 : 0.085) * edgeFade;
      const focusAlpha = focus * (isFive ? 0.52 : 0.28);

      if (focus > 0.12) {
        sctx.strokeStyle = `rgba(37, 99, 235, ${Math.min(0.68, baseAlpha + focusAlpha).toFixed(3)})`;
      } else {
        sctx.strokeStyle = `rgba(11, 14, 20, ${baseAlpha.toFixed(3)})`;
      }
      sctx.lineWidth = isTen ? 1.1 : 0.85;
      sctx.beginPath();
      sctx.moveTo(tx, baseLineY);
      sctx.lineTo(tx, baseLineY - tickH);
      sctx.stroke();
    }

    // 激活路由项底部的唯一钴蓝焦点定位细标
    const activeSlot = slots[activeIndex.value];
    if (activeSlot) {
      sctx.fillStyle = '#2563EB';
      sctx.beginPath();
      sctx.roundRect(activeSlot.cx - 8, height - 3.5, 16, 2, 1);
      sctx.fill();
    }

    // 绘制各模块清晰中文文字（让 WebGL2 透镜划过时折射真实文字笔画）
    sctx.font = '600 13px "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei UI", sans-serif';
    sctx.textAlign = 'center';
    sctx.textBaseline = 'middle';
    const textY = height * 0.47;

    props.items.forEach((item, idx) => {
      const slot = slots[idx];
      if (!slot) return;
      const isAct = idx === activeIndex.value;
      const isHov = idx === hoveredIndex.value;
      if (isAct) {
        sctx.fillStyle = item.ai ? '#2563EB' : '#0B0E14';
      } else if (isHov) {
        sctx.fillStyle = '#0B0E14';
      } else {
        sctx.fillStyle = '#525B6A';
      }
      sctx.fillText(item.label, slot.cx, textY);

      // PigBOT 专属精密冰蓝/钴蓝单点微标（不加花哨渐变胶囊）
      if (item.ai) {
        const textW = sctx.measureText(item.label).width;
        sctx.fillStyle = isAct ? '#2563EB' : '#7DD3FC';
        sctx.beginPath();
        sctx.arc(slot.cx + textW * 0.5 + 5.5, textY - 4, 2.1, 0, Math.PI * 2);
        sctx.fill();
      }
    });

    sctx.restore();
  };

  let rafId: number | null = null;
  let lastTime = performance.now();

  const tick = (now: number) => {
    const dt = Math.min(0.033, Math.max(0.001, (now - lastTime) / 1000));
    lastTime = now;

    const targetIdx = hoveredIndex.value !== null ? hoveredIndex.value : activeIndex.value;
    const goalSlot = slots[targetIdx] || slots[0];

    if (goalSlot) {
      if (reducedMotion) {
        lensX = goalSlot.cx;
        lensW = goalSlot.width;
        lensVx = 0;
        press = isPressed.value ? 1 : 0;
      } else {
        // 二阶欠阻尼弹簧（stiffness=210, damping=24.5）
        const k = 210;
        const c = 24.5;
        const ax = (goalSlot.cx - lensX) * k - lensVx * c;
        lensVx += ax * dt;
        lensX += lensVx * dt;

        const aw = (goalSlot.width - lensW) * 230 - lensVw * 26;
        lensVw += aw * dt;
        lensW += lensVw * dt;

        const goalPress = isPressed.value ? 1 : 0;
        const ap = (goalPress - press) * 280 - pressV * 24;
        pressV += ap * dt;
        press += pressV * dt;
      }
    }

    drawScene2D();

    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, sceneTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sceneCanvas);

    gl.useProgram(program);
    gl.bindVertexArray(vao);
    gl.uniform1i(uniforms.uScene, 0);
    gl.uniform2f(uniforms.uRes, canvas.width, canvas.height);
    gl.uniform2f(uniforms.uLensPos, lensX * dpr, height * 0.5 * dpr);
    gl.uniform2f(
      uniforms.uLensHalfSize,
      Math.max(24, lensW * 0.5) * dpr,
      Math.max(13, (height - 10) * 0.5) * dpr,
    );
    gl.uniform1f(uniforms.uLensRadius, Math.max(12, (height - 10) * 0.5) * dpr);
    gl.uniform2f(uniforms.uVelocity, lensVx * dpr, 0);
    gl.uniform1f(uniforms.uPress, Math.max(0, Math.min(1.2, press)));
    gl.drawArrays(gl.TRIANGLES, 0, 3);

    rafId = requestAnimationFrame(tick);
  };

  rafId = requestAnimationFrame(tick);

  cleanupFn = () => {
    if (rafId !== null) cancelAnimationFrame(rafId);
    ro?.disconnect();
    window.removeEventListener('resize', measureSlots);
    if (sceneTex) gl.deleteTexture(sceneTex);
    if (vao) gl.deleteVertexArray(vao);
    gl.deleteProgram(program);
  };
});

watch(
  () => [props.activePath, props.items.length],
  () => {
    void nextTick(() => measureFn?.());
  },
);

onBeforeUnmount(() => {
  cleanupFn?.();
});
</script>

<template>
  <nav
    ref="containerRef"
    aria-label="主导航"
    class="pointer-events-auto relative hidden xl:flex items-center gap-0.5 rounded-full p-1.5 overflow-hidden select-none apple-glass"
    @pointerleave="
      hoveredIndex = null;
      isPressed = false;
    "
  >
    <!-- WebGL2 光学透镜折射画布层 -->
    <canvas
      ref="glCanvasRef"
      aria-hidden="true"
      class="pointer-events-none absolute inset-0 w-full h-full block rounded-full"
      :class="glReady ? 'opacity-100' : 'opacity-0'"
    ></canvas>

    <!-- 语义化交互按钮层：WebGL2 激活时文字由光学画布渲染以获得真实透镜折射弯曲，同时完整保留无障碍与键盘焦点 -->
    <button
      v-for="(item, idx) in items"
      :key="item.id"
      :ref="(el) => setBtnRef(el, idx)"
      type="button"
      :aria-current="item.path === activePath ? 'page' : undefined"
      class="relative z-10 flex items-center justify-center px-3.5 2xl:px-4 py-2 rounded-full text-[13px] font-semibold whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:ring-[#2563EB]"
      :class="
        glReady
          ? 'text-transparent bg-transparent'
          : item.path === activePath
            ? 'bg-[#0B0E14] text-white shadow-sm'
            : 'text-[#525B6A] hover:text-[#0B0E14] hover:bg-black/[0.04]'
      "
      @pointerenter="hoveredIndex = idx"
      @pointerdown="isPressed = true"
      @pointerup="isPressed = false"
      @focus="hoveredIndex = idx"
      @blur="hoveredIndex = null"
      @click="emit('navigate', item.path)"
    >
      <span>{{ item.label }}</span>
    </button>
  </nav>
</template>
