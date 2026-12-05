<script setup lang="ts">
/**
 * Login.vue — Awwwards 级交互叙事开场幕：《乌金玉雪 · 生命数字孪生》
 * ============================================================
 * - 左侧/主舞台搭载实时可拖拽、可爆炸拆解、可模拟病灶标红的 3D 金华两头乌模型；
 * - 右侧悬浮 Apple Liquid Glass 液态玻璃登录圆舱，支持 3D 物理弹簧追光微倾；
 * - 严格保留全部认证测试契约（#login-username / #login-password / role="alert" / 口令清空）。
 */
import { computed, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Layers,
  Loader2,
  Lock,
  ScanEye,
  Sparkles,
  User,
} from 'lucide-vue-next';
import { apiService } from '../api';
import { startSessionRenewal } from '../sessionRenewal';
import { startAlertVoiceListener } from '../services/alertVoice';
import AnatomyPig3D, { PIG_ANATOMY_PARTS, type PigPartId } from '../components/AnatomyPig3D.vue';
import { magneticDirective as vMagnetic, springTiltDirective as vSpringTilt } from '../composables/useSpringTilt';
import { cn } from '../utils';

const router = useRouter();
const route = useRoute();

const username = ref('');
const password = ref('');
const errorMessage = ref('');
const submitting = ref(false);

// 3D 两头乌交互叙事状态（默认展示圆润鲜活的正宗金华两头乌活体，支持一键 X光透视与同轴层析）
const explodeLevel = ref<number>(0);
const activePart = ref<PigPartId>('head');
const activeDemoAlert = ref<'fever' | 'limp' | 'thorax' | 'healthy'>('healthy');

const alertParts = computed<PigPartId[]>(() => {
  if (activeDemoAlert.value === 'fever') return ['head'];
  if (activeDemoAlert.value === 'limp') return ['limbs'];
  if (activeDemoAlert.value === 'thorax') return ['thorax'];
  return [];
});

const currentPartMeta = computed(() => {
  return (
    PIG_ANATOMY_PARTS.find((p) => p.id === activePart.value) || PIG_ANATOMY_PARTS[0]
  );
});

function triggerDemoScenario(mode: 'fever' | 'limp' | 'thorax' | 'healthy') {
  activeDemoAlert.value = mode;
  if (mode === 'fever') activePart.value = 'head';
  else if (mode === 'limp') activePart.value = 'limbs';
  else if (mode === 'thorax') activePart.value = 'thorax';
  else activePart.value = 'dorsal';
}

function handlePartClick(partId: PigPartId) {
  activePart.value = partId;
}

async function handleSubmit() {
  errorMessage.value = '';

  if (!username.value.trim() || !password.value) {
    errorMessage.value = '请输入账号与口令';
    return;
  }

  submitting.value = true;
  try {
    const res = await apiService.login(username.value.trim(), password.value);

    if (res?.code === 200 && res?.data?.token) {
      startSessionRenewal();
      startAlertVoiceListener();

      const redirect =
        typeof route.query.redirect === 'string' ? route.query.redirect : '/dashboard';
      await router.replace(redirect);
      return;
    }

    errorMessage.value = res?.message || '登录失败，请重试';
  } catch (err: any) {
    errorMessage.value = err?.message || '无法连接服务，请检查网络';
  } finally {
    submitting.value = false;
    password.value = '';
  }
}
</script>

<template>
  <div class="relative min-h-[100dvh] w-full overflow-hidden flex flex-col justify-between px-4 sm:px-8 lg:px-12 py-6">
    <!-- Z 轴底层巨型建筑感空心描边水印大字（Awwwards 12:1 极端字号比） -->
    <div
      aria-hidden="true"
      class="pointer-events-none select-none fixed inset-x-0 top-1/2 -translate-y-1/2 flex flex-col items-center justify-center z-0 overflow-hidden"
    >
      <span class="awwwards-watermark text-[15vw] whitespace-nowrap">TWO-END BLACK</span>
      <span class="awwwards-watermark text-[11vw] whitespace-nowrap -mt-4">ANATOMY TWIN</span>
    </div>

    <!-- 顶栏：悬浮品牌铭牌与叙事章节标尺 -->
    <header class="relative z-20 flex items-center justify-between">
      <div class="apple-pill !py-1.5 !pl-2 !pr-4">
        <div class="w-7 h-7 rounded-full bg-white p-1 shadow-sm flex items-center justify-center">
          <img alt="掌上明猪" class="w-full h-full object-contain" src="/logo.png" />
        </div>
        <span class="text-xs font-bold text-[#1D1D1F] tracking-tight">掌上明猪 · 金华两头乌</span>
      </div>

      <div class="hidden md:flex items-center gap-3">
        <span class="awwwards-label">ACT 00 / BIOLOGICAL DIGITAL TWIN</span>
        <span class="w-10 h-px bg-slate-900/15"></span>
        <span class="apple-pill !py-1 !px-3 text-[11px] text-emerald-700">
          <span class="w-2 h-2 rounded-full bg-[#34C759] pulse-indicator"></span>
          3D 解剖引擎实时在线
        </span>
      </div>
    </header>

    <!-- 核心双翼空间舞台：左侧 3D 两头乌爆炸拆解与标红交互展台 + 右侧苹果液态玻璃登录舱 -->
    <div class="relative z-10 max-w-[1480px] w-full mx-auto my-auto grid grid-cols-1 lg:grid-cols-12 gap-8 items-center py-4">
      <!-- 左侧 7 列：3D 两头乌实时解剖与病灶标红舞台 -->
      <section class="lg:col-span-7 flex flex-col justify-between relative min-h-[460px] sm:min-h-[560px]">
        <!-- 左上标题叙事与悬浮部位生理气泡 -->
        <div class="flex flex-col sm:flex-row sm:items-start justify-between gap-4 z-20 pointer-events-none">
          <div class="max-w-md space-y-2">
            <p class="awwwards-label text-emerald-700">JINHUA SOVEREIGN BREED · 乌头乌尾雪白身</p>
            <h1 class="awwwards-display text-3xl sm:text-5xl text-[#1D1D1F]">
              一眼洞穿每一寸<br />
              <span class="bg-gradient-to-r from-[#1D1D1F] via-emerald-700 to-teal-600 bg-clip-text text-transparent">
                生命体征与病灶。
              </span>
            </h1>
          </div>

          <!-- 当前锁定部位的 Apple 液态玻璃浮动诊断气泡卡 -->
          <div
            v-spring-tilt="{ maxTilt: 4, lift: 3 }"
            class="pointer-events-auto apple-glass p-4 w-full sm:w-64 shrink-0 space-y-2"
          >
            <div class="flex items-center justify-between">
              <span class="text-[10px] font-mono font-bold uppercase tracking-wider text-[#6E6E73]">
                {{ currentPartMeta.enName }}
              </span>
              <span
                class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold"
                :class="
                  alertParts.includes(currentPartMeta.id)
                    ? 'bg-[#FF3B30]/15 text-[#FF3B30]'
                    : 'bg-emerald-500/15 text-emerald-700'
                "
              >
                <span
                  class="w-1.5 h-1.5 rounded-full"
                  :class="alertParts.includes(currentPartMeta.id) ? 'bg-[#FF3B30] animate-ping' : 'bg-[#34C759]'"
                ></span>
                {{ alertParts.includes(currentPartMeta.id) ? '病灶标红预警' : '体征正常' }}
              </span>
            </div>

            <h3 class="text-sm font-bold text-[#1D1D1F]">{{ currentPartMeta.name }}</h3>
            <div class="flex items-baseline justify-between pt-1 border-t border-black/5">
              <span class="text-[11px] text-[#6E6E73]">{{ currentPartMeta.metricLabel }}</span>
              <span
                class="text-base font-bold font-mono tabular-nums"
                :class="alertParts.includes(currentPartMeta.id) ? 'text-[#FF3B30]' : 'text-[#1D1D1F]'"
              >
                {{
                  activeDemoAlert === 'fever' && currentPartMeta.id === 'head'
                    ? '40.5 °C ↑'
                    : activeDemoAlert === 'limp' && currentPartMeta.id === 'limbs'
                      ? '61.0 分 ↓'
                      : activeDemoAlert === 'thorax' && currentPartMeta.id === 'thorax'
                        ? '39 次/分 ↑'
                        : currentPartMeta.metricValue
                }}
              </span>
            </div>
            <p class="text-[11px] text-[#6E6E73] leading-relaxed">
              {{ currentPartMeta.desc }}
            </p>
          </div>
        </div>

        <!-- 中央深空黑曜石聚光 3D 两头乌爆炸拆解画布 -->
        <div class="relative w-full h-[310px] sm:h-[380px] my-2 rounded-[30px] bg-[#0A0C10] border border-slate-900/15 shadow-2xl overflow-hidden">
          <AnatomyPig3D
            dark-theater
            hide-internal-tooltip
            :explode-progress="explodeLevel"
            :selected-part="activePart"
            :alert-parts="alertParts"
            @select-part="handlePartClick"
          />
          <span class="pointer-events-none absolute top-3.5 left-4 px-3 py-1 rounded-full bg-white/[0.06] border border-white/10 text-[10px] font-mono tracking-[0.2em] text-slate-300 uppercase">
            DRAG TO INSPECT · Z-PIG 159 BONES
          </span>
        </div>

        <!-- 底部悬浮苹果胶囊控制台：三档钟表级拆解深度 + 模拟不同部位异常标红 -->
        <div class="relative z-20 flex flex-wrap items-center justify-between gap-2.5">
          <div class="apple-glass !rounded-full p-1 inline-flex items-center gap-1">
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-bold transition-all inline-flex items-center gap-1',
                  explodeLevel === 0
                    ? 'bg-[#1D1D1F] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="explodeLevel = 0"
            >
              <span>活体真猪</span>
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-bold transition-all inline-flex items-center gap-1',
                  explodeLevel > 0 && explodeLevel < 0.6
                    ? 'bg-[#1D1D1F] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="explodeLevel = 0.3"
            >
              <span>X光透视</span>
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-bold transition-all inline-flex items-center gap-1',
                  explodeLevel >= 0.6
                    ? 'bg-[#1D1D1F] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="explodeLevel = 0.88"
            >
              <Layers class="w-3 h-3" />
              <span>同轴层析</span>
            </button>
          </div>

          <div class="apple-glass !rounded-full p-1 flex flex-wrap items-center gap-1">
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-semibold transition-all',
                  activeDemoAlert === 'fever'
                    ? 'bg-[#FF3B30] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="triggerDemoScenario('fever')"
            >
              头部高热标红
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-semibold transition-all',
                  activeDemoAlert === 'limp'
                    ? 'bg-[#FF3B30] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="triggerDemoScenario('limp')"
            >
              四肢跛行标红
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-semibold transition-all',
                  activeDemoAlert === 'thorax'
                    ? 'bg-[#FF3B30] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="triggerDemoScenario('thorax')"
            >
              胸腔应激标红
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3 py-1.5 rounded-full text-[11px] font-semibold transition-all',
                  activeDemoAlert === 'healthy'
                    ? 'bg-[#34C759] text-white shadow-sm'
                    : 'text-[#515154] hover:text-[#1D1D1F]',
                )
              "
              @click="triggerDemoScenario('healthy')"
            >
              全躯健康态
            </button>
          </div>
        </div>
      </section>

      <!-- 右侧 5 列：Apple Liquid Glass 悬浮登录圆舱 -->
      <main class="lg:col-span-5 flex justify-center lg:justify-end">
        <div
          v-spring-tilt="{ maxTilt: 3.2, lift: 4 }"
          class="w-full max-w-[420px] apple-glass !rounded-[34px] p-8 sm:p-10 space-y-7 relative z-20"
        >
          <div class="space-y-2">
            <div class="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/10 text-emerald-700 text-[11px] font-semibold">
              <Sparkles class="w-3 h-3" />
              <span>Spatial Command Access</span>
            </div>
            <h2 class="text-2xl sm:text-3xl font-bold text-[#1D1D1F] tracking-tight">
              进入智慧牧场中枢
            </h2>
            <p class="text-xs text-[#6E6E73] leading-relaxed">
              验证作业身份后即可接管全场 14,502 头两头乌实时遥测、猪舍沙盘与驻场兽医 AI
            </p>
          </div>

          <form class="space-y-4" @submit.prevent="handleSubmit">
            <div class="space-y-1.5">
              <label class="block text-xs font-semibold text-[#1D1D1F] pl-1" for="login-username">
                账号
              </label>
              <div class="relative">
                <User class="w-4 h-4 text-[#86868B] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="login-username"
                  v-model="username"
                  autocomplete="username"
                  placeholder="输入牧场作业账号"
                  class="w-full pl-11 pr-4 py-3.5 rounded-2xl bg-white/80 hover:bg-white focus:bg-white border border-black/[0.08] focus:border-emerald-500 text-sm text-[#1D1D1F] placeholder:text-[#86868B] outline-none focus:ring-4 focus:ring-emerald-500/15 transition-all shadow-inner"
                  name="username"
                  type="text"
                />
              </div>
            </div>

            <div class="space-y-1.5">
              <label class="block text-xs font-semibold text-[#1D1D1F] pl-1" for="login-password">
                口令
              </label>
              <div class="relative">
                <Lock class="w-4 h-4 text-[#86868B] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="login-password"
                  v-model="password"
                  autocomplete="current-password"
                  placeholder="输入安全访问口令"
                  class="w-full pl-11 pr-4 py-3.5 rounded-2xl bg-white/80 hover:bg-white focus:bg-white border border-black/[0.08] focus:border-emerald-500 text-sm text-[#1D1D1F] placeholder:text-[#86868B] outline-none focus:ring-4 focus:ring-emerald-500/15 transition-all shadow-inner"
                  name="password"
                  type="password"
                />
              </div>
            </div>

            <!-- 无障碍错误播报胶囊 -->
            <div
              v-if="errorMessage"
              class="flex items-start gap-2.5 rounded-2xl bg-[#FF3B30]/10 border border-[#FF3B30]/25 px-4 py-3 text-[#D70015] text-xs font-semibold"
              role="alert"
            >
              <AlertCircle class="w-4 h-4 shrink-0 mt-0.5 text-[#FF3B30]" />
              <span>{{ errorMessage }}</span>
            </div>

            <div class="pt-2">
              <button
                v-magnetic="6"
                :disabled="submitting"
                class="w-full apple-btn-primary !py-3.5 text-sm disabled:opacity-55 disabled:cursor-not-allowed"
                type="submit"
              >
                <Loader2 v-if="submitting" class="w-4 h-4 animate-spin" />
                <span>{{ submitting ? '正在登录…' : '登录' }}</span>
                <ArrowRight v-if="!submitting" class="w-4 h-4" />
              </button>
            </div>
          </form>

          <div class="pt-4 border-t border-black/[0.06] flex items-center justify-between text-[11px] text-[#6E6E73]">
            <span class="inline-flex items-center gap-1.5">
              <ScanEye class="w-3.5 h-3.5 text-emerald-600" />
              360° 拖拽猪身或点击部位体验
            </span>
            <span class="inline-flex items-center gap-1">
              <Activity class="w-3.5 h-3.5 text-emerald-600" />
              JWT 零信任续期
            </span>
          </div>
        </div>
      </main>
    </div>

    <!-- 底部极简画廊标尺 -->
    <footer class="relative z-20 flex items-center justify-between text-[11px] text-[#6E6E73]">
      <span>JINHUA TWO-END BLACK PIG · SMART AGRICULTURE</span>
      <span class="font-mono hidden sm:inline">INTERACTIVE 3D ANATOMY · LIQUID GLASS UI</span>
    </footer>
  </div>
</template>
