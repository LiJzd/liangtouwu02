<script setup lang="ts">
/**
 * Login.vue — 定稿（Dinggao）认证登录入口
 * ============================================================
 * - 遵循定稿色彩克制律令：冷白舞台 #F8F9FB + 纯白光学面板 + 唯一钴蓝 #2563EB 聚焦焦点；
 * - 零未登录假数据、零模拟病灶演示按钮；
 * - 严格保留全部认证测试契约（#login-username / #login-password / role="alert" / 口令清空）。
 */
import { ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import {
  Activity,
  AlertCircle,
  ArrowRight,
  Bot,
  Loader2,
  Lock,
  ShieldCheck,
  TrendingUp,
  User,
} from 'lucide-vue-next';
import { apiService } from '../api';
import { startSessionRenewal } from '../sessionRenewal';
import { startAlertVoiceListener } from '../services/alertVoice';
import { magneticDirective as vMagnetic, springTiltDirective as vSpringTilt } from '../composables/useSpringTilt';
import { assetUrl } from '../utils';

const router = useRouter();
const route = useRoute();

const username = ref('');
const password = ref('');
const errorMessage = ref('');
const submitting = ref(false);

const systemCapabilities = [
  {
    icon: Activity,
    title: '牧场监测与环境趋势',
    desc: '汇总在栏生猪体征、猪舍温湿度采样与监控在线状态，辅助日常巡检。',
  },
  {
    icon: Bot,
    title: '异常问诊与 3D 解剖定位',
    desc: '登录后基于真实异常个体在 PigBOT 会诊与全息解剖页进行部位定位与推理。',
  },
  {
    icon: TrendingUp,
    title: '生长动力学曲线分析',
    desc: '结合历史称重记录与 Gompertz 生长方程拟合增重趋势并生成每日简报。',
  },
  {
    icon: ShieldCheck,
    title: '多租户鉴权与设备控制',
    desc: '基于 JWT 与角色权限隔离猪场数据，支持风机、照明、温控与饲喂联动。',
  },
];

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
  <div class="relative min-h-[100dvh] w-full overflow-hidden flex flex-col justify-between px-5 sm:px-8 lg:px-12 py-6">
    <!-- 顶栏品牌标识 -->
    <header class="relative z-20 flex items-center justify-between max-w-[1280px] w-full mx-auto">
      <div class="flex items-center gap-2.5">
        <div class="w-9 h-9 rounded-full bg-white p-1 border border-black/[0.07] flex items-center justify-center shrink-0">
          <img alt="掌上明猪" class="w-full h-full object-contain" :src="assetUrl('logo.png')" />
        </div>
        <span class="text-[17px] font-bold text-[#0B0E14] tracking-[-0.02em]">掌上明猪</span>
      </div>
      <span class="section-note hidden sm:inline">金华两头乌智慧农牧中枢</span>
    </header>

    <!-- 主内容区：左侧系统定位与能力架构 + 右侧认证登录卡片 -->
    <div class="relative z-10 max-w-[1280px] w-full mx-auto my-auto grid grid-cols-1 lg:grid-cols-12 gap-10 lg:gap-12 items-center py-8">
      <!-- 左侧 7 列：简洁严谨的工程架构概述 -->
      <section class="lg:col-span-7 space-y-7">
        <div class="space-y-3 max-w-xl">
          <h1 class="awwwards-display text-[clamp(2rem,1.5rem+2vw,3.15rem)] text-[#0B0E14]">
            金华两头乌智慧养殖平台
          </h1>
          <p class="page-subtitle !max-w-xl">
            面向规模化养殖场的生猪健康监测、环境趋势分析、生长动力学建模与多智能体辅助诊断终端。
          </p>
        </div>

        <!-- 四大真实模块列表：单一 BK7 光学面板 + 逢 5 精密节奏标尺底线，零虚假实时数值 -->
        <div class="apple-glass p-6 sm:p-7">
          <dl class="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-6">
            <div
              v-for="(item, idx) in systemCapabilities"
              :key="item.title"
              class="flex items-start gap-3.5"
            >
              <span
                class="w-9 h-9 rounded-xl border flex items-center justify-center shrink-0 mt-0.5 transition-colors"
                :class="
                  idx === 0
                    ? 'bg-[#2563EB]/[0.07] border-[#2563EB]/20 text-[#2563EB]'
                    : 'bg-[#F8F9FB] border-black/[0.06] text-[#0B0E14]'
                "
              >
                <component :is="item.icon" class="w-4 h-4" />
              </span>
              <div class="space-y-1 min-w-0">
                <dt class="text-sm font-bold text-[#0B0E14]">{{ item.title }}</dt>
                <dd class="text-[13px] leading-relaxed text-[#525B6A]">{{ item.desc }}</dd>
              </div>
            </div>
          </dl>

          <!-- 精密逢 5 游标分隔尺 -->
          <div class="mt-6 pt-4 border-t border-black/[0.06] space-y-2.5">
            <svg class="w-full h-2.5 block opacity-65" viewBox="0 0 400 10" preserveAspectRatio="none" aria-hidden="true">
              <line
                v-for="n in 41"
                :key="n"
                :x1="(n - 1) * 10"
                :y1="10"
                :x2="(n - 1) * 10"
                :y2="(n - 1) % 10 === 0 ? 1 : (n - 1) % 5 === 0 ? 3.5 : 6.5"
                :stroke="(n - 1) === 20 ? '#2563EB' : '#0B0E14'"
                :stroke-opacity="(n - 1) === 20 ? '0.85' : Math.max(0.08, Math.cos(Math.abs((n - 21) / 20) * 1.45) * ((n - 1) % 5 === 0 ? 0.35 : 0.16))"
                :stroke-width="(n - 1) === 20 ? '1.5' : '1'"
              />
            </svg>
            <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-[#525B6A]">
              <span>三端协同架构：Vue 3 · Spring Boot · FastAPI / LangGraph</span>
              <span>严格 JWT 鉴权与租户物理隔离</span>
            </div>
          </div>
        </div>
      </section>

      <!-- 右侧 5 列：认证登录卡片 -->
      <main class="lg:col-span-5 flex justify-center lg:justify-end">
        <div
          v-spring-tilt="{ maxTilt: 2.2, lift: 2.5 }"
          class="w-full max-w-[420px] apple-glass !rounded-[24px] p-8 sm:p-9 space-y-6 relative z-20"
        >
          <div class="space-y-1.5">
            <h2 class="text-[1.625rem] font-bold text-[#0B0E14] tracking-[-0.025em] leading-tight">
              登录牧场
            </h2>
            <p class="section-note">
              请输入牧场账号与口令，验证身份后访问所属养殖场的实时监测与诊断功能。
            </p>
          </div>

          <form class="space-y-4" @submit.prevent="handleSubmit">
            <div class="space-y-1.5">
              <label class="block text-sm font-semibold text-[#0B0E14] pl-0.5" for="login-username">
                账号
              </label>
              <div class="relative">
                <User class="w-4 h-4 text-[#525B6A] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="login-username"
                  v-model="username"
                  autocomplete="username"
                  placeholder="请输入账号"
                  class="w-full pl-11 pr-4 py-3 rounded-xl bg-[#F8F9FB] hover:bg-white focus:bg-white border border-black/[0.08] focus:border-[#2563EB] text-sm text-[#0B0E14] placeholder:text-[#7B8494] outline-none focus:ring-4 focus:ring-[#2563EB]/12 transition"
                  name="username"
                  type="text"
                />
              </div>
            </div>

            <div class="space-y-1.5">
              <label class="block text-sm font-semibold text-[#0B0E14] pl-0.5" for="login-password">
                口令
              </label>
              <div class="relative">
                <Lock class="w-4 h-4 text-[#525B6A] absolute left-4 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  id="login-password"
                  v-model="password"
                  autocomplete="current-password"
                  placeholder="请输入口令"
                  class="w-full pl-11 pr-4 py-3 rounded-xl bg-[#F8F9FB] hover:bg-white focus:bg-white border border-black/[0.08] focus:border-[#2563EB] text-sm text-[#0B0E14] placeholder:text-[#7B8494] outline-none focus:ring-4 focus:ring-[#2563EB]/12 transition"
                  name="password"
                  type="password"
                />
              </div>
            </div>

            <!-- 无障碍错误播报 -->
            <div
              v-if="errorMessage"
              class="flex items-start gap-2.5 rounded-xl bg-[#DC2626]/[0.07] border border-[#DC2626]/25 px-4 py-3 text-[#DC2626] text-sm font-semibold"
              role="alert"
            >
              <AlertCircle class="w-4 h-4 shrink-0 mt-0.5 text-[#DC2626]" />
              <span>{{ errorMessage }}</span>
            </div>

            <div class="pt-2">
              <button
                v-magnetic="5"
                :disabled="submitting"
                class="w-full apple-btn-primary !py-3.5 text-sm disabled:opacity-55 disabled:cursor-not-allowed"
                type="submit"
              >
                <Loader2 v-if="submitting" class="w-4 h-4 animate-spin" />
                <span>{{ submitting ? '正在验证…' : '登录' }}</span>
                <ArrowRight v-if="!submitting" class="w-4 h-4 text-[#7DD3FC]" />
              </button>
            </div>
          </form>

          <p class="pt-4 border-t border-black/[0.06] text-xs text-[#525B6A]">
            所有业务接口均受 JWT 签名校验与租户隔离保护，请使用授权账号登录。
          </p>
        </div>
      </main>
    </div>

    <footer class="relative z-20 max-w-[1280px] w-full mx-auto flex flex-wrap items-center justify-between gap-2 section-note">
      <span>金华两头乌智慧养殖平台</span>
      <span>掌上明猪 · 智慧农牧综合管理终端</span>
    </footer>
  </div>
</template>
