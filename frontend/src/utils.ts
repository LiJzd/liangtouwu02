import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";
import axios, { AxiosInstance, AxiosResponse, InternalAxiosRequestConfig } from 'axios';

// Tailwind 类合并组件
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

// Axios 实例封装

// 响应结构定义
interface ApiResponse<T = any> {
  code?: number;
  data: T;
  message: string;
}

interface HttpErrorInfo {
  status?: number;
  message: string;
  data?: unknown;
  isNetworkError: boolean;
}

// 统一子路径与 API 前缀（本地开发默认为 "/"，子路径部署时通过 VITE_BASE_PATH 如 "/liangtouwu/" 注入）
export const APP_BASE_URL = (import.meta.env.BASE_URL || '/').replace(/\/?$/, '/');
export const API_BASE_URL = `${APP_BASE_URL}api`;
export const AI_API_BASE_URL = `${APP_BASE_URL}api/v1`;
export function assetUrl(path: string): string {
  return `${APP_BASE_URL}${path.replace(/^\/+/, '')}`;
}

// 实例化 Axios
const http: AxiosInstance = axios.create({
  baseURL: API_BASE_URL, // 统一使用相对前缀，兼容根路径开发与子路径反代部署
  timeout: 120000, // 增加到 120 秒（2 分钟），因为 AI 生成简报需要时间
  headers: {
    'Content-Type': 'application/json',
  },
});

/** 令牌在 localStorage 中的键名，与 backend/frontend-sdk 保持一致。 */
export const AUTH_TOKEN_KEY = 'auth_token';

/**
 * 凭证失效事件名。
 *
 * 收到 401 时由拦截器广播，由 main.ts 转成一次路由跳转。
 * 用事件而非直接 import router：router.ts 已经 import 了本模块，
 * 反向再引一次会形成循环依赖。
 */
export const AUTH_EXPIRED_EVENT = 'liangtouwu:auth-expired';

// 请求拦截器
http.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // 认证凭证：登录后由 /auth/login 签发并存入 localStorage。
    const token = localStorage.getItem(AUTH_TOKEN_KEY);
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`;
    }

    // X-User-ID 仅在后端跑 dev_insecure_headers 模式时才被采纳，严格 JWT 模式下
    // 会被忽略。保留它是为了本地开发不必先登录；它<b>不是</b>隔离依据——
    // 真正的租户来自令牌里的 tid 声明，前端改这个头没有任何作用。
    config.headers['X-User-ID'] = localStorage.getItem('user_id') || 'demo_user';
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// 响应拦截器
http.interceptors.response.use(
  (response: AxiosResponse<ApiResponse | unknown>) => {
    const res = response.data as any;
    if (res && typeof res === 'object' && 'code' in res) {
      if (res.code === 200) return response;
      return Promise.reject({
        status: response.status,
        message: res.message || '业务错误',
        data: res,
        isNetworkError: false,
      } satisfies HttpErrorInfo);
    }
    return response;
  },
  (error) => {
    console.error('Axios Error Details:', {
      message: error.message,
      code: error.code,
      config: error.config,
      response: error.response,
      request: error.request
    });

    return Promise.reject(extractHttpError(error));
  }
);

/**
 * 把一个 axios 失败归类为结构化错误，并执行该状态码对应的副作用。
 *
 * 从拦截器里提取出来是为了能直接测：401 与 503 的区别（是否结束会话）
 * 只体现在副作用上，内联在拦截器里就只能靠端到端流程间接验证。
 */
export function extractHttpError(error: any): HttpErrorInfo {
    let message = '';
    const status = error?.response?.status;

    switch (status) {
      case 400:
        message = '请求参数错误';
        break;
      case 401:
        // 令牌缺失、过期或签名无效。清掉本地凭证，否则界面会带着一枚
        // 已经不被接受的令牌反复重试，每次都得到同样的 401。
        localStorage.removeItem(AUTH_TOKEN_KEY);
        localStorage.removeItem('user_info');
        message = '登录状态已失效，请重新登录';
        // 广播出去，让路由把用户送回登录页——只清凭证不跳转的话，
        // 用户会停在一个所有请求都失败、却看不出原因的页面上。
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
        }
        break;
      case 403:
        // 与 401 区分开：这是"身份有效但权限不足"，重新登录并不能解决，
        // 把它也说成"请重新登录"会让用户困在无效的重试里。
        message = '当前账号无权执行该操作';
        break;
      case 404:
        message = '接口请求地址不存在';
        break;
      case 500:
        message = '系统服务响应异常';
        break;
      case 503:
        // 刻意不清除令牌。服务端在"无法确认登录状态"时返回 503（而不是 401）
        // 正是为了区分这两种情况：凭证本身没问题，只是暂时校验不了。
        // 若在这里也清掉令牌，一次几秒钟的后端抖动就会把所有在线用户踢到
        // 登录页，而那个登录请求同样需要刚刚不可用的后端才能成功。
        message = '服务暂时不可用，请稍后重试';
        break;
      default:
        message = status ? `通讯链路异常 [${status}]` : '网络连接失败，请检查网络状态';
    }

    const structured: HttpErrorInfo = {
      status,
      message,
      data: error?.response?.data,
      isNetworkError: !status,
    };

    console.error('HTTP Error:', structured);
    return structured;
}

export default http;
