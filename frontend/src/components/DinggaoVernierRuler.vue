<script setup lang="ts">
/**
 * DinggaoVernierRuler.vue — 定稿（Dinggao）精密磁力游标刻度尺控制器
 * =========================================================================
 * - 物理参照物：瑞士机械游标卡尺 / 相机镜头阻尼调校环；
 * - 招牌动作：拖拽/滚轮惯性滑行 + 低速自动磁吸齿槽 + 越界橡皮筋回弹 + 方向键步进；
 * - 视觉约束：逢 5 加长加亮配微定位圆点、逢 10 加长标等宽数、两端平滑余弦指数渐隐、
 *   中央主针唯一点亮冰蓝 #7DD3FC -> 钴蓝 #2563EB，读数逐字符定宽锁位零左右晃动。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue';

const props = withDefaults(
  defineProps<{
    modelValue: number;
    min?: number;
    max?: number;
    step?: number;
    decimals?: number;
    unit?: string;
    label?: string;
    disabled?: boolean;
    tone?: 'light' | 'dark';
  }>(),
  {
    min: 0,
    max: 100,
    step: 1,
    decimals: 0,
    unit: '%',
    label: '输出调节',
    disabled: false,
    tone: 'light',
  },
);

const emit = defineEmits<{
  (e: 'update:modelValue', val: number): void;
  (e: 'change', val: number): void;
}>();

const wrapRef = ref<HTMLElement | null>(null);
const canvasRef = ref<HTMLCanvasElement | null>(null);

let internalValue = props.modelValue;
let displayValue = props.modelValue;
let velocity = 0;
let dragging = false;
let lastPointerX = 0;
let lastMoveTime = 0;
let pulseEnergy = 0;
let lastTickIndex: number | null = null;
let lastEmittedRounded = props.modelValue;

watch(
  () => props.modelValue,
  (nextVal) => {
    if (!dragging && Math.abs(nextVal - internalValue) > props.step * 0.25) {
      internalValue = nextVal;
      lastEmittedRounded = nextVal;
    }
  },
);

function clampAndSnap(raw: number): number {
  const clamped = Math.min(props.max, Math.max(props.min, raw));
  const factor = Math.pow(10, props.decimals);
  const snapped = Math.round(clamped / props.step) * props.step;
  return Math.round(snapped * factor) / factor;
}

function emitIfChanged(raw: number, forceFinal = false) {
  const rounded = clampAndSnap(raw);
  if (rounded !== lastEmittedRounded) {
    lastEmittedRounded = rounded;
    emit('update:modelValue', rounded);
    if (forceFinal) emit('change', rounded);
  } else if (forceFinal) {
    emit('change', rounded);
  }
}

function stepByKey(dir: number) {
  if (props.disabled) return;
  const next = clampAndSnap(internalValue + dir * props.step);
  internalValue = next;
  velocity = 0;
  pulseEnergy = Math.min(1, pulseEnergy + 0.45);
  emitIfChanged(next, true);
}

function onKeyDown(e: KeyboardEvent) {
  if (props.disabled) return;
  if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') {
    e.preventDefault();
    stepByKey(-1);
  } else if (e.key === 'ArrowRight' || e.key === 'ArrowUp') {
    e.preventDefault();
    stepByKey(1);
  }
}

let cleanupFn: (() => void) | null = null;

onMounted(() => {
  if (typeof window === 'undefined' || /jsdom/i.test(navigator.userAgent || '')) return;
  const wrap = wrapRef.value;
  const canvas = canvasRef.value;
  if (!wrap || !canvas) return;

  const ctx = canvas.getContext('2d');
  if (!ctx) return;

  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  let width = 260;
  let height = 74;
  let dpr = Math.min(window.devicePixelRatio || 1, 2);

  const pxPerStep = () => Math.max(7.5, Math.min(13, width / 26));

  const resize = () => {
    const rect = wrap.getBoundingClientRect();
    if (rect.width < 40) return;
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    width = Math.round(rect.width);
    height = 74;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
  };

  resize();
  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(resize) : null;
  ro?.observe(wrap);
  window.addEventListener('resize', resize, { passive: true });

  const onPointerDown = (e: PointerEvent) => {
    if (props.disabled) return;
    dragging = true;
    velocity = 0;
    lastPointerX = e.clientX;
    lastMoveTime = performance.now();
    canvas.setPointerCapture?.(e.pointerId);
  };

  const onPointerMove = (e: PointerEvent) => {
    if (!dragging || props.disabled) return;
    const now = performance.now();
    const dx = e.clientX - lastPointerX;
    const dtMs = Math.max(4, now - lastMoveTime);
    lastPointerX = e.clientX;
    lastMoveTime = now;

    const unitPerPx = props.step / pxPerStep();
    // 拖拽标尺方向：向右拖标尺则刻度往小数值推，向左拖往大数值推；但直观滑块调节采用向右拖增大/亦可自然联动
    // 此处采用符合仪器调校直觉的阻尼映射：向右滑增加读数，向左滑减小读数
    const deltaVal = dx * unitPerPx * 1.15;
    let resist = 1.0;
    if (internalValue < props.min || internalValue > props.max) {
      resist = 0.28; // 越界橡皮筋阻力
    }
    internalValue += deltaVal * resist;
    velocity = (deltaVal / (dtMs * 0.001)) * 0.65;
    emitIfChanged(internalValue, false);
  };

  const endDrag = (e: PointerEvent) => {
    if (!dragging) return;
    dragging = false;
    try {
      canvas.releasePointerCapture?.(e.pointerId);
    } catch {
      // ignore
    }
    emitIfChanged(internalValue, true);
  };

  const onWheel = (e: WheelEvent) => {
    if (props.disabled) return;
    e.preventDefault();
    const dir = e.deltaY > 0 ? -1 : 1;
    velocity += dir * props.step * 5.5;
  };

  canvas.addEventListener('pointerdown', onPointerDown);
  canvas.addEventListener('pointermove', onPointerMove);
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);
  canvas.addEventListener('wheel', onWheel, { passive: false });

  // 定稿规范 5.1：逐字符定宽锁位绘制 + 径向光晕兜底，杜绝跳数晃动
  const drawLockedReadout = (text: string, unitStr: string, rightX: number, cy: number, isDark: boolean) => {
    const fontSize = 15;
    ctx.save();
    ctx.font = `600 ${fontSize}px "SF Mono", "JetBrains Mono", ui-monospace, Consolas, monospace`;
    const charW = ctx.measureText('0').width;
    const chars = Array.from(text);
    const widths = chars.map((ch) =>
      ch === '.' ? charW * 0.48 : ch === '+' || ch === '-' ? charW * 0.72 : charW,
    );
    const numW = widths.reduce((a, b) => a + b, 0);

    ctx.font = `500 11px "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif`;
    const unitW = unitStr ? ctx.measureText(unitStr).width + 3 : 0;
    const totalW = numW + unitW;
    const cx = rightX - totalW * 0.5;

    const halo = ctx.createRadialGradient(cx, cy, 2, cx, cy, totalW * 0.85);
    halo.addColorStop(0, isDark ? 'rgba(5, 6, 8, 0.9)' : 'rgba(255, 255, 255, 0.92)');
    halo.addColorStop(1, isDark ? 'rgba(5, 6, 8, 0)' : 'rgba(255, 255, 255, 0)');
    ctx.fillStyle = halo;
    ctx.fillRect(rightX - totalW - 8, cy - fontSize, totalW + 16, fontSize * 2);

    ctx.font = `600 ${fontSize}px "SF Mono", "JetBrains Mono", ui-monospace, Consolas, monospace`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';

    let x = rightX - totalW;
    chars.forEach((ch, i) => {
      ctx.fillStyle = props.disabled
        ? isDark
          ? 'rgba(255,255,255,0.4)'
          : '#8B95A5'
        : isDark
          ? '#F8FAFC'
          : '#0B0E14';
      ctx.fillText(ch, x + widths[i] * 0.5, cy);
      x += widths[i];
    });

    if (unitStr) {
      ctx.font = `500 11px "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif`;
      ctx.textAlign = 'left';
      ctx.fillStyle = isDark ? 'rgba(255,255,255,0.58)' : '#525B6A';
      ctx.fillText(unitStr, x + 3, cy + 0.5);
    }
    ctx.restore();
  };

  let rafId: number | null = null;
  let lastTime = performance.now();

  const render = (now: number) => {
    const dt = Math.min(0.033, Math.max(0.001, (now - lastTime) / 1000));
    lastTime = now;

    if (!dragging) {
      if (reducedMotion) {
        velocity = 0;
        internalValue = clampAndSnap(internalValue);
      } else {
        // 惯性指数摩擦衰减
        velocity *= Math.exp(-5.2 * dt);
        internalValue += velocity * dt;

        // 低速自动磁力吸合到最近精细齿槽
        if (Math.abs(velocity) / Math.max(props.step, 1e-4) < 3.0) {
          const nearest = Math.round(internalValue / props.step) * props.step;
          internalValue += (nearest - internalValue) * (1 - Math.exp(-12.0 * dt));
        }

        // 越界橡皮筋柔和回弹
        if (internalValue < props.min) {
          internalValue += (props.min - internalValue) * (1 - Math.exp(-18 * dt));
          velocity *= 0.42;
        } else if (internalValue > props.max) {
          internalValue -= (internalValue - props.max) * (1 - Math.exp(-18 * dt));
          velocity *= 0.42;
        }

        if (Math.abs(velocity) > props.step * 0.15) {
          emitIfChanged(internalValue, false);
        }
      }
    }

    displayValue += (internalValue - displayValue) * (1 - Math.exp(-22 * dt));
    pulseEnergy *= Math.exp(-8.5 * dt);

    const curTickIdx = Math.round(displayValue / props.step);
    if (lastTickIndex !== null && curTickIdx !== lastTickIndex) {
      const isMajor = curTickIdx % 5 === 0;
      pulseEnergy = Math.min(1, pulseEnergy + (isMajor ? 0.55 : 0.2));
    }
    lastTickIndex = curTickIdx;

    const isDark = props.tone === 'dark';
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, width, height);

    // 导轨凹槽光学底盘
    const trackY = 26;
    const trackH = 44;
    ctx.fillStyle = isDark ? '#07090E' : '#F4F6F9';
    ctx.beginPath();
    ctx.roundRect(0, trackY, width, trackH, 12);
    ctx.fill();

    ctx.strokeStyle = isDark ? 'rgba(255,255,255,0.09)' : 'rgba(11, 14, 20, 0.075)';
    ctx.lineWidth = 1;
    ctx.stroke();

    // 顶栏标签与逐位锁死读数
    ctx.font = '600 12px "Inter", -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif';
    ctx.fillStyle = isDark ? 'rgba(255,255,255,0.68)' : '#525B6A';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(props.label, 2, 11);

    const clampedShow = Math.min(props.max, Math.max(props.min, displayValue));
    drawLockedReadout(clampedShow.toFixed(props.decimals), props.unit, width - 2, 11, isDark);

    // 裁剪导轨内部区域绘制精密逢 5 / 逢 10 刻度与中央光学微焦散
    ctx.save();
    ctx.beginPath();
    ctx.roundRect(1, trackY + 1, width - 2, trackH - 2, 11);
    ctx.clip();

    const cx = width * 0.5;
    const cy = trackY + trackH * 0.5;
    const stepPx = pxPerStep();
    const spanHalf = width * 0.48;

    // 中央唯一焦点微焦散光斑（冰蓝 -> 钴蓝，克制收敛）
    if (!props.disabled) {
      const glow = ctx.createRadialGradient(cx, cy + 4, 2, cx, cy + 4, 54);
      glow.addColorStop(0, `rgba(125, 211, 252, ${(0.14 + pulseEnergy * 0.1).toFixed(3)})`);
      glow.addColorStop(0.5, `rgba(37, 99, 235, ${(0.06 + pulseEnergy * 0.05).toFixed(3)})`);
      glow.addColorStop(1, 'rgba(37, 99, 235, 0)');
      ctx.fillStyle = glow;
      ctx.fillRect(cx - 60, trackY, 120, trackH);
    }

    const minIndex = Math.round(props.min / props.step);
    const maxIndex = Math.round(props.max / props.step);
    const centerIndexFloat = displayValue / props.step;
    const visibleSteps = Math.ceil(spanHalf / stepPx) + 2;
    const startIdx = Math.max(minIndex, Math.floor(centerIndexFloat - visibleSteps));
    const endIdx = Math.min(maxIndex, Math.ceil(centerIndexFloat + visibleSteps));

    ctx.font = '500 9.5px "SF Mono", "JetBrains Mono", ui-monospace, monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'bottom';

    const bottomBaseY = trackY + trackH - 4;

    for (let idx = startIdx; idx <= endIdx; idx++) {
      const dx = (idx - centerIndexFloat) * stepPx;
      const absNorm = Math.abs(dx) / spanHalf;
      if (absNorm >= 1) continue;

      // 定稿规范 5.2：两端平滑余弦包络渐隐 + 中心 ±2 格聚焦染亮
      const edgeFade = Math.pow(Math.cos(absNorm * Math.PI * 0.5), 1.65);
      const focus = props.disabled ? 0 : Math.exp(-(dx * dx) / (stepPx * stepPx * 4.8));

      const relIdx = idx - minIndex;
      const isTen = relIdx % 10 === 0;
      const isFive = relIdx % 5 === 0;
      const tickH = isTen ? 18 : isFive ? 12.5 : 6.8;

      const x = cx + dx;
      const baseAlpha = isDark
        ? (isTen ? 0.52 : isFive ? 0.38 : 0.22) * edgeFade
        : (isTen ? 0.44 : isFive ? 0.3 : 0.15) * edgeFade;

      if (focus > 0.12) {
        const mixA = Math.min(0.92, baseAlpha + focus * 0.65);
        ctx.strokeStyle = `rgba(37, 99, 235, ${mixA.toFixed(3)})`;
      } else {
        ctx.strokeStyle = isDark
          ? `rgba(241, 245, 249, ${baseAlpha.toFixed(3)})`
          : `rgba(11, 14, 20, ${baseAlpha.toFixed(3)})`;
      }

      ctx.lineWidth = isTen ? 1.35 : isFive ? 1.1 : 0.9;
      ctx.beginPath();
      ctx.moveTo(x, bottomBaseY);
      ctx.lineTo(x, bottomBaseY - tickH);
      ctx.stroke();

      // 逢 5 补微定位圆点（1.35px）
      if (isFive && !isTen) {
        ctx.fillStyle =
          focus > 0.15
            ? `rgba(37, 99, 235, ${(0.55 * edgeFade + focus * 0.4).toFixed(3)})`
            : isDark
              ? `rgba(241, 245, 249, ${(0.38 * edgeFade).toFixed(3)})`
              : `rgba(11, 14, 20, ${(0.28 * edgeFade).toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(x, bottomBaseY - tickH - 2.6, 1.35, 0, Math.PI * 2);
        ctx.fill();
      }

      // 逢 10 标等宽刻度读数
      if (isTen) {
        const tickVal = (idx * props.step).toFixed(props.decimals);
        ctx.fillStyle = isDark
          ? `rgba(226, 232, 240, ${(0.82 * edgeFade).toFixed(3)})`
          : `rgba(82, 91, 106, ${(0.82 * edgeFade).toFixed(3)})`;
        ctx.fillText(tickVal, x, bottomBaseY - tickH - 2.5);
      }
    }

    // 中央游标主针（唯一冰蓝 #7DD3FC -> 钴蓝 #2563EB 焦点）
    const needleGrad = ctx.createLinearGradient(cx, trackY + 3, cx, trackY + trackH - 2);
    if (props.disabled) {
      needleGrad.addColorStop(0, '#94A3B8');
      needleGrad.addColorStop(1, '#64748B');
    } else {
      needleGrad.addColorStop(0, '#7DD3FC');
      needleGrad.addColorStop(0.45, '#2563EB');
      needleGrad.addColorStop(1, '#1D4ED8');
    }
    ctx.strokeStyle = needleGrad;
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(cx, trackY + 4);
    ctx.lineTo(cx, trackY + trackH - 2);
    ctx.stroke();

    // 顶部倒三角精密游标卡头
    ctx.fillStyle = props.disabled ? '#94A3B8' : '#2563EB';
    ctx.beginPath();
    ctx.moveTo(cx - 4, trackY + 1);
    ctx.lineTo(cx + 4, trackY + 1);
    ctx.lineTo(cx, trackY + 6.5);
    ctx.closePath();
    ctx.fill();

    ctx.restore();
    ctx.restore();

    rafId = requestAnimationFrame(render);
  };

  rafId = requestAnimationFrame(render);

  cleanupFn = () => {
    if (rafId !== null) cancelAnimationFrame(rafId);
    ro?.disconnect();
    window.removeEventListener('resize', resize);
    canvas.removeEventListener('pointerdown', onPointerDown);
    canvas.removeEventListener('pointermove', onPointerMove);
    canvas.removeEventListener('pointerup', endDrag);
    canvas.removeEventListener('pointercancel', endDrag);
    canvas.removeEventListener('wheel', onWheel);
  };
});

onBeforeUnmount(() => {
  cleanupFn?.();
});
</script>

<template>
  <div
    ref="wrapRef"
    role="slider"
    tabindex="0"
    :aria-label="label"
    :aria-valuemin="min"
    :aria-valuemax="max"
    :aria-valuenow="modelValue"
    :aria-disabled="disabled"
    class="w-full select-none outline-none focus-visible:ring-2 focus-visible:ring-[#2563EB] rounded-xl"
    :class="disabled ? 'opacity-65 cursor-not-allowed' : 'cursor-ew-resize'"
    @keydown="onKeyDown"
  >
    <canvas ref="canvasRef" class="w-full h-[74px] block touch-none"></canvas>
  </div>
</template>
