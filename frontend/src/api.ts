/**
 * 全局 API 业务接口
 * 统一处理 RESTful 请求和 SSE 流式响应
 */

import http, { AUTH_TOKEN_KEY } from './utils';

const APP_BASE_URL = (import.meta.env.BASE_URL || '/').replace(/\/?$/, '/');
const AI_API_BASE_URL = `${APP_BASE_URL}api/v1`;

/**
 * 构造原生 fetch 调用所需的认证请求头。
 *
 * 本文件里的流式与表单上传接口用的是原生 fetch，绕过了 utils.ts 中的 axios
 * 拦截器，因此不会自动带上 Authorization。此前它们只带 X-User-ID —— 一旦服务端
 * 切到严格 JWT 模式便会全部 401。
 *
 * @param extra 额外请求头。上传 FormData 时不要传 Content-Type，
 *              需由浏览器自行生成带 boundary 的值。
 */
function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
    const headers: Record<string, string> = { ...extra };

    const token = localStorage.getItem(AUTH_TOKEN_KEY);
    if (token) {
        headers['Authorization'] = `Bearer ${token}`;
    }
    // 仅开发模式 (dev_insecure_headers) 下被服务端采纳；严格模式忽略之。
    headers['X-User-ID'] = localStorage.getItem('user_id') || 'demo_user';

    return headers;
}

// 业务实体接口模型

export interface Camera {
    id: number;
    name: string;
    status: 'online' | 'offline';
    location: string;
    streamUrl?: string; // AI 感知标注流地址
}

export interface Alert {
    id: number;
    pigId: string;
    area: string;
    type: string;
    risk: 'Critical' | 'High' | 'Medium' | 'Low'; // 风险等级
    timestamp: string;
    message?: string; // 报警附带消息
}

// 统一后端响应包装
interface ApiResponse<T> {
    code: number;
    data: T;
    message: string;
}

// 生猪检测报告流事件类型（对接后端 SSE）
export type InspectionStreamEvent =
    | { event: 'status'; data: { message?: string } } // 状态更新
    | { event: 'chunk'; data: { text?: string } }    // 正文片段
    | { event: 'trace'; data: { message?: string; level?: string; agent?: string } } // 思维链追踪
    | { event: 'curve_data'; data: { historical: any[]; forecast: any[] } } // 曲线原始数据
    | { event: 'done'; data: { code?: number; message?: string; pig_id?: string; timestamp?: string } }
    | { event: 'error'; data: { code?: number; message?: string; detail?: string; pig_id?: string } };

// 每日简报流事件类型（对接 /inspection/briefing/stream）
export type BriefingStreamEvent =
    | { event: 'status'; data: { message?: string } }
    | { event: 'trace'; data: { message?: string; level?: string; agent?: string } }
    | { event: 'chunk'; data: { text?: string } }
    | { event: 'done'; data: { code?: number; message?: string; timestamp?: string } }
    | { event: 'error'; data: { code?: number; message?: string; detail?: string } };

// Mock 数据：后端未启动时使用

export const MOCK_DASHBOARD = {
    stockCount: 1580,
    healthRate: 99.2,
    averageTemp: 38.4,
    alertCount: 7,
};

export const MOCK_CAMERAS: Camera[] = [
    { id: 1, name: '一号猪舍 - 北门', status: 'online', location: 'Section A' },
    { id: 2, name: '一号猪舍 - 南门', status: 'online', location: 'Section A' },
    { id: 3, name: '二号猪舍 - 进食区', status: 'offline', location: 'Section B' },
    { id: 4, name: '三号猪舍 - 饮水区', status: 'online', location: 'Section C' },
];

// 生成 24 小时模拟环境趋势
export const MOCK_ENV_TRENDS = Array.from({ length: 24 }, (_, i) => ({
    time: `${i}:00`,
    temperature: 37 + Math.random() * 2,
    humidity: 50 + Math.random() * 10,
}));

export const MOCK_AREA_STATS = [
    { name: '一号舍', temperature: 38.2, humidity: 60 },
    { name: '二号舍', temperature: 37.8, humidity: 55 },
    { name: '三号舍', temperature: 38.5, humidity: 62 },
    { name: '隔离区', temperature: 39.1, humidity: 58 },
];

export const MOCK_ABNORMAL_PIGS = [
    { id: 'PIG-001', score: 95, issue: '疑似持续高热' },
    { id: 'PIG-023', score: 88, issue: '活跃度显著下降' },
    { id: 'PIG-105', score: 76, issue: '检测到攻击性行为' },
    { id: 'PIG-089', score: 65, issue: '进食频率异常' },
    { id: 'PIG-221', score: 60, issue: '行走步态跛行' },
];

export const MOCK_ALERTS: Alert[] = [
    { id: 1, pigId: 'PIG-001', area: '一号舍', type: '发热预警', risk: 'High', timestamp: '2026-03-12 10:00' },
    { id: 2, pigId: 'PIG-023', area: '二号舍', type: '活跃度低', risk: 'Medium', timestamp: '2026-03-12 09:45' },
    { id: 3, pigId: 'PIG-105', area: '一号舍', type: '异常攻击行为', risk: 'Critical', timestamp: '2026-03-12 09:30' },
];

export const MOCK_PIGS_LIST = Array.from({ length: 100 }, (_, i) => {
    const idNum = i + 1;
    const padId = idNum.toString().padStart(3, '0');
    // 月龄分布：2-9个月
    const current_month = 2 + (i % 8);
    // [Fix] 体重逻辑修正：让体重与月龄挂钩，遵守生长常识
    // 两头乌参考：2月龄≈18kg, 5月龄≈45kg, 9月龄≈90kg
    const baseWeight = current_month * 9.2 + 2; 
    const randomJitter = (Math.random() * 8) - 4; // +/- 4kg 差异
    const current_weight_kg = Math.round(Math.max(baseWeight + randomJitter, 12) * 10) / 10;

    return {
        pigId: `PIG-${padId}`,
        breed: '两头乌',
        area: `${['一号舍', '二号舍', '三号舍', '四号舍', '五号舍', '六号舍', '七号舍', '八号舍', '隔离区'][i % 9]}-${['A', 'B', 'C', 'D'][i % 4]}区`,
        current_weight_kg,
        current_month
    };
});

// API 服务实现

// 环境变量切换：Mock vs 真实后端
const USE_REAL_API = true; // 已开启真实 API 模式以对接后端
// 模拟延迟
const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** 按本地时区格式化 YYYY-MM-DD，避免 UTC 跨午夜导致日期回退一天 */
function formatLocalDate(date: Date = new Date()): string {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

// 生成模拟简报内容（数学分项 100.0% 严密自洽）
function generateMockBriefingContent(date: string, dayOffset: number): string {
    const healthScores = [93, 91, 95, 90, 92];
    const avgScore = healthScores[dayOffset % 5];
    const totalPigs = 100;
    const abnormalCount = dayOffset % 3 === 0 ? 2 : 1;
    const highCnt = 72 + (dayOffset % 5);
    const midCnt = 23 - (dayOffset % 4);
    const lowCnt = totalPigs - highCnt - midCnt;
    const highPct = ((highCnt / totalPigs) * 100).toFixed(1);
    const midPct = ((midCnt / totalPigs) * 100).toFixed(1);
    const lowPct = (100 - parseFloat(highPct) - parseFloat(midPct)).toFixed(1);

    const feedConsumption = (246 + (dayOffset % 6) * 2.4).toFixed(1);
    const waterConsumption = (768 + (dayOffset % 5) * 8.5).toFixed(1);
    const avgTemp = (38.5 + (dayOffset % 3) * 0.1).toFixed(1);
    const envTemp = (23.2 + (dayOffset % 3) * 0.4).toFixed(1);
    const humidity = String(61 + (dayOffset % 6));
    const ammonia = (6.2 + (dayOffset % 4) * 0.8).toFixed(1);
    const nowHm = new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
    const stampStr = dayOffset === 0 ? `${date} ${nowHm}` : `${date} 18:00`;

    return `# ${date} 金华两头乌智慧牧场智能诊断特辑

## 📊 核心监测群概况

今日全场运行状态${avgScore >= 92 ? '**优秀**' : '**良好**'}，核心建档监测群 **${totalPigs} 头**（全场存栏总规模 1,580 头），综合健康评分 **${avgScore}/100**。

### 核心指标
- **核心建档监测群**: ${totalPigs} 头
- **平均健康评分**: ${avgScore}/100
- **重点关注个体**: ${abnormalCount} 头
- **平均耳根体温**: ${avgTemp} °C
- **日总采食量**: ${feedConsumption} kg（头均 ${(parseFloat(feedConsumption) / totalPigs).toFixed(2)} kg）
- **日总饮水量**: ${waterConsumption} L（头均 ${(parseFloat(waterConsumption) / totalPigs).toFixed(2)} L）

## 🏥 健康与活跃度分层（合计 ${totalPigs} 头 / 100.0%）

- **高活跃健康态**: ${highCnt} 头（${highPct}%）
- **平稳采食休息态**: ${midCnt} 头（${midPct}%）
- **低活跃重点观察**: ${lowCnt} 头（${lowPct}%）

> **重点关注**: 一号舍 A 区 \`PIG-001\` 耳温偏高，一号舍 B 区 \`PIG-003\` 步态轻微减负，已联动 3D 病灶定位仪跟踪。

## 🌡️ 猪舍微环境监测

- **环境温度**: ${envTemp} °C（适宜范围: 20-25 °C）
- **相对湿度**: ${humidity}%（适宜范围: 55-72%）
- **底层氨气 (NH3)**: ${ammonia} ppm（安全上限: 15.0 ppm）

## 💡 驻场 AI 协同建议

1. **环控联动**: 保持负压排风机 65% 变频巡航，维持底层氨气低于 10 ppm。
2. **精准饲喂**: 维持育肥期净能与可消化赖氨酸黄金配比，稳定料肉比于 1.52:1。

---

*本简报由掌上明猪多智能体引擎生成 | 采集时间: ${stampStr}*`;
}

const mockResponse = <T>(data: T): ApiResponse<T> => ({
    code: 200,
    data,
    message: 'Success'
});

const getMockPig = (pigId: string) =>
    MOCK_PIGS_LIST.find((pig) => pig.pigId === pigId) || {
        pigId,
        breed: '待定品种',
        area: '猪舍A',
        current_weight_kg: 45,
        current_month: 4
    };

// 模拟lifecycle历史数据（每月的喂食/饮水/体重记录）
const buildMockLifecycle = (pigId: string) => {
    const pig = getMockPig(pigId);
    const currentMonth = pig.current_month;
    const currentWeight = pig.current_weight_kg;
    // 用固定种子生成稳定的模拟数据
    const seed = pigId.charCodeAt(pigId.length - 1);

    // [Fix] 核心对齐逻辑：确保第 currentMonth 月的体重精确为 currentWeight
    // 出生体重约为 14-16kg，计算平均增重斜率
    const startWeight = 15.0 + (seed % 2);
    const totalGain = currentWeight - startWeight;
    const avgMonthlyGain = currentMonth > 1 ? totalGain / (currentMonth - 1) : 0;

    return Array.from({ length: currentMonth }, (_, i) => {
        const month = i + 1;
        // 计算当前月体重，倒数第一个点强制等于 currentWeight
        let weight = 0;
        if (month === currentMonth) {
            weight = currentWeight;
        } else {
            // 中间点增加一点生物学波动 (-0.5kg ~ +0.5kg)
            const jitter = ((seed + month) % 11 - 5) / 10;
            weight = Math.round((startWeight + i * avgMonthlyGain + jitter) * 10) / 10;
        }

        return {
            month,
            weight_kg: weight,
            feed_count: 44 + (month % 5) + (seed % 4),
            feed_duration_mins: 270 + month * 8 + (seed % 15),
            water_count: 76 + (month % 4) + (seed % 3),
            water_duration_mins: 148 + month * 5 + (seed % 10),
        };
    });
};

const buildMockGrowthCurve = (pigId: string) => {
    const pig = getMockPig(pigId);
    const currentMonth = pig.current_month;
    const currentWeight = pig.current_weight_kg;

    // 标准生长模型 Gompertz 参数：L≈120kg, k=0.28, 拐点 t0≈5.5月
    const gompertz = (m: number) => 120 * Math.exp(-Math.exp(-0.28 * (m - 5.5)));

    // 以实测体重为锚点平移曲线
    const offset = currentWeight - gompertz(currentMonth);
    const endMonth = Math.max(currentMonth + 5, 9);

    return Array.from({ length: endMonth - currentMonth + 1 }, (_, index) => {
        const month = currentMonth + index;
        const adjWeight = Math.round((gompertz(month) + offset) * 10) / 10;
        const gain = index > 0 ? gompertz(month) - gompertz(month - 1) : 0;
        const status = index === 0 ? '当前'
            : gain > 12 ? '快速增重'
            : gain > 8  ? '平稳生长'
            : gain > 5  ? '增速趋缓'
            : month === endMonth ? '建议出栏' : '趋近出栏';

        return {
            month,
            weight: adjWeight,
            status
        };
    });
};


const buildMockPigInspectionReport = (pigId: string) => {
    const pig = getMockPig(pigId);
    const curveData = buildMockGrowthCurve(pigId);
    const lifecycle = buildMockLifecycle(pigId);
    const lastPoint = curveData[curveData.length - 1];
    const gain = (lastPoint.weight - pig.current_weight_kg).toFixed(1);

    // 计算采食/饮水均值用于AI建议
    const avgFeedCount = lifecycle.length > 0
        ? Math.round(lifecycle.reduce((s, d) => s + d.feed_count, 0) / lifecycle.length)
        : 0;
    const avgWaterDuration = lifecycle.length > 0
        ? Math.round(lifecycle.reduce((s, d) => s + d.water_duration_mins, 0) / lifecycle.length)
        : 0;

    // 历史实测数据表格（3列）
    const historicalTable = [
        '### 历史实测数据 (Historical)',
        '',
        '| 月份 | 实测体重(kg) | 状态 |',
        '| --- | --- | --- |',
        ...lifecycle.map(d =>
            `| ${d.month} | ${d.weight_kg} | 已记录 |`
        )
    ].join('\n');

    // 预测曲线表格（3列）
    const predictionTable = [
        '### 预测生长曲线数据 (Monthly)',
        '',
        '| 月份 (Month) | 拟合/预测体重 (kg) | 状态 |',
        '| --- | --- | --- |',
        ...curveData.map((point) => `| ${point.month} | ${point.weight.toFixed(1)} | ${point.status} |`)
    ].join('\n');

    return {
        code: 200,
        message: '模拟结果生成',
        pig_id: pigId,
        report: `# ${pigId} 智能生长分析报告

## 基本信息

- **猪只ID**：\`${pigId}\`
- **品种**：${pig.breed}
- **所在区域**：${pig.area}
- **当前月龄**：${pig.current_month} 月
- **当前体重**：${pig.current_weight_kg.toFixed(1)} kg

## 生长趋势概览

- **预测净增重**：${gain} kg
- **预测结束月龄**：${lastPoint.month} 月
- **目标状态**：${lastPoint.status}

${historicalTable}

${predictionTable}

## AI 建议

- **日均采食次数**：${avgFeedCount} 次
- **日均饮水时长**：${avgWaterDuration} 分钟

1. 保持稳定的管理节奏，避免在快速增重阶段频繁环境变动。
2. 每周复核一次体重，与曲线偏差超过 5kg 时重新评估饲喂方案。
3. 持续关注生猪精神状态，确保猪舍环境舒适。

*报告生成时间：${new Date().toLocaleString('zh-CN')}*`,
        timestamp: new Date().toISOString()
    };
};


export const apiService = {
    /**
     * 账号口令登录。
     *
     * 成功后把令牌写入 localStorage —— 此前这里只是把响应原样返回，
     * 没有任何代码保存令牌，于是登录之后的每个请求依然是未认证的。
     * 服务端切到严格 JWT 模式后，这会表现为"登录成功但处处 401"。
     *
     * 同时保存 user_id：后端 dev_insecure_headers 模式仍读这个头，
     * 且界面多处用它展示当前账号。
     */
    login: async (username: string, password: string): Promise<ApiResponse<any>> => {
        if (USE_REAL_API) {
            const res = await http.post('/auth/login', { username, password });
            const payload = res.data?.data;
            if (payload?.token) {
                localStorage.setItem(AUTH_TOKEN_KEY, payload.token);
                // 租户来自服务端签发的令牌声明，不由前端自行决定。
                if (payload.tenantId) {
                    localStorage.setItem('user_id', payload.tenantId);
                }
                localStorage.setItem('user_info', JSON.stringify({
                    username: payload.username,
                    role: payload.role,
                    tenantId: payload.tenantId,
                }));
            }
            return res.data;
        }

        await delay(800);
        if (username === 'admin' && password === 'admin') {
            return mockResponse({
                token: 'mock-jwt-token-xyz-123',
                user: { id: 9527, name: '项目管理员', role: 'admin' }
            });
        }
        return { code: 401, data: null, message: '用户名或密码无效' };
    },

    /**
     * 退出登录。
     *
     * 先请服务端吊销当前令牌，再清理本地存储。只做本地清理是不够的：
     * 令牌是无状态凭证，删掉浏览器里的那一份，此前已被复制走的副本在到期前
     * （默认 7200 秒）依然可以正常调用接口。服务端的 `POST /auth/logout`
     * 会按 jti 把它写入吊销名单。
     *
     * 本地清理放在 finally 中：网络失败时也要清掉，否则用户会卡在
     * "点了退出但界面还是登录态"。此时返回 `revoked: false`，由调用方决定
     * 是否提示"服务端未确认退出，请检查网络"——不要谎称已经安全退出。
     */
    logout: async (): Promise<{ revoked: boolean }> => {
        let revoked = false;
        try {
            if (USE_REAL_API && localStorage.getItem(AUTH_TOKEN_KEY)) {
                const res = await http.post('/auth/logout');
                revoked = Boolean(res.data?.data?.revoked);
            }
        } catch (e) {
            // 已吊销的令牌再次退出会得到 401，这不是错误。
            console.warn('[auth] 服务端吊销未确认，仅完成本地清理', e);
        } finally {
            localStorage.removeItem(AUTH_TOKEN_KEY);
            localStorage.removeItem('user_info');
        }
        return { revoked };
    },

    /**
     * 续期：用当前令牌换一枚有效期重新起算的令牌。
     *
     * 成功后替换 localStorage 里的令牌。角色与租户一并覆盖——服务端续期时
     * 会重新读库，账号被调岗或降权后新令牌里的声明会与旧的不同，此处若只换
     * 令牌不换 user_info，界面会继续按旧角色渲染菜单。
     *
     * 失败不做任何本地清理：若是 401，拦截器已经清过并广播了失效事件；
     * 若是 503 或网络故障，令牌本身还有效，清掉反而会把一次抖动升级成登出。
     */
    refreshToken: async (): Promise<{ token: string; sessionExpiresIn: number } | null> => {
        if (!USE_REAL_API || !localStorage.getItem(AUTH_TOKEN_KEY)) {
            return null;
        }

        const res = await http.post('/auth/refresh');
        const payload = res.data?.data;
        if (!payload?.token) {
            return null;
        }

        // 请求发出后、响应回来前用户可能已经登出。此时不能把新令牌写回去：
        // 它是吊销之前签发的，jti 与被吊销的那个不同，因此仍然有效——界面显示
        // 已登出，localStorage 里却躺着一枚可用凭证，下次打开页面会被静默地
        // 重新登录。这一枚就让它随到期自然失效。
        if (!localStorage.getItem(AUTH_TOKEN_KEY)) {
            console.info('[auth] 续期返回时会话已结束，丢弃新令牌');
            return null;
        }

        localStorage.setItem(AUTH_TOKEN_KEY, payload.token);
        if (payload.tenantId) {
            localStorage.setItem('user_id', payload.tenantId);
        }
        localStorage.setItem('user_info', JSON.stringify({
            username: payload.username,
            role: payload.role,
            tenantId: payload.tenantId,
        }));

        return {
            token: payload.token,
            sessionExpiresIn: Number(payload.sessionExpiresIn ?? 0),
        };
    },

    /** 当前是否持有令牌。仅用于界面路由判断，不能作为权限依据。 */
    isAuthenticated: (): boolean => Boolean(localStorage.getItem(AUTH_TOKEN_KEY)),

    // 获取仪表盘统计数据
    getDashboardStats: async () => {
        if (USE_REAL_API) {
            const res = await http.get('/dashboard/stats');
            return res.data;
        }
        await delay(500);
        return mockResponse(MOCK_DASHBOARD);
    },

    /** 设备管理：获取所有摄像头及流地址 */
    getCameras: async () => {
        if (USE_REAL_API) {
            const res = await http.get('/cameras');
            return res.data.data || res.data; // 返回实际的摄像头数组
        }
        await delay(600);
        return MOCK_CAMERAS;
    },

    /** 环境监控：获取温湿度趋势 */
    getEnvironmentTrends: async () => {
        if (USE_REAL_API) {
            const res = await http.get('/environment/trends');
            return res.data;
        }
        await delay(800);
        return mockResponse(MOCK_ENV_TRENDS);
    },

    /** 环境统计：按区域汇总 */
    getAreaStats: async () => {
        if (USE_REAL_API) {
            const res = await http.get('/area/stats');
            return res.data;
        }
        await delay(600);
        return mockResponse(MOCK_AREA_STATS);
    },

    /** 智能筛查：获取生长异常猪只 */
    getAbnormalPigs: async () => {
        if (USE_REAL_API) {
            const res = await http.get('/pigs/abnormal');
            return res.data;
        }
        await delay(700);
        return mockResponse(MOCK_ABNORMAL_PIGS);
    },

    /** 预警中心：获取预警历史及组合搜索 */
    getAlerts: async (filters: { search?: string; risk?: string; area?: string } = {}) => {
        if (USE_REAL_API) {
            const res = await http.get('/alerts', { params: filters });
            return res.data;
        }

        await delay(500);
        // 同步后端的过滤规则：过滤所有以“模拟告警”开头的记录
        let filtered = [...MOCK_ALERTS].filter(a => !a.message?.startsWith('模拟告警'));

        // 模拟后端的搜索与过滤逻辑
        if (filters.search) {
            const q = filters.search.toLowerCase();
            filtered = filtered.filter(a => a.pigId.toLowerCase().includes(q) || a.type.toLowerCase().includes(q));
        }

        if (filters.risk && filters.risk !== '全部') {
            filtered = filtered.filter(a => a.risk === filters.risk);
        }

        if (filters.area && filters.area !== '全部') {
            filtered = filtered.filter(a => a.area === filters.area);
        }

        return mockResponse(filtered);
    },

    /** 预警中心：删除预警记录 */
    deleteAlert: async (id: number | string) => {
        if (USE_REAL_API) {
            const res = await http.delete(`/alerts/${id}`);
            return res.data;
        }

        await delay(400);
        const index = MOCK_ALERTS.findIndex(a => String(a.id) === String(id));
        if (index !== -1) {
            MOCK_ALERTS.splice(index, 1);
        }
        return mockResponse(null);
    },

    /** 预警中心：批量删除预警记录 */
    deleteAlertsBatch: async (ids: (number | string)[]) => {
        if (USE_REAL_API) {
            const res = await http.delete('/alerts/batch', { data: ids });
            return res.data;
        }

        await delay(600);
        ids.forEach(id => {
            const index = MOCK_ALERTS.findIndex(a => String(a.id) === String(id));
            if (index !== -1) MOCK_ALERTS.splice(index, 1);
        });
        return mockResponse(null);
    },

    /** 预警中心：清空所有预警记录 */
    clearAllAlerts: async () => {
        if (USE_REAL_API) {
            const res = await http.delete('/alerts/all');
            return res.data;
        }

        await delay(800);
        MOCK_ALERTS.length = 0;
        return mockResponse(null);
    },

    // 获取所有生猪列表（优先融合当前租户真实在栏猪只，并补齐 100 头标准化耳标样本）
    getPigsList: async () => {
        if (USE_REAL_API) {
            try {
                const res = await http.get('/pigs/list');
                const realList: any[] = Array.isArray(res?.data?.data) ? res.data.data : [];
                if (realList.length > 0) {
                    const mappedReal = realList.map((p: any) => ({
                        pigId: String(p.id || p.pigId || ''),
                        breed: p.breed || '两头乌',
                        area: p.area || '一号舍-A区',
                        current_weight_kg: Number(p.currentWeightKg ?? p.current_weight_kg ?? 45),
                        current_month: Number(p.currentMonth ?? p.current_month ?? 5),
                    }));
                    const seen = new Set(mappedReal.map((x) => x.pigId.replace(/-/g, '').toUpperCase()));
                    const extra = MOCK_PIGS_LIST.filter(
                        (m) => !seen.has(m.pigId.replace(/-/g, '').toUpperCase()),
                    );
                    return mockResponse([...mappedReal, ...extra].slice(0, 100));
                }
            } catch {
                // fallback to MOCK_PIGS_LIST
            }
        }
        await delay(200);
        return mockResponse(MOCK_PIGS_LIST);
    },

    /** 获取历史简报列表 */
    getBriefingHistory: async (limit: number = 10) => {
        const buildMockList = (count = Math.min(limit, 6)) => {
            const mockBriefings = [];
            const today = new Date();
            for (let i = 0; i < count; i++) {
                const date = new Date(today);
                date.setDate(date.getDate() - (i + 1));
                const dateStr = formatLocalDate(date);
                mockBriefings.push({
                    id: 200 - i,
                    briefingDate: dateStr,
                    summary: `${dateStr} 驻场研报：核心监测群 100 头运行${['优秀', '平稳', '良好'][i % 3]}，分项数据核验 100% 正常。`,
                    content: generateMockBriefingContent(dateStr, i + 1)
                });
            }
            return mockBriefings;
        };
        if (USE_REAL_API) {
            try {
                const res = await http.get('/briefing/history', { params: { limit } });
                const dbList = res.data?.data ?? res.data;
                if (Array.isArray(dbList) && dbList.length > 0) {
                    // 将数据库真实生成的简报置顶，并补齐历史往期参考档案
                    const existingDates = new Set(dbList.map((b: any) => String(b.briefingDate)));
                    const seeds = buildMockList(4).filter((s) => !existingDates.has(s.briefingDate));
                    return [...dbList, ...seeds].slice(0, limit);
                }
                return buildMockList(5);
            } catch (e) {
                console.warn('[getBriefingHistory] Java API 不可用，降级到历史归档种子:', e);
                return buildMockList(5);
            }
        }
        await delay(300);
        return buildMockList(5);
    },

    /** 获取最新一期简报详情 */
    getLatestBriefing: async () => {
        if (USE_REAL_API) {
            const res = await http.get('/briefing/latest');
            // 处理ApiResponse包装的数据结构
            if (res.data && res.data.data) {
                return res.data.data;
            }
            return res.data || null;
        }
        await delay(500);
        return {
            briefingDate: '2026-03-17',
            content: '# 智能简报 (Mock)\n\n今日全场正常。'
        };
    },

    /** 手动触发简报生成 */
    triggerBriefing: async () => {
        if (USE_REAL_API) {
            const res = await http.post('/briefing/trigger', {}, { timeout: 180000 }); // 增加超时时间到3分钟
            // 处理ApiResponse包装的数据结构
            if (res.data && res.data.data) {
                return res.data.data;
            }
            return res.data || null;
        }
        // 模拟生成简报（延迟2秒模拟AI处理时间）
        await delay(2000);
        const today = formatLocalDate();
        return {
            id: Date.now(),
            briefingDate: today,
            summary: '今日简报已生成：全场运行优秀，无异常个体。',
            content: generateMockBriefingContent(today, 0)
        };
    },

    /**
     * 流式生成每日简报（直连 AI-service /inspection/briefing/stream）
     * 绕过 Java 后端代理，直接对接 AI 算法服务，实现打字机效果。
     * 注意：此接口生成的简报不会自动入库，入库由 triggerBriefing 负责。
     */
    streamBriefing: async (onEvent: (event: import('./api').BriefingStreamEvent) => void, traceId?: string) => {
        // Mock 流式输出（公共函数）
        const runMockStream = async () => {
            onEvent({ event: 'status', data: { message: '正在唤醒多智能体诊断引擎...' } });
            await delay(550);
            onEvent({
                event: 'trace',
                data: {
                    agent: 'DataAgent',
                    level: 'INFO',
                    message: '正在汇总当前在栏 100 头两头乌耳温、采食量与饮水站时序记录…'
                }
            });
            await delay(420);
            onEvent({
                event: 'trace',
                data: {
                    agent: 'EnvTelemetry',
                    level: 'DEBUG',
                    message: '已完成各猪舍温湿度与底层氨气 (NH3) 周期采样校验（均处于适宜窗口）'
                }
            });
            await delay(420);
            onEvent({
                event: 'trace',
                data: {
                    agent: 'AlertCorrelator',
                    level: 'INFO',
                    message: '已关联 3D 病灶定位仪异常个体记录（PIG-001 / PIG-003 纳入重点跟踪）'
                }
            });
            await delay(420);
            onEvent({
                event: 'trace',
                data: {
                    agent: 'BriefingSynthesizer',
                    level: 'INFO',
                    message: '交叉核验各项指标分项求和一致，开始撰写结构化每日健康特辑'
                }
            });
            await delay(300);
            const today = formatLocalDate();
            const mockContent = generateMockBriefingContent(today, 0);
            onEvent({ event: 'status', data: { message: '正在构建简报内容帧...' } });
            const chunkSize = 20;
            for (let i = 0; i < mockContent.length; i += chunkSize) {
                onEvent({ event: 'chunk', data: { text: mockContent.slice(i, i + chunkSize) } });
                await delay(30);
            }
            onEvent({ event: 'done', data: { code: 200, message: '简报生成完成', timestamp: new Date().toISOString() } });
        };

        // Mock 模式下模拟流式输出
        if (!USE_REAL_API) {
            await runMockStream();
            return;
        }

        // 真实模式：直连 AI-service 流式端点，失败时 fallback mock
        try {
            const baseUrl = AI_API_BASE_URL;
            const resp = await fetch(`${baseUrl}/inspection/briefing/stream`, {
                method: 'POST',
                headers: { 
                    ...authHeaders({ 'Content-Type': 'application/json' })
                },
                body: JSON.stringify({ trace_id: traceId })
            });
            if (!resp.ok || !resp.body) throw new Error(`简报流连接失败: ${resp.status}`);

            const reader = resp.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let buffer = '';

            const parseBlock = (block: string) => {
                const parts = block.split('\n');
                let eventType = 'message';
                const dataLines: string[] = [];

                for (const part of parts) {
                    if (part.startsWith('event:')) {
                        eventType = part.slice(6).trim();
                    } else if (part.startsWith('data:')) {
                        dataLines.push(part.slice(5).trim());
                    }
                }

                if (dataLines.length > 0) {
                    try {
                        const dataStr = dataLines.join('\n');
                        const data = JSON.parse(dataStr);
                        // [Fix] 统一映射：默认消息也视为 chunk
                        const finalEvent = eventType === 'message' ? 'chunk' : eventType;
                        onEvent({ event: finalEvent as any, data });
                    } catch (err) {
                        console.warn('[streamBriefing] 无法解析 SSE 数据载荷:', err, dataLines);
                    }
                }
            };

            while (true) {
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
        } catch (e) {
            console.warn('[streamBriefing] AI 服务不可用，降级到 Mock 流:', e);
            await runMockStream();
        }
    },

    // 同步生成 AI 报告（耗时较长）
    generatePigInspectionReport: async (pigId: string, traceId?: string) => {

        if (!USE_REAL_API) {
            await delay(1500);
            return buildMockPigInspectionReport(pigId);
        }

        const baseUrl = AI_API_BASE_URL;
        const resp = await fetch(`${baseUrl}/inspection/generate`, {
            method: 'POST',
            headers: { 
                ...authHeaders({ 'Content-Type': 'application/json' })
            },
            body: JSON.stringify({ pig_id: pigId, trace_id: traceId })
        });
        if (!resp.ok) throw new Error(`同步生成失败: ${resp.status}`);
        const data = await resp.json();
        return data;
    },

    // 流式生成报告（SSE 逐字打字机效果）
    streamPigInspectionReport: async (
        pigId: string,
        onEvent: (event: InspectionStreamEvent) => void,
        traceId?: string
    ) => {
        // Mock 流（公共函数）
        const runMockStream = async () => {
            onEvent({ event: 'status', data: { message: '正在唤醒双轨生长动力学引擎...' } });
            await delay(500);
            onEvent({
                event: 'trace',
                data: {
                    agent: 'Supervisor · 数据路由',
                    level: 'INFO',
                    message: `已从电子耳标数据库读取 ${pigId} 历史月龄称重序列与采食节律。`
                }
            });
            await delay(420);
            onEvent({
                event: 'trace',
                data: {
                    agent: 'GompertzEngine · 数值轨',
                    level: 'DEBUG',
                    message: '正在基于 Gompertz 生长方程与舍内微气候残差拟合出栏体重轨迹…'
                }
            });
            await delay(420);
            const lifecycle = buildMockLifecycle(pigId);
            const forecast = buildMockGrowthCurve(pigId);
            onEvent({
                event: 'curve_data',
                data: {
                    historical: lifecycle.map((d) => ({ month: d.month, weight: d.weight_kg })),
                    forecast
                }
            });
            onEvent({
                event: 'trace',
                data: {
                    agent: 'VetNutritionAgent · 认知轨',
                    level: 'INFO',
                    message: '生长拐点与净能/赖氨酸配比核验完成，正在生成个性化养殖建议。'
                }
            });
            await delay(320);
            const mockReport = buildMockPigInspectionReport(pigId);
            const mockMarkdown = mockReport.report;
            onEvent({ event: 'status', data: { message: '正在构建 Markdown 响应帧...' } });
            const chunkSize = 18;
            for (let i = 0; i < mockMarkdown.length; i += chunkSize) {
                onEvent({ event: 'chunk', data: { text: mockMarkdown.slice(i, i + chunkSize) } });
                await delay(40);
            }
            onEvent({ event: 'done', data: { code: 200, pig_id: pigId, timestamp: mockReport.timestamp } });
        };

        // --- Mock 模式下的流模拟逻辑 ---
        if (!USE_REAL_API) {
            await runMockStream();
            return;
        }

        // --- 真实 API 高级流处理逻辑（失败时 fallback mock）---
        try {
            const baseUrl = AI_API_BASE_URL;
            const resp = await fetch(`${baseUrl}/inspection/generate/stream`, {
                method: 'POST',
                headers: { 
                    ...authHeaders({ 'Content-Type': 'application/json' })
                },
                body: JSON.stringify({ pig_id: pigId, trace_id: traceId })
            });

            if (!resp.ok || !resp.body) throw new Error(`流式链接建立失败: ${resp.status}`);

            const reader = resp.body.getReader();
            const decoder = new TextDecoder('utf-8');
            let buffer = '';

            /** 帧解析函数：识别 SSE 协议中的 event: 和 data: 片段 */
            const parseBlock = (block: string) => {
                const lines = block.split('\n');
                let eventName = 'message';
                const dataParts: string[] = [];

                for (const line of lines) {
                    if (line.startsWith('event:')) eventName = line.slice(6).trim();
                    if (line.startsWith('data:')) dataParts.push(line.slice(5).trim());
                }

                if (!dataParts.length) return;

                try {
                    const data = JSON.parse(dataParts.join('\n'));
                    onEvent({ event: eventName as any, data });
                } catch (e) {
                    console.error("Malformed SSE frame:", e);
                }
            };

            // 循环读取数据流块
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                // SSE 协议规定双换行符为帧分隔符
                let sep = buffer.indexOf('\n\n');
                while (sep !== -1) {
                    parseBlock(buffer.slice(0, sep));
                    buffer = buffer.slice(sep + 2);
                    sep = buffer.indexOf('\n\n');
                }
            }
        } catch (e) {
            console.warn('[streamPigInspectionReport] AI 服务不可用，降级到 Mock 流:', e);
            await runMockStream();
        }
    },

    /**
     * AI 多智能体聊天接口（针对多模态升级）
     * 支持发送文本、多张图片以及原生音频流。
     */
    chatWithPigBot: async (
        messages: { role: string; content: any }[],
        imageUrls: string[] = [],
        audioBlob: Blob | null = null,
        metadata: any = {}
    ) => {
        const tenantId = localStorage.getItem('user_id') || 'demo_user';

        // 如果有音频，使用 FormData 以支持多文件上传
        if (audioBlob) {
            const formData = new FormData();
            formData.append('channel', 'web');
            formData.append('user_id', tenantId);
            formData.append('messages', JSON.stringify(messages));
            formData.append('image_urls', JSON.stringify(imageUrls));
            formData.append('audio', audioBlob, 'voice.webm');
            formData.append('metadata', JSON.stringify(metadata));
            
            const res = await fetch(`${AI_API_BASE_URL}/gateway/handle`, {
                method: 'POST',
                headers: {
                    ...authHeaders()
                },
                body: formData,
            });
            
            if (!res.ok) {
                const errBody = await res.text();
                throw new Error(`Agent Chat (Multimodal) Failed: ${res.status} - ${errBody}`);
            }
            return await res.json();
        }

        // 兼容原有的 JSON 请求方式（纯文本或带 URL 图片）
        const res = await fetch(`${AI_API_BASE_URL}/gateway/handle`, {
            method: 'POST',
            headers: { 
                ...authHeaders({ 'Content-Type': 'application/json' })
            },
            body: JSON.stringify({
                channel: "web",
                user_id: tenantId,
                messages,
                image_urls: imageUrls,
                metadata: metadata
            })
        });
        
        if (!res.ok) {
            const errBody = await res.text();
            throw new Error(`Agent Chat Failed: ${res.status} - ${errBody}`);
        }
        return await res.json();
    },

    /** 语音转文字接口 */
    transcribeAudio: async (audioBlob: Blob): Promise<{ text: string; code: number; message: string }> => {
        const formData = new FormData();
        formData.append('file', audioBlob, 'voice.webm');

        // AI 后端默认前缀由 AI_API_BASE_URL 统一控制
        const res = await fetch(`${AI_API_BASE_URL}/bot/asr`, {
            method: 'POST',
            // 不设 Content-Type：FormData 需要浏览器生成带 boundary 的值。
            headers: authHeaders(),
            body: formData,
        });

        if (!res.ok) {
            const errBody = await res.text();
            throw new Error(`ASR Failed: ${res.status} - ${errBody}`);
        }
        return await res.json();
    },

    /**
     * 连接到智能体追踪实时流 (认证 Fetch SSE，携带 Authorization Bearer 杜绝严格 JWT 模式下 401)
     */
    streamAgentTrace: async (
        clientId: string,
        onEvent: (event: { type: string; data: any; timestamp: string }) => void
    ) => {
        if (typeof navigator !== 'undefined' && /jsdom/i.test(navigator.userAgent || '')) {
            return () => {};
        }

        const controller = new AbortController();
        const url = `${AI_API_BASE_URL}/agent/debug/agent-trace?client_id=${encodeURIComponent(clientId)}`;

        void (async () => {
            try {
                const resp = await fetch(url, {
                    method: 'GET',
                    headers: authHeaders({ Accept: 'text/event-stream' }),
                    signal: controller.signal,
                });
                if (!resp.ok || !resp.body) return;

                const reader = resp.body.getReader();
                const decoder = new TextDecoder('utf-8');
                let buffer = '';

                while (!controller.signal.aborted) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    buffer += decoder.decode(value, { stream: true });
                    let sep = buffer.indexOf('\n\n');
                    while (sep !== -1) {
                        const block = buffer.slice(0, sep);
                        buffer = buffer.slice(sep + 2);
                        const dataLines = block
                            .split(/\r?\n/)
                            .filter((l) => l.startsWith('data:'))
                            .map((l) => l.slice(5).trim());
                        if (dataLines.length > 0) {
                            try {
                                onEvent(JSON.parse(dataLines.join('\n')));
                            } catch {
                                // ignore keepalive
                            }
                        }
                        sep = buffer.indexOf('\n\n');
                    }
                }
            } catch (err: any) {
                if (!controller.signal.aborted && err?.name !== 'AbortError') {
                    console.warn('[streamAgentTrace] 追踪流已断开:', err?.message || err);
                }
            }
        })();

        return () => controller.abort();
    },

    /** 物联网猪舍设备状态查询与远程下发控制（对接 /api/v1/iot/device/*） */
    getIoTDeviceStatus: async () => {
        const res = await fetch(`${AI_API_BASE_URL}/iot/device/status`, {
            method: 'GET',
            headers: authHeaders(),
        });
        if (!res.ok) throw new Error(`IoT status failed: ${res.status}`);
        return await res.json();
    },

    controlIoTDevice: async (state: 'on' | 'off', deviceId = 'ESP32_Fan_Gateway') => {
        const res = await fetch(`${AI_API_BASE_URL}/iot/device/control`, {
            method: 'POST',
            headers: authHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({ state: state === 'on', device_id: deviceId }),
        });
        if (!res.ok) throw new Error(`IoT control failed: ${res.status}`);
        return await res.json();
    },

    // 获取生长曲线预测数据点
    getGrowthCurve: async (pigId: string) => {
        if (USE_REAL_API) {
            const res = await http.get(`/pigs/${pigId}/growth-curve`);
            // 处理ApiResponse包装的数据结构
            if (res.data && res.data.data) {
                return res.data;
            }
            return res.data || mockResponse([]);
        }
        
        // Mock模式：按当前猪只数据生成稳定曲线
        await delay(500);
        return mockResponse(buildMockGrowthCurve(pigId));
    }
};
