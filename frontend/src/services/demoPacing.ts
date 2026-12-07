/**
 * 演示节奏与拟真加载延迟调度工具
 * =========================================================================
 * - 用于为页面数据同步、多智能体 ReAct 推理、流式文本吐字注入克制而真实的停顿与微卡顿；
 * - 在 Vitest / jsdom 测试环境下自动零延迟返回，避免拖慢单测与断言超时。
 */

export function isTestRuntime(): boolean {
  try {
    if (typeof import.meta !== 'undefined' && import.meta.env?.MODE === 'test') {
      return true;
    }
  } catch {
    // ignore
  }
  if (typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent || '')) {
    return true;
  }
  return false;
}

export function randomBetween(minMs: number, maxMs: number, rand: () => number = Math.random): number {
  if (maxMs <= minMs) return Math.round(minMs);
  return Math.round(minMs + rand() * (maxMs - minMs));
}

export function waitMs(ms: number): Promise<void> {
  if (ms <= 0 || isTestRuntime()) {
    return Promise.resolve();
  }
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export async function jitterDelay(minMs: number, maxMs: number): Promise<void> {
  if (isTestRuntime()) return;
  await waitMs(randomBetween(minMs, maxMs));
}

export async function ensureMinDelay(
  startedAt: number,
  minMs: number,
  maxMs: number = minMs,
): Promise<void> {
  if (isTestRuntime()) return;
  const target = randomBetween(minMs, maxMs);
  const elapsed = Date.now() - startedAt;
  const remaining = target - elapsed;
  if (remaining > 0) {
    await waitMs(remaining);
  }
}

export interface StreamDelayOptions {
  baseMin?: number;
  baseMax?: number;
  stallChance?: number;
  rand?: () => number;
}

/**
 * 纯计算拟真 LLM 流式吐字延迟（毫秒）：
 * - 基础字符延迟 + 换行/句末标点/逗号自然停顿 + 偶发推理微卡顿
 */
export function computePacedDelayMs(chunk: string, options: StreamDelayOptions = {}): number {
  const rand = options.rand ?? Math.random;
  const baseMin = options.baseMin ?? 44;
  const baseMax = options.baseMax ?? 84;
  const stallChance = options.stallChance ?? 0.13;

  let delay = randomBetween(baseMin, baseMax, rand);

  if (chunk.includes('\n')) {
    delay += randomBetween(260, 420, rand);
  } else if (/[。！？；：]/.test(chunk)) {
    delay += randomBetween(170, 290, rand);
  } else if (/[，、]/.test(chunk)) {
    delay += randomBetween(80, 145, rand);
  }

  if (rand() < stallChance) {
    delay += randomBetween(240, 480, rand);
  }

  return delay;
}

export function computeStreamDelay(chunk: string, options: Omit<StreamDelayOptions, 'rand'> = {}): number {
  if (isTestRuntime()) return 0;
  return computePacedDelayMs(chunk, options);
}
