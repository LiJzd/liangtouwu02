/**
 * 令牌静默续期
 * =====================================
 * 令牌默认 7200 秒到期。在此之前没有任何续期动作，于是一名技术员在猪舍连续
 * 作业两小时后会毫无预警地被登出，并丢掉当前未提交的操作。
 *
 * 这里做的是**主动**续期，而不是"401 之后再补救"：拦截器收到 401 时已经清掉
 * 了本地凭证，此时手上没有可用于换新的令牌，唯一的出路就是重新登录。要避免
 * 那一刻，续期必须发生在到期之前。
 *
 * 续期时机取寿命的 75%（7200 秒的令牌约 90 分钟续一次）。留 25% 余量是为了
 * 让第一次尝试失败后仍有充足时间重试：定时器在标签页被浏览器挂起时不会准点
 * 触发，页面重新可见时也要补一次检查。
 *
 * 服务端对会话总时长设了绝对上限（默认 12 小时），到顶后续期被拒。那是刻意
 * 如此：滑动续期若无上限，一枚被复制走的令牌就成了永久凭证。因此这里也不做
 * 无限重试——`sessionExpiresIn` 见底时提前告知用户，让其在操作间隙主动重新
 * 登录，而不是在中途被打断。
 */

import { apiService } from './api';
import { AUTH_TOKEN_KEY } from './utils';

/** 在寿命走到这个比例时续期。 */
const RENEW_AT_LIFETIME_FRACTION = 0.75;

/** 单次 setTimeout 的上限，避免超出 32 位定时器范围后立即触发。 */
const MAX_TIMER_MS = 20 * 60 * 1000;

/** 续期失败后的重试间隔。503 与网络故障都属于"稍后应当能成"。 */
const RETRY_DELAY_MS = 60 * 1000;

/** 会话剩余额度低于此值时提醒用户。 */
const SESSION_WARNING_THRESHOLD_SECONDS = 10 * 60;

/**
 * 会话即将到顶事件。
 *
 * 与令牌失效事件分开：那个表示"已经不能用了"，这个表示"还能用，但请找个
 * 合适的时机重新登录"。界面对两者的处理方式完全不同。
 */
export const SESSION_EXPIRING_EVENT = 'liangtouwu:session-expiring';

interface JwtPayload {
    /** 本枚令牌的到期时刻。 */
    exp?: number;
    /**
     * 本枚令牌的签发时刻，每次续期都会前移。
     *
     * 计算续期时机用的是它，<b>不是</b> `ses`：`ses` 固定在首次登录，续期后
     * 它与 `exp` 的跨度远大于单枚令牌的寿命，据此推算会越算越早，接近会话
     * 上限时更会算出一个已经过去的时刻，从而每次 tick 都立刻续期。
     */
    iat?: number;
}

/**
 * 读取令牌载荷中的时间声明。
 *
 * 这里只是**读取未经验证的声明**，用于安排本地定时器，不作任何权限判断——
 * 真正的校验在服务端。因此解析失败不是错误，返回空对象让调用方走保守分支。
 */
export function decodeTokenClaims(token: string): JwtPayload {
    try {
        const segments = token.split('.');
        if (segments.length !== 3) {
            return {};
        }
        // JWT 用的是 base64url：转回标准 base64 再补齐填充，否则 atob 会抛。
        const normalized = segments[1].replace(/-/g, '+').replace(/_/g, '/');
        const padded = normalized.padEnd(
            normalized.length + ((4 - (normalized.length % 4)) % 4),
            '=',
        );
        const claims = JSON.parse(atob(padded));
        return typeof claims === 'object' && claims !== null ? claims : {};
    } catch {
        return {};
    }
}

/**
 * 距离下一次续期还有多少毫秒。
 *
 * 无法判断（缺 exp、解析失败）时返回 0，即"立刻续期"。这个方向是安全的：
 * 多续一次只是一个请求，而漏续会让用户在两小时后被登出。
 */
export function millisecondsUntilRenewal(token: string, now: number = Date.now()): number {
    const { exp, iat } = decodeTokenClaims(token);
    if (typeof exp !== 'number') {
        return 0;
    }

    const expiresAtMs = exp * 1000;
    if (expiresAtMs <= now) {
        // 已经过期，续期换不回来了，交给 401 流程处理。
        return 0;
    }

    // 缺 iat 时退回"从现在起算剩余寿命"，续期会发生得更早一些——多续一次
    // 只是一个请求，方向是安全的。
    const issuedAtMs = typeof iat === 'number' ? Math.min(iat * 1000, now) : now;
    const lifetimeMs = expiresAtMs - issuedAtMs;
    const renewAtMs = issuedAtMs + lifetimeMs * RENEW_AT_LIFETIME_FRACTION;

    return Math.max(0, renewAtMs - now);
}

let timer: ReturnType<typeof setTimeout> | null = null;
let running = false;
let visibilityHandler: (() => void) | null = null;

function clearTimer(): void {
    if (timer !== null) {
        clearTimeout(timer);
        timer = null;
    }
}

function schedule(delayMs: number): void {
    clearTimer();
    if (!running) {
        return;
    }
    // 拆成不超过 MAX_TIMER_MS 的分段：标签页长时间挂起后，一个超长定时器
    // 的触发时刻并不可靠，分段重排等于顺便做了校准。
    timer = setTimeout(() => void tick(), Math.min(delayMs, MAX_TIMER_MS));
}

async function tick(): Promise<void> {
    if (!running) {
        return;
    }

    const token = localStorage.getItem(AUTH_TOKEN_KEY);
    if (!token) {
        // 已登出。停下来，等下一次登录重新启动。
        return;
    }

    const waitMs = millisecondsUntilRenewal(token);
    if (waitMs > 0) {
        schedule(waitMs);
        return;
    }

    try {
        const renewed = await apiService.refreshToken();
        if (!renewed) {
            return;
        }

        if (
            renewed.sessionExpiresIn > 0 &&
            renewed.sessionExpiresIn <= SESSION_WARNING_THRESHOLD_SECONDS &&
            typeof window !== 'undefined'
        ) {
            window.dispatchEvent(
                new CustomEvent(SESSION_EXPIRING_EVENT, {
                    detail: { secondsRemaining: renewed.sessionExpiresIn },
                }),
            );
        }

        schedule(millisecondsUntilRenewal(renewed.token));
    } catch (error: any) {
        if (error?.status === 401) {
            // 会话到顶、令牌被吊销或账号被禁用。拦截器已经清凭证并广播了
            // 失效事件，这里不再重试——重试只会得到同一个 401。
            console.info('[auth] 续期被拒绝，会话结束', error?.message);
            return;
        }
        // 503 或网络故障：令牌还有效，稍后再试。
        console.warn('[auth] 续期暂时失败，将重试', error?.message);
        schedule(RETRY_DELAY_MS);
    }
}

/**
 * 启动静默续期。
 *
 * 幂等：重复调用不会叠加定时器。登录成功后与应用启动时各调一次即可。
 */
export function startSessionRenewal(): void {
    if (running) {
        return;
    }
    running = true;

    // 立即跑一次而不是等第一个定时器：页面刷新后手上的令牌可能已经过了
    // 续期点（浏览器关闭期间定时器并不存在），此时应当马上补上。
    void tick();

    if (typeof document !== 'undefined' && visibilityHandler === null) {
        visibilityHandler = () => {
            if (document.visibilityState === 'visible') {
                // 标签页在后台时定时器可能被节流到分钟级甚至暂停，
                // 回到前台先按真实时间重新判断一次。
                void tick();
            }
        };
        document.addEventListener('visibilitychange', visibilityHandler);
    }
}

/** 停止续期。登出时调用。 */
export function stopSessionRenewal(): void {
    running = false;
    clearTimer();
    if (visibilityHandler !== null && typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', visibilityHandler);
        visibilityHandler = null;
    }
}
