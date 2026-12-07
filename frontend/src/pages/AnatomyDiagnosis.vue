<script setup lang="ts">
/**
 * AnatomyDiagnosis.vue — 致敬 Prägen Hätlen 奢华制表美学的极简滚轮爆炸与浮动引线全息诊断画卷
 * =========================================================================================
 * - 极少字、90% 深空碳黑负空间留白 (#0A0C10)，彻底摒弃后台式密集侧边栏；
 * - 阻尼虚拟滚轮驱动 (Damped Virtual Scroll)：开场工程蓝图校准 -> 活体高反差雕塑 -> 42° 机芯爆炸；
 * - 3D 锚点实时屏幕投射 + 弹簧物理阻尼滞后追踪 (Spring-Damped Leader Lines) + 字符机械解码动效 (`[+]` Callouts)。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import AnatomyPig3D, {
  type AnatomySystemId,
  type PigPartId,
  type ProjectedAnchor,
} from '../components/AnatomyPig3D.vue';

const route = useRoute();
const router = useRouter();

// 开场 0.9s 精密蓝图校准动画 (致敬 Prägen 图 1 Blueprint Wireframe Intro)
const introBlueprint = ref(true);

// 物理阻尼平滑滚轮状态 (0..1)、瞬时滚动速度与失重呼吸时钟 (驱动文字流体惯性浮动！)
const rawScroll = ref(0.88); // 默认落在最惊艳的机芯层析展开态，同时支持滚轮上下全行程把玩！
const smoothScroll = ref(0.88);
const scrollVelocity = ref(0);
const floatClock = ref(0);
const pointerNorm = reactive({ x: 0, y: 0 });

const focusedOrganKey = ref<string | null>(null);
const skinGhostVisible = ref(true);

const visibleSystems = computed<AnatomySystemId[]>(() =>
  skinGhostVisible.value
    ? ['skin', 'skeletal', 'cardiovascular', 'respiratory', 'digestive', 'neural', 'renal']
    : ['skeletal', 'cardiovascular', 'respiratory', 'digestive', 'neural', 'renal'],
);

interface MinimalCaseSpec {
  pigId: string;
  tag: string;
  part: PigPartId;
  alertOrgans: string[];
  organMetrics: Record<string, string>;
  issueTitle: string;
}

const CASES: MinimalCaseSpec[] = [
  {
    pigId: 'PIG-023',
    tag: '胸膜应激',
    part: 'thorax',
    alertOrgans: ['organ_lungs', 'organ_heart'],
    issueTitle: '疑似传染性胸膜肺炎',
    organMetrics: {
      organ_lungs: 'RESP 41/MIN · NH3 14.2PPM [ALERT]',
      organ_heart: 'HR 108 BPM · 代偿性搏动亢进',
      skel_skull: 'TEMP 39.4 °C · 鼻腔通畅',
      skel_axial: '15 PAIRS RIBS · 胸膜摩擦微痛',
      organ_liver: 'HEPATIC INDEX 95.8 · NOMINAL',
      organ_intestines: 'FCR 1.54 · 蠕动正常',
      organ_kidneys: 'RENAL FLOW 7.4L/D · NOMINAL',
    },
  },
  {
    pigId: 'PIG-089',
    tag: '回肠异常',
    part: 'abdomen',
    alertOrgans: ['organ_intestines', 'organ_stomach'],
    issueTitle: '急性增生性回肠炎预警',
    organMetrics: {
      organ_intestines: 'INTAKE -24% · 螺旋结肠黏膜应激 [ALERT]',
      organ_liver: 'BILE FLOW · 轻度代谢负荷',
      organ_lungs: 'RESP 23/MIN · NOMINAL',
      organ_heart: 'HR 76 BPM · SINUS RHYTHM',
      skel_skull: 'TEMP 38.9 °C · NOMINAL',
      skel_axial: 'BACKFAT 24.1 MM · NOMINAL',
      organ_kidneys: 'HYDRATION · 饮水频次偏高',
    },
  },
  {
    pigId: 'PIG-001',
    tag: '稽留高热',
    part: 'head',
    alertOrgans: ['organ_brain', 'skel_skull'],
    issueTitle: '持续稽留高热 40.8°C',
    organMetrics: {
      skel_skull: 'EAR TAG 40.8 °C · 一级高热锁定 [ALERT]',
      organ_lungs: 'RESP 34/MIN · 热性喘息',
      organ_heart: 'HR 112 BPM · 颈动脉亢进',
      skel_axial: 'POSTURE · 嗜睡微弓背',
      organ_liver: 'METABOLIC · 热应激态',
      organ_intestines: 'INTAKE 1.6 KG/D · 减退',
      organ_kidneys: 'URINARY · 浓缩倾向',
    },
  },
  {
    pigId: 'PIG-003',
    tag: '后肢跛行',
    part: 'limbs',
    alertOrgans: ['skel_limbs', 'skel_axial'],
    issueTitle: '后肢行走步态跛行 38.6°C',
    organMetrics: {
      skel_skull: 'EAR TAG 38.6 °C · NOMINAL',
      organ_lungs: 'RESP 24/MIN · NOMINAL',
      organ_heart: 'HR 78 BPM · NOMINAL',
      skel_axial: 'GAIT SYMMETRY 62% · 后肢负重偏移 [ALERT]',
      organ_liver: 'HEPATIC INDEX 96.4 · NOMINAL',
      organ_intestines: 'FCR 1.53 · NOMINAL',
      organ_kidneys: 'RENAL · NOMINAL',
    },
  },
  {
    pigId: 'PIG-008',
    tag: '体征正常',
    part: 'dorsal',
    alertOrgans: [],
    issueTitle: '金华两头乌标准生理基线',
    organMetrics: {
      skel_skull: 'EAR TAG 38.6 °C · NOMINAL',
      organ_lungs: 'RESP 22/MIN · CLEAR ALVEOLI',
      organ_heart: 'HR 74 BPM · LUB-DUB NOMINAL',
      skel_axial: 'BACKFAT 24.8 MM · GRADE A',
      organ_liver: 'HEPATIC INDEX 98.2 · OPTIMAL',
      organ_intestines: 'FCR 1.50:1 · SPIRAL INTACT',
      organ_kidneys: 'RENAL 7.8 L/D · BALANCED',
    },
  },
];

const initialPigId = typeof route.query.pigId === 'string' ? route.query.pigId.trim().toUpperCase() : '';
const activeCaseId = ref(
  CASES.some((c) => c.pigId === initialPigId) ? initialPigId : 'PIG-001',
);
const activeCase = computed(() => CASES.find((c) => c.pigId === activeCaseId.value) || CASES[0]);
const activeAlertParts = computed<PigPartId[]>(() =>
  activeCase.value.alertOrgans.length ? [activeCase.value.part] : [],
);

// 字符级机械乱码解码动效 (Character Scramble Decode — 赋予极简微字灵动的瑞士数字精密感)
const SCRAMBLE_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/:·';
const displayTexts = reactive<Record<string, string>>({});
const scrambleTimers = new Map<string, ReturnType<typeof setInterval>>();

function triggerTextScramble(key: string, finalStr: string) {
  const prev = scrambleTimers.get(key);
  if (prev) clearInterval(prev);
  let step = 0;
  const totalSteps = 10;
  const timer = setInterval(() => {
    step++;
    if (step >= totalSteps) {
      displayTexts[key] = finalStr;
      clearInterval(timer);
      scrambleTimers.delete(key);
      return;
    }
    const revealed = Math.floor((step / totalSteps) * finalStr.length);
    let out = finalStr.slice(0, revealed);
    for (let i = revealed; i < finalStr.length; i++) {
      const ch = finalStr[i];
      out += ch === ' ' ? ' ' : SCRAMBLE_CHARS[(step * 7 + i * 13) % SCRAMBLE_CHARS.length];
    }
    displayTexts[key] = out;
  }, 28);
  scrambleTimers.set(key, timer);
}

// 弹簧阻尼物理追踪的 3D 引出线浮动节点
interface DampedCallout {
  key: string;
  order: number;
  partId: PigPartId;
  label: string;
  enLabel: string;
  side: 'left' | 'right';
  targetX: number;
  targetY: number;
  curX: number;
  curY: number;
  velX: number;
  velY: number;
  endY: number;
  isAlert: boolean;
  visible: boolean;
  stiffness: number;
}

const calloutMap = reactive<Record<string, DampedCallout>>({});
const calloutsVisible = computed(() => smoothScroll.value > 0.36 && !introBlueprint.value);

watch(calloutsVisible, (vis) => {
  if (vis) {
    Object.values(calloutMap).forEach((c) => {
      triggerTextScramble(c.key, c.label);
    });
  }
});

watch(activeCaseId, () => {
  Object.values(calloutMap).forEach((c) => {
    triggerTextScramble(c.key, c.label);
  });
  centerActiveCompactCase();
});

function handleAnchorsUpdate(anchors: ProjectedAnchor[]) {
  // 赋予每侧稳定的解剖学自上而下槽位顺序，彻底防止心跳/呼吸微动引发相邻引线上下翻转重叠！
  const SLOT_ORDER: Record<string, number> = {
    skel_skull: 1,
    organ_lungs: 2,
    organ_heart: 3,
    skel_axial: 1,
    organ_kidneys: 2,
    organ_liver: 3,
    organ_intestines: 4,
  };
  anchors.forEach((a, idx) => {
    if (!calloutMap[a.key]) {
      calloutMap[a.key] = {
        key: a.key,
        order: SLOT_ORDER[a.key] ?? idx + 1,
        partId: a.partId,
        label: a.label,
        enLabel: a.enLabel,
        side: a.side,
        targetX: a.nx * 100,
        targetY: a.ny * 100,
        curX: a.nx * 100,
        curY: a.ny * 100,
        velX: 0,
        velY: 0,
        endY: a.ny * 100,
        isAlert: a.isAlert,
        visible: a.visible,
        // 不同标签错开弹簧刚度，转动或滚动时呈现层次分明的波浪微滞后浮动感！
        stiffness: 0.085 + (idx % 4) * 0.018,
      };
      displayTexts[a.key] = a.label;
    } else {
      const item = calloutMap[a.key];
      item.targetX = a.nx * 100;
      item.targetY = a.ny * 100;
      item.isAlert = a.isAlert;
      item.visible = a.visible;
    }
  });
}

const sortedCallouts = computed(() => Object.values(calloutMap).filter((c) => c.visible));

// 当前章节极简微标题 (随滚轮进度切换，仅寥寥数词！)
const activeChapterMeta = computed(() => {
  const s = smoothScroll.value;
  if (s < 0.24) {
    return { index: '01', code: 'SILHOUETTE', cn: '乌金雪玉 · 活体雕塑' };
  }
  if (s < 0.58) {
    return { index: '02', code: 'ARCHITECTURE', cn: '蓝宝石层析 · 骨骼架构' };
  }
  return { index: '03', code: 'HOROLOGY', cn: '生物机芯 · 精密层析' };
});

const hasInteracted = ref(false);
const compactCaseStripRef = ref<HTMLElement | null>(null);

function centerActiveCompactCase() {
  void nextTick(() => {
    const strip = compactCaseStripRef.value;
    if (!strip) return;
    const activeBtn = strip.querySelector('[data-active-case="true"]') as HTMLElement | null;
    if (activeBtn && typeof activeBtn.scrollIntoView === 'function') {
      activeBtn.scrollIntoView({ inline: 'center', block: 'nearest', behavior: 'smooth' });
    }
  });
}

function selectCallout(c: DampedCallout) {
  hasInteracted.value = true;
  focusedOrganKey.value = focusedOrganKey.value === c.key ? null : c.key;
}

function selectCase(id: string) {
  hasInteracted.value = true;
  activeCaseId.value = id;
  focusedOrganKey.value = null;
  if (id !== 'PIG-008' && rawScroll.value < 0.35) {
    rawScroll.value = 0.88;
  }
}

function jumpToScrollStage(val: number) {
  hasInteracted.value = true;
  focusedOrganKey.value = null;
  rawScroll.value = val;
}

function onKeyDown(e: KeyboardEvent) {
  if (e.key === 'Escape' && focusedOrganKey.value) {
    focusedOrganKey.value = null;
  }
}

function dispatchToPigBot() {
  const PART_CN: Record<PigPartId, string> = {
    head: '颅脑与耳根测温区',
    thorax: '心肺胸腔机芯',
    dorsal: '玉雪背膘与中轴脊柱',
    abdomen: '肝胃与螺旋结肠',
    limbs: '肩胛四肢与偶蹄',
    caudal: '乌金尾臀与双肾',
  };
  const focused = focusedOrganKey.value
    ? calloutMap[focusedOrganKey.value]?.label
    : undefined;
  void router.push({
    path: '/pig-bot',
    query: {
      pigId: activeCase.value.pigId,
      organ: focused || PART_CN[activeCase.value.part] || activeCase.value.part,
      issue: activeCase.value.issueTitle,
    },
  });
}

let rafId: number | null = null;
let introTimer: ReturnType<typeof setTimeout> | null = null;

function onWheelScroll(e: WheelEvent) {
  e.preventDefault();
  if (introBlueprint.value) return;
  hasInteracted.value = true;
  const delta = e.deltaY * 0.00068;
  rawScroll.value = Math.max(0, Math.min(1, rawScroll.value + delta));
}

let touchStartY = 0;
function onTouchStart(e: TouchEvent) {
  touchStartY = e.touches[0]?.clientY ?? 0;
}
function onTouchMove(e: TouchEvent) {
  const y = e.touches[0]?.clientY ?? touchStartY;
  const dy = touchStartY - y;
  touchStartY = y;
  rawScroll.value = Math.max(0, Math.min(1, rawScroll.value + dy * 0.002));
}

function onPointerMoveParallax(e: PointerEvent) {
  const w = window.innerWidth || 1;
  const h = window.innerHeight || 1;
  pointerNorm.x = (e.clientX / w) * 2 - 1;
  pointerNorm.y = (e.clientY / h) * 2 - 1;
}

onMounted(() => {
  centerActiveCompactCase();
  introTimer = setTimeout(() => {
    introBlueprint.value = false;
  }, 750);

  let lastFrameNow = performance.now();

  const tick = (now: number) => {
    rafId = requestAnimationFrame(tick);
    // 定稿规范 4.1：帧率无关 dt 积分，消除 60Hz/120Hz 手感漂移
    const dt = Math.min(0.033, Math.max(0.001, (now - lastFrameNow) / 1000));
    lastFrameNow = now;

    const t = now * 0.001;
    floatClock.value = t;
    const diff = rawScroll.value - smoothScroll.value;
    scrollVelocity.value = diff * 22.0;
    const scrollAlpha = 1 - Math.exp(-6.5 * dt);
    smoothScroll.value += diff * scrollAlpha;

    // 更新全部 3D 引出标签的帧率无关二阶弹簧物理坐标 + 稳定解剖槽位防碰撞排斥
    for (const side of ['left', 'right'] as const) {
      const group = Object.values(calloutMap)
        .filter((c) => c.visible && c.side === side)
        .sort((a, b) => a.order - b.order);

      const minGap = 14.0;
      const desiredYs = group.map((g, idx) => {
        const zeroG = Math.sin(t * 1.45 + idx * 1.35 + (side === 'left' ? 0 : 0.8)) * 0.36;
        const mouseFloat = -pointerNorm.y * (0.3 + (idx % 3) * 0.14);
        const topBias = idx === 0 ? -4.5 : 0;
        return Math.max(19, Math.min(78, g.targetY + topBias + zeroG + mouseFloat));
      });
      for (let i = 1; i < desiredYs.length; i++) {
        if (desiredYs[i] - desiredYs[i - 1] < minGap) {
          desiredYs[i] = desiredYs[i - 1] + minGap;
        }
      }
      for (let i = desiredYs.length - 2; i >= 0; i--) {
        if (desiredYs[i + 1] - desiredYs[i] < minGap) {
          desiredYs[i] = desiredYs[i + 1] - minGap;
        }
      }

      const endAlpha = 1 - Math.exp(-8.0 * dt);
      group.forEach((item, idx) => {
        const k = 150 + (idx % 4) * 26;
        const damp = 21.5;
        item.velX += ((item.targetX - item.curX) * k - item.velX * damp) * dt;
        item.velY += ((item.targetY - item.curY) * k - item.velY * damp) * dt;
        item.curX += item.velX * dt;
        item.curY += item.velY * dt;
        item.endY += (desiredYs[idx] - item.endY) * endAlpha;
      });
    }
  };
  rafId = requestAnimationFrame(tick);

  window.addEventListener('wheel', onWheelScroll, { passive: false });
  window.addEventListener('keydown', onKeyDown);
  window.addEventListener('pointermove', onPointerMoveParallax, { passive: true });
  window.addEventListener('touchstart', onTouchStart, { passive: true });
  window.addEventListener('touchmove', onTouchMove, { passive: true });
});

onBeforeUnmount(() => {
  if (rafId !== null) cancelAnimationFrame(rafId);
  if (introTimer) clearTimeout(introTimer);
  scrambleTimers.forEach((t) => clearInterval(t));
  window.removeEventListener('wheel', onWheelScroll);
  window.removeEventListener('keydown', onKeyDown);
  window.removeEventListener('pointermove', onPointerMoveParallax);
  window.removeEventListener('touchstart', onTouchStart);
  window.removeEventListener('touchmove', onTouchMove);
});
</script>

<template>
  <div class="fixed inset-0 z-[80] bg-[#050608] text-[#E2E8F0] overflow-hidden select-none font-sans">
    <h1 class="sr-only">两头乌全屏 3D 解剖诊断</h1>
    <!-- 顶部 2px 极细进度尺（末端唯一冰蓝/钴蓝焦点） -->
    <div class="fixed top-0 left-0 right-0 h-[2px] z-50 bg-white/[0.05]">
      <div
        class="h-full bg-gradient-to-r from-[#2563EB] to-[#7DD3FC] transition-transform duration-75 origin-left"
        :style="{ transform: `scaleX(${Math.max(0.04, smoothScroll)})` }"
      ></div>
    </div>

    <!-- 顶栏：Prägen Hätlen 风格五点式无框极简等宽导航（全视口完整可达、零遮挡） -->
    <header class="fixed top-0 inset-x-0 z-50 px-4 sm:px-8 lg:px-12 pt-3 sm:pt-0 sm:h-16 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-[10px] sm:text-[11px] font-mono tracking-[0.15em] sm:tracking-[0.18em] uppercase">
      <!-- 桌面与平板单行五点式布局 -->
      <div class="hidden sm:flex items-center gap-5 md:gap-8 lg:gap-14">
        <button
          type="button"
          class="text-slate-400 hover:text-white transition-colors whitespace-nowrap"
          @click="router.push('/dashboard')"
        >
          <span class="text-slate-600 mr-1">[01]</span>空间总览
        </button>
        <button
          type="button"
          class="text-slate-400 hover:text-white transition-colors whitespace-nowrap"
          @click="router.push('/remote-control')"
        >
          <span class="text-slate-600 mr-1">[02]</span>猪舍沙盘
        </button>
      </div>

      <div class="flex sm:hidden items-center justify-between w-full">
        <button
          type="button"
          class="text-slate-300 hover:text-white transition-colors"
          @click="router.push('/dashboard')"
        >
          <span class="text-slate-600 mr-1">[01]</span>总览
        </button>
        <button
          type="button"
          class="text-xs font-bold tracking-[0.22em] text-white"
          @click="jumpToScrollStage(smoothScroll > 0.5 ? 0 : 0.9)"
        >
          JINHUA · 掌上明猪
        </button>
        <button
          type="button"
          class="text-slate-300 hover:text-white transition-colors"
          @click="dispatchToPigBot"
        >
          <span class="text-slate-600 mr-1">[04]</span>PIGBOT
        </button>
      </div>

      <div class="flex sm:hidden items-center justify-center gap-5 text-[9px] text-slate-400">
        <button type="button" class="hover:text-white" @click="router.push('/remote-control')">
          <span class="text-slate-600 mr-0.5">[02]</span>猪舍沙盘
        </button>
        <span class="text-white/15">·</span>
        <button type="button" class="hover:text-white" @click="router.push('/alerts')">
          <span class="text-slate-600 mr-0.5">[03]</span>病灶预警
        </button>
        <span class="text-white/15">·</span>
        <button type="button" class="hover:text-white" @click="skinGhostVisible = !skinGhostVisible">
          {{ skinGhostVisible ? '隐藏表皮' : '显示表皮' }}
        </button>
      </div>

      <button
        type="button"
        class="hidden sm:inline-block text-xs lg:text-sm font-bold tracking-[0.24em] lg:tracking-[0.28em] text-white whitespace-nowrap"
        @click="jumpToScrollStage(smoothScroll > 0.5 ? 0 : 0.9)"
      >
        JINHUA · 掌上明猪
      </button>

      <div class="hidden sm:flex items-center gap-5 md:gap-8 lg:gap-14">
        <button
          type="button"
          class="text-slate-400 hover:text-white transition-colors whitespace-nowrap"
          @click="router.push('/alerts')"
        >
          <span class="text-slate-600 mr-1">[03]</span>病灶预警
        </button>
        <button
          type="button"
          class="text-slate-400 hover:text-white transition-colors whitespace-nowrap"
          @click="dispatchToPigBot"
        >
          <span class="text-slate-600 mr-1">[04]</span>PIGBOT
        </button>
      </div>
    </header>

    <!-- 开场精密建筑网格与水平校准线过渡层 (Blueprint Intro) -->
    <Transition
      leave-active-class="transition-opacity duration-700 ease-out"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="introBlueprint"
        aria-hidden="true"
        class="pointer-events-none absolute inset-0 z-30 flex items-center justify-center bg-gradient-to-b from-[#CBD5E1]/15 via-[#1E293B]/35 to-[#0A0C10]"
      >
        <div
          class="absolute inset-16 opacity-20"
          style="
            background-image:
              linear-gradient(to right, rgba(226, 232, 240, 0.35) 1px, transparent 1px),
              linear-gradient(to bottom, rgba(226, 232, 240, 0.35) 1px, transparent 1px);
            background-size: 72px 72px;
          "
        ></div>
        <div class="w-full px-12 flex items-center justify-between text-[10px] font-mono tracking-[0.26em] text-slate-300 relative">
          <div class="absolute inset-x-12 top-1/2 h-px bg-white/15 -z-10"></div>
          <span class="bg-[#0A0C10]/60 px-3">JINHUA TWIN</span>
          <span class="bg-[#0A0C10]/60 px-3 text-slate-400">CALIBRATING</span>
          <span class="w-48"></span>
          <span class="bg-[#0A0C10]/60 px-3 text-slate-400">Z-PIG ATLAS</span>
          <span class="bg-[#0A0C10]/60 px-3">BIOMETRY</span>
        </div>
      </div>
    </Transition>

    <!-- 全屏无遮挡纯粹中央 3D 舞台 -->
    <div class="absolute inset-0 z-10">
      <AnatomyPig3D
        :scroll-progress="smoothScroll"
        :view-mode="introBlueprint ? 'blueprint' : undefined"
        :visible-systems="visibleSystems"
        :focused-organ-key="focusedOrganKey"
        :alert-parts="activeAlertParts"
        :alert-organ-keys="activeCase.alertOrgans"
        dark-theater
        hide-internal-tooltip
        @anchors-update="handleAnchorsUpdate"
        @select-organ="(p) => (focusedOrganKey = focusedOrganKey === p.key ? null : p.key)"
      />
    </div>

    <!-- Prägen Hätlen 图 3 同款：SVG 1px 极细水平引出线 + 弹簧物理浮动微字标注层（md+ 宽屏展开，窄屏转为顶部无遮挡刻度条） -->
    <div
      class="pointer-events-none absolute inset-0 z-20 hidden md:block transition-opacity duration-500"
      :class="calloutsVisible ? 'opacity-100' : 'opacity-0'"
    >
      <!-- SVG 引线层 (百分比视口映射 0..100) -->
      <svg class="w-full h-full" viewBox="0 0 100 100" preserveAspectRatio="none">
        <g v-for="c in sortedCallouts" :key="`line-${c.key}`">
          <polyline
            :points="
              c.side === 'left'
                ? `${c.curX.toFixed(2)},${c.curY.toFixed(2)} ${(c.curX - 2.8).toFixed(2)},${c.endY.toFixed(2)} 5.5,${c.endY.toFixed(2)}`
                : `${c.curX.toFixed(2)},${c.curY.toFixed(2)} ${(c.curX + 2.8).toFixed(2)},${c.endY.toFixed(2)} 94.5,${c.endY.toFixed(2)}`
            "
            fill="none"
            :stroke="
              c.isAlert
                ? 'rgba(220, 38, 38, 0.72)'
                : focusedOrganKey === c.key
                  ? 'rgba(125, 211, 252, 0.85)'
                  : 'rgba(226, 232, 240, 0.24)'
            "
            stroke-width="0.11"
          />
        </g>
      </svg>

      <!-- 3D 器官锚点处的 3px 微定位圆点 -->
      <div
        v-for="c in sortedCallouts"
        :key="`dot-${c.key}`"
        class="absolute w-1.5 h-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full transition-colors duration-300"
        :class="c.isAlert ? 'bg-[#DC2626]' : focusedOrganKey === c.key ? 'bg-[#7DD3FC]' : 'bg-slate-300/85'"
        :style="{ left: `${c.curX}%`, top: `${c.curY}%` }"
      ></div>

      <!-- 左右两侧水平引线上方轻盈浮动的 `[+]` 微字标签（配定稿径向暗光晕兜底） -->
      <button
        v-for="(c, idx) in sortedCallouts"
        :key="`lbl-${c.key}`"
        type="button"
        class="pointer-events-auto absolute -translate-y-full pb-1.5 px-2 rounded-lg text-halo-dark text-left group transition-opacity duration-300 will-change-transform"
        :class="[
          c.side === 'left' ? 'left-[4.2%] xl:left-[8.2%]' : 'right-[4.2%] xl:right-[8.2%] text-right',
          focusedOrganKey && focusedOrganKey !== c.key ? 'opacity-40 hover:opacity-90' : 'opacity-100',
        ]"
        :style="{
          top: `${c.endY}%`,
          transform: `translate3d(${(Math.cos(floatClock * 1.15 + idx * 1.7) * 2.0 - pointerNorm.x * 3.0).toFixed(1)}px, calc(-100% + ${(scrollVelocity * (0.9 + (idx % 3) * 0.4)).toFixed(1)}px), 0)`,
        }"
        @click="selectCallout(c)"
      >
        <div
          class="inline-flex items-center gap-2 text-[10px] xl:text-[11px] font-mono tracking-[0.14em] xl:tracking-[0.16em] uppercase transition-transform duration-300 group-hover:translate-x-0.5"
          :class="c.isAlert ? 'text-red-400' : focusedOrganKey === c.key ? 'text-[#7DD3FC]' : 'text-slate-200 group-hover:text-white'"
        >
          <span class="text-slate-500 group-hover:text-slate-300">
            {{ focusedOrganKey === c.key ? '[-]' : c.isAlert ? '[!]' : '[+]' }}
          </span>
          <span>{{ displayTexts[c.key] || c.label }}</span>
        </div>

        <Transition
          enter-active-class="transition duration-300 ease-out"
          enter-from-class="opacity-0 translate-y-1"
          enter-to-class="opacity-100 translate-y-0"
          leave-active-class="transition duration-150 ease-in"
          leave-from-class="opacity-100"
          leave-to-class="opacity-0"
        >
          <p
            v-if="focusedOrganKey === c.key || c.isAlert"
            class="text-[10px] font-mono tabular-nums tracking-[0.12em] mt-1"
            :class="c.isAlert ? 'text-red-300/95' : 'text-[#7DD3FC]/90'"
          >
            {{ activeCase.organMetrics[c.key] || c.enLabel }}
          </p>
        </Transition>
      </button>
    </div>

    <!-- 右侧边缘（xl+）定稿竖向逢 5 节奏层析深度游标标尺（深黑舞台次级刻度抬升至 0.42/0.22 确保清晰） -->
    <div
      aria-hidden="true"
      class="pointer-events-none fixed right-4 top-1/2 -translate-y-1/2 z-20 hidden xl:flex flex-col items-end gap-1.5"
    >
      <span class="font-mono tabular-nums text-[10px] text-[#7DD3FC] tracking-wider pr-1">
        {{ String(Math.round(smoothScroll * 100)).padStart(3, '0') }}%
      </span>
      <svg class="w-4 h-44 block" viewBox="0 0 16 176">
        <line
          v-for="tick in 21"
          :key="tick"
          :x1="16 - ((tick - 1) % 10 === 0 ? 13 : (tick - 1) % 5 === 0 ? 9 : 5)"
          :y1="(tick - 1) * 8.4 + 4"
          x2="16"
          :y2="(tick - 1) * 8.4 + 4"
          :stroke="Math.abs((tick - 1) / 20 - smoothScroll) < 0.055 ? '#7DD3FC' : '#E2E8F0'"
          :stroke-opacity="
            Math.abs((tick - 1) / 20 - smoothScroll) < 0.055
              ? '0.95'
              : Math.max(
                  0.14,
                  Math.pow(Math.cos(Math.abs(((tick - 1) - 10) / 10) * 1.35), 1.4) *
                    ((tick - 1) % 5 === 0 ? 0.46 : 0.24),
                )
          "
          :stroke-width="(tick - 1) % 5 === 0 ? '1.2' : '0.9'"
        />
        <!-- 当前深度冰蓝游标针 -->
        <circle
          cx="2.5"
          :cy="smoothScroll * 168 + 4"
          r="2"
          fill="#7DD3FC"
        />
      </svg>
    </div>

    <!-- 手机竖屏 (< md) 顶部轻盈无遮挡器官横滑微尺（零 backdrop-blur） -->
    <div
      v-if="calloutsVisible"
      class="fixed top-16 inset-x-0 z-30 md:hidden px-4 space-y-1.5"
    >
      <div class="flex items-center gap-2 overflow-x-auto no-scrollbar py-1">
        <button
          v-for="c in sortedCallouts"
          :key="`m-lbl-${c.key}`"
          type="button"
          class="shrink-0 px-2.5 py-1 rounded-full border text-[10px] font-mono tracking-wider transition-colors"
          :class="
            focusedOrganKey === c.key
              ? 'bg-white text-[#050608] border-white font-bold'
              : c.isAlert
                ? 'bg-[#DC2626]/20 border-[#DC2626]/50 text-red-200'
                : 'bg-[#050608]/88 border-white/15 text-slate-200'
          "
          @click="selectCallout(c)"
        >
          {{ c.isAlert ? '[!] ' : '' }}{{ c.label }}
        </button>
      </div>
      <p
        v-if="focusedOrganKey && calloutMap[focusedOrganKey]"
        class="text-center text-[10px] font-mono tabular-nums tracking-wider text-slate-200 bg-[#050608]/92 py-1 px-3 rounded-full border border-white/15 mx-auto w-fit max-w-full truncate"
      >
        {{ activeCase.organMetrics[focusedOrganKey] || calloutMap[focusedOrganKey]?.enLabel }}
      </p>
    </div>

    <!-- 超宽桌面 (xl+) 左下角极简浮动章节微标 -->
    <div
      class="pointer-events-none fixed left-12 bottom-9 z-20 hidden 2xl:flex items-center gap-4 text-xs font-mono tracking-[0.16em] text-slate-400 transition-transform duration-200"
      :style="{ transform: `translateY(${(-scrollVelocity * 1.1).toFixed(1)}px)` }"
    >
      <span class="text-slate-300">[{{ activeChapterMeta.index }}]</span>
      <span>{{ activeChapterMeta.cn }}</span>
      <span class="w-8 h-px bg-white/15"></span>
      <button
        type="button"
        class="pointer-events-auto hover:text-white transition-colors"
        @click="skinGhostVisible = !skinGhostVisible"
      >
        {{ skinGhostVisible ? '隐藏表皮' : '显示表皮' }}
      </button>
    </div>

    <!-- 超宽桌面 (xl+) 右下角极简无框病猪个体刻度切换 -->
    <div class="fixed right-12 bottom-9 z-20 hidden 2xl:flex items-center gap-5 text-xs font-mono tracking-[0.1em]">
      <button
        v-for="item in CASES"
        :key="item.pigId"
        type="button"
        class="transition pb-0.5 border-b whitespace-nowrap"
        :class="
          activeCaseId === item.pigId
            ? item.alertOrgans.length
              ? 'text-rose-300 border-rose-400'
              : 'text-white border-white'
            : 'text-slate-400 border-transparent hover:text-white'
        "
        @click="selectCase(item.pigId)"
      >
        {{ item.pigId }} · {{ item.tag }}
      </button>
    </div>

    <!-- 底部正中：Prägen Hätlen 冷银雾白行动舱（< xl 自动整合病猪刻度与表皮开关，彻底杜绝平板/手机碰撞！） -->
    <div class="fixed bottom-4 sm:bottom-6 inset-x-3 sm:inset-x-auto sm:left-1/2 sm:-translate-x-1/2 z-30 flex flex-col items-center gap-2 sm:gap-2.5">
      <!-- 平板与手机 (< xl) 居中病猪个体切换微标（自动将激活项滚至视口正中） -->
      <div
        ref="compactCaseStripRef"
        class="flex 2xl:hidden items-center justify-start sm:justify-center gap-4 sm:gap-5 w-full max-w-full overflow-x-auto no-scrollbar px-4 text-xs font-mono tracking-[0.08em]"
      >
        <button
          v-for="item in CASES"
          :key="`compact-${item.pigId}`"
          type="button"
          :data-active-case="activeCaseId === item.pigId ? 'true' : undefined"
          class="transition pb-0.5 border-b shrink-0 whitespace-nowrap"
          :class="
            activeCaseId === item.pigId
              ? item.alertOrgans.length
                ? 'text-rose-300 border-rose-400'
                : 'text-white border-white'
              : 'text-slate-400 border-transparent hover:text-white'
          "
          @click="selectCase(item.pigId)"
        >
          {{ item.pigId }} · {{ item.tag }}
        </button>
      </div>

      <div class="flex flex-wrap items-center justify-center gap-1 sm:gap-1.5 text-xs font-mono tracking-[0.12em] text-slate-300 p-1 rounded-full bg-white/[0.06]">
        <button
          type="button"
          class="px-3 py-1 rounded-full transition-colors"
          :class="smoothScroll < 0.24 ? 'bg-white text-[#0A0C10] font-semibold' : 'hover:text-white'"
          @click="jumpToScrollStage(0)"
        >
          活体
        </button>
        <button
          type="button"
          class="px-3 py-1 rounded-full transition-colors"
          :class="smoothScroll >= 0.24 && smoothScroll < 0.58 ? 'bg-white text-[#0A0C10] font-semibold' : 'hover:text-white'"
          @click="jumpToScrollStage(0.4)"
        >
          透视
        </button>
        <button
          type="button"
          class="px-3 py-1 rounded-full transition-colors"
          :class="smoothScroll >= 0.58 ? 'bg-white text-[#0A0C10] font-semibold' : 'hover:text-white'"
          @click="jumpToScrollStage(0.92)"
        >
          机芯爆炸
        </button>
        <template v-if="true">
          <span class="hidden sm:inline 2xl:hidden w-px h-4 bg-white/20 mx-1"></span>
          <button
            type="button"
            class="hidden sm:inline px-3 py-1 rounded-full 2xl:hidden text-slate-300 hover:text-white transition-colors"
            @click="skinGhostVisible = !skinGhostVisible"
          >
            {{ skinGhostVisible ? '隐藏表皮' : '显示表皮' }}
          </button>
        </template>
      </div>

      <button
        type="button"
        class="px-6 sm:px-9 py-2.5 sm:py-3 bg-[#CBD5E1] hover:bg-white text-[#0A0C10] text-[10px] sm:text-[11px] font-mono font-semibold tracking-[0.2em] sm:tracking-[0.22em] uppercase rounded-[3px] transition duration-300 hover:tracking-[0.25em] whitespace-nowrap"
        @click="dispatchToPigBot"
      >
        诊断 {{ activeCase.pigId }}
      </button>
    </div>
  </div>
</template>
