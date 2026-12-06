<script setup lang="ts">
/**
 * DinggaoOpticalDial.vue — 定稿（Dinggao）蓝宝石球面表镜精密体征表盘
 * =========================================================================
 * - 物理参照物：腕表拱形蓝宝石球面表镜与精密测温表圈；
 * - 招牌动作：指针悬停二阶弹簧视差微倾 + 进度弧末端唯一冰蓝/钴蓝焦点点亮 + 静置 5.2s 呼吸微视差；
 * - 安全区硬约束：球面表镜折射弧率严格从 smoothstep(0.58, 1.0, rNorm) 起步，中心 58% 半径零畸变，
 *   逐字符定宽锁位渲染真实业务传感器读数，移动端绝不撞边。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';

const props = withDefaults(
  defineProps<{
    value: number;
    min?: number;
    max?: number;
    decimals?: number;
    unit?: string;
    label: string;
    sublabel?: string;
    placeholder?: string;
  }>(),
  {
    min: 36.0,
    max: 42.0,
    decimals: 1,
    unit: '°C',
    sublabel: '正常区间 38.0–39.5 °C',
    placeholder: '--',
  },
);

const wrapRef = ref<HTMLElement | null>(null);
const glCanvasRef = ref<HTMLCanvasElement | null>(null);

const normalizedProgress = computed(() => {
  if (!Number.isFinite(props.value) || props.value <= 0) return 0;
  return Math.max(0.02, Math.min(1, (props.value - props.min) / Math.max(1e-4, props.max - props.min)));
});

const formattedValue = computed(() => {
  if (!Number.isFinite(props.value) || props.value <= 0) return props.placeholder;
  return props.value.toFixed(props.decimals);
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
uniform vec2 uCenter;
uniform float uRadius;
uniform vec2 uTilt;

vec3 sampleScenePx(vec2 px) {
  vec2 uv = clamp(px / uRes, vec2(0.001), vec2(0.999));
  return texture(uScene, uv).rgb;
}

void main() {
  vec2 px = vec2(vUv.x * uRes.x, (1.0 - vUv.y) * uRes.y);
  vec3 col = sampleScenePx(px);

  vec2 lensCenter = uCenter + uTilt * 4.5;
  vec2 rel = px - lensCenter;
  float dist = length(rel);
  float d = dist - uRadius;

  // 双层表镜阴影（中性环境影 + 底部极淡钴蓝焦散冷影）
  float dAmb = length(px - (lensCenter + vec2(0.0, 6.5))) - uRadius;
  float amb = exp(-max(dAmb, 0.0) * 0.14) * 0.09 * (1.0 - smoothstep(-1.5, 0.0, d));

  float dCaust = length(px - (lensCenter + vec2(-uTilt.x * 3.0, 10.5))) - uRadius;
  float caust = exp(-max(dCaust, 0.0) * 0.16) * smoothstep(20.0, 0.0, max(dCaust, 0.0));

  col = mix(col, vec3(0.043, 0.055, 0.078), amb);
  col = mix(col, mix(col, vec3(0.145, 0.388, 0.922), 0.2), caust * 0.25 * smoothstep(-1.0, 5.0, d));

  float inside = 1.0 - smoothstep(-1.2, 0.8, d);
  if (inside > 0.001) {
    float rNorm = clamp(dist / max(uRadius, 1.0), 0.0, 1.0);
    // 严格遵守安全区规则：中心 58% 半径几乎零畸变，绝不干扰中心大读数
    float edgeCurve = smoothstep(0.58, 1.0, rNorm);
    float rimPow = pow(edgeCurve, 2.2);
    vec2 dir = dist > 1e-4 ? rel / dist : vec2(0.0, -1.0);

    vec2 offset = -dir * rimPow * 11.5 - rel * 0.025 * edgeCurve;
    float disp = 0.014 + rimPow * 0.055;

    vec3 gS = sampleScenePx(px + offset);
    vec3 rawDisp = vec3(
      sampleScenePx(px + offset * (1.0 - disp)).r,
      gS.g,
      sampleScenePx(px + offset * (1.0 + disp * 1.12)).b
    );
    vec3 glass = mix(gS, rawDisp, 0.62) * vec3(0.988, 0.995, 1.0);

    // 拱形蓝宝石表镜左上高光弧与右下冰蓝折射边
    vec3 N = normalize(vec3(dir * edgeCurve * 0.95, sqrt(max(0.1, 1.0 - edgeCurve * edgeCurve * 0.82))));
    vec3 L = normalize(vec3(-0.45 + uTilt.x * 0.25, -0.75 + uTilt.y * 0.25, 0.52));
    vec3 H = normalize(L + vec3(0.0, 0.0, 1.0));
    float spec = pow(max(dot(N, H), 0.0), 46.0) * (0.2 + 0.65 * rimPow);

    float rimRing = exp(-abs(uRadius - dist - 1.6) * 0.85);
    vec3 ice = vec3(0.490, 0.827, 0.988);
    vec3 cobalt = vec3(0.145, 0.388, 0.922);
    vec3 rimTint = mix(ice, cobalt, smoothstep(-0.4, 0.9, dir.y));

    glass += vec3(1.0) * spec * 0.65;
    glass = mix(glass, rimTint, rimRing * 0.34 * smoothstep(-0.1, 0.95, dir.y));
    glass = mix(glass, vec3(1.0), rimRing * 0.45 * smoothstep(0.1, -0.95, dir.y));
    glass = mix(glass, vec3(0.06, 0.09, 0.15), exp(-abs(uRadius - dist - 0.6) * 1.3) * 0.12);

    col = mix(col, glass, inside);
  }

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`;

let cleanupFn: (() => void) | null = null;

onMounted(() => {
  if (typeof window === 'undefined' || /jsdom/i.test(navigator.userAgent || '')) return;
  const wrap = wrapRef.value;
  const canvas = glCanvasRef.value;
  if (!wrap || !canvas) return;

  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const sceneCanvas = document.createElement('canvas');
  const sctx = sceneCanvas.getContext('2d', { alpha: false });
  if (!sctx) return;

  const gl = canvas.getContext('webgl2', { antialias: true, alpha: false });
  let program: WebGLProgram | null = null;
  let vao: WebGLVertexArrayObject | null = null;
  let sceneTex: WebGLTexture | null = null;
  let uniforms: Record<string, WebGLUniformLocation | null> = {};
  let fallback2d: CanvasRenderingContext2D | null = null;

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
      const p = gl.createProgram();
      if (p) {
        gl.attachShader(p, vs);
        gl.attachShader(p, fs);
        gl.linkProgram(p);
        if (gl.getProgramParameter(p, gl.LINK_STATUS)) {
          program = p;
          vao = gl.createVertexArray();
          sceneTex = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, sceneTex);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
          uniforms = {
            uScene: gl.getUniformLocation(p, 'uScene'),
            uRes: gl.getUniformLocation(p, 'uRes'),
            uCenter: gl.getUniformLocation(p, 'uCenter'),
            uRadius: gl.getUniformLocation(p, 'uRadius'),
            uTilt: gl.getUniformLocation(p, 'uTilt'),
          };
        }
      }
      gl.deleteShader(vs);
      gl.deleteShader(fs);
    }
  }

  if (!program) {
    fallback2d = canvas.getContext('2d');
  }

  let size = 186;
  let dpr = Math.min(window.devicePixelRatio || 1, 2);

  const resize = () => {
    const rect = wrap.getBoundingClientRect();
    size = Math.max(152, Math.min(206, Math.round(rect.width || 186)));
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    const px = Math.round(size * dpr);
    canvas.width = px;
    canvas.height = px;
    sceneCanvas.width = px;
    sceneCanvas.height = px;
    if (gl && program) gl.viewport(0, 0, px, px);
  };

  resize();
  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(resize) : null;
  ro?.observe(wrap);

  let tiltX = 0;
  let tiltY = 0;
  let tiltVx = 0;
  let tiltVy = 0;
  let goalX = 0;
  let goalY = 0;
  let isHovering = false;
  let lastInteractSec = -10;
  let loopPhase = 0.25;
  let animProg = normalizedProgress.value;

  const onMove = (e: PointerEvent) => {
    const r = canvas.getBoundingClientRect();
    goalX = Math.max(-1, Math.min(1, ((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * 2));
    goalY = Math.max(-1, Math.min(1, ((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * 2));
    isHovering = true;
    lastInteractSec = performance.now() * 0.001;
  };

  const onLeave = () => {
    isHovering = false;
    goalX = 0;
    goalY = 0;
  };

  canvas.addEventListener('pointermove', onMove, { passive: true });
  canvas.addEventListener('pointerleave', onLeave, { passive: true });

  const drawDial2D = (cx: number, cy: number, outerR: number, glassR: number) => {
    sctx.save();
    sctx.scale(dpr, dpr);

    // 纯白光学面板底色
    sctx.fillStyle = '#FFFFFF';
    sctx.fillRect(0, 0, size, size);

    // 270° 开口逢 5 精密放射刻度环（从 135° 到 405°）
    const startDeg = 135;
    const sweepDeg = 270;
    const totalTicks = 40;
    const activeTickFloat = animProg * totalTicks;

    for (let i = 0; i <= totalTicks; i++) {
      const deg = startDeg + (i / totalTicks) * sweepDeg;
      const rad = (deg * Math.PI) / 180;
      const isTen = i % 10 === 0;
      const isFive = i % 5 === 0;
      const innerLen = isTen ? 9.5 : isFive ? 6.8 : 4.0;
      const rOut = outerR;
      const rIn = outerR - innerLen;

      const distTip = Math.abs(i - activeTickFloat);
      const tipFocus = animProg > 0.02 ? Math.exp(-(distTip * distTip) / 3.2) : 0;
      const passed = i <= activeTickFloat && animProg > 0.02;

      if (tipFocus > 0.16) {
        // 唯一焦点：仅在当前进度弧末端点亮冰蓝 -> 钴蓝
        sctx.strokeStyle = `rgba(37, 99, 235, ${Math.min(0.95, 0.35 + tipFocus * 0.65).toFixed(3)})`;
      } else if (passed) {
        sctx.strokeStyle = isFive ? 'rgba(11, 14, 20, 0.62)' : 'rgba(11, 14, 20, 0.32)';
      } else {
        sctx.strokeStyle = isTen
          ? 'rgba(11, 14, 20, 0.24)'
          : isFive
            ? 'rgba(11, 14, 20, 0.16)'
            : 'rgba(11, 14, 20, 0.085)';
      }

      sctx.lineWidth = isTen ? 1.45 : isFive ? 1.15 : 0.9;
      sctx.beginPath();
      sctx.moveTo(cx + Math.cos(rad) * rIn, cy + Math.sin(rad) * rIn);
      sctx.lineTo(cx + Math.cos(rad) * rOut, cy + Math.sin(rad) * rOut);
      sctx.stroke();

      // 逢 5 微定位圆点
      if (isFive && !isTen) {
        sctx.fillStyle = passed ? 'rgba(11, 14, 20, 0.42)' : 'rgba(11, 14, 20, 0.15)';
        sctx.beginPath();
        sctx.arc(cx + Math.cos(rad) * (rOut + 3.2), cy + Math.sin(rad) * (rOut + 3.2), 1.2, 0, Math.PI * 2);
        sctx.fill();
      }
    }

    // 进度弧末端唯一焦点亮珠（冰蓝芯 + 钴蓝环）
    if (animProg > 0.02) {
      const tipRad = ((startDeg + animProg * sweepDeg) * Math.PI) / 180;
      const tipR = outerR - 4.5;
      const tx = cx + Math.cos(tipRad) * tipR;
      const ty = cy + Math.sin(tipRad) * tipR;

      const glow = sctx.createRadialGradient(tx, ty, 0.5, tx, ty, 9);
      glow.addColorStop(0, 'rgba(125, 211, 252, 0.85)');
      glow.addColorStop(0.5, 'rgba(37, 99, 235, 0.35)');
      glow.addColorStop(1, 'rgba(37, 99, 235, 0)');
      sctx.fillStyle = glow;
      sctx.beginPath();
      sctx.arc(tx, ty, 9, 0, Math.PI * 2);
      sctx.fill();

      sctx.fillStyle = '#2563EB';
      sctx.beginPath();
      sctx.arc(tx, ty, 2.8, 0, Math.PI * 2);
      sctx.fill();
    }

    // 中心安全区（<= 0.58 * glassR）内排版逐字符定宽锁位读数
    const mainFont = Math.round(glassR * 0.42);
    const valStr = formattedValue.value;
    sctx.font = `600 ${mainFont}px "SF Mono", "JetBrains Mono", ui-monospace, Consolas, monospace`;
    const charW = sctx.measureText('0').width;
    const chars = Array.from(valStr);
    const widths = chars.map((ch) => (ch === '.' ? charW * 0.48 : ch === '-' ? charW * 0.65 : charW));
    const numW = widths.reduce((a, b) => a + b, 0);

    // 白底径向柔光兜底
    const halo = sctx.createRadialGradient(cx, cy - 2, 4, cx, cy - 2, glassR * 0.68);
    halo.addColorStop(0, 'rgba(255,255,255,0.96)');
    halo.addColorStop(1, 'rgba(255,255,255,0)');
    sctx.fillStyle = halo;
    sctx.beginPath();
    sctx.arc(cx, cy, glassR * 0.7, 0, Math.PI * 2);
    sctx.fill();

    let curX = cx - numW * 0.5;
    sctx.textAlign = 'center';
    sctx.textBaseline = 'middle';
    const numY = cy - glassR * 0.08;
    let passedDot = false;
    chars.forEach((ch, idx) => {
      if (ch === '.') passedDot = true;
      sctx.fillStyle = passedDot && ch !== '.' ? '#2563EB' : '#0B0E14';
      sctx.fillText(ch, curX + widths[idx] * 0.5, numY);
      curX += widths[idx];
    });

    // 单位与紧凑副标题严格收纳在中心安全区内
    sctx.font = `600 ${Math.max(10, Math.round(glassR * 0.165))}px "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif`;
    sctx.fillStyle = '#525B6A';
    sctx.fillText(`${props.label} (${props.unit})`, cx, cy + glassR * 0.27);

    sctx.restore();
  };

  let rafId: number | null = null;
  let lastTime = performance.now();

  const loop = (now: number) => {
    const dt = Math.min(0.033, Math.max(0.001, (now - lastTime) / 1000));
    lastTime = now;
    const nowSec = now * 0.001;

    if (!reducedMotion && !isHovering && nowSec - lastInteractSec > 2.2) {
      loopPhase = (loopPhase + dt / 5.2) % 1;
      const p = loopPhase * Math.PI * 2;
      goalX = ((Math.sin(p) + 0.14 * Math.sin(3 * p)) / 1.05) * 0.55;
      goalY = Math.cos(p) * 0.45;
    }

    const k = isHovering ? 210 : 95;
    const c = isHovering ? 24.5 : 17.5;
    tiltVx += ((goalX - tiltX) * k - tiltVx * c) * dt;
    tiltVy += ((goalY - tiltY) * k - tiltVy * c) * dt;
    tiltX += tiltVx * dt;
    tiltY += tiltVy * dt;

    animProg += (normalizedProgress.value - animProg) * (1 - Math.exp(-10 * dt));

    const cx = size * 0.5;
    const cy = size * 0.52;
    const outerR = size * 0.43;
    const glassR = size * 0.34;

    drawDial2D(cx, cy, outerR, glassR);

    if (gl && program && vao && sceneTex) {
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, sceneTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sceneCanvas);

      gl.useProgram(program);
      gl.bindVertexArray(vao);
      gl.uniform1i(uniforms.uScene, 0);
      gl.uniform2f(uniforms.uRes, canvas.width, canvas.height);
      gl.uniform2f(uniforms.uCenter, cx * dpr, cy * dpr);
      gl.uniform1f(uniforms.uRadius, glassR * dpr);
      gl.uniform2f(uniforms.uTilt, tiltX, tiltY);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else if (fallback2d) {
      fallback2d.clearRect(0, 0, canvas.width, canvas.height);
      fallback2d.drawImage(sceneCanvas, 0, 0);
    }

    if (!reducedMotion) {
      rafId = requestAnimationFrame(loop);
    }
  };

  rafId = requestAnimationFrame(loop);

  cleanupFn = () => {
    if (rafId !== null) cancelAnimationFrame(rafId);
    ro?.disconnect();
    canvas.removeEventListener('pointermove', onMove);
    canvas.removeEventListener('pointerleave', onLeave);
    if (gl && program) {
      if (sceneTex) gl.deleteTexture(sceneTex);
      if (vao) gl.deleteVertexArray(vao);
      gl.deleteProgram(program);
    }
  };
});

onBeforeUnmount(() => {
  cleanupFn?.();
});
</script>

<template>
  <div ref="wrapRef" class="flex flex-col items-center justify-center">
    <canvas
      ref="glCanvasRef"
      class="w-[168px] h-[168px] sm:w-[182px] sm:h-[182px] block rounded-full select-none"
      :aria-label="`${label}: ${formattedValue} ${unit}`"
    ></canvas>
    <p v-if="sublabel" class="section-note text-center -mt-1 whitespace-nowrap">
      {{ sublabel }}
    </p>
  </div>
</template>
