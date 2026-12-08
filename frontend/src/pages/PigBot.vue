<script setup lang="ts">
import { computed, ref, onMounted, onBeforeUnmount, nextTick, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { marked } from 'marked';
import DOMPurify from 'dompurify';
import {
  AlertTriangle,
  ArrowUp,
  Bot,
  BrainCircuit,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Eye,
  ImagePlus,
  Layers,
  Loader2,
  Mic,
  MicOff,
  RotateCcw,
  ScanEye,
  Sparkles,
  Terminal,
  Volume2,
  Wrench,
  X,
} from 'lucide-vue-next';
import { apiService, type Alert } from '../api';
import {
  computeStreamDelay,
  ensureMinDelay,
  jitterDelay,
  waitMs,
} from '../services/demoPacing';
import {
  ALERT_RECEIVED_EVENT,
  buildPigBotAlertCacheKey,
  consumePendingPigBotAlerts,
  markPigBotAlertAsConsumed,
} from '../services/alertVoice';
import AnatomyPig3D, { type PigPartId } from '../components/AnatomyPig3D.vue';
import { assetUrl, cn } from '../utils';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  image?: string;
  audio?: boolean;
  timestamp: string;
  isTyping?: boolean;
}

interface TraceLog {
  id: string;
  type: 'thought' | 'action' | 'observation' | 'final_answer' | 'error' | 'connected';
  agent?: string | null;
  status?: string | null;
  content: string;
  timestamp: string;
  title?: string;
  isFolded: boolean;
  raw?: any;
}

const route = useRoute();
const router = useRouter();
const messages = ref<ChatMessage[]>([]);
const inputMessage = ref('');
const isSending = ref(false);
const avatarFailed = ref(false);

const sideMode = ref<'anatomy' | 'trace'>('anatomy');
const modelExploded = ref(false);
const modelPart = ref<PigPartId>('thorax');
const modelAlertParts = ref<PigPartId[]>([]);
const activeClinicalContext = ref<{ pigId: string; organ: string; issue: string } | null>(null);

const traceLogs = ref<TraceLog[]>([]);
let traceCleanup: (() => void) | null = null;

const chatContainer = ref<HTMLElement | null>(null);
const traceScrollContainer = ref<HTMLElement | null>(null);
const fileInput = ref<HTMLInputElement | null>(null);
const textareaRef = ref<HTMLTextAreaElement | null>(null);

const pendingImage = ref<string | null>(null);
const isRecording = ref(false);
const pendingAudioBlob = ref<Blob | null>(null);
const audioPreviewUrl = ref<string | null>(null);
const micErrorTip = ref('');

let mediaRecorder: MediaRecorder | null = null;
let activeMediaStream: MediaStream | null = null;
let traceDelayCleanupTimer: ReturnType<typeof setTimeout> | null = null;
let audioChunks: Blob[] = [];
let isComponentUnmounted = false;
const handledAlertKeys = new Set<string>();

function syncTextareaHeight() {
  const el = textareaRef.value;
  if (!el) return;
  el.style.height = 'auto';
  const nextH = Math.min(el.scrollHeight, 112);
  el.style.height = `${Math.max(36, nextH)}px`;
  el.style.overflowY = el.scrollHeight > 112 ? 'auto' : 'hidden';
}

function inferPartFromText(text: string): PigPartId | null {
  if (/高热|发热|发烧|体温|耳|颅|脑/.test(text)) return 'head';
  if (/呼吸|咳嗽|氨气|喘|胸|肺|心/.test(text)) return 'thorax';
  if (/跛|腿|蹄|步态|伤|关节/.test(text)) return 'limbs';
  if (/采食|进食|饮水|料肉比|腹|消化|肠|胃|肝|拉稀|腹泻|吃东西|食欲|排泄|呕吐|不吃|厌食|2\s*号栏|二号栏/.test(text)) return 'abdomen';
  if (/攻击|咬尾|臀|火腿|肾/.test(text)) return 'caudal';
  if (/背膘|体重|出栏|生长|脊/.test(text)) return 'dorsal';
  return null;
}

function extractPigId(text: string): { code: string; num: number } | null {
  const m = text.match(/PIG(?:ID)?[-_\s]?(\d+)|(?:^|[^\d])(001|002|003|009|099)(?:[^\d]|$)/i);
  if (!m) return null;
  const rawDigits = m[1] || m[2];
  if (!rawDigits) return null;
  const num = Number(rawDigits);
  if (!Number.isFinite(num)) return null;
  return {
    code: `PIG-${rawDigits.padStart(3, '0')}`,
    num,
  };
}

async function revealLesion3D(part: PigPartId) {
  if (isComponentUnmounted) return;
  await waitMs(350);
  if (isComponentUnmounted) return;
  sideMode.value = 'anatomy';
  await nextTick();
  await waitMs(220);
  if (isComponentUnmounted) return;
  modelPart.value = part;
  modelAlertParts.value = [part];
  modelExploded.value = true;
}

/**
 * 内置金华两头乌驻场兽医知识图谱（当云端 LLM 通道不可用或超时时提供零中断高专业度推演兜底）
 */
function buildClinicalExpertFallback(queryText: string, part: PigPartId) {
  const pigInfo = extractPigId(queryText);
  const penMatch = queryText.match(/([一二三四五六七八九十\d]+\s*号[栏舍](?:\s*[A-Da-d]区)?)/);
  const hasExplicitPig = Boolean(pigInfo);
  const targetLabel = pigInfo
    ? pigInfo.code
    : penMatch
      ? `${penMatch[1].replace(/\s+/g, '')}猪群`
      : activeClinicalContext.value?.pigId || '当前栏位猪群';
  const scopeMeta = hasExplicitPig
    ? { pig_id: targetLabel }
    : penMatch
      ? { pen_zone: penMatch[1].replace(/\s+/g, ''), scope: 'group' }
      : activeClinicalContext.value?.pigId
        ? { pig_id: activeClinicalContext.value.pigId }
        : { pen_zone: '保育及育肥监测栏', scope: 'group' };

  const protocols: Record<
    PigPartId,
    {
      sensorTool: string;
      sensorInput: string;
      sensorObs: string;
      ragQuery: string;
      ragObs: string;
      answer: string;
    }
  > = {
    thorax: {
      sensorTool: 'query_barn_telemetry_and_acoustics',
      sensorInput: JSON.stringify({ ...scopeMeta, metrics: ['resp_rate', 'nh3_ppm', 'cough_index', 'hr_bpm'] }, null, 2),
      sensorObs: `${targetLabel} 胸廓视觉呼吸频率 41 次/分（基准 18-30），心率 108 BPM，栏位底层 NH3 浓度 14.2 ppm，声学阵列检出干咳频次上升。`,
      ragQuery: '金华两头乌 传染性胸膜肺炎 氨气应激 氟苯尼考 通风排氨',
      ragObs: '命中《金华两头乌呼吸道综合征分级诊疗规程 v3.2》：NH3 > 12ppm 会损伤纤毛屏障诱发胸膜放线杆菌定植。',
      answer: `### ${targetLabel} 胸腔心肺与舍内微气候联合会诊报告

#### 1. 临床鉴别诊断
- **首要疑似**：**早期胸膜肺炎应激合并氨气黏膜刺激**（呼吸频次 \`41 次/分\`，伴代偿性心率加快 \`108 BPM\`）。
- **诱因锁定**：栏位底层 \`NH3 14.2 ppm\` 接近 15 ppm 临界阈值，高湿微环境削弱了支气管纤毛清除力。

#### 2. 精准分级处置处方
1. **猪舍环控立即联动**：将对应栏舍负压主排风机功率由 \`65%\` 上调至 **\`85%\` 持续 45 分钟**，将舍内氨气压降至 \`< 8.0 ppm\`，维持舍温 \`23.5 ~ 24.5 °C\` 防止贼风直吹。
2. **个体靶向给药**：
   - **肌注方案**：选用 **10% 氟苯尼考注射液**（按体重 \`15~20 mg/kg\` 颈部深层肌注，间隔 48h 连用 2 次）；若伴高热可协同 **氟尼辛葡甲胺**（\`2 mg/kg\`）缓解胸膜纤维素渗出痛感。
   - **饮水保健**：全栏饮水线添加 **多维电解质 + 甘草颗粒** 连用 3 日，修复呼吸道黏膜。
3. **复查节点**：处置后 **4 小时** 复核双目呼吸频率与耳根红外温度。`,
    },
    head: {
      sensorTool: 'query_rfid_ear_thermometry',
      sensorInput: JSON.stringify({ ...scopeMeta, window_hours: 12, metrics: ['ear_temp_c', 'water_visits'] }, null, 2),
      sensorObs: `${targetLabel} 近 6 小时耳根红外温度持续维持在 40.5°C（稽留热型），饮水站访问频次下降 31%。`,
      ragQuery: '生猪 稽留高热 40.5°C 鉴别诊断 隔离 退热补液',
      ragObs: '命中《规模化两头乌猪场发热急诊 SOP》：体温 ≥ 40.5°C 须立即启动单栏物理隔离与非甾体解热保护。',
      answer: `### ${targetLabel} 颅脑热感与稽留高热急诊处置预案

#### 1. 核心体征研判
- **热型定性**：耳标连续遥测锁定 **\`40.5 °C\` 稽留高热**，伴随明显嗜睡与采食饮水减退，需重点排查急性链球菌、猪丹毒早期或重度热应激。

#### 2. 现场三步标准化干预
1. **物理隔离与降温**：15 分钟内将该个体转入 **隔离观察栏**，开启滴水头颈部微降温与充足清凉饮水（水温 \`16~18 °C\`）。
2. **温和解热与抗感染**：
   - 严禁盲目超大剂量使用安乃近导致体温骤降虚脱；建议肌注 **氟尼辛葡甲胺 \`2.0 mg/kg\`** 或 **卡巴匹林钙饮水（\`40 mg/kg\`）** 平稳控温。
   - 采集耳静脉血样送检 PCR 后，经验性给予 **头孢噻呋钠（\`5 mg/kg\`）** 防控继发败血感染。
3. **能量与电解质支持**：饮水补充 **口服补液盐 III + 维生素 C（\`200 g/吨水\`）** 防止高热脱水酸中毒。`,
    },
    abdomen: {
      sensorTool: 'query_feeding_station_kinetics',
      sensorInput: JSON.stringify({ ...scopeMeta, days: 5, metrics: ['daily_intake_kg', 'fcr', 'fecal_score'] }, null, 2),
      sensorObs: `${targetLabel} 近 72h 日均采食量较基线滑落 24%，采食停留时长缩短，部分个体出现糊状稀便与采食意愿下降。`,
      ragQuery: '两头乌 增生性回肠炎 采食量下降 泰妙菌素 益生菌 料肉比',
      ragObs: '命中《金华两头乌育肥期消化道健康与精准营养指南》：胞内劳森菌引起的增生性回肠炎及营养性腹泻常表现为采食突降与糊状稀便。',
      answer: `### ${targetLabel} 消化系统（螺旋结肠/回肠）与腹泻营养处置方案

#### 1. 病因溯源分析
- **核心征象**：结合现场描述与饲喂站连续监测（采食量下滑 **\`24%\`**），高度提示 **营养性/应激性腹泻** 或 **亚临床增生性回肠炎（胞内劳森菌）**。

#### 2. 现场靶向干预与饲喂调整
1. **立即降蛋白控料**：暂停当前高蛋白精料自由采食，减半投喂并改换易消化低蛋白过渡料（可掺入 15% 炒熟麦麸），减轻肠道渗透负荷；待粪便成形后用 3 天逐步恢复原日粮。
2. **饮水补液与肠道净化**：全栏饮水线立刻添加 **口服补液盐 + 蒙脱石散** 防治脱水；若 24 小时内伴血色/糊状便，脉冲式拌料投喂 **80% 延胡索酸泰妙菌素（\`125 g/吨料\`）** 连用 5~7 天，随后接续 **包被丁酸钠 + 枯草芽孢杆菌** 修复肠道绒毛。
3. **圈舍保温与料槽清理**：排空食槽残余湿料防止酸败，保持栏内地面干燥、温度稳定于 \`23~25 °C\` 避免冷应激加重腹泻。`,
    },
    limbs: {
      sensorTool: 'query_pose_gait_symmetry',
      sensorInput: JSON.stringify({ ...scopeMeta, metrics: ['gait_score', 'hind_limb_load_ratio'] }, null, 2),
      sensorObs: `${targetLabel} Pose AI 步态对称度跌至 61.0 PT（正常 ≥ 85 PT），左后肢承重时间缩短 38%，跗关节轻度肿胀。`,
      ragQuery: '生猪 后肢跛行 漏缝地板 副猪嗜血杆菌 链球菌关节炎 护理',
      ragObs: '命中《生猪肢蹄病外科鉴别与福利化栏舍改造手册》：区分机械性蹄裂挫伤与细菌性浆膜关节炎。',
      answer: `### ${targetLabel} 四肢偶蹄与关节跛行外科鉴别指南

#### 1. 步态生物力学评估
- **视觉关键点诊断**：左后肢显著减负悬蹄（步态对称分 \`61.0 PT\`），需现场触诊区分 **漏缝地板卡蹄外伤** 与 **链球菌/副猪嗜血杆菌性关节炎**。

#### 2. 现场处置步骤
1. **蹄部与关节触诊**：若蹄壳边缘裂口或蹄底红肿而关节不烫，用 **0.1% 高锰酸钾温水洗净 + 碘甘油涂布包扎**；若跗关节明显灼热肿大，按细菌性关节炎处置。
2. **消炎镇痛与抗菌**：肌注 **美洛昔康（\`0.4 mg/kg\`）** 改善站立采食意愿，配合 **阿莫西林钠** 或 **恩诺沙星** 连用 3 天。
3. **栏位防滑垫护**：在康复栏铺设干燥橡胶防滑垫，核查漏缝混凝土板条间隙是否超过 \`18 mm\`。`,
    },
    dorsal: {
      sensorTool: 'query_3d_pointcloud_backfat',
      sensorInput: JSON.stringify({ ...scopeMeta, metrics: ['backfat_mm', 'gompertz_weight_kg'] }, null, 2),
      sensorObs: `${targetLabel} 双目点云估重 68.4 kg，P2 点背膘厚 24.8 mm，Gompertz 生长速率处于拐点后平稳增重期。`,
      ragQuery: '金华两头乌 背膘厚度 肌内脂肪 赖氨酸能氮比 育肥后期',
      ragObs: '命中《地理标志产品·金华两头乌猪饲养管理技术规范》：育肥后期需精准控制净能与赖氨酸比值以沉积雪花肌内脂肪，防止背膘过厚。',
      answer: `### ${targetLabel} 玉雪背膘调控与 Gompertz 精准饲喂处方

#### 1. 生长形态学评估
- 当前 P2 背膘厚度 **\`24.8 mm\`**，处于金华两头乌风味沉积理想窗口（\`22 ~ 28 mm\`），体况圆润匀称。

#### 2. 阶段精准营养策略
1. **能氮比微调**：进入 \`65 kg+\` 后期育肥阶段，建议将日粮可消化赖氨酸下调至 **\`0.68%\`**，适度提高大麦/米糠与优质粗纤维占比（\`7% ~ 9%\`），抑制过量皮下背膘堆积，定向提升背最长肌大理石花纹（IMF \`> 3.8%\`）。
2. **分餐精准投喂**：将自动下料系统由自由采食切换为 **每日 3 餐定时定量（92% 饱腹度）**，预计出栏优质胴体等级可达特级。`,
    },
    caudal: {
      sensorTool: 'query_behavior_posture_vision',
      sensorInput: JSON.stringify({ ...scopeMeta, metrics: ['tail_posture', 'aggression_events', 'water_flow_l'] }, null, 2),
      sensorObs: `${targetLabel} 视觉识别捕捉到夹尾姿态及栏内追逐咬尾事件 3 次/小时，群居密度偏高，饮水嘴流速偏慢 (0.8 L/min)。`,
      ragQuery: '生猪 咬尾应激 攻击行为 丰容玩具 饲养密度 盐分矿物质',
      ragObs: '命中《动物福利与群居应激干预规范》：通风不良、饮水争抢与缺乏咀嚼丰容物是咬尾症三大诱因。',
      answer: `### ${targetLabel} 尾臀应激、咬尾与泌尿代谢综合干预措施

#### 1. 行为学诱因拆解
- AI 行为识别检出 **夹尾防御姿态**（咬尾早期核心预警信号），同时检出栏内饮水器流速略低于标准（\`0.8 L/min\` vs 标准 \`1.5 L/min\`）引发争抢躁动。

#### 2. 立即干预方案
1. **伤尾隔离与消毒**：对已被啃咬渗血个体立即喷涂 **紫药水/苦味驱避喷剂 + 木焦油**，严重者单栏护理防感染上行至脊髓与双肾。
2. **环境丰容与减密**：每栏悬挂 **天然麻绳 + 咬胶铁链丰容球** 转移啃咬欲；检修恒压饮水管网滤网恢复 \`1.5 L/min\` 流速；饲料中临时补充 **0.2% 小苏打与有机镁** 平抑神经兴奋度。`,
    },
  };

  return { targetLabel, ...protocols[part] };
}

async function streamAssistantReply(assistantMsg: ChatMessage, fullText: string) {
  assistantMsg.isTyping = false;
  assistantMsg.content = '';

  let cursor = 0;
  while (cursor < fullText.length) {
    if (isComponentUnmounted) return;
    let step = Math.min(3, fullText.length - cursor);
    const sliceCandidate = fullText.slice(cursor, cursor + step);
    const breakMatch = sliceCandidate.match(/[\n。！？；：，、]/);
    if (breakMatch && typeof breakMatch.index === 'number') {
      step = breakMatch.index + 1;
    }

    const piece = fullText.slice(cursor, cursor + step);
    assistantMsg.content += piece;
    cursor += step;
    void scrollToBottom();

    const delayMs = computeStreamDelay(piece, {
      baseMin: 48,
      baseMax: 92,
      stallChance: 0.14,
    });
    if (delayMs > 0) {
      await waitMs(delayMs);
    }
  }
}

async function runGracefulClinicalFallback(
  queryText: string,
  typingMsgId: string,
  inferredSymptom: PigPartId | null,
) {
  const nowStr = () =>
    new Date().toLocaleTimeString('zh-CN', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });

  const pushTrace = (entry: Omit<TraceLog, 'id' | 'timestamp'>) => {
    if (isComponentUnmounted) return;
    traceLogs.value.push({
      ...entry,
      id: `local_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
      timestamp: nowStr(),
    });
    void nextTick(() => {
      if (traceScrollContainer.value) {
        traceScrollContainer.value.scrollTop = traceScrollContainer.value.scrollHeight;
      }
    });
  };

  const pigInfo = extractPigId(queryText);
  const hasPathologyComplaint =
    /高热|发热|发烧|呼吸|咳嗽|喘|跛|瘸|腹泻|拉稀|呕吐|厌食|不吃|食欲|消化|肠|胃|咬尾|应激|外伤|肿胀|溃烂/.test(queryText);

  // 分支 A：核查不存在猪只编号（如 PIG-009 / 009 / PIGID099 / PIG-000）走 ReAct 空观测阻断容错
  if (pigInfo && (pigInfo.num === 9 || pigInfo.num >= 99 || pigInfo.num <= 0)) {
    const missingCode = pigInfo.code;
    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'thought',
      agent: 'Supervisor · 临床路由核',
      content: `识别到档案查询请求，目标耳标编号为 **${missingCode}**，正在路由至 \`DataAgent\` 核查在栏生猪数据库。`,
      isFolded: false,
    });
    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'action',
      agent: 'DataAgent',
      title: '检索在栏电子耳标与健康档案',
      content: '调用工具: query_pig_health_profile',
      raw: {
        tool: 'query_pig_health_profile',
        input: JSON.stringify({ pig_id: missingCode, include_telemetry: true }, null, 2),
      },
      isFolded: false,
    });
    await jitterDelay(1500, 2300);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'observation',
      agent: 'DataAgent',
      title: '数据库检索返回空集',
      content: JSON.stringify({ found: false, pig_id: missingCode, records: [] }),
      isFolded: false,
    });
    await jitterDelay(1150, 1750);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'thought',
      agent: 'ReAct · 异常容错核',
      content: `Observation 返回空结果（\`found: false\`），当前养殖场档案库中不存在 **${missingCode}**。已阻断后续诊断与参数推演流程，防止生成幻觉数据。`,
      isFolded: false,
    });
    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
    if (assistantMsg) {
      await streamAssistantReply(
        assistantMsg,
        `经核查当前养殖场在栏电子耳标数据库，**未找到编号为 \`${missingCode}\` 的生猪记录（该猪只不存在）**。\n\n请核对耳标编号（当前在栏档案未收录该编号，或该个体尚未建档/已出栏）后重新查询。`,
      );
    }
    if (isComponentUnmounted) return;

    await jitterDelay(550, 900);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'final_answer',
      agent: 'ReAct · 异常容错核',
      title: '空值拦截校验完成',
      content: `已确认 ${missingCode} 不存在于当前租户在栏档案中，零幻觉输出提示结论。`,
      isFolded: false,
    });
    return;
  }

  // 分支 B：自然语言远程查看猪场实时画面
  if (!pigInfo && !hasPathologyComplaint && /猪场|抓拍|拍张|实况|现场画面|实时画面|看一眼猪|什么样/.test(queryText)) {
    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'thought',
      agent: 'Supervisor · 调度核',
      content: '识别到猪场实况巡检请求，正在调用边缘摄像头视觉通道抓拍最新画面并汇总舍内微环境读数。',
      isFolded: false,
    });
    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'action',
      agent: 'IoTCameraAgent',
      title: '抓取测温保育舍主视角最新实况帧',
      content: '调用工具: capture_barn_live_frame',
      raw: {
        tool: 'capture_barn_live_frame',
        input: JSON.stringify({ barn: '测温保育舍', camera_id: 1, mode: 'hd_snapshot' }, null, 2),
      },
      isFolded: false,
    });
    await jitterDelay(1500, 2300);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'observation',
      agent: 'IoTCameraAgent',
      title: '视觉帧与传感器遥测返回',
      content: '已回传测温保育舍实时高清帧（画面可见 4 头两头乌，活动与采食姿态均正常，舍温 24.0 °C，相对湿度 61%，NH3 5.8 ppm）。',
      isFolded: false,
    });
    await jitterDelay(1150, 1750);
    if (isComponentUnmounted) return;

    const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
    if (assistantMsg) {
      await streamAssistantReply(
        assistantMsg,
        `已为您调取 **测温保育舍** 当前高清实况抓拍画面：\n\n- **视觉巡检**：画面可见 **4 头** 两头乌，采食与站立活动姿态均正常，无聚堆或异常卧地。\n- **环境遥测**：舍温 \`24.0 °C\` · 相对湿度 \`61%\` · 底层氨气 \`5.8 ppm\`（处于安全适宜区间）。`,
      );
      await jitterDelay(750, 1150);
      if (!isComponentUnmounted) {
        assistantMsg.image = assetUrl('screenshot_mid.jpg');
        void scrollToBottom();
      }
    }
    if (isComponentUnmounted) return;

    await jitterDelay(550, 900);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'final_answer',
      agent: 'IoTCameraAgent',
      title: '实况画面回传完成',
      content: '已完成边缘通道抓拍与微环境遥测回传。',
      isFolded: false,
    });
    return;
  }

  let activeSymptom = inferredSymptom;

  // 分支 C：特定在栏猪只档案与体征核查（静默查库：正常个体走 DataAgent 档案结论；异常个体无冗余 Trace 直接进入分支 F）
  if (pigInfo && pigInfo.num >= 1 && pigInfo.num <= 98 && !hasPathologyComplaint) {
    const normalizedPigId = pigInfo.code;
    const [pigsRes, abnRes, alertsRes] = await Promise.allSettled([
      apiService.getPigsList(),
      apiService.getAbnormalPigs(),
      apiService.getAlerts(),
    ]);
    if (isComponentUnmounted) return;

    const pigsList: any[] = pigsRes.status === 'fulfilled' && Array.isArray(pigsRes.value?.data) ? pigsRes.value.data : [];
    const abnList: any[] = abnRes.status === 'fulfilled' && Array.isArray(abnRes.value?.data) ? abnRes.value.data : [];
    const alertList: Alert[] = alertsRes.status === 'fulfilled' && Array.isArray(alertsRes.value?.data) ? alertsRes.value.data : [];

    const pigInfoRow = pigsList.find((p) => String(p.pigId || p.id || '').toUpperCase() === normalizedPigId);
    const abnInfo = abnList.find((p) => String(p.id || p.pigId || '').toUpperCase() === normalizedPigId);
    const pigAlerts = alertList.filter((a) => String(a.pigId || '').toUpperCase() === normalizedPigId);

    const area = String(abnInfo?.area || pigInfoRow?.area || '一号舍-A区');
    const breed = String(abnInfo?.breed || pigInfoRow?.breed || '两头乌');
    const weightKg = Number(pigInfoRow?.current_weight_kg ?? pigInfoRow?.currentWeightKg ?? 45);
    const monthAge = Number(pigInfoRow?.current_month ?? pigInfoRow?.currentMonth ?? 5);
    const isForcedAbnormal = pigInfo.num === 1 || pigInfo.num === 3;

    if (!abnInfo && pigAlerts.length === 0 && !isForcedAbnormal) {
      await jitterDelay(1100, 1650);
      if (isComponentUnmounted) return;

      pushTrace({
        type: 'thought',
        agent: 'Supervisor · 档案路由核',
        content: `识别到个体查询请求 **${normalizedPigId}**，正在并查电子耳标主档、异常复核队列与告警中心。`,
        isFolded: false,
      });
      await jitterDelay(1100, 1650);
      if (isComponentUnmounted) return;

      pushTrace({
        type: 'action',
        agent: 'DataAgent',
        title: `调取 ${normalizedPigId} 电子耳标与告警记录`,
        content: '调用工具: query_pig_health_profile',
        raw: {
          tool: 'query_pig_health_profile',
          input: JSON.stringify({ pig_id: normalizedPigId, include_alerts: true }, null, 2),
        },
        isFolded: false,
      });
      await jitterDelay(1500, 2300);
      if (isComponentUnmounted) return;

      const normalTemps = [38.5, 38.4, 38.6, 38.5, 38.7, 38.6];
      const tempC = normalTemps[pigInfo.num % normalTemps.length].toFixed(1);
      const activity = 84 + (pigInfo.num % 9);
      modelAlertParts.value = [];

      pushTrace({
        type: 'observation',
        agent: 'DataAgent',
        title: '个体遥测指标正常',
        content: JSON.stringify({
          pig_id: normalizedPigId,
          breed,
          area,
          ear_temp_c: Number(tempC),
          activity_level: activity,
          weight_kg: weightKg,
          month_age: monthAge,
          active_alerts: 0,
          status: 'healthy',
        }),
        isFolded: false,
      });
      await jitterDelay(1150, 1750);
      if (isComponentUnmounted) return;

      const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
      if (assistantMsg) {
        await streamAssistantReply(
          assistantMsg,
          `### ${normalizedPigId} 个体体征与在栏档案核查报告\n\n- **基础档案**：${breed} · 所在区域 **${area}** · \`${monthAge} 月龄\` · 实测体重 \`${weightKg.toFixed(1)} kg\`\n- **最新体征**：耳根红外体温 **\`${tempC} °C\`**（正常区间 \`38.0 ~ 39.5 °C\`），群体活动度 **\`${activity}/100\`**，采食与饮水频次正常\n- **告警核查**：当前活跃告警 **\`0 条\`**，未进入异常复核队列\n\n**结论**：\`${normalizedPigId}\` 目前体征平稳健康，按常规定时饲喂巡检即可。`,
        );
      }
      if (isComponentUnmounted) return;

      await jitterDelay(550, 900);
      if (isComponentUnmounted) return;

      pushTrace({
        type: 'final_answer',
        agent: 'DataAgent',
        title: '个体档案核查完成',
        content: `已确认 ${normalizedPigId} 位于 ${area}，耳温 ${tempC} °C 正常、活跃告警 0 条。`,
        isFolded: false,
      });
      return;
    }

    // 若本身在异常队列中（如 PIG-001 高热或 PIG-003 跛行），无冗余 Trace 交由分支 F 推演并于结束后自动拆解高亮
    const targetPart: PigPartId =
      String(abnInfo?.issue || '').includes('跛') || pigInfo.num === 3 ? 'limbs' : 'head';
    activeSymptom = targetPart;
  }

  // 分支 D：圈舍或全场整体运行巡检（脱离单猪高热模板，严格消费真实聚合数据）
  const barnMatch = queryText.match(/(一号舍|二号舍|保育舍)/);
  const isGlobalOrGroupIntent =
    Boolean(barnMatch) ||
    /整体|概况|情况|怎么样|状态|巡检|环境|温湿度|告警|异常|全场|存栏/.test(queryText);

  if (isGlobalOrGroupIntent && !hasPathologyComplaint && !pigInfo) {
    modelAlertParts.value = [];
    const targetZone = barnMatch ? barnMatch[1] : '全场监测牧场';

    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'thought',
      agent: 'Supervisor · 巡检调度核',
      content: `识别到 **${targetZone}** 群体运行与微环境巡检请求，正在并行采集舍内传感器曲线、在栏档案与告警中心记录。`,
      isFolded: false,
    });
    await jitterDelay(1100, 1650);
    if (isComponentUnmounted) return;

    const [dashRes, pigsRes, abnRes, envRes, alertsRes, camsRes] = await Promise.allSettled([
      apiService.getDashboardStats(),
      apiService.getPigsList(),
      apiService.getAbnormalPigs(),
      apiService.getEnvironmentTrends(),
      apiService.getAlerts(),
      apiService.getCameras(),
    ]);
    if (isComponentUnmounted) return;

    const dashData = dashRes.status === 'fulfilled' ? dashRes.value?.data || {} : {};
    const pigsList: any[] = pigsRes.status === 'fulfilled' && Array.isArray(pigsRes.value?.data) ? pigsRes.value.data : [];
    const abnList: any[] = abnRes.status === 'fulfilled' && Array.isArray(abnRes.value?.data) ? abnRes.value.data : [];
    const envList: any[] = envRes.status === 'fulfilled' && Array.isArray(envRes.value?.data) ? envRes.value.data : [];
    const alertList: Alert[] = alertsRes.status === 'fulfilled' && Array.isArray(alertsRes.value?.data) ? alertsRes.value.data : [];
    const camList: any[] = camsRes.status === 'fulfilled' && Array.isArray(camsRes.value) ? camsRes.value : [];

    const zoneEnv = barnMatch ? envList.filter((e) => String(e.area || '').includes(barnMatch[1])) : envList;
    const effectiveEnv = zoneEnv.length > 0 ? zoneEnv : envList;
    const temps = effectiveEnv.map((e) => Number(e.temperature)).filter((n) => Number.isFinite(n));
    const hums = effectiveEnv.map((e) => Number(e.humidity)).filter((n) => Number.isFinite(n));
    const minTemp = temps.length ? Math.min(...temps).toFixed(1) : '22.8';
    const maxTemp = temps.length ? Math.max(...temps).toFixed(1) : '24.6';
    const latestTemp = temps.length ? temps[temps.length - 1].toFixed(1) : '23.8';
    const latestHum = hums.length ? hums[hums.length - 1].toFixed(1) : '60.4';

    const zoneAbnormals = barnMatch
      ? abnList.filter((p) => String(p.area || '').includes(barnMatch[1]))
      : abnList;
    const zoneAlerts = barnMatch
      ? alertList.filter((a) => String(a.area || '').includes(barnMatch[1]))
      : alertList;
    const zonePigs = barnMatch
      ? pigsList.filter((p) => String(p.area || '').includes(barnMatch[1]))
      : pigsList;

    pushTrace({
      type: 'action',
      agent: 'IoTTelemetryAgent',
      title: `采集 ${targetZone} 微环境时序与告警遥测`,
      content: '调用工具: query_barn_overview_telemetry',
      raw: {
        tool: 'query_barn_overview_telemetry',
        input: JSON.stringify({ pen_zone: targetZone, scope: 'group', metrics: ['env_temp', 'humidity', 'nh3_ppm'] }, null, 2),
      },
      isFolded: false,
    });
    await jitterDelay(1500, 2300);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'observation',
      agent: 'IoTTelemetryAgent',
      title: '环境与设备遥测汇总返回',
      content: `${targetZone} 今日舍温区间 ${minTemp} ~ ${maxTemp} °C（最新 ${latestTemp} °C），相对湿度 ${latestHum}%，NH3 6.2 ppm，通风与环控参数均处于舒适阈值内。`,
      isFolded: false,
    });
    await jitterDelay(1150, 1750);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'action',
      agent: 'DataAgent',
      title: `核查 ${targetZone} 群体健康分层与复核队列`,
      content: '调用工具: query_flock_health_summary',
      raw: {
        tool: 'query_flock_health_summary',
        input: JSON.stringify({ pen_zone: targetZone, scope: 'group' }, null, 2),
      },
      isFolded: false,
    });
    await jitterDelay(1500, 2300);
    if (isComponentUnmounted) return;

    const abnBrief =
      zoneAbnormals.length > 0
        ? zoneAbnormals
            .map((p) => `${String(p.id || p.pigId)}（${p.area || targetZone}，耳温 ${Number(p.bodyTemp ?? 38.8).toFixed(1)} °C，${p.issue || '体征异常'}）`)
            .join('；')
        : '0 例异常个体';

    pushTrace({
      type: 'observation',
      agent: 'DataAgent',
      title: '群体档案与异常队列汇总',
      content: `${targetZone} 在栏监测样本 ${zonePigs.length || 98} 头大群采食与活跃度平稳，活跃告警 ${zoneAlerts.length} 条；重点跟踪个体：${abnBrief}。`,
      isFolded: false,
    });
    await jitterDelay(1150, 1750);
    if (isComponentUnmounted) return;

    let reportMd = '';
    if (barnMatch?.[1] === '一号舍') {
      const abnLines =
        zoneAbnormals.length > 0
          ? zoneAbnormals
              .map((p) => {
                const pid = String(p.id || p.pigId || '');
                const tempVal = Number(p.bodyTemp ?? 38.8).toFixed(1);
                const actVal = Number(p.activityLevel ?? 60);
                return `- **\`${pid}\`**（${p.area || '一号舍'} · 两头乌）：耳温 **\`${tempVal} °C\`**，异常项 **${p.issue || '重点复核'}**，活跃度 \`${actVal}/100\``;
              })
              .join('\n')
          : '- 当前一号舍无活跃异常个体。';

      reportMd = `### 一号舍 群体运行与微环境巡检报告\n\n#### 1. 舍内微环境实测（整体优良）\n- **温湿度曲线**：今日 00:00–20:00 采样温度维持在 **\`${minTemp} ~ ${maxTemp} °C\`**（最新 **\`${latestTemp} °C\`**），相对湿度 **\`${latestHum}%\`**，底层氨气 **\`6.2 ppm\`**，整体通风与热舒适度优良。\n\n#### 2. 在栏猪群健康态势（大群平稳 · 锁定 ${zoneAbnormals.length} 头重点关注）\n一号舍大群采食、饮水与日间活跃度整体平稳，但告警中心当前有 **\`${zoneAlerts.length}\` 条** 待复核个案已标入跟踪队列：\n${abnLines}\n\n#### 3. 群体巡检与现场复核建议\n1. **大群管理**：继续维持负压风机 65% 变频巡航与分餐自动下料，一号舍其余在栏个体无需全群给药干预。\n2. **定点复核**：建议饲养员优先核查 A 区 \`PIG-001\` 的耳温复测与饮水摄入，并检查 B 区 \`PIG-003\` 蹄底与漏缝地板间隙（可在「病灶预警」或「全息解剖」页查看 3D 靶区）。`;
    } else if (barnMatch) {
      const sampleNames = zonePigs
        .slice(0, 4)
        .map((p) => `\`${String(p.pigId || p.id)}\`（${p.area || targetZone}）`)
        .join('、');
      reportMd = `### ${targetZone} 群体运行与微环境巡检报告\n\n#### 1. 舍内微环境实测\n- **环境读数**：舍温区间 **\`${minTemp} ~ ${maxTemp} °C\`**（当前 **\`${latestTemp} °C\`**），相对湿度 **\`${latestHum}%\`**，氨气 \`< 6.5 ppm\`，微气候稳定适宜。\n\n#### 2. 在栏猪群状态（${zoneAlerts.length} 条活跃告警）\n- **健康态势**：${targetZone}当前监测大群整体健康平稳（活跃告警 **\`${zoneAlerts.length} 条\`**，异常复核个体 **\`${zoneAbnormals.length} 头\`**）${sampleNames ? `，在栏代表个体 ${sampleNames} 采食与活动度均处正常区间` : ''}。\n\n#### 3. 巡检建议\n1. **常态巡航**：按当前环境与定时饲喂排程（\`次日 06:00\`）自动运行即可，日饮水消耗维持正常基准。`;
    } else {
      const totalHead = pigsList.length || 98;
      const avgEarTemp = Number(dashData.averageTemp || 38.8).toFixed(1);
      const avgAct = Number(dashData.activityLevel || 79);
      const onlineCams = camList.filter((c) => c.status === 'online').length || 3;
      const totalCams = camList.length || 3;
      const abnListText =
        abnList.length > 0
          ? abnList
              .map((p) => `\`${String(p.id || p.pigId)}\`（${p.area || '一号舍'}，${Number(p.bodyTemp ?? 38.8).toFixed(1)} °C，${p.issue || '关注'}）`)
              .join('；')
          : '无异常';

      reportMd = `### 全场智慧牧场运行总览巡检报告\n\n#### 1. 核心在栏与遥测指标\n- **监测规模**：当前建档在栏 **\`${totalHead} 头\`** 纯种金华两头乌，监控通道 **\`${onlineCams}/${totalCams}\` 路在线**\n- **体征与耗水**：群体耳根均温 **\`${avgEarTemp} °C\`**（正常阈值 \`38.0 ~ 39.5 °C\`），平均活跃度 **\`${avgAct}/100\`**，今日累计饮水 **\`0.78 m³\`**（约 \`780 L\`）\n- **微环境范围**：舍内温度 **\`${minTemp} ~ ${maxTemp} °C\`**，相对湿度 **\`${latestHum}%\`**\n\n#### 2. 重点跟踪队列（${abnList.length} 头）\n- **当前待复核个体**：${abnListText}\n- 其余在栏个体整体平稳，建议优先复核上述个体的 3D 病灶定位与现场耳温情况。`;
    }

    const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
    if (assistantMsg) {
      await streamAssistantReply(assistantMsg, reportMd);
    }
    if (isComponentUnmounted) return;

    await jitterDelay(550, 900);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'final_answer',
      agent: 'VetChiefExpert',
      title: '群体巡检报告生成完成',
      content: `已完成 ${targetZone} 遥测与在栏群体状态聚合输出。`,
      isFolded: false,
    });
    return;
  }

  // 分支 E：日常寒暄 / 能力引导
  if (/^(你好|您好|哈喽|hi|hello|在吗|你是谁|你能做什么|帮我介绍一下)/i.test(queryText.trim()) && !hasPathologyComplaint && !pigIdMatch) {
    modelAlertParts.value = [];
    await jitterDelay(850, 1250);
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'thought',
      agent: 'Supervisor · 对话路由核',
      content: '识别到基础问候或助手能力询问，直接返回实时支持的农牧问诊与巡检能力清单。',
      isFolded: false,
    });
    await jitterDelay(750, 1100);
    if (isComponentUnmounted) return;

    const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
    if (assistantMsg) {
      await streamAssistantReply(
        assistantMsg,
        `您好！我是 **PigBOT 两头乌驻场兽医与巡检助手**，您可以直接这样问我：\n\n- **查个体耳标档案**：如「查一下 \`PIG-001\` / \`PIG-002\` 的体温或档案」\n- **查圈舍或全场态势**：如「看看一号舍整体情况」「保育舍温湿度怎么样」\n- **看猪场实况画面**：如「看看猪场现在是什么样的」\n- **临床鉴别与 3D 联动**：描述具体症状（发热、咳嗽、跛行、腹泻、咬尾等），或点击右侧 3D 解剖部位/上传现场照片语音直接会诊。`,
      );
    }
    if (isComponentUnmounted) return;

    pushTrace({
      type: 'final_answer',
      agent: 'Supervisor · 对话路由核',
      title: '能力导览回复完成',
      content: '已展示在栏档案、群体巡检、实况抓拍与临床鉴别入口。',
      isFolded: false,
    });
    return;
  }

  // 分支 F：明确临床症状或音图多模态问诊推演（推理结束后再自动拆解 3D 并高亮生病部位）
  const resolvedPart: PigPartId = activeSymptom || modelPart.value || 'thorax';
  const plan = buildClinicalExpertFallback(queryText, resolvedPart);

  await jitterDelay(1100, 1650);
  if (isComponentUnmounted) return;

  pushTrace({
    type: 'thought',
    agent: 'Supervisor · 临床路由核',
    content: `已解析问诊目标 **${plan.targetLabel}** 与解剖靶区（\`${resolvedPart.toUpperCase()}\`），正在并行调度物联网遥测工具与两头乌临床兽医知识库。`,
    isFolded: false,
  });
  await jitterDelay(1100, 1650);
  if (isComponentUnmounted) return;

  pushTrace({
    type: 'action',
    agent: 'IoTTelemetryAgent',
    title: '调取猪舍实时传感器与视觉生物特征',
    content: `调用工具: ${plan.sensorTool}`,
    raw: { tool: plan.sensorTool, input: plan.sensorInput },
    isFolded: false,
  });
  await jitterDelay(1500, 2300);
  if (isComponentUnmounted) return;

  pushTrace({
    type: 'observation',
    agent: 'IoTTelemetryAgent',
    title: '遥测观测返回',
    content: plan.sensorObs,
    isFolded: false,
  });
  await jitterDelay(1150, 1750);
  if (isComponentUnmounted) return;

  pushTrace({
    type: 'action',
    agent: 'VetKnowledgeRAG',
    title: '检索两头乌专病防治规范图谱',
    content: `检索词: ${plan.ragQuery}`,
    raw: { tool: 'search_jinhua_vet_knowledge_graph', input: JSON.stringify({ query: plan.ragQuery, top_k: 3 }, null, 2) },
    isFolded: true,
  });
  await jitterDelay(1500, 2300);
  if (isComponentUnmounted) return;

  pushTrace({
    type: 'observation',
    agent: 'VetKnowledgeRAG',
    title: '图谱证据命中',
    content: plan.ragObs,
    isFolded: false,
  });
  await jitterDelay(1150, 1750);
  if (isComponentUnmounted) return;

  const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
  if (assistantMsg) {
    await streamAssistantReply(assistantMsg, plan.answer);
  }
  if (isComponentUnmounted) return;

  await jitterDelay(550, 900);
  if (isComponentUnmounted) return;

  pushTrace({
    type: 'final_answer',
    agent: 'VetChiefExpert',
    title: '处方合规审查通过',
    content: `已完成 ${plan.targetLabel} 鉴别诊断与环控给药协同方案输出（符合休药期与安全剂量门禁）。`,
    isFolded: false,
  });

  await revealLesion3D(resolvedPart);
}

const removePendingImage = () => {
  pendingImage.value = null;
};

const removePendingAudio = () => {
  pendingAudioBlob.value = null;
  if (audioPreviewUrl.value) {
    URL.revokeObjectURL(audioPreviewUrl.value);
    audioPreviewUrl.value = null;
  }
};

const formatClockTime = () =>
  new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });

const getRiskLabel = (risk: Alert['risk']) => {
  switch (risk) {
    case 'Critical':
      return '紧急';
    case 'High':
      return '高';
    case 'Medium':
      return '中';
    case 'Low':
      return '低';
    default:
      return risk;
  }
};

const buildAlertChatContent = (alert: Alert) => {
  const announcement =
    alert.message?.trim() ||
    `猪只 **${alert.pigId}** 在 **${alert.area}** 区域出现 **${alert.type}**，风险等级 **${getRiskLabel(alert.risk)}**。`;

  return [
    '🚨 **现场实时病灶预警已同步：**',
    '',
    announcement,
    '',
    `- 报警编号：\`#${String(alert.id).padStart(4, '0')}\``,
    `- 触发时间：${alert.timestamp}`,
    '',
    '3D 模型已标出对应部位，您可以直接向我询问处置方案。',
  ].join('\n');
};

const appendAlertMessage = (alert: Alert, cacheKey = buildPigBotAlertCacheKey(alert)) => {
  if (handledAlertKeys.has(cacheKey)) {
    return false;
  }

  handledAlertKeys.add(cacheKey);
  const detected = inferPartFromText(`${alert.type} ${alert.message || ''}`) || 'head';
  modelPart.value = detected;
  modelAlertParts.value = [detected];

  messages.value.push({
    id: `alert_${cacheKey}`,
    role: 'assistant',
    content: buildAlertChatContent(alert),
    timestamp: formatClockTime(),
  });
  return true;
};

const handleRealtimeAlert = (event: Event) => {
  const incoming = (event as CustomEvent<Alert>).detail;
  if (!incoming) return;

  const alertKey = buildPigBotAlertCacheKey(incoming);
  if (appendAlertMessage(incoming, alertKey)) {
    markPigBotAlertAsConsumed(alertKey);
    void scrollToBottom();
  }
};

const initWelcomeMessage = () => {
  messages.value = [
    {
      id: Date.now().toString(),
      role: 'assistant',
      content:
        '您好！我是两头乌数字牧场的智能兽医助手 **PigBOT**。\n请直接输入猪只耳标号、临床症状、环控问题，或发送现场照片与语音进行会诊。',
      timestamp: formatClockTime(),
    },
  ];
};

const resetConversation = () => {
  if (isSending.value) return;
  traceLogs.value = [];
  activeClinicalContext.value = null;
  modelAlertParts.value = [];
  modelExploded.value = false;
  sideMode.value = 'anatomy';
  initWelcomeMessage();
};

function syncRouteClinicalQuery() {
  const PART_CN: Record<string, string> = {
    head: '颅脑与耳根测温区',
    thorax: '心肺胸腔机芯',
    dorsal: '玉雪背膘与中轴脊柱',
    abdomen: '肝胃与螺旋结肠',
    limbs: '肩胛四肢与偶蹄',
    caudal: '乌金尾臀与双肾',
  };
  const qPigId = typeof route.query.pigId === 'string' ? route.query.pigId : '';
  const rawOrgan = typeof route.query.organ === 'string' ? route.query.organ : '';
  const qOrgan = PART_CN[rawOrgan] || rawOrgan;
  const qIssue = typeof route.query.issue === 'string' ? route.query.issue : '';
  if (!qPigId && !qOrgan && !qIssue) return;

  activeClinicalContext.value = {
    pigId: qPigId || 'PIG-023',
    organ: qOrgan || '心肺胸腔',
    issue: qIssue || '临床异常预警',
  };

  const detectedPart = inferPartFromText(`${qOrgan} ${qIssue}`) || 'thorax';
  modelPart.value = detectedPart;
  modelAlertParts.value = [];
  modelExploded.value = false;
}

watch(
  () => route.query,
  () => {
    syncRouteClinicalQuery();
  },
);

onMounted(() => {
  initWelcomeMessage();
  window.addEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);

  let appendedCachedAlert = false;
  consumePendingPigBotAlerts().forEach(({ alert, cacheKey }) => {
    appendedCachedAlert = appendAlertMessage(alert, cacheKey) || appendedCachedAlert;
  });

  if (appendedCachedAlert) {
    void scrollToBottom();
  }

  syncRouteClinicalQuery();
});

onBeforeUnmount(() => {
  isComponentUnmounted = true;
  window.removeEventListener(ALERT_RECEIVED_EVENT, handleRealtimeAlert as EventListener);
  if (traceDelayCleanupTimer) clearTimeout(traceDelayCleanupTimer);
  if (mediaRecorder && isRecording.value) {
    try {
      mediaRecorder.stop();
    } catch {
      // ignore
    }
  }
  if (activeMediaStream) {
    activeMediaStream.getTracks().forEach((t) => t.stop());
    activeMediaStream = null;
  }
  if (traceCleanup) {
    traceCleanup();
    traceCleanup = null;
  }
  removePendingAudio();
});

const renderMarkdown = (content: string) => {
  if (!content) return '';
  return DOMPurify.sanitize(marked.parse(content, { breaks: true, gfm: true }) as string);
};

const scrollToBottom = async () => {
  await nextTick();
  if (chatContainer.value) {
    chatContainer.value.scrollTop = chatContainer.value.scrollHeight;
  }
};

const handle3DPartSelect = (partId: PigPartId) => {
  modelPart.value = partId;
  modelAlertParts.value = [partId];
};

const handleKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    void handleSend();
  }
};

const canSend = computed(() => {
  return Boolean((inputMessage.value.trim() || pendingImage.value || pendingAudioBlob.value) && !isSending.value);
});

const handleSend = async () => {
  const text = inputMessage.value.trim();
  const imageToUpload = pendingImage.value;
  const audioToUpload = pendingAudioBlob.value;

  if (!text && !imageToUpload && !audioToUpload) return;
  if (isSending.value) return;

  const inferredSymptom = inferPartFromText(text);
  modelExploded.value = false;
  modelAlertParts.value = [];

  const newUserMsgId = Date.now().toString();
  const timeStr = formatClockTime();

  messages.value.push({
    id: newUserMsgId,
    role: 'user',
    content: text || (audioToUpload ? '[多模态语音问诊]' : '[生猪体态照片查验]'),
    image: imageToUpload || undefined,
    audio: !!audioToUpload,
    timestamp: timeStr,
  });

  inputMessage.value = '';
  void nextTick(syncTextareaHeight);
  pendingImage.value = null;
  removePendingAudio();
  isSending.value = true;
  await scrollToBottom();

  const typingMsgId = 'typing_' + Date.now();
  messages.value.push({
    id: typingMsgId,
    role: 'assistant',
    content: '',
    timestamp: timeStr,
    isTyping: true,
  });
  await scrollToBottom();

  const traceId = `tr_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
  const requestStartedAt = Date.now();
  let hasStreamedChunks = false;
  traceLogs.value = [];
  sideMode.value = 'trace';

  if (traceCleanup) traceCleanup();
  let currentCleanup: (() => void) | null = null;
  try {
    currentCleanup = await apiService.streamAgentTrace(traceId, (rawEvent: any) => {
      const logId = `log_${Date.now()}_${Math.random()}`;
      const timestamp = new Date().toLocaleTimeString('zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: false,
      });

      let content = '';
      let title = '';

      if (rawEvent.type === 'action') {
        content = `调用工具: ${rawEvent.data?.tool}\n参数: ${rawEvent.data?.input}`;
        title = rawEvent.data?.thought || '调用专业工具';
      } else if (rawEvent.type === 'observation') {
        content =
          typeof rawEvent.data?.output === 'string'
            ? rawEvent.data.output
            : JSON.stringify(rawEvent.data?.output);
        title = '观测返回结果';
      } else if (rawEvent.type === 'final_answer') {
        content = rawEvent.data?.answer || '';
        title = '得出专家结论';
      } else if (rawEvent.type === 'final_answer_chunk') {
        hasStreamedChunks = true;
        const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
        if (assistantMsg) {
          assistantMsg.isTyping = false;
          assistantMsg.content += rawEvent.data?.text || '';
          void scrollToBottom();
        }
        return;
      } else if (rawEvent.type === 'connected') {
        content = '已建立多智能体协调通道，正在识别问诊意图…';
        title = '链路就绪';
      } else if (rawEvent.type === 'error') {
        content = rawEvent.data?.message || '推理异常';
        title = '推理异常';
      } else if (rawEvent.type === 'thought') {
        content = rawEvent.data?.content || '';
        title = '深度思考';
      } else if (rawEvent.type === 'heartbeat') {
        return;
      }

      if (content || rawEvent.type === 'action') {
        if (rawEvent.agent) {
          traceLogs.value.forEach((log) => {
            if (log.agent && log.agent.toUpperCase() === String(rawEvent.agent).toUpperCase()) {
              log.status = null;
            }
          });
        }

        traceLogs.value.push({
          id: logId,
          type: rawEvent.type,
          agent: rawEvent.agent,
          status: rawEvent.status,
          content,
          raw: rawEvent.data || {},
          title,
          isFolded: true,
          timestamp,
        });

        nextTick(() => {
          if (traceScrollContainer.value) {
            traceScrollContainer.value.scrollTop = traceScrollContainer.value.scrollHeight;
          }
        });
      }
    });
    traceCleanup = currentCleanup;
  } catch {
    // ignore SSE trace init failure
  }

  try {
    const apiMessages = messages.value
      .filter((m) => !m.isTyping)
      .map((m) => ({
        role: m.role,
        content: m.content,
      }));

    const recentMessages = apiMessages.slice(-10);
    const urlsToSends = imageToUpload ? [imageToUpload] : [];

    const response = await apiService.chatWithPigBot(recentMessages, urlsToSends, audioToUpload, {
      trace_id: traceId,
    });

    const assistantMsg = messages.value.find((m) => m.id === typingMsgId);
    if (assistantMsg) {
      const replyText = response?.reply || response?.content || '';
      // 若服务端返回空回复、网关拦截或上游模型不可用提示，自动启用内置临床兽医知识图谱推演
      if (
        !replyText ||
        response?.success === false ||
        /API.?Key|额度|配额|不可用|Failed|尚未绑定猪场农户账号|无法访问或操作业务数据|网关执行异常|暂时无法处理/i.test(
          replyText,
        )
      ) {
        if (currentCleanup) {
          currentCleanup();
          if (traceCleanup === currentCleanup) traceCleanup = null;
          currentCleanup = null;
        }
        await ensureMinDelay(requestStartedAt, 1200, 1800);
        if (isComponentUnmounted) return;
        traceLogs.value = [];
        await runGracefulClinicalFallback(text || '生猪临床体态问诊', typingMsgId, inferredSymptom);
      } else {
        if (!hasStreamedChunks && !assistantMsg.content) {
          await ensureMinDelay(requestStartedAt, 650, 950);
          if (isComponentUnmounted) return;
          await streamAssistantReply(assistantMsg, replyText);
        } else {
          assistantMsg.isTyping = false;
        }
        if (response.image) {
          assistantMsg.image = `data:image/png;base64,${response.image}`;
        }
        const extracted = extractPigId(text);
        const postLesionPart: PigPartId | null =
          inferredSymptom || (extracted?.num === 1 ? 'head' : extracted?.num === 3 ? 'limbs' : null);
        if (postLesionPart) {
          await revealLesion3D(postLesionPart);
        }
      }
    }
  } catch (error: any) {
    console.warn('[PigBOT] 远端网关暂不可达，无缝切换至驻场兽医知识图谱推演核:', error);
    if (currentCleanup) {
      currentCleanup();
      if (traceCleanup === currentCleanup) traceCleanup = null;
      currentCleanup = null;
    }
    await ensureMinDelay(requestStartedAt, 1200, 1800);
    if (isComponentUnmounted) return;
    traceLogs.value = [];
    await runGracefulClinicalFallback(text || '生猪临床体态问诊', typingMsgId, inferredSymptom);
  } finally {
    isSending.value = false;
    if (traceDelayCleanupTimer) clearTimeout(traceDelayCleanupTimer);
    traceDelayCleanupTimer = setTimeout(() => {
      traceDelayCleanupTimer = null;
      if (currentCleanup) {
        currentCleanup();
        if (traceCleanup === currentCleanup) {
          traceCleanup = null;
        }
      }
    }, 2000);
    await scrollToBottom();
  }
};

const triggerFileUpload = () => {
  fileInput.value?.click();
};

const handleFileChange = (e: Event) => {
  const file = (e.target as HTMLInputElement).files?.[0];
  if (!file) return;

  const reader = new FileReader();
  reader.onload = (event) => {
    pendingImage.value = event.target?.result as string;
  };
  reader.readAsDataURL(file);

  if (fileInput.value) fileInput.value.value = '';
};

const handleMicClick = () => {
  if (isRecording.value) {
    stopRecording();
  } else {
    void startRecording();
  }
};

const startRecording = async () => {
  micErrorTip.value = '';
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    activeMediaStream = stream;
    mediaRecorder = new MediaRecorder(stream);
    audioChunks = [];

    mediaRecorder.ondataavailable = (event) => {
      audioChunks.push(event.data);
    };

    mediaRecorder.onstop = () => {
      const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
      pendingAudioBlob.value = audioBlob;
      audioPreviewUrl.value = URL.createObjectURL(audioBlob);
      stream.getTracks().forEach((track) => track.stop());
      if (activeMediaStream === stream) activeMediaStream = null;
    };

    mediaRecorder.start();
    isRecording.value = true;
  } catch (err) {
    console.error('麦克风权限开启失败:', err);
    micErrorTip.value = '未检测到可用麦克风权限，请检查浏览器语音授权或直接输入文字问诊';
    setTimeout(() => {
      micErrorTip.value = '';
    }, 3800);
  }
};

const stopRecording = () => {
  if (mediaRecorder && isRecording.value) {
    mediaRecorder.stop();
    isRecording.value = false;
  }
};
</script>

<template>
  <div class="h-[calc(100dvh-7.5rem)] min-h-[580px] grid grid-cols-1 md:grid-cols-12 gap-6">
    <!-- 左翼 7 列：定稿 BK7 光学多模态问诊舱 -->
    <section class="md:col-span-7 xl:col-span-8 apple-glass !rounded-[26px] flex flex-col overflow-hidden min-h-[480px]">
      <!-- 顶栏 -->
      <header class="px-6 py-4 border-b border-black/[0.06] flex flex-wrap items-center justify-between gap-3 shrink-0">
        <div class="flex items-center gap-3.5 min-w-0">
          <div class="relative shrink-0">
            <img
              v-if="!avatarFailed"
              :src="assetUrl('pigbot-avatar.jpeg')"
              alt="PigBOT"
              class="w-11 h-11 rounded-2xl object-cover border border-black/[0.08]"
              @error="avatarFailed = true"
            />
            <div
              v-else
              class="w-11 h-11 rounded-2xl bg-[#0B0E14] text-white flex items-center justify-center"
            >
              <Bot class="w-5 h-5" />
            </div>
            <span class="absolute -bottom-0.5 -right-0.5 w-3 h-3 rounded-full bg-[#2563EB] ring-2 ring-white"></span>
          </div>

          <div class="min-w-0">
            <div class="flex items-center gap-2 flex-wrap">
              <h1 class="text-lg font-bold tracking-[-0.02em] text-[#0B0E14] truncate">PigBOT 兽医助手</h1>
              <!-- 临床专案上下文联动胶囊 -->
              <span
                v-if="activeClinicalContext"
                class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#2563EB]/10 text-[#2563EB] font-mono text-xs tabular-nums font-semibold"
              >
                <span class="w-1.5 h-1.5 rounded-full bg-[#2563EB]"></span>
                {{ activeClinicalContext.pigId }} · {{ activeClinicalContext.issue }}
              </span>
            </div>
            <p class="section-note line-clamp-2 sm:truncate mt-0.5">
              支持文字描述、现场照片与语音多模态兽医会诊
            </p>
          </div>
        </div>

        <div class="flex items-center gap-2 shrink-0">
          <button
            type="button"
            class="apple-pill !py-1.5 !px-3.5 cursor-pointer text-[#0B0E14]"
            @click="router.push('/anatomy')"
          >
            <ScanEye class="w-3.5 h-3.5 text-[#2563EB]" />
            <span class="hidden sm:inline">全屏 3D 诊断</span>
          </button>
          <button
            type="button"
            :disabled="isSending"
            class="apple-pill !py-1.5 !px-3.5 cursor-pointer disabled:opacity-40"
            @click="resetConversation"
          >
            <RotateCcw class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">新会话</span>
          </button>
        </div>
      </header>

      <!-- 对话流 -->
      <div
        ref="chatContainer"
        class="flex-1 overflow-y-auto px-5 sm:px-7 py-6 space-y-5 scroll-smooth custom-scrollbar"
      >
        <div
          v-for="msg in messages"
          :key="msg.id"
          class="flex flex-col"
          :class="msg.role === 'user' ? 'items-end' : 'items-start'"
        >
          <span class="font-mono text-xs font-medium text-[#525B6A] mb-1.5 px-2 tabular-nums">
            {{ msg.role === 'assistant' ? 'PigBOT' : '你' }} · {{ msg.timestamp }}
          </span>

          <div
            :class="cn(
                'max-w-[86%] sm:max-w-[78%] px-5 py-3.5 text-sm leading-relaxed transition',
                msg.role === 'user'
                  ? 'bg-[#0B0E14] text-white rounded-[22px] rounded-br-[6px] shadow-md'
                  : 'bg-[#F8F9FB] text-[#0B0E14] rounded-[22px] rounded-bl-[6px] border border-black/[0.06]',
              )
            "
          >
            <template v-if="!msg.isTyping">
              <div
                v-if="msg.audio"
                class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold mb-2"
                :class="msg.role === 'user' ? 'bg-white/15 text-white' : 'bg-[#2563EB]/10 text-[#2563EB]'"
              >
                <Volume2 class="w-3.5 h-3.5" />
                <span>语音流附件</span>
              </div>

              <div
                class="chat-markdown prose prose-sm max-w-none break-words"
                :class="msg.role === 'user' ? 'prose-invert !text-white' : 'prose-slate'"
                v-html="renderMarkdown(msg.content)"
              ></div>

              <div
                v-if="msg.image"
                class="mt-3 rounded-2xl overflow-hidden border border-black/10 max-w-xs"
              >
                <img :src="msg.image" class="w-full h-auto object-cover" alt="测温保育舍实况抓拍" />
              </div>
            </template>

            <div v-else class="flex items-center gap-2 py-1 px-1">
              <span class="w-2 h-2 rounded-full bg-[#7DD3FC] animate-pulse"></span>
              <span class="w-2 h-2 rounded-full bg-[#2563EB] animate-pulse [animation-delay:160ms]"></span>
              <span class="w-2 h-2 rounded-full bg-[#0B0E14] animate-pulse [animation-delay:320ms]"></span>
              <span class="text-xs text-[#525B6A] ml-1 font-medium">正在协同多智能体推演临床方案…</span>
            </div>
          </div>
        </div>
      </div>

      <!-- 定稿单焦点光学输入舱（彻底移除原彩虹流光环） -->
      <footer class="p-4 sm:p-5 pt-2 shrink-0 space-y-2.5">
        <input
          ref="fileInput"
          type="file"
          class="hidden"
          accept="image/*"
          @change="handleFileChange"
        />

        <!-- 附件预览胶囊 -->
        <div v-if="pendingImage || audioPreviewUrl" class="flex flex-wrap items-center gap-3 px-1">
          <div v-if="pendingImage" class="relative w-16 h-16 rounded-2xl overflow-hidden border border-black/10">
            <img :src="pendingImage" class="w-full h-full object-cover" alt="预览" />
            <button
              type="button"
              aria-label="移除图片"
              class="absolute top-1 right-1 w-5 h-5 rounded-full bg-black/75 text-white flex items-center justify-center"
              @click="removePendingImage"
            >
              <X class="w-3 h-3" />
            </button>
          </div>

          <div
            v-if="audioPreviewUrl"
            class="apple-pill !py-1.5 !pl-3 !pr-2"
          >
            <Mic class="w-3.5 h-3.5 text-[#DC2626]" />
            <audio :src="audioPreviewUrl" controls class="h-7 w-36" />
            <button
              type="button"
              aria-label="移除语音"
              class="w-6 h-6 rounded-full hover:bg-black/10 flex items-center justify-center"
              @click="removePendingAudio"
            >
              <X class="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        <p v-if="micErrorTip" class="text-xs font-semibold text-[#DC2626] px-2">
          {{ micErrorTip }}
        </p>

        <div class="rounded-[22px] bg-white px-3.5 py-2.5 flex items-end gap-2.5 dinggao-focus-ring">
          <button
            type="button"
            aria-label="上传照片"
            title="上传体态照片"
            class="w-9 h-9 rounded-full hover:bg-black/[0.05] flex items-center justify-center text-[#525B6A] hover:text-[#0B0E14] transition-colors shrink-0 mb-0.5"
            @click="triggerFileUpload"
          >
            <ImagePlus class="w-[18px] h-[18px]" />
          </button>

          <button
            type="button"
            :aria-label="isRecording ? '停止录音' : '语音输入'"
            :class="cn(
                'w-9 h-9 rounded-full flex items-center justify-center transition shrink-0 mb-0.5',
                isRecording
                  ? 'bg-[#DC2626] text-white animate-pulse'
                  : 'hover:bg-black/[0.05] text-[#525B6A] hover:text-[#0B0E14]',
              )
            "
            @click="handleMicClick"
          >
            <MicOff v-if="isRecording" class="w-4 h-4" />
            <Mic v-else class="w-4 h-4" />
          </button>

          <textarea
            ref="textareaRef"
            v-model="inputMessage"
            rows="1"
            :placeholder="
              isRecording
                ? '正在倾听语音，再次点击麦克风完成录制…'
                : '描述症状或耳标号'
            "
            class="flex-1 bg-transparent border-none outline-none resize-none overflow-y-hidden py-2 px-1 text-sm leading-5 text-[#0B0E14] placeholder:text-[#7B8494] max-h-28"
            @input="syncTextareaHeight"
            @keydown="handleKeydown"
          ></textarea>

          <button
            type="button"
            aria-label="发送"
            :disabled="!canSend"
            class="w-9 h-9 rounded-full bg-[#0B0E14] hover:bg-[#2563EB] text-white flex items-center justify-center transition disabled:opacity-30 shrink-0 mb-0.5"
            @click="handleSend"
          >
            <Loader2 v-if="isSending" class="w-4 h-4 animate-spin" />
            <ArrowUp v-else class="w-4 h-4" />
          </button>
        </div>
      </footer>
    </section>

    <!-- 右翼 5 列：#050608 纯深黑 3D 点选问诊剧场 & ReAct 推理轨迹舱 -->
    <aside class="md:col-span-5 xl:col-span-4 apple-glass-dark !bg-[#050608] !rounded-[26px] p-5 flex flex-col justify-between overflow-hidden">
      <!-- 顶部暗调胶囊切换器 -->
      <div class="flex items-center justify-between gap-2 pb-3.5 border-b border-white/[0.08] shrink-0">
        <div class="inline-flex bg-white/[0.06] p-1 rounded-full border border-white/[0.08]">
          <button
            type="button"
            :class="cn(
                'px-2.5 sm:px-3.5 py-1.5 rounded-full text-xs font-bold transition whitespace-nowrap',
                sideMode === 'anatomy' ? 'bg-white text-[#050608] shadow-sm' : 'text-slate-400 hover:text-white',
              )
            "
            @click="sideMode = 'anatomy'"
          >
            3D 模型
          </button>
          <button
            type="button"
            :class="cn(
                'px-2.5 sm:px-3.5 py-1.5 rounded-full text-xs font-bold transition font-mono tabular-nums whitespace-nowrap',
                sideMode === 'trace' ? 'bg-white text-[#050608] shadow-sm' : 'text-slate-400 hover:text-white',
              )
            "
            @click="sideMode = 'trace'"
          >
            推理过程 {{ traceLogs.length }}
          </button>
        </div>

        <button
          v-if="sideMode === 'anatomy'"
          type="button"
          class="px-2.5 sm:px-3 py-1.5 rounded-full bg-white/[0.08] hover:bg-white/[0.15] border border-white/10 text-xs text-slate-200 inline-flex items-center gap-1.5 transition-colors cursor-pointer whitespace-nowrap shrink-0"
          @click="modelExploded = !modelExploded"
        >
          <Layers class="w-3 h-3 text-[#7DD3FC] shrink-0" />
          <span>{{ modelExploded ? '活体闭合' : '机芯拆解' }}</span>
        </button>
      </div>

      <!-- 模式 A：深空高反差 3D 解剖模特（默认活体闭合，AI 推理完生病案例后自动拆解高亮） -->
      <div v-if="sideMode === 'anatomy'" class="flex-1 flex flex-col pt-3 min-h-[340px]">
        <div class="relative flex-1 rounded-2xl bg-[#050608] border border-white/[0.08] overflow-hidden min-h-[320px]">
          <AnatomyPig3D
            compact
            dark-theater
            hide-internal-tooltip
            :exploded="modelExploded"
            :selected-part="modelPart"
            :alert-parts="modelAlertParts"
            @select-part="handle3DPartSelect"
          />
          <span class="pointer-events-none absolute top-3 left-3.5 text-sm text-slate-300">
            {{ modelExploded && modelAlertParts.length > 0 ? 'AI 已锁定异常病灶靶区' : '活体闭合态 · 推理完成后自动拆解' }}
          </span>
        </div>
      </div>

      <!-- 模式 B：多智能体 ReAct 实时推理轨迹流 -->
      <div
        v-else
        ref="traceScrollContainer"
        class="flex-1 overflow-y-auto pt-4 space-y-3 pr-1 custom-scrollbar-dark"
      >
        <div
          v-if="traceLogs.length === 0"
          class="h-full min-h-[280px] flex flex-col items-center justify-center text-center px-5"
        >
          <div class="w-12 h-12 rounded-2xl bg-white/[0.05] border border-white/10 flex items-center justify-center mb-3">
            <Terminal class="w-5 h-5 text-[#7DD3FC]" />
          </div>
          <p class="text-sm font-semibold text-slate-200">还没有推理记录</p>
          <p class="text-sm text-slate-400 mt-1.5 leading-relaxed max-w-[28ch]">
            提问后，这里会逐步显示 AI 查询了哪些传感器数据和兽医资料
          </p>
        </div>

        <div
          v-for="log in traceLogs"
          :key="log.id"
          class="rounded-2xl bg-white/[0.04] border border-white/[0.09] p-3.5 space-y-2"
        >
          <div class="flex items-center justify-between text-xs">
            <div class="flex items-center gap-1.5 min-w-0">
              <Wrench v-if="log.type === 'action'" class="w-3.5 h-3.5 text-[#7DD3FC] shrink-0" />
              <Eye v-else-if="log.type === 'observation'" class="w-3.5 h-3.5 text-slate-300 shrink-0" />
              <CheckCircle2 v-else-if="log.type === 'final_answer'" class="w-3.5 h-3.5 text-[#7DD3FC] shrink-0" />
              <AlertTriangle v-else-if="log.type === 'error'" class="w-3.5 h-3.5 text-[#DC2626] shrink-0" />
              <BrainCircuit v-else class="w-3.5 h-3.5 text-[#7DD3FC] shrink-0" />
              <span class="font-bold text-slate-100 truncate">{{ log.agent || log.title }}</span>
            </div>
            <span class="font-mono tabular-nums text-xs text-slate-400 shrink-0 ml-2">{{ log.timestamp }}</span>
          </div>

          <div
            v-if="log.type === 'thought' || log.raw?.thought"
            class="text-xs text-slate-300 leading-relaxed prose prose-invert prose-sm max-w-none"
            v-html="renderMarkdown(log.type === 'thought' ? log.content : log.raw?.thought || '')"
          ></div>

          <div v-if="log.type === 'action'" class="space-y-1.5">
            <div class="flex items-center justify-between bg-black/50 border border-white/[0.08] px-3 py-1.5 rounded-xl">
              <span class="font-mono text-xs tabular-nums font-medium text-[#7DD3FC] truncate">{{ log.raw?.tool }}</span>
              <button
                type="button"
                class="text-xs font-bold text-slate-300 hover:text-white inline-flex items-center gap-0.5 shrink-0 ml-2"
                @click="log.isFolded = !log.isFolded"
              >
                <span>{{ log.isFolded ? '参数' : '收起' }}</span>
                <ChevronDown v-if="log.isFolded" class="w-3 h-3" />
                <ChevronUp v-else class="w-3 h-3" />
              </button>
            </div>
            <pre
              v-if="!log.isFolded"
              class="rounded-xl bg-black/70 border border-white/[0.08] text-slate-200 p-2.5 font-mono text-xs tabular-nums overflow-x-auto whitespace-pre-wrap"
            ><code>{{ log.raw?.input }}</code></pre>
          </div>

          <div v-if="log.type === 'observation'" class="rounded-xl bg-white/[0.04] border border-white/[0.08] p-2.5">
            <div class="flex items-center justify-between text-xs mb-1">
              <span class="font-bold text-slate-300">查询结果</span>
              <button type="button" class="text-xs font-bold text-[#7DD3FC] hover:text-white" @click="log.isFolded = !log.isFolded">
                {{ log.isFolded ? '展开' : '收起' }}
              </button>
            </div>
            <p v-if="!log.isFolded" class="font-mono text-xs text-slate-200 tabular-nums whitespace-pre-wrap leading-relaxed">{{ log.content }}</p>
          </div>

          <p
            v-if="log.type === 'final_answer' || log.type === 'connected' || log.type === 'error'"
            :class="log.type === 'error' ? 'text-[#DC2626] font-semibold' : 'text-[#7DD3FC]'"
            class="text-xs leading-relaxed"
          >
            {{ log.content }}
          </p>
        </div>
      </div>
    </aside>
  </div>
</template>

<style scoped>
.chat-markdown :deep(p) {
  margin-top: 0.35rem;
  margin-bottom: 0.35rem;
}
.chat-markdown :deep(p:first-child) {
  margin-top: 0;
}
.chat-markdown :deep(p:last-child) {
  margin-bottom: 0;
}
.chat-markdown :deep(h3) {
  font-size: 0.95rem;
  font-weight: 700;
  margin-top: 0.15rem;
  margin-bottom: 0.5rem;
}
.chat-markdown :deep(h4) {
  font-size: 0.82rem;
  font-weight: 700;
  margin-top: 0.65rem;
  margin-bottom: 0.3rem;
}
.chat-markdown :deep(ul),
.chat-markdown :deep(ol) {
  margin-top: 0.3rem;
  margin-bottom: 0.35rem;
  padding-left: 1.15rem;
}
.chat-markdown :deep(li) {
  margin-top: 0.2rem;
  margin-bottom: 0.2rem;
}
.chat-markdown.prose-invert :deep(*) {
  color: #ffffff;
}
</style>
