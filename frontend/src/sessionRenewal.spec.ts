/**
 * 静默续期的时机与失败处理
 * =====================================
 * 这里要盯住的性质有三条，都是"功能看起来正常但保护已失效"的那类：
 *
 * 1. 续期时机按**本枚令牌的寿命**推算（`iat`→`exp`），不是按会话起点（`ses`）。
 *    用 `ses` 会随着续期次数越算越早，接近会话上限时算出的时刻已经过去，
 *    于是每次 tick 都立刻续期——一个安静的请求循环。
 * 2. 401 不重试。会话到顶或令牌被吊销时重试只会得到同一个 401。
 * 3. 503 与网络故障要重试。此时令牌仍然有效，放弃就等于把一次几秒的抖动
 *    升级成一次登出。
 */

import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest';

import { AUTH_TOKEN_KEY } from './utils';

const TOKEN_KEY = AUTH_TOKEN_KEY;

/** 造一枚只含时间声明的令牌。签名部分不参与本地解析，填占位即可。 */
function makeToken(claims: Record<string, unknown>): string {
    const encode = (obj: Record<string, unknown>) =>
        btoa(JSON.stringify(obj)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    return `${encode({ alg: 'HS256', typ: 'JWT' })}.${encode(claims)}.signature`;
}

const refreshToken = vi.fn();

vi.mock('./api', () => ({
    apiService: {
        refreshToken: (...args: unknown[]) => refreshToken(...args),
    },
}));

/**
 * 与本目录其他测试一致：自备 localStorage 替身，不依赖运行环境提供的实现。
 */
function stubLocalStorage() {
    const store = new Map<string, string>();
    vi.stubGlobal('localStorage', {
        getItem: vi.fn((key: string) => store.get(key) ?? null),
        setItem: vi.fn((key: string, value: string) => store.set(key, value)),
        removeItem: vi.fn((key: string) => store.delete(key)),
        clear: vi.fn(() => store.clear()),
    });
    return store;
}

let sessionRenewal: typeof import('./sessionRenewal');

beforeEach(async () => {
    vi.resetModules();
    refreshToken.mockReset();
    stubLocalStorage();
    vi.useFakeTimers();
    sessionRenewal = await import('./sessionRenewal');
});

afterEach(() => {
    // 模块级状态（running / timer / visibility 监听）跨测试残留会让后一个测试
    // 收到前一个排下的定时器，所以每次都显式停掉。
    sessionRenewal?.stopSessionRenewal();
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

// ---------------------------------------------------------------------------
// 续期时机
// ---------------------------------------------------------------------------

describe('millisecondsUntilRenewal', () => {
    it('在寿命的 75% 处续期', () => {
        const now = 1_700_000_000_000;
        const iat = now / 1000;
        const token = makeToken({ iat, exp: iat + 7200 });

        // 7200 秒的 75% = 5400 秒
        expect(sessionRenewal.millisecondsUntilRenewal(token, now)).toBe(5400 * 1000);
    });

    it('按本枚令牌的寿命推算，不受会话起点影响', () => {
        const now = 1_700_000_000_000;
        const iat = now / 1000;
        // 会话已经进行了 11 小时（接近 12 小时上限），但这枚令牌是刚签发的。
        const token = makeToken({ iat, exp: iat + 7200, ses: iat - 39600 });

        expect(sessionRenewal.millisecondsUntilRenewal(token, now)).toBe(5400 * 1000);
    });

    it('对一枚已过半的令牌给出更短的等待', () => {
        const now = 1_700_000_000_000;
        const iat = now / 1000 - 3600; // 一小时前签发
        const token = makeToken({ iat, exp: iat + 7200 });

        // 续期点在签发后 5400 秒，此刻已过去 3600 秒，还剩 1800 秒。
        expect(sessionRenewal.millisecondsUntilRenewal(token, now)).toBe(1800 * 1000);
    });

    it('已经过了续期点则返回 0', () => {
        const now = 1_700_000_000_000;
        const iat = now / 1000 - 6000;
        const token = makeToken({ iat, exp: iat + 7200 });

        expect(sessionRenewal.millisecondsUntilRenewal(token, now)).toBe(0);
    });

    it('已过期的令牌返回 0，交给 401 流程', () => {
        const now = 1_700_000_000_000;
        const token = makeToken({ iat: now / 1000 - 8000, exp: now / 1000 - 100 });

        expect(sessionRenewal.millisecondsUntilRenewal(token, now)).toBe(0);
    });

    it('缺 exp 时返回 0：宁可多续一次，不可漏续', () => {
        expect(sessionRenewal.millisecondsUntilRenewal(makeToken({ sub: 'x' }))).toBe(0);
    });

    it('无法解析的令牌返回 0 而不是抛异常', () => {
        expect(sessionRenewal.millisecondsUntilRenewal('not-a-jwt')).toBe(0);
        expect(sessionRenewal.millisecondsUntilRenewal('a.b.c')).toBe(0);
        expect(sessionRenewal.millisecondsUntilRenewal('')).toBe(0);
    });
});

describe('decodeTokenClaims', () => {
    it('读出时间声明', () => {
        const claims = sessionRenewal.decodeTokenClaims(makeToken({ iat: 111, exp: 222 }));
        expect(claims).toEqual({ iat: 111, exp: 222 });
    });

    it('对畸形输入返回空对象', () => {
        expect(sessionRenewal.decodeTokenClaims('garbage')).toEqual({});
    });
});

// ---------------------------------------------------------------------------
// 启动与调度
// ---------------------------------------------------------------------------

describe('startSessionRenewal', () => {
    it('没有令牌时不发请求', async () => {
        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);

        expect(refreshToken).not.toHaveBeenCalled();
    });

    it('令牌尚未到续期点时不立即续期', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec, exp: nowSec + 7200 }));

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);

        expect(refreshToken).not.toHaveBeenCalled();
    });

    it('令牌已过续期点时立即续期', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        // 刷新页面时常见的情形：浏览器关闭期间没有定时器在跑。
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
        refreshToken.mockResolvedValue({
            token: makeToken({ iat: nowSec, exp: nowSec + 7200 }),
            sessionExpiresIn: 30000,
        });

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);

        expect(refreshToken).toHaveBeenCalledTimes(1);
    });

    it('重复启动不会叠加定时器', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
        refreshToken.mockResolvedValue({
            token: makeToken({ iat: nowSec, exp: nowSec + 7200 }),
            sessionExpiresIn: 30000,
        });

        sessionRenewal.startSessionRenewal();
        sessionRenewal.startSessionRenewal();
        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);

        expect(refreshToken).toHaveBeenCalledTimes(1);
    });

    it('续期成功后按新令牌重新排期，不进入循环', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
        refreshToken.mockImplementation(async () => {
            const t = Math.floor(Date.now() / 1000);
            const fresh = makeToken({ iat: t, exp: t + 7200 });
            localStorage.setItem(TOKEN_KEY, fresh);
            return { token: fresh, sessionExpiresIn: 30000 };
        });

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        expect(refreshToken).toHaveBeenCalledTimes(1);

        // 再走 20 分钟（一个定时器分段）。新令牌的续期点在 90 分钟后，
        // 因此不应再次续期。
        await vi.advanceTimersByTimeAsync(20 * 60 * 1000);
        expect(refreshToken).toHaveBeenCalledTimes(1);
    });

    it('会话额度见底时广播提醒', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
        refreshToken.mockResolvedValue({
            token: makeToken({ iat: nowSec, exp: nowSec + 7200 }),
            sessionExpiresIn: 300, // 5 分钟
        });

        const listener = vi.fn();
        window.addEventListener(sessionRenewal.SESSION_EXPIRING_EVENT, listener);
        try {
            sessionRenewal.startSessionRenewal();
            await vi.advanceTimersByTimeAsync(0);
        } finally {
            window.removeEventListener(sessionRenewal.SESSION_EXPIRING_EVENT, listener);
        }

        expect(listener).toHaveBeenCalledTimes(1);
        expect(listener.mock.calls[0][0].detail).toEqual({ secondsRemaining: 300 });
    });

    it('额度充足时不广播提醒', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
        refreshToken.mockResolvedValue({
            token: makeToken({ iat: nowSec, exp: nowSec + 7200 }),
            sessionExpiresIn: 30000,
        });

        const listener = vi.fn();
        window.addEventListener(sessionRenewal.SESSION_EXPIRING_EVENT, listener);
        try {
            sessionRenewal.startSessionRenewal();
            await vi.advanceTimersByTimeAsync(0);
        } finally {
            window.removeEventListener(sessionRenewal.SESSION_EXPIRING_EVENT, listener);
        }

        expect(listener).not.toHaveBeenCalled();
    });
});

// ---------------------------------------------------------------------------
// 失败处理
// ---------------------------------------------------------------------------

describe('续期失败', () => {
    function armExpiredToken() {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
    }

    it('401 不重试：会话已结束，重试只会得到同一个 401', async () => {
        armExpiredToken();
        refreshToken.mockRejectedValue({ status: 401, message: '登录状态已失效' });

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        expect(refreshToken).toHaveBeenCalledTimes(1);

        await vi.advanceTimersByTimeAsync(10 * 60 * 1000);
        expect(refreshToken).toHaveBeenCalledTimes(1);
    });

    it('503 稍后重试：令牌仍然有效，不该因一次抖动登出', async () => {
        armExpiredToken();
        refreshToken.mockRejectedValue({ status: 503, message: '服务暂时不可用' });

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        expect(refreshToken).toHaveBeenCalledTimes(1);

        await vi.advanceTimersByTimeAsync(60 * 1000);
        expect(refreshToken).toHaveBeenCalledTimes(2);
    });

    it('网络故障同样重试', async () => {
        armExpiredToken();
        refreshToken.mockRejectedValue({ isNetworkError: true, message: '网络连接失败' });

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        await vi.advanceTimersByTimeAsync(60 * 1000);

        expect(refreshToken).toHaveBeenCalledTimes(2);
    });

    it('重试期间成功即恢复正常排期', async () => {
        armExpiredToken();
        const nowSec = Math.floor(Date.now() / 1000);
        refreshToken
            .mockRejectedValueOnce({ status: 503, message: '服务暂时不可用' })
            .mockImplementation(async () => {
                const t = Math.floor(Date.now() / 1000);
                const fresh = makeToken({ iat: t, exp: t + 7200 });
                localStorage.setItem(TOKEN_KEY, fresh);
                return { token: fresh, sessionExpiresIn: 30000 };
            });
        expect(nowSec).toBeGreaterThan(0);

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        await vi.advanceTimersByTimeAsync(60 * 1000);
        expect(refreshToken).toHaveBeenCalledTimes(2);

        // 已经换到新令牌，接下来 20 分钟内不应再有请求。
        await vi.advanceTimersByTimeAsync(20 * 60 * 1000);
        expect(refreshToken).toHaveBeenCalledTimes(2);
    });
});

// ---------------------------------------------------------------------------
// 停止
// ---------------------------------------------------------------------------

describe('stopSessionRenewal', () => {
    it('停止后不再续期', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec, exp: nowSec + 7200 }));

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        sessionRenewal.stopSessionRenewal();

        await vi.advanceTimersByTimeAsync(3 * 60 * 60 * 1000);
        expect(refreshToken).not.toHaveBeenCalled();
    });

    it('停止后可以重新启动：登出再登录必须恢复续期', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 6000, exp: nowSec + 1200 }));
        refreshToken.mockResolvedValue({
            token: makeToken({ iat: nowSec, exp: nowSec + 7200 }),
            sessionExpiresIn: 30000,
        });

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        expect(refreshToken).toHaveBeenCalledTimes(1);

        sessionRenewal.stopSessionRenewal();

        // 重新启动后手上仍是一枚已过续期点的令牌，应当再续一次。
        // 若 stop 之后 start 起不来，登出再登录的用户就不再有续期保护了。
        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        expect(refreshToken).toHaveBeenCalledTimes(2);
    });

    it('登出清掉令牌后，已排期的定时器不会发请求', async () => {
        const nowSec = Math.floor(Date.now() / 1000);
        localStorage.setItem(TOKEN_KEY, makeToken({ iat: nowSec - 5000, exp: nowSec + 2200 }));

        sessionRenewal.startSessionRenewal();
        await vi.advanceTimersByTimeAsync(0);
        localStorage.removeItem(TOKEN_KEY);

        await vi.advanceTimersByTimeAsync(60 * 60 * 1000);
        expect(refreshToken).not.toHaveBeenCalled();
    });
});
