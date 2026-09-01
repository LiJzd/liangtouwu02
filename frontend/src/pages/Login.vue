<script setup lang="ts">
/**
 * 登录页
 * =====================================
 * 服务端已切到严格 JWT 模式，但此前前端<b>没有登录入口</b>：
 * `apiService.login()` 存在却无人调用，令牌永远不会被签发，于是每个请求都是
 * 未认证的。这个页面补上这个入口。
 *
 * 几处刻意的处理：
 * - 失败信息直接透传服务端措辞。服务端对"账号不存在"与"口令错误"返回完全
 *   相同的文本，前端不得再做区分（例如先探测账号是否存在），否则会把服务端
 *   刚刚堵上的用户名枚举通道又打开。
 * - 提交期间禁用按钮，避免重复提交导致多次 BCrypt 校验（每次约 46ms）。
 * - 不做任何前端"记住密码"。
 */
import { ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { apiService } from '../api';
import { startSessionRenewal } from '../sessionRenewal';

const router = useRouter();
const route = useRoute();

const username = ref('');
const password = ref('');
const errorMessage = ref('');
const submitting = ref(false);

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
      // 令牌到手才排续期。上一次登出已经把它停了，不在这里重启的话，
      // 本次会话到期时用户会被无预警登出。
      startSessionRenewal();

      // 登录前被拦下的目标页，登录后直接送回去。
      const redirect = typeof route.query.redirect === 'string'
        ? route.query.redirect
        : '/dashboard';
      await router.replace(redirect);
      return;
    }

    errorMessage.value = res?.message || '登录失败，请重试';
  } catch (err: any) {
    // 拦截器已把 401/403 等转成结构化错误；直接用它的措辞，不再自行改写。
    errorMessage.value = err?.message || '无法连接服务，请检查网络';
  } finally {
    submitting.value = false;
    // 无论成败都不保留明文口令。
    password.value = '';
  }
}
</script>

<template>
  <div class="min-h-[100dvh] flex items-center justify-center bg-emerald-50/40 px-4">
    <div class="w-full max-w-sm bg-white/90 backdrop-blur-md border border-emerald-200 rounded-2xl shadow-xl p-8">
      <div class="flex flex-col items-center gap-3 mb-8">
        <img alt="掌上明猪" class="h-10 object-contain" src="/logo.png" />
        <h1 class="font-headline text-lg font-bold text-emerald-900">两头乌智能养殖</h1>
        <p class="text-on-surface-variant/80 text-[10px] font-bold uppercase tracking-widest">
          请登录以继续
        </p>
      </div>

      <form class="space-y-5" @submit.prevent="handleSubmit">
        <div class="space-y-1.5">
          <label class="block font-inter text-xs font-semibold text-emerald-900" for="login-username">
            账号
          </label>
          <input
            id="login-username"
            v-model="username"
            autocomplete="username"
            class="w-full px-3 py-2.5 rounded-lg border border-emerald-200 bg-white font-inter text-sm text-emerald-900 outline-none focus:border-secondary focus:ring-2 focus:ring-secondary/20 transition"
            name="username"
            type="text"
          />
        </div>

        <div class="space-y-1.5">
          <label class="block font-inter text-xs font-semibold text-emerald-900" for="login-password">
            口令
          </label>
          <input
            id="login-password"
            v-model="password"
            autocomplete="current-password"
            class="w-full px-3 py-2.5 rounded-lg border border-emerald-200 bg-white font-inter text-sm text-emerald-900 outline-none focus:border-secondary focus:ring-2 focus:ring-secondary/20 transition"
            name="password"
            type="password"
          />
        </div>

        <!--
          role="alert" 使读屏软件在错误出现时主动播报，而不是等用户自己
          再次浏览到这个区域。
        -->
        <p
          v-if="errorMessage"
          class="flex items-start gap-1.5 text-rose-600 font-inter text-xs font-medium"
          role="alert"
        >
          <span class="material-symbols-outlined text-sm leading-none mt-px">error</span>
          <span>{{ errorMessage }}</span>
        </p>

        <button
          :disabled="submitting"
          class="w-full flex items-center justify-center gap-2 bg-secondary text-white px-6 py-2.5 rounded-lg font-headline text-sm font-bold shadow-lg shadow-secondary/30 hover:scale-[1.01] active:scale-95 transition-all border-none disabled:opacity-60 disabled:cursor-not-allowed disabled:hover:scale-100"
          type="submit"
        >
          <span
            v-if="submitting"
            class="material-symbols-outlined text-base animate-spin leading-none"
          >progress_activity</span>
          <span>{{ submitting ? '正在登录…' : '登录' }}</span>
        </button>
      </form>
    </div>
  </div>
</template>
