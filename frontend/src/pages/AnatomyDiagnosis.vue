<script setup lang="ts">
/**
 * AnatomyDiagnosis.vue — 独立全屏沉浸式 3D 解剖与病理诊断专页 (/anatomy)
 * =========================================================================
 * - 100vw × 100dvh VisionOS 深空黑曜石无影手术剧场，支持滚轮无级光学变焦与 360° 轨道检视；
 * - 搭载 CC0 写实金华两头乌真皮 + Z-Anatomy (Z-PIG) 博物馆级扫描生猪全身骨骼 + 9 大饱满咬合脏器血管机芯；
 * - 支持「活体全真 / X光水晶透视 / 钟表同轴平行层析」三模丝滑切换、7 大解剖系统独立剥离显隐、单颗器官镜头聚焦与 AI 处方联动。
 */
import { computed, onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import {
  Activity,
  Bot,
  Eye,
  EyeOff,
  HeartPulse,
  Layers,
  Maximize2,
  Minimize2,
  RotateCcw,
  ScanEye,
  ShieldAlert,
  Sliders,
  Sparkles,
  Stethoscope,
} from 'lucide-vue-next';
import AnatomyPig3D, {
  type AnatomySystemId,
  type DiagnosisViewMode,
  type PigPartId,
} from '../components/AnatomyPig3D.vue';
import { apiService } from '../api';
import { cn } from '../utils';

const router = useRouter();

const stageRef = ref<InstanceType<typeof AnatomyPig3D> | null>(null);
const hudCollapsed = ref(false);

// 核心 3D 检视状态（默认以极具视觉冲击力的 X光水晶透视 / 钟表层析展现完整真骨骼与饱满内脏！）
const viewMode = ref<DiagnosisViewMode>('xray');
const explodeSlider = ref<number>(32);
const selectedPart = ref<PigPartId>('thorax');
const focusedOrganKey = ref<string | null>(null);

const SYSTEM_TOGGLES: Array<{ id: AnatomySystemId; label: string; dot: string }> = [
  { id: 'skin', label: '乌金表皮', dot: 'bg-slate-200' },
  { id: 'skeletal', label: '博物馆真骨骼', dot: 'bg-[#EFE6D5]' },
  { id: 'cardiovascular', label: '心脏动静脉', dot: 'bg-[#EF4444]' },
  { id: 'respiratory', label: '气管与双肺', dot: 'bg-[#F472B6]' },
  { id: 'digestive', label: '肝胃螺旋肠', dot: 'bg-[#FB923C]' },
  { id: 'neural', label: '脑与脊髓神经', dot: 'bg-[#F9A8D4]' },
  { id: 'renal', label: '双肾泌尿系', dot: 'bg-[#BE123C]' },
];

const visibleSystems = ref<AnatomySystemId[]>([
  'skin',
  'skeletal',
  'cardiovascular',
  'respiratory',
  'digestive',
  'neural',
  'renal',
]);

interface OrganCatalogItem {
  key: string;
  partId: PigPartId;
  system: Exclude<AnatomySystemId, 'skin'>;
  name: string;
  latin: string;
  telemetryLabel: string;
  normalReading: string;
  pathologyNote: string;
}

const ORGAN_CATALOG: OrganCatalogItem[] = [
  {
    key: 'organ_heart',
    partId: 'thorax',
    system: 'cardiovascular',
    name: '搏动心脏与全身主动脉树',
    latin: 'Cor & Systema Arteriosum',
    telemetryLabel: '实时心率 / 心输出节律',
    normalReading: '74 BPM · 窦性节律稳定',
    pathologyNote: '监测心肌热应激代偿性心动过速、心包积液及全身动脉灌注异常。',
  },
  {
    key: 'organ_lungs',
    partId: 'thorax',
    system: 'respiratory',
    name: '左右六叶呼吸双肺',
    latin: 'Pulmo Sinister & Dexter',
    telemetryLabel: '胸廓呼吸频率 / 咳嗽声纹',
    normalReading: '22 次/分 · 肺泡音清澈',
    pathologyNote: '重点筛查猪传染性胸膜肺炎、支原体气喘病及高氨气环境诱发的肺尖叶实变。',
  },
  {
    key: 'organ_trachea',
    partId: 'thorax',
    system: 'respiratory',
    name: '喉软骨、环状气管与支气管',
    latin: 'Larynx, Trachea & Bronchi',
    telemetryLabel: '上呼吸道气流阻抗',
    normalReading: '通畅 · 黏膜湿润度正常',
    pathologyNote: '耦合舍内 NH3 / 粉尘传感器捕捉早期气管纤毛受损与干咳频发。',
  },
  {
    key: 'organ_liver',
    partId: 'abdomen',
    system: 'digestive',
    name: '四叶穹窿肝脏与胆囊',
    latin: 'Hepar & Vesica Biliaris',
    telemetryLabel: '能量代谢与霉菌毒素负荷',
    normalReading: '代谢指数 96.2 · 胆汁排泄正常',
    pathologyNote: '关联饲粮批次监控黄曲霉毒素蓄积性肝肿大与脂质代谢障碍。',
  },
  {
    key: 'organ_stomach',
    partId: 'abdomen',
    system: 'digestive',
    name: 'J型大胃囊与伴行脾脏',
    latin: 'Ventriculus (Gaster) & Lien',
    telemetryLabel: '单次采食排空速率 / 脾免疫态',
    normalReading: '2.48 kg/日 · 胃排空正常',
    pathologyNote: '预警急性胃溃疡、断奶应激性厌食以及病毒感染引发的脾脏边缘梗死肿大。',
  },
  {
    key: 'organ_intestines',
    partId: 'abdomen',
    system: 'digestive',
    name: '圆锥螺旋结肠与盘绕空回肠',
    latin: 'Colon Spirale, Jejunum & Ileum',
    telemetryLabel: '肠道蠕动活性 / 料肉转化比',
    normalReading: 'FCR 1.52:1 · 粪便成形正常',
    pathologyNote: '生猪标志性圆锥螺旋结肠，精准定位增生性回肠炎、流行性腹泻 (PEDV) 与结肠胀气。',
  },
  {
    key: 'organ_brain',
    partId: 'head',
    system: 'neural',
    name: '沟回大脑与中枢脊髓神经束',
    latin: 'Encephalon & Medulla Spinalis',
    telemetryLabel: '耳根红外核心体温 / 神经反射',
    normalReading: '38.6 °C · 姿态平衡正常',
    pathologyNote: '第一时间锁定稽留高热、伪狂犬/链球菌脑膜炎引发的共济失调与神经震颤。',
  },
  {
    key: 'organ_kidneys',
    partId: 'caudal',
    system: 'renal',
    name: '蚕豆双肾、输尿管与膀胱',
    latin: 'Renes, Ureteres & Vesica Urinaria',
    telemetryLabel: '日饮水频次 / 泌尿电解质平衡',
    normalReading: '7.8 L/日 · 肾小球滤过正常',
    pathologyNote: '监控断水热应激脱水、猪瘟特征性“麻雀卵肾”皮质出血点及母猪泌尿道感染。',
  },
  {
    key: 'skel_skull',
    partId: 'head',
    system: 'skeletal',
    name: '博物馆扫描生猪颅骨与下颌齿列',
    latin: 'Cranium & Mandibula (Z-PIG)',
    telemetryLabel: '鼻甲骨对称度 / 咀嚼咬合频次',
    normalReading: '咬合有力 · 鼻梁无歪斜',
    pathologyNote: '筛查传染性萎缩性鼻炎导致的鼻甲骨萎缩歪鼻及仔猪剪牙感染。',
  },
  {
    key: 'skel_axial',
    partId: 'dorsal',
    system: 'skeletal',
    name: '全段颈胸腰尾椎与15对真肋笼',
    latin: 'Columna Vertebralis & Costae (Z-PIG)',
    telemetryLabel: '3D 点云体长背弓曲率',
    normalReading: '背线平直 · 肋骨钙磷充盈',
    pathologyNote: '评估育肥期骨架伸展速率、弓背疼痛体征（常提示腹膜炎或胸膜痛）及钙磷营养。',
  },
  {
    key: 'skel_limbs',
    partId: 'limbs',
    system: 'skeletal',
    name: '肩胛骨盆与四肢分趾偶蹄骨',
    latin: 'Scapula, Pelvis & Ossa Membrorum',
    telemetryLabel: 'Pose AI 步态对称度评分',
    normalReading: '96.4 分 · 四肢承重均衡',
    pathologyNote: '精准定位副猪嗜血杆菌/链球菌关节肿大、蹄裂腐蹄病及产房地面打滑损伤。',
  },
];

interface ClinicalCaseItem {
  pigId: string;
  pen: string;
  title: string;
  severity: 'healthy' | 'high' | 'critical';
  badge: string;
  part: PigPartId;
  alertOrgans: string[];
  focusOrgan: string | null;
  abnormalReading: string;
  aiSummary: string;
  recommendedMode: DiagnosisViewMode;
  recommendedExplode: number;
}

const clinicalCases: ClinicalCaseItem[] = [
  {
    pigId: 'PIG-023',
    pen: '二号育肥舍 · B04栏',
    title: '疑似传染性胸膜肺炎',
    severity: 'critical',
    badge: '呼吸 41次/分 ↑',
    part: 'thorax',
    alertOrgans: ['organ_lungs', 'organ_trachea', 'organ_heart'],
    focusOrgan: 'organ_lungs',
    abnormalReading: '呼吸 41 次/分 · 心率 108 BPM · 腹式呼吸伴高频阵咳',
    aiSummary:
      '声学阵列检出连续湿性咳嗽，耦合舍内凌晨 NH3 峰值 14.2ppm，双肺膈叶与心叶呈典型高热充血应激征象，建议立即增大新风换气并隔离听诊。',
    recommendedMode: 'xray',
    recommendedExplode: 28,
  },
  {
    pigId: 'PIG-089',
    pen: '三号保育舍 · A02栏',
    title: '急性增生性回肠炎预警',
    severity: 'high',
    badge: '采食 -24% ↓',
    part: 'abdomen',
    alertOrgans: ['organ_intestines', 'organ_stomach'],
    focusOrgan: 'organ_intestines',
    abnormalReading: '日采食降至 1.42 kg (-24%) · 螺旋结肠蠕动紊乱',
    aiSummary:
      '饲喂站记录连续 36 小时采食时长骤减而饮水频次反常升高，病灶锁定于回肠末端与圆锥螺旋结肠黏膜增厚区，建议排查胞内劳森菌感染。',
    recommendedMode: 'xray',
    recommendedExplode: 32,
  },
  {
    pigId: 'PIG-001',
    pen: '一号核心舍 · A01栏',
    title: '持续稽留高热与脑膜充血',
    severity: 'critical',
    badge: '耳温 40.8°C ↑',
    part: 'head',
    alertOrgans: ['organ_brain', 'organ_heart'],
    focusOrgan: 'organ_brain',
    abnormalReading: '耳根红外 40.8 °C · 嗜睡扎堆 · 颈动脉搏动亢进',
    aiSummary:
      '超高频耳标连续 6 次采样超过 40.5°C 阈值，下丘脑体温调节中枢处于高热锁定态，需立即采样开展抗原快检并启动紧急退热补液方案。',
    recommendedMode: 'xray',
    recommendedExplode: 26,
  },
  {
    pigId: 'PIG-221',
    pen: '四号育肥舍 · D03栏',
    title: '左后肢关节炎步态跛行',
    severity: 'high',
    badge: '步态 58分 ↓',
    part: 'limbs',
    alertOrgans: ['skel_limbs'],
    focusOrgan: 'skel_limbs',
    abnormalReading: '步态对称度 58.0 分 · 后肢支撑相缩短 37%',
    aiSummary:
      '骨骼关键点视觉模型捕获跗关节与膝关节承重闪避，卧地起身耗时延长 2.4 倍，疑似链球菌或副猪嗜血杆菌性滑膜炎。',
    recommendedMode: 'horology',
    recommendedExplode: 78,
  },
  {
    pigId: 'PIG-105',
    pen: '一号母猪舍 · C06栏',
    title: '热应激脱水与肾代谢负荷',
    severity: 'high',
    badge: '饮水异常',
    part: 'caudal',
    alertOrgans: ['organ_kidneys'],
    focusOrgan: 'organ_kidneys',
    abnormalReading: '有效饮水不足 3.9 L/日 · 尿液浓缩风险偏高',
    aiSummary:
      '水嘴流量计检出低压堵塞倾向，双肾浓缩负荷升高并伴随轻度烦躁咬栏行为，建议立即巡检该栏恒压饮水碗并补充多维电解质。',
    recommendedMode: 'horology',
    recommendedExplode: 86,
  },
  {
    pigId: 'PIG-008',
    pen: '金华保种核心舍 · S01栏',
    title: '国宝两头乌健康基准标本',
    severity: 'healthy',
    badge: '全项健康 99分',
    part: 'dorsal',
    alertOrgans: [],
    focusOrgan: null,
    abnormalReading: '体温 38.6°C · 呼吸 22次/分 · 背膘 24.8mm 极佳',
    aiSummary:
      '正宗金华两头乌（乌头乌尾雪白中躯）标准生理数字孪生基线，心肺、肝胆胃肠、骨骼与神经各项遥测指标均处于黄金健康区间。',
    recommendedMode: 'living',
    recommendedExplode: 0,
  },
];

const activeCaseId = ref<string>('PIG-023');
const liveAlertCount = ref<number>(5);

const activeCase = computed(() => {
  return clinicalCases.find((c) => c.pigId === activeCaseId.value) || clinicalCases[0];
});

const activeAlertParts = computed<PigPartId[]>(() => {
  if (activeCase.value.severity === 'healthy') return [];
  return [activeCase.value.part];
});

const activeOrganDetail = computed<OrganCatalogItem>(() => {
  if (focusedOrganKey.value) {
    const match = ORGAN_CATALOG.find((o) => o.key === focusedOrganKey.value);
    if (match) return match;
  }
  const byCase = activeCase.value.focusOrgan
    ? ORGAN_CATALOG.find((o) => o.key === activeCase.value.focusOrgan)
    : null;
  return (
    byCase ||
    ORGAN_CATALOG.find((o) => o.partId === selectedPart.value) ||
    ORGAN_CATALOG[0]
  );
});

function selectClinicalCase(item: ClinicalCaseItem) {
  activeCaseId.value = item.pigId;
  selectedPart.value = item.part;
  // 切换病猪时保持全景完整构图，仅当在右侧目录单点具体器官时才推入微距特写
  focusedOrganKey.value = null;
  viewMode.value = item.recommendedMode;
  explodeSlider.value = item.recommendedExplode;
  if (!visibleSystems.value.includes('skin') && item.recommendedMode === 'living') {
    visibleSystems.value.push('skin');
  }
}

function switchViewMode(mode: DiagnosisViewMode) {
  viewMode.value = mode;
  if (mode === 'living') {
    explodeSlider.value = 0;
    focusedOrganKey.value = null;
    if (!visibleSystems.value.includes('skin')) {
      visibleSystems.value = [...visibleSystems.value, 'skin'];
    }
  } else if (mode === 'xray') {
    explodeSlider.value = 30;
  } else {
    explodeSlider.value = 88;
  }
}

function onSliderInput() {
  if (explodeSlider.value <= 2) {
    viewMode.value = 'living';
  } else if (explodeSlider.value <= 52) {
    viewMode.value = 'xray';
  } else {
    viewMode.value = 'horology';
  }
}

function toggleSystemLayer(sysId: AnatomySystemId) {
  const idx = visibleSystems.value.indexOf(sysId);
  if (idx >= 0) {
    if (visibleSystems.value.length <= 1) return;
    visibleSystems.value = visibleSystems.value.filter((s) => s !== sysId);
  } else {
    visibleSystems.value = [...visibleSystems.value, sysId];
  }
}

function isolatePureAnatomy() {
  // 一键剥离外皮，直视整副博物馆真实扫描白玉骨骼 + 跳动内脏血管！
  if (visibleSystems.value.includes('skin')) {
    visibleSystems.value = visibleSystems.value.filter((s) => s !== 'skin');
    if (viewMode.value === 'living') {
      viewMode.value = 'xray';
      explodeSlider.value = 25;
    }
  } else {
    visibleSystems.value = SYSTEM_TOGGLES.map((s) => s.id);
  }
}

function handle3DSelectPart(partId: PigPartId) {
  selectedPart.value = partId;
}

function handle3DSelectOrgan(payload: { key: string; partId: PigPartId }) {
  selectedPart.value = payload.partId;
  focusedOrganKey.value =
    focusedOrganKey.value === payload.key ? null : payload.key;
}

function pickOrganFromList(org: OrganCatalogItem) {
  selectedPart.value = org.partId;
  focusedOrganKey.value = org.key;
  if (viewMode.value === 'living') {
    viewMode.value = 'xray';
    explodeSlider.value = 30;
  }
  if (!visibleSystems.value.includes(org.system)) {
    visibleSystems.value = [...visibleSystems.value, org.system];
  }
}

function resetCameraAndFocus() {
  focusedOrganKey.value = null;
  stageRef.value?.resetView();
}

function dispatchToPigBot() {
  void router.push({
    path: '/pig-bot',
    query: {
      pigId: activeCase.value.pigId,
      organ: activeOrganDetail.value.name,
      issue: activeCase.value.title,
    },
  });
}

onMounted(async () => {
  try {
    const res = await apiService.getAlerts();
    if (Array.isArray(res?.data) && res.data.length > 0) {
      liveAlertCount.value = res.data.length;
    }
  } catch {
    // fallback to built-in clinical queue count
  }
});
</script>

<template>
  <div class="fixed inset-0 z-30 bg-[#060A12] text-white overflow-hidden select-none">
    <!-- 深空医疗手术级环境体积散景光场 + 精密十字微米坐标网 -->
    <div aria-hidden="true" class="pointer-events-none absolute inset-0 overflow-hidden">
      <div
        class="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[78vw] h-[78vh] rounded-full blur-[130px] transition-colors duration-1000"
        :class="
          activeCase.severity === 'critical'
            ? 'bg-rose-600/18'
            : activeCase.severity === 'high'
              ? 'bg-amber-500/14'
              : 'bg-emerald-500/15'
        "
      ></div>
      <div class="absolute -top-24 right-1/4 w-[42vw] h-[42vw] rounded-full bg-sky-500/10 blur-[120px]"></div>
      <div
        class="absolute inset-0 opacity-[0.07]"
        style="
          background-image:
            linear-gradient(to right, rgba(148, 163, 184, 0.35) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(148, 163, 184, 0.35) 1px, transparent 1px);
          background-size: 56px 56px;
        "
      ></div>
      <!-- 底层建筑感超巨型暗夜描边水印 -->
      <div class="absolute inset-x-0 top-1/2 -translate-y-1/2 flex flex-col items-center justify-center opacity-25">
        <span
          class="font-extrabold tracking-[-0.05em] text-[13vw] leading-[0.86] text-transparent whitespace-nowrap"
          style="-webkit-text-stroke: 1px rgba(148, 163, 184, 0.16)"
        >
          JINHUA ANATOMY
        </span>
      </div>
    </div>

    <!-- 中央 100vw × 100dvh 巨幕 3D 解剖与病理透视主舞台 -->
    <div class="absolute inset-0 z-10 pt-14 pb-24">
      <AnatomyPig3D
        ref="stageRef"
        :view-mode="viewMode"
        :explode-progress="explodeSlider / 100"
        :visible-systems="visibleSystems"
        :selected-part="selectedPart"
        :focused-organ-key="focusedOrganKey"
        :alert-parts="activeAlertParts"
        :alert-organ-keys="activeCase.alertOrgans"
        dark-theater
        enable-zoom
        @select-part="handle3DSelectPart"
        @select-organ="handle3DSelectOrgan"
      />
    </div>

    <!-- 顶栏副标题条：全屏模式切换与操作指引浮标 -->
    <div class="pointer-events-none absolute top-[74px] inset-x-4 sm:inset-x-7 z-20 flex items-center justify-between">
      <div class="pointer-events-auto inline-flex items-center gap-2.5 px-3.5 py-1.5 rounded-full bg-slate-900/75 backdrop-blur-xl border border-white/12 text-xs">
        <Stethoscope class="w-3.5 h-3.5 text-emerald-400" />
        <span class="font-bold tracking-tight text-white">全息解剖与器官级病理诊断舱</span>
        <span class="hidden md:inline text-slate-400 font-mono text-[10px]">
          Z-PIG 159-BONE ATLAS · 滚轮无级缩放 · 左键 360° 检视
        </span>
      </div>

      <div class="pointer-events-auto flex items-center gap-2">
        <button
          type="button"
          class="px-3 py-1.5 rounded-full bg-slate-900/75 hover:bg-slate-800 backdrop-blur-xl border border-white/12 text-[11px] font-semibold text-slate-200 inline-flex items-center gap-1.5 transition-colors"
          @click="isolatePureAnatomy"
        >
          <EyeOff v-if="visibleSystems.includes('skin')" class="w-3.5 h-3.5 text-sky-400" />
          <Eye v-else class="w-3.5 h-3.5 text-emerald-400" />
          <span>{{ visibleSystems.includes('skin') ? '一键剥离表皮' : '恢复乌金表皮' }}</span>
        </button>

        <button
          type="button"
          class="px-3 py-1.5 rounded-full bg-slate-900/75 hover:bg-slate-800 backdrop-blur-xl border border-white/12 text-[11px] font-semibold text-slate-200 inline-flex items-center gap-1.5 transition-colors"
          title="复位 3D 视角与缩放"
          @click="resetCameraAndFocus"
        >
          <RotateCcw class="w-3.5 h-3.5" />
          <span class="hidden sm:inline">复位视角</span>
        </button>

        <button
          type="button"
          class="px-3 py-1.5 rounded-full bg-slate-900/75 hover:bg-slate-800 backdrop-blur-xl border border-white/12 text-[11px] font-semibold text-slate-200 inline-flex items-center gap-1.5 transition-colors"
          @click="hudCollapsed = !hudCollapsed"
        >
          <Maximize2 v-if="!hudCollapsed" class="w-3.5 h-3.5" />
          <Minimize2 v-else class="w-3.5 h-3.5" />
          <span class="hidden sm:inline">{{ hudCollapsed ? '展开诊断舱' : '纯享巨幕' }}</span>
        </button>
      </div>
    </div>

    <!-- 左翼悬浮暗黑液态玻璃舱：临床待诊病猪档案队列 -->
    <Transition
      enter-active-class="transition duration-300 ease-apple-spring"
      enter-from-class="opacity-0 -translate-x-6"
      enter-to-class="opacity-100 translate-x-0"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0 -translate-x-6"
    >
      <aside
        v-if="!hudCollapsed"
        class="hidden xl:flex flex-col justify-between absolute left-6 top-[120px] bottom-[118px] w-[300px] z-20 apple-glass-dark !rounded-[28px] p-4 border border-white/12 overflow-hidden"
      >
        <div class="flex items-center justify-between pb-3 border-b border-white/10 shrink-0">
          <div>
            <span class="text-[10px] font-mono uppercase tracking-widest text-emerald-400 block">
              CLINICAL TRIAGE QUEUE
            </span>
            <h2 class="text-sm font-bold text-white mt-0.5">待诊生猪与标准标本</h2>
          </div>
          <span class="px-2.5 py-0.5 rounded-full bg-rose-500/20 text-rose-300 border border-rose-500/30 text-[10px] font-bold tabular-nums">
            {{ liveAlertCount }} 项活跃告警
          </span>
        </div>

        <div class="flex-1 overflow-y-auto space-y-2 py-3 pr-1 custom-dark-scroll">
          <button
            v-for="item in clinicalCases"
            :key="item.pigId"
            type="button"
            :class="
              cn(
                'w-full text-left p-3 rounded-2xl border transition-all duration-200',
                activeCaseId === item.pigId
                  ? item.severity === 'healthy'
                    ? 'bg-emerald-500/20 border-emerald-400/50 shadow-lg shadow-emerald-950/50'
                    : 'bg-rose-500/22 border-rose-400/55 shadow-lg shadow-rose-950/50'
                  : 'bg-white/[0.04] hover:bg-white/[0.08] border-white/[0.07]',
              )
            "
            @click="selectClinicalCase(item)"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="font-mono text-xs font-bold text-white">{{ item.pigId }}</span>
              <span
                class="text-[10px] font-bold px-2 py-0.5 rounded-full tabular-nums"
                :class="
                  item.severity === 'critical'
                    ? 'bg-rose-500 text-white'
                    : item.severity === 'high'
                      ? 'bg-amber-500/25 text-amber-200 border border-amber-400/30'
                      : 'bg-emerald-500/25 text-emerald-200 border border-emerald-400/30'
                "
              >
                {{ item.badge }}
              </span>
            </div>
            <p class="text-xs font-semibold text-slate-100 mt-1">{{ item.title }}</p>
            <p class="text-[10px] text-slate-400 mt-0.5">{{ item.pen }}</p>
          </button>
        </div>

        <div class="pt-3 border-t border-white/10 text-[11px] text-slate-400 flex items-center justify-between shrink-0">
          <span>切换个体将自动对焦病变脏器</span>
          <button
            type="button"
            class="text-sky-400 hover:underline font-semibold"
            @click="router.push('/alerts')"
          >
            告警台 ↗
          </button>
        </div>
      </aside>
    </Transition>

    <!-- 右翼悬浮暗黑液态玻璃舱：器官级精密遥测、解剖目录直选与 AI 兽医会诊 -->
    <Transition
      enter-active-class="transition duration-300 ease-apple-spring"
      enter-from-class="opacity-0 translate-x-6"
      enter-to-class="opacity-100 translate-x-0"
      leave-active-class="transition duration-200 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0 translate-x-6"
    >
      <aside
        v-if="!hudCollapsed"
        class="hidden lg:flex flex-col justify-between absolute right-6 top-[120px] bottom-[118px] w-[340px] z-20 apple-glass-dark !rounded-[28px] p-4 border border-white/12 overflow-hidden"
      >
        <!-- 当前锁定器官临床卡片 -->
        <div class="space-y-3 shrink-0">
          <div class="flex items-center justify-between">
            <span class="text-[10px] font-mono uppercase tracking-widest text-sky-400">
              ORGAN-LEVEL PATHOLOGY
            </span>
            <span
              class="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold"
              :class="
                activeCase.alertOrgans.includes(activeOrganDetail.key)
                  ? 'bg-rose-500/25 text-rose-200 border border-rose-400/40'
                  : 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/30'
              "
            >
              <span
                class="w-1.5 h-1.5 rounded-full"
                :class="
                  activeCase.alertOrgans.includes(activeOrganDetail.key)
                    ? 'bg-rose-400 animate-ping'
                    : 'bg-emerald-400'
                "
              ></span>
              {{ activeCase.alertOrgans.includes(activeOrganDetail.key) ? '病灶红光锁定' : '器官体征正常' }}
            </span>
          </div>

          <div>
            <h3 class="text-base font-bold text-white leading-snug">
              {{ activeOrganDetail.name }}
            </h3>
            <p class="text-[11px] font-mono text-slate-400 italic">
              {{ activeOrganDetail.latin }}
            </p>
          </div>

          <div class="p-3 rounded-2xl bg-white/[0.05] border border-white/10 space-y-1.5">
            <div class="flex items-center justify-between text-[11px] text-slate-400">
              <span>{{ activeOrganDetail.telemetryLabel }}</span>
              <Activity class="w-3.5 h-3.5 text-emerald-400" />
            </div>
            <p
              class="text-xs font-mono font-bold"
              :class="
                activeCase.alertOrgans.includes(activeOrganDetail.key)
                  ? 'text-rose-300'
                  : 'text-emerald-300'
              "
            >
              {{
                activeCase.alertOrgans.includes(activeOrganDetail.key)
                  ? activeCase.abnormalReading
                  : activeOrganDetail.normalReading
              }}
            </p>
          </div>

          <div class="p-3 rounded-2xl bg-slate-950/55 border border-white/[0.07] space-y-1">
            <span class="text-[10px] font-bold text-amber-300 flex items-center gap-1">
              <Sparkles class="w-3 h-3" />
              AI 兽医临床研判 ({{ activeCase.pigId }})
            </span>
            <p class="text-[11px] text-slate-300 leading-relaxed">
              {{ activeCase.aiSummary }}
            </p>
          </div>
        </div>

        <!-- 11 大立体骨骼与内部脏器一键聚焦目录 -->
        <div class="flex-1 min-h-0 flex flex-col my-3 border-t border-white/10 pt-2.5">
          <div class="flex items-center justify-between mb-1.5 shrink-0">
            <span class="text-[10px] font-mono uppercase tracking-wider text-slate-400">
              11 大解剖结构直选聚焦
            </span>
            <button
              v-if="focusedOrganKey"
              type="button"
              class="text-[10px] text-sky-400 hover:underline"
              @click="focusedOrganKey = null"
            >
              解除单器官特写
            </button>
          </div>
          <div class="flex-1 overflow-y-auto grid grid-cols-1 gap-1 pr-1 custom-dark-scroll">
            <button
              v-for="org in ORGAN_CATALOG"
              :key="org.key"
              type="button"
              :class="
                cn(
                  'px-2.5 py-1.5 rounded-xl text-left text-[11px] flex items-center justify-between transition-colors',
                  focusedOrganKey === org.key
                    ? 'bg-emerald-500/25 text-white border border-emerald-400/45 font-bold'
                    : activeCase.alertOrgans.includes(org.key)
                      ? 'bg-rose-500/15 text-rose-200 border border-rose-500/30 hover:bg-rose-500/25'
                      : 'bg-white/[0.03] text-slate-300 hover:bg-white/[0.08]',
                )
              "
              @click="pickOrganFromList(org)"
            >
              <span class="truncate">{{ org.name }}</span>
              <span
                class="w-1.5 h-1.5 rounded-full shrink-0 ml-2"
                :class="
                  activeCase.alertOrgans.includes(org.key)
                    ? 'bg-rose-400 animate-ping'
                    : focusedOrganKey === org.key
                      ? 'bg-emerald-400'
                      : 'bg-slate-600'
                "
              ></span>
            </button>
          </div>
        </div>

        <!-- 底部双联协同处置按钮 -->
        <div class="grid grid-cols-2 gap-2 pt-2 border-t border-white/10 shrink-0">
          <button
            type="button"
            class="py-2.5 px-3 rounded-2xl bg-gradient-to-r from-emerald-500 to-teal-500 hover:brightness-110 text-white text-xs font-bold inline-flex items-center justify-center gap-1.5 shadow-lg shadow-emerald-950/60 transition-all"
            @click="dispatchToPigBot"
          >
            <Bot class="w-3.5 h-3.5" />
            <span>PigBOT 处方推演</span>
          </button>
          <button
            type="button"
            class="py-2.5 px-3 rounded-2xl bg-white/10 hover:bg-white/15 border border-white/15 text-white text-xs font-semibold inline-flex items-center justify-center gap-1.5 transition-all"
            @click="router.push('/remote-control')"
          >
            <Sliders class="w-3.5 h-3.5" />
            <span>联动环控干预</span>
          </button>
        </div>
      </aside>
    </Transition>

    <!-- 底部中央悬浮 VisionOS 灵动控制台：三态模式 + 连续层析滑块 + 7大解剖系统图层剥离芯片 -->
    <div class="pointer-events-none absolute bottom-4 inset-x-4 z-20 flex justify-center">
      <div class="pointer-events-auto w-full max-w-[940px] apple-glass-dark !rounded-[28px] px-4 py-3 border border-white/15 shadow-2xl space-y-2.5">
        <div class="flex flex-col sm:flex-row items-center justify-between gap-3">
          <!-- 三大检视模式胶囊分段器 -->
          <div class="inline-flex items-center gap-1 bg-black/40 p-1 rounded-full border border-white/10 shrink-0">
            <button
              type="button"
              :class="
                cn(
                  'px-3.5 py-1.5 rounded-full text-xs font-bold transition-all inline-flex items-center gap-1.5',
                  viewMode === 'living'
                    ? 'bg-white text-slate-950 shadow-sm'
                    : 'text-slate-300 hover:text-white',
                )
              "
              @click="switchViewMode('living')"
            >
              <span>活体全真</span>
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3.5 py-1.5 rounded-full text-xs font-bold transition-all inline-flex items-center gap-1.5',
                  viewMode === 'xray'
                    ? 'bg-sky-400 text-slate-950 shadow-sm'
                    : 'text-slate-300 hover:text-white',
                )
              "
              @click="switchViewMode('xray')"
            >
              <ScanEye class="w-3.5 h-3.5" />
              <span>X光水晶透视</span>
            </button>
            <button
              type="button"
              :class="
                cn(
                  'px-3.5 py-1.5 rounded-full text-xs font-bold transition-all inline-flex items-center gap-1.5',
                  viewMode === 'horology'
                    ? 'bg-emerald-400 text-slate-950 shadow-sm'
                    : 'text-slate-300 hover:text-white',
                )
              "
              @click="switchViewMode('horology')"
            >
              <Layers class="w-3.5 h-3.5" />
              <span>钟表同轴层析</span>
            </button>
          </div>

          <!-- 连续同轴层析滑块 -->
          <div class="flex items-center gap-3 w-full sm:flex-1 max-w-md">
            <span class="text-[11px] font-semibold text-slate-300 shrink-0">层析深度</span>
            <input
              v-model.number="explodeSlider"
              type="range"
              min="0"
              max="100"
              aria-label="调节同轴层析深度"
              class="flex-1 accent-emerald-400 h-1.5 bg-white/15 rounded-full cursor-pointer"
              @input="onSliderInput"
            />
            <span class="font-mono text-xs font-bold text-emerald-300 w-10 text-right tabular-nums">
              {{ explodeSlider }}%
            </span>
          </div>
        </div>

        <!-- 7 大解剖系统独立剥离显隐芯片条 -->
        <div class="flex flex-wrap items-center justify-center gap-1.5 pt-1 border-t border-white/[0.08]">
          <span class="text-[10px] font-mono uppercase tracking-wider text-slate-400 mr-1">
            解剖图层开关:
          </span>
          <button
            v-for="sys in SYSTEM_TOGGLES"
            :key="sys.id"
            type="button"
            :class="
              cn(
                'px-2.5 py-1 rounded-full text-[11px] font-semibold inline-flex items-center gap-1.5 border transition-all',
                visibleSystems.includes(sys.id)
                  ? 'bg-white/14 text-white border-white/25 shadow-sm'
                  : 'bg-transparent text-slate-500 border-white/[0.06] hover:text-slate-300',
              )
            "
            @click="toggleSystemLayer(sys.id)"
          >
            <span
              class="w-2 h-2 rounded-full transition-opacity"
              :class="[sys.dot, visibleSystems.includes(sys.id) ? 'opacity-100' : 'opacity-25']"
            ></span>
            <span>{{ sys.label }}</span>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.custom-dark-scroll::-webkit-scrollbar {
  width: 4px;
}
.custom-dark-scroll::-webkit-scrollbar-track {
  background: transparent;
}
.custom-dark-scroll::-webkit-scrollbar-thumb {
  background: rgba(255, 255, 255, 0.16);
  border-radius: 9999px;
}
</style>
