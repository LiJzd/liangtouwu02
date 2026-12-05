import { reactive } from 'vue';
import type { Alert } from '../api';
import { AUTH_TOKEN_KEY } from '../utils';

const API_BASE_URL = `${(import.meta.env.BASE_URL || '/').replace(/\/?$/, '/')}api`;

export const ALERT_RECEIVED_EVENT = 'liangtouwu-alert-received';
export const SIMULATION_ACTION_EVENT = 'liangtouwu-simulation-action';

interface AlertBroadcastEvent {
  eventId: string;
  spokenText: string;
  alert: Alert;
}

export interface PigBotCachedAlert {
  cacheKey: string;
  eventId: string;
  spokenText: string;
  alert: Alert;
  receivedAt: number;
  consumed: boolean;
}

export const alertVoiceState = reactive({
  connected: false,
  speaking: false,
  pendingCount: 0,
  requiresInteraction: false,
  serviceUnavailable: false,
  lastError: '',
  useBrowserTTS: true,
});

const queue: AlertBroadcastEvent[] = [];
const seenEventIds = new Set<string>();
const PIGBOT_ALERT_CACHE_STORAGE_KEY = 'liangtouwu-pigbot-alert-cache';
const PIGBOT_ALERT_CACHE_LIMIT = 50;
const pigBotAlertCache: PigBotCachedAlert[] = loadPigBotAlertCache();

export function buildPigBotAlertCacheKey(alert: Alert) {
  return `${String(alert.id ?? 'unknown')}-${alert.timestamp ?? 'unknown'}`;
}

export function consumePendingPigBotAlerts(): PigBotCachedAlert[] {
  const pendingAlerts = pigBotAlertCache
    .filter((item) => !item.consumed)
    .reverse()
    .map((item) => ({
      ...item,
      alert: { ...item.alert },
    }));

  if (pendingAlerts.length === 0) {
    return pendingAlerts;
  }

  pigBotAlertCache.forEach((item) => {
    if (!item.consumed) {
      item.consumed = true;
    }
  });
  persistPigBotAlertCache();

  return pendingAlerts;
}

export function markPigBotAlertAsConsumed(cacheKey: string) {
  const target = pigBotAlertCache.find((item) => item.cacheKey === cacheKey);
  if (!target || target.consumed) {
    return;
  }

  target.consumed = true;
  persistPigBotAlertCache();
}

/**
 * 同步清理本地模拟告警缓存（防止在 Alerts 页面删除/清空后刷新原地复活）
 */
export function removeCachedAlertsByIds(ids?: (number | string)[]) {
  if (!ids) {
    pigBotAlertCache.length = 0;
  } else {
    const idSet = new Set(ids.map((x) => String(x)));
    for (let i = pigBotAlertCache.length - 1; i >= 0; i--) {
      if (idSet.has(String(pigBotAlertCache[i].alert?.id))) {
        pigBotAlertCache.splice(i, 1);
      }
    }
  }
  persistPigBotAlertCache();
}

let started = false;
let userUnlockedAudio = false;
let sseAbortController: AbortController | null = null;
let reconnectTimer: number | null = null;
let audioElement: HTMLAudioElement | null = null;
let moduleDetachUnlockListeners: (() => void) | null = null;

function isTestDomEnv(): boolean {
  return typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent || '');
}

export function setTTSMode(useBrowser: boolean) {
  alertVoiceState.useBrowserTTS = useBrowser;
}

export function startAlertVoiceListener() {
  if (isTestDomEnv()) {
    return;
  }
  const token = typeof localStorage !== 'undefined' ? localStorage.getItem(AUTH_TOKEN_KEY) : null;
  if (!token) {
    return;
  }

  if (started) {
    if (!alertVoiceState.connected && !sseAbortController) {
      void connectAuthenticatedStream();
    }
    return;
  }
  started = true;

  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    speechSynthesis.onvoiceschanged = () => {
      speechSynthesis.getVoices();
    };
    speechSynthesis.getVoices();
  }

  if (typeof Audio !== 'undefined') {
    audioElement = new Audio();
    audioElement.preload = 'auto';
  }

  const unlock = () => {
    userUnlockedAudio = true;
    alertVoiceState.requiresInteraction = false;
    moduleDetachUnlockListeners?.();
    void drainQueue();
  };

  moduleDetachUnlockListeners = () => {
    window.removeEventListener('click', unlock);
    window.removeEventListener('keydown', unlock);
    window.removeEventListener('touchstart', unlock);
    moduleDetachUnlockListeners = null;
  };

  window.addEventListener('click', unlock, { passive: true });
  window.addEventListener('keydown', unlock, { passive: true });
  window.addEventListener('touchstart', unlock, { passive: true });

  void connectAuthenticatedStream();
}

export function stopAlertVoiceListener() {
  started = false;

  moduleDetachUnlockListeners?.();

  if (sseAbortController) {
    sseAbortController.abort();
    sseAbortController = null;
  }

  clearReconnectTimer();

  if (audioElement) {
    audioElement.pause();
    audioElement.src = '';
    audioElement = null;
  }

  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {
      // ignore speechSynthesis errors in restricted environments
    }
  }

  queue.length = 0;
  seenEventIds.clear();
  alertVoiceState.connected = false;
  alertVoiceState.speaking = false;
  alertVoiceState.pendingCount = 0;
}

function loadPigBotAlertCache(): PigBotCachedAlert[] {
  if (typeof window === 'undefined' || !window.sessionStorage) {
    return [];
  }

  try {
    const rawCache = window.sessionStorage.getItem(PIGBOT_ALERT_CACHE_STORAGE_KEY);
    if (!rawCache) {
      return [];
    }

    const parsed = JSON.parse(rawCache);
    if (!Array.isArray(parsed)) {
      return [];
    }

    return parsed
      .filter((item): item is PigBotCachedAlert => {
        return Boolean(item && typeof item.cacheKey === 'string' && item.alert);
      })
      .slice(0, PIGBOT_ALERT_CACHE_LIMIT);
  } catch {
    return [];
  }
}

function persistPigBotAlertCache() {
  if (typeof window === 'undefined' || !window.sessionStorage) {
    return;
  }

  try {
    window.sessionStorage.setItem(
      PIGBOT_ALERT_CACHE_STORAGE_KEY,
      JSON.stringify(pigBotAlertCache.slice(0, PIGBOT_ALERT_CACHE_LIMIT)),
    );
  } catch {
    // ignore storage quota errors
  }
}

function cachePigBotAlert(payload: AlertBroadcastEvent) {
  const cacheKey = buildPigBotAlertCacheKey(payload.alert);
  const existing = pigBotAlertCache.find((item) => item.cacheKey === cacheKey);

  if (existing) {
    existing.eventId = payload.eventId;
    existing.spokenText = payload.spokenText;
    existing.alert = payload.alert;
    existing.receivedAt = Date.now();
    persistPigBotAlertCache();
    return existing;
  }

  pigBotAlertCache.unshift({
    cacheKey,
    eventId: payload.eventId,
    spokenText: payload.spokenText,
    alert: payload.alert,
    receivedAt: Date.now(),
    consumed: false,
  });

  if (pigBotAlertCache.length > PIGBOT_ALERT_CACHE_LIMIT) {
    pigBotAlertCache.length = PIGBOT_ALERT_CACHE_LIMIT;
  }

  persistPigBotAlertCache();
  return pigBotAlertCache[0];
}

async function drainQueue() {
  if (!audioElement || alertVoiceState.speaking || queue.length === 0) {
    return;
  }

  if (!userUnlockedAudio) {
    alertVoiceState.requiresInteraction = true;
    return;
  }

  const next = queue[0];
  alertVoiceState.speaking = true;

  try {
    if (alertVoiceState.useBrowserTTS) {
      for (let i = 0; i < 3; i++) {
        await synthesizeSpeechBrowser(next.spokenText);
      }
    } else {
      const audioBlob = await synthesizeSpeechServer(next.spokenText);
      if (audioBlob.size > 0) {
        const objectUrl = URL.createObjectURL(audioBlob);
        for (let i = 0; i < 3; i++) {
          await playAudio(objectUrl);
        }
        URL.revokeObjectURL(objectUrl);
      }
    }

    queue.shift();
    alertVoiceState.pendingCount = queue.length;
    alertVoiceState.lastError = '';
  } catch (error) {
    const message = error instanceof Error ? error.message : '语音播报失败';
    alertVoiceState.lastError = message;

    if (message.includes('用户交互') || message.includes('自动播放')) {
      alertVoiceState.requiresInteraction = true;
      userUnlockedAudio = false;
      return;
    }

    queue.shift();
    alertVoiceState.pendingCount = queue.length;
  } finally {
    alertVoiceState.speaking = false;
    if (queue.length > 0 && userUnlockedAudio) {
      void drainQueue();
    }
  }
}

async function playAudio(objectUrl: string) {
  if (!objectUrl) return;
  if (!audioElement) throw new Error('音频播放器未初始化');

  audioElement.src = objectUrl;
  try {
    await audioElement.play();
  } catch {
    throw new Error('浏览器阻止了自动播放，请先与页面进行一次交互后再继续播报');
  }

  await new Promise<void>((resolve, reject) => {
    if (!audioElement) {
      resolve();
      return;
    }
    audioElement.onended = () => resolve();
    audioElement.onerror = () => reject(new Error('音频播放失败'));
  });
}

function synthesizeSpeechBrowser(text: string): Promise<Blob> {
  return new Promise((resolve, reject) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      reject(new Error('浏览器不支持语音合成功能'));
      return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'zh-CN';
    utterance.rate = 1.0;
    utterance.pitch = 1.0;
    utterance.volume = 1.0;

    const voices = speechSynthesis.getVoices();
    const chineseVoice = voices.find(
      (voice) => voice.lang.startsWith('zh') || voice.lang.startsWith('cmn'),
    );
    if (chineseVoice) {
      utterance.voice = chineseVoice;
    }

    utterance.onend = () => resolve(new Blob([], { type: 'audio/wav' }));
    utterance.onerror = (event) => reject(new Error(`语音合成失败: ${event.error}`));

    speechSynthesis.speak(utterance);
  });
}

async function synthesizeSpeechServer(text: string): Promise<Blob> {
  const token = localStorage.getItem(AUTH_TOKEN_KEY);
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-User-ID': localStorage.getItem('user_id') || 'demo_user',
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const response = await fetch(buildApiUrl('/alerts/tts'), {
    method: 'POST',
    headers,
    credentials: 'include',
    body: JSON.stringify({ text }),
  });

  if (!response.ok) {
    // 若后端未配置讯飞密钥 (503) 或鉴权受限，自动优雅降级为浏览器原生 TTS
    if (response.status === 503 || response.status === 401) {
      alertVoiceState.serviceUnavailable = true;
      alertVoiceState.useBrowserTTS = true;
      return synthesizeSpeechBrowser(text);
    }
    throw new Error(`语音服务请求失败 [${response.status}]`);
  }

  alertVoiceState.serviceUnavailable = false;
  const blob = await response.blob();
  if (blob.size === 0) {
    return synthesizeSpeechBrowser(text);
  }
  return blob;
}

function handleIncomingAlert(payload: AlertBroadcastEvent) {
  alertVoiceState.connected = true;

  const uniqueId = payload.eventId || `${payload.alert.id}-${payload.alert.timestamp}`;
  if (seenEventIds.has(uniqueId)) {
    return;
  }
  seenEventIds.add(uniqueId);

  if (seenEventIds.size > 1000) {
    const firstId = seenEventIds.values().next().value;
    if (firstId) seenEventIds.delete(firstId);
  }

  cachePigBotAlert(payload);
  queue.push(payload);
  alertVoiceState.pendingCount = queue.length;

  window.dispatchEvent(new CustomEvent<Alert>(ALERT_RECEIVED_EVENT, { detail: payload.alert }));

  const msg = payload.alert.message || '';
  const type = payload.alert.type || '';
  const spoken = payload.spokenText || '';

  const isSimulated = spoken.includes('模拟') || type.includes('模拟') || msg.includes('模拟');
  const isEnvironment =
    spoken.includes('环境') || type.includes('环境') || spoken.includes('氨气') || msg.includes('氨气');
  const isHealth =
    spoken.includes('体温') ||
    type.includes('体温') ||
    spoken.includes('健康') ||
    type.includes('健康') ||
    spoken.includes('活跃度');

  if (isSimulated) {
    let action = '系统自动化巡检与评估';
    let icon = 'brain';

    if (isEnvironment) {
      action = '自动调用风扇进行排风';
      icon = 'fan';
    } else if (isHealth) {
      action = '自动生成诊断建议并通知兽医';
      icon = 'medical';
    } else if (spoken.includes('异常') || type.includes('异常')) {
      action = 'AI 深度分析任务下发中';
      icon = 'brain';
    }

    window.dispatchEvent(
      new CustomEvent(SIMULATION_ACTION_EVENT, {
        detail: {
          action,
          icon,
          target: payload.alert.area || '实验室',
        },
      }),
    );
  }

  void drainQueue();
}

/**
 * 使用带 Bearer 令牌的 fetch + ReadableStream 建立零 401 的认证 SSE 长连接
 */
async function connectAuthenticatedStream() {
  if (!started || isTestDomEnv()) return;

  const token = localStorage.getItem(AUTH_TOKEN_KEY);
  if (!token) {
    alertVoiceState.connected = false;
    return;
  }

  if (sseAbortController) {
    sseAbortController.abort();
  }
  const controller = new AbortController();
  sseAbortController = controller;

  try {
    const response = await fetch(buildApiUrl('/alerts/stream'), {
      method: 'GET',
      headers: {
        Accept: 'text/event-stream',
        Authorization: `Bearer ${token}`,
        'X-User-ID': localStorage.getItem('user_id') || 'demo_user',
      },
      signal: controller.signal,
    });

    if (response.status === 401 || response.status === 403) {
      alertVoiceState.connected = false;
      sseAbortController = null;
      // 认证失效时不死循环重连，等待下次重新登录唤醒
      return;
    }

    if (!response.ok || !response.body) {
      throw new Error(`SSE status ${response.status}`);
    }

    alertVoiceState.connected = true;
    alertVoiceState.lastError = '';
    clearReconnectTimer();

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    const parseBlock = (block: string) => {
      const lines = block.split(/\r?\n/);
      let eventName = 'message';
      const dataLines: string[] = [];

      for (const line of lines) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim();
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim());
        }
      }

      if (eventName === 'connected' || eventName === 'heartbeat') {
        alertVoiceState.connected = true;
        return;
      }

      if (dataLines.length > 0) {
        try {
          const parsed = JSON.parse(dataLines.join('\n'));
          if (eventName === 'alert' || parsed?.alert) {
            handleIncomingAlert(parsed as AlertBroadcastEvent);
          }
        } catch {
          // ignore non-json comment/keepalive frames
        }
      }
    };

    while (started && !controller.signal.aborted) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep = buffer.indexOf('\n\n');
      while (sep !== -1) {
        parseBlock(buffer.slice(0, sep));
        buffer = buffer.slice(sep + 2);
        sep = buffer.indexOf('\n\n');
      }
    }

    if (started && !controller.signal.aborted) {
      alertVoiceState.connected = false;
      scheduleReconnect();
    }
  } catch (err: any) {
    if (controller.signal.aborted || err?.name === 'AbortError') {
      return;
    }
    alertVoiceState.connected = false;
    scheduleReconnect();
  } finally {
    if (sseAbortController === controller) {
      sseAbortController = null;
    }
  }
}

function scheduleReconnect() {
  if (!started || reconnectTimer !== null) {
    return;
  }

  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = null;
    void connectAuthenticatedStream();
  }, 5000);
}

function clearReconnectTimer() {
  if (reconnectTimer === null) {
    return;
  }
  window.clearTimeout(reconnectTimer);
  reconnectTimer = null;
}

function buildApiUrl(path: string) {
  return `${API_BASE_URL}${path}`;
}
