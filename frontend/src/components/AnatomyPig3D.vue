<script lang="ts">
import * as THREE from 'three';

export type PigPartId = 'head' | 'thorax' | 'abdomen' | 'dorsal' | 'limbs' | 'caudal';

export type AnatomySystemId =
  | 'skin'
  | 'skeletal'
  | 'respiratory'
  | 'cardiovascular'
  | 'digestive'
  | 'neural'
  | 'renal';

export type OrganStyle =
  | 'bone'
  | 'brain'
  | 'trachea'
  | 'heart'
  | 'vein'
  | 'lung'
  | 'liver'
  | 'stomach'
  | 'intestine'
  | 'kidney';

export type DiagnosisViewMode = 'living' | 'xray' | 'horology';

export interface PigAnatomyPartMeta {
  id: PigPartId;
  name: string;
  shortName: string;
  enName: string;
  sensor: string;
  metricLabel: string;
  metricValue: string;
  normalRange: string;
  desc: string;
}

export const PIG_ANATOMY_PARTS: PigAnatomyPartMeta[] = [
  {
    id: 'head',
    name: '颅脑与耳根测温区',
    shortName: '颅脑耳标',
    enName: 'CRANIAL & NEURAL CORE',
    sensor: 'RFID 超高频耳标 + 红外热成像测温',
    metricLabel: '实时耳根体温',
    metricValue: '38.6 °C',
    normalRange: '38.0 – 39.5 °C',
    desc: '内嵌真实生猪颅骨、下颌齿列、双半球沟回大脑与颈动脉分支，稽留高热时触发一级红光预警。',
  },
  {
    id: 'thorax',
    name: '心肺血管胸腔机芯',
    shortName: '心肺胸腔',
    enName: 'CARDIOPULMONARY & VASCULAR',
    sensor: '声学咳嗽阵列 + 胸廓呼吸视觉监测',
    metricLabel: '呼吸 / 心率耦合',
    metricValue: '22 次/分 · 74 BPM',
    normalRange: '18 – 30 次/分',
    desc: '由 15 对真实肋骨笼护卫，集成双峰搏动心脏、全身红蓝主干动静脉网、环状气管与左右六叶双肺。',
  },
  {
    id: 'dorsal',
    name: '玉雪背膘与中轴脊柱',
    shortName: '雪白背膘',
    enName: 'DORSAL LOIN & VERTEBRAE',
    sensor: '双目深度相机 3D 点云无接触估重',
    metricLabel: 'Gompertz 背膘厚',
    metricValue: '24.8 mm',
    normalRange: '22.0 – 28.0 mm',
    desc: '金华两头乌标志性“玉雪中躯”，下方贯穿真实扫描全段颈胸腰骶尾椎与中枢脊髓神经束。',
  },
  {
    id: 'abdomen',
    name: '肝胆胃脾与螺旋肠道',
    shortName: '肝胃肠道',
    enName: 'HEPATIC & SPIRAL GI SYSTEM',
    sensor: '精准饲喂站采食频次 + 饮水流量计',
    metricLabel: '日采食 / 料肉转化',
    metricValue: '2.48 kg/日',
    normalRange: '料肉比 1.5:1',
    desc: '严丝合缝咬合四叶穹窿大肝脏、胆囊、J型大胃囊、伴行脾脏及生猪特有的圆锥螺旋结肠与空回肠团。',
  },
  {
    id: 'limbs',
    name: '肩胛骨盆与四肢偶蹄',
    shortName: '肩胛四肢',
    enName: 'SCAPULA, PELVIS & LIMBS',
    sensor: '骨骼关键点步态追踪 (Pose AI)',
    metricLabel: '步态对称度评分',
    metricValue: '96.4 分',
    normalRange: '≥ 85 分正常',
    desc: '完整配准波兰科学院博物馆级扫描肩胛骨、髋骨骨盆、肱骨、桡尺骨、股骨、胫腓骨与分趾偶蹄骨。',
  },
  {
    id: 'caudal',
    name: '乌金丰臀与双肾泌尿系',
    shortName: '乌金尾臀',
    enName: 'CAUDAL HAM & RENAL AXIS',
    sensor: '行为姿态视觉识别 + 代谢监测',
    metricLabel: '活跃度与泌尿代谢',
    metricValue: '活跃正常',
    normalRange: '无夹尾 / 脱水',
    desc: '外覆金华火腿核心乌金圆臀与卷尾，内藏左右对称腰部蚕豆双肾、双侧输尿管与盆腔膀胱总成。',
  },
];

export interface LoadedShellSpec {
  key: 'shell_left' | 'shell_right';
  geometry: THREE.BufferGeometry;
  centroid: THREE.Vector3;
  layerOffsetZ: number;
}

export interface LoadedOrganSpec {
  key: string;
  partId: PigPartId;
  system: Exclude<AnatomySystemId, 'skin'>;
  label: string;
  latin: string;
  style: OrganStyle;
  layerOffsetZ: number;
  microExplode: THREE.Vector3;
  centroid: THREE.Vector3;
  geometry: THREE.BufferGeometry;
}

export interface CachedPigAsset {
  shells: LoadedShellSpec[];
  organs: LoadedOrganSpec[];
  shellGeometries: THREE.BufferGeometry[];
  partCentroids: Record<PigPartId, THREE.Vector3>;
  skinTexture: THREE.Texture;
  roughnessTexture: THREE.Texture;
}

let sharedAssetPromise: Promise<CachedPigAsset> | null = null;

function loadGLTFStyleTexture(url: string, isSRGB: boolean): Promise<THREE.Texture> {
  return new Promise((resolve, reject) => {
    new THREE.TextureLoader().load(
      url,
      (tex) => {
        tex.flipY = false;
        tex.colorSpace = isSRGB ? THREE.SRGBColorSpace : THREE.NoColorSpace;
        tex.anisotropy = 8;
        tex.wrapS = THREE.ClampToEdgeWrapping;
        tex.wrapT = THREE.ClampToEdgeWrapping;
        tex.needsUpdate = true;
        resolve(tex);
      },
      undefined,
      reject,
    );
  });
}

/**
 * 全局单例加载 v3.0 博物馆级金华两头乌三维解剖资产：
 * - Grab3D CC0 写实真猪拓扑 + 原生 UV 烘焙正宗乌头乌尾雪白身 PBR 双贴图
 * - Z-Anatomy (Z-PIG) 真实扫描生猪全身骨骼 (颅骨下颌齿列 / 全脊椎15对肋笼 / 肩胛骨盆四肢偶蹄)
 * - 9 大严丝合缝咬合立体脏器与全身红蓝主干动静脉、中枢脊髓神经系
 */
export function loadRealJinhuaPigAsset(): Promise<CachedPigAsset> {
  if (sharedAssetPromise) return sharedAssetPromise;

  sharedAssetPromise = (async () => {
    const [metaResp, binResp, skinTexture, roughnessTexture] = await Promise.all([
      fetch('/models/jinhua_pig_meta.json'),
      fetch('/models/jinhua_pig_3d.bin'),
      loadGLTFStyleTexture('/models/jinhua_pig_skin.jpg', true),
      loadGLTFStyleTexture('/models/jinhua_pig_roughness.jpg', false),
    ]);

    const meta = await metaResp.json();
    const arrayBuffer = await binResp.arrayBuffer();

    const readIndex = (info: { indexType?: string; index: { offset: number; count: number } }) => {
      if (info.indexType === 'uint32') {
        return new THREE.BufferAttribute(
          new Uint32Array(arrayBuffer, info.index.offset, info.index.count),
          1,
        );
      }
      return new THREE.BufferAttribute(
        new Uint16Array(arrayBuffer, info.index.offset, info.index.count),
        1,
      );
    };

    const shells: LoadedShellSpec[] = [];
    const shellGeometries: THREE.BufferGeometry[] = [];

    for (const [key, info] of Object.entries<any>(meta.shells)) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute(
        'position',
        new THREE.BufferAttribute(
          new Float32Array(arrayBuffer, info.position.offset, info.position.count),
          3,
        ),
      );
      geo.setAttribute(
        'normal',
        new THREE.BufferAttribute(
          new Float32Array(arrayBuffer, info.normal.offset, info.normal.count),
          3,
        ),
      );
      geo.setAttribute(
        'uv',
        new THREE.BufferAttribute(
          new Float32Array(arrayBuffer, info.uv.offset, info.uv.count),
          2,
        ),
      );
      if (info.color) {
        geo.setAttribute(
          'color',
          new THREE.BufferAttribute(
            new Float32Array(arrayBuffer, info.color.offset, info.color.count),
            3,
          ),
        );
      }
      geo.setIndex(readIndex(info));
      geo.computeBoundingSphere();

      shells.push({
        key: key as 'shell_left' | 'shell_right',
        geometry: geo,
        centroid: new THREE.Vector3(info.centroid[0], info.centroid[1], info.centroid[2]),
        layerOffsetZ: Number(info.layerOffsetZ || 0),
      });
      shellGeometries.push(geo);
    }

    const organs: LoadedOrganSpec[] = [];
    for (const [key, info] of Object.entries<any>(meta.organs)) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute(
        'position',
        new THREE.BufferAttribute(
          new Float32Array(arrayBuffer, info.position.offset, info.position.count),
          3,
        ),
      );
      geo.setAttribute(
        'normal',
        new THREE.BufferAttribute(
          new Float32Array(arrayBuffer, info.normal.offset, info.normal.count),
          3,
        ),
      );
      geo.setIndex(readIndex(info));
      geo.computeBoundingSphere();

      organs.push({
        key,
        partId: info.partId as PigPartId,
        system: info.system as Exclude<AnatomySystemId, 'skin'>,
        label: info.label as string,
        latin: info.latin as string,
        style: info.style as OrganStyle,
        layerOffsetZ: Number(info.layerOffsetZ || 0),
        microExplode: new THREE.Vector3(
          info.microExplode[0],
          info.microExplode[1],
          info.microExplode[2],
        ),
        centroid: new THREE.Vector3(info.centroid[0], info.centroid[1], info.centroid[2]),
        geometry: geo,
      });
    }

    const partCentroids = {} as Record<PigPartId, THREE.Vector3>;
    for (const [pid, c] of Object.entries<number[]>(meta.partCentroids)) {
      partCentroids[pid as PigPartId] = new THREE.Vector3(c[0], c[1], c[2]);
    }

    return {
      shells,
      organs,
      shellGeometries,
      partCentroids,
      skinTexture,
      roughnessTexture,
    };
  })();

  return sharedAssetPromise;
}
</script>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const ALL_SYSTEMS: AnatomySystemId[] = [
  'skin',
  'skeletal',
  'respiratory',
  'cardiovascular',
  'digestive',
  'neural',
  'renal',
];

const props = withDefaults(
  defineProps<{
    exploded?: boolean;
    explodeProgress?: number;
    viewMode?: DiagnosisViewMode;
    visibleSystems?: AnatomySystemId[];
    selectedPart?: PigPartId | null;
    focusedOrganKey?: string | null;
    alertParts?: PigPartId[];
    alertOrganKeys?: string[];
    growthScale?: number;
    compact?: boolean;
    darkTheater?: boolean;
    enableZoom?: boolean;
  }>(),
  {
    exploded: false,
    explodeProgress: undefined,
    viewMode: undefined,
    visibleSystems: () => [
      'skin',
      'skeletal',
      'respiratory',
      'cardiovascular',
      'digestive',
      'neural',
      'renal',
    ],
    selectedPart: null,
    focusedOrganKey: null,
    alertParts: () => [],
    alertOrganKeys: () => [],
    growthScale: 1.0,
    compact: false,
    darkTheater: false,
    enableZoom: false,
  },
);

const emit = defineEmits<{
  (e: 'selectPart', partId: PigPartId): void;
  (e: 'selectOrgan', payload: { key: string; partId: PigPartId; label: string; latin: string }): void;
  (e: 'update:exploded', val: boolean): void;
}>();

const wrapRef = ref<HTMLDivElement | null>(null);
const webglReady = ref(false);
const modelLoaded = ref(false);
const hoveredInfo = ref<{ partId: PigPartId; label: string; latin?: string } | null>(null);
const fallbackImgUrl = '/models/jinhua_pig_cutout.png';

const effectiveExplode = computed(() => {
  if (typeof props.explodeProgress === 'number') {
    return Math.max(0, Math.min(1, props.explodeProgress));
  }
  return props.exploded ? 0.85 : 0;
});

const effectiveMode = computed<DiagnosisViewMode>(() => {
  if (props.viewMode) return props.viewMode;
  const ex = effectiveExplode.value;
  if (ex <= 0.02) return 'living';
  if (ex <= 0.56) return 'xray';
  return 'horology';
});

let cleanupFn: (() => void) | null = null;
let syncStateFn: (() => void) | null = null;
let resetCameraFn: (() => void) | null = null;

defineExpose({
  resetView: () => resetCameraFn?.(),
});

function canUseWebGL(): boolean {
  if (typeof window === 'undefined' || typeof document === 'undefined') return false;
  if (/jsdom/i.test(navigator.userAgent || '')) return false;
  try {
    const c = document.createElement('canvas');
    return Boolean(c.getContext('webgl2') || c.getContext('webgl'));
  } catch {
    return false;
  }
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / Math.max(1e-5, edge1 - edge0)));
  return t * t * (3 - 2 * t);
}

/**
 * 根据外皮局部三维命中点自动推断 6 大生理传感区（使外皮保持 100% 完整流线不断头的同时支持精确分区点选！）
 */
function classifyOuterPointToPart(localPt: THREE.Vector3): PigPartId {
  if (localPt.x > 0.46) return 'head';
  if (localPt.x < -0.76 && localPt.y > -0.22) return 'caudal';
  if (localPt.y < -0.26) return 'limbs';
  if (localPt.y > 0.24) return 'dorsal';
  if (localPt.x > 0.02) return 'thorax';
  return 'abdomen';
}

function createOrganMaterial(style: OrganStyle): {
  mat: THREE.MeshPhysicalMaterial;
  baseColor: THREE.Color;
} {
  const presets: Record<
    OrganStyle,
    {
      hex: string;
      roughness: number;
      metalness: number;
      clearcoat: number;
      clearcoatRoughness: number;
      sheen: number;
      sheenHex: string;
    }
  > = {
    bone: {
      hex: '#EFE6D5',
      roughness: 0.34,
      metalness: 0.06,
      clearcoat: 0.32,
      clearcoatRoughness: 0.24,
      sheen: 0.2,
      sheenHex: '#FFFBEB',
    },
    heart: {
      hex: '#C81E32',
      roughness: 0.18,
      metalness: 0.03,
      clearcoat: 0.95,
      clearcoatRoughness: 0.08,
      sheen: 0.45,
      sheenHex: '#FDA4AF',
    },
    vein: {
      hex: '#2563EB',
      roughness: 0.22,
      metalness: 0.06,
      clearcoat: 0.9,
      clearcoatRoughness: 0.1,
      sheen: 0.35,
      sheenHex: '#93C5FD',
    },
    lung: {
      hex: '#E57F84',
      roughness: 0.3,
      metalness: 0.01,
      clearcoat: 0.68,
      clearcoatRoughness: 0.16,
      sheen: 0.58,
      sheenHex: '#FFE4E6',
    },
    trachea: {
      hex: '#DCE6EC',
      roughness: 0.26,
      metalness: 0.05,
      clearcoat: 0.72,
      clearcoatRoughness: 0.15,
      sheen: 0.25,
      sheenHex: '#FFFFFF',
    },
    liver: {
      hex: '#7F1D26',
      roughness: 0.16,
      metalness: 0.04,
      clearcoat: 0.96,
      clearcoatRoughness: 0.07,
      sheen: 0.35,
      sheenHex: '#F87171',
    },
    stomach: {
      hex: '#DF8B76',
      roughness: 0.26,
      metalness: 0.01,
      clearcoat: 0.8,
      clearcoatRoughness: 0.14,
      sheen: 0.42,
      sheenHex: '#FFEDD5',
    },
    intestine: {
      hex: '#E49B8B',
      roughness: 0.25,
      metalness: 0.01,
      clearcoat: 0.84,
      clearcoatRoughness: 0.13,
      sheen: 0.45,
      sheenHex: '#FFE4E6',
    },
    brain: {
      hex: '#F0B4BC',
      roughness: 0.28,
      metalness: 0.02,
      clearcoat: 0.78,
      clearcoatRoughness: 0.15,
      sheen: 0.5,
      sheenHex: '#FCE7F3',
    },
    kidney: {
      hex: '#9B2C36',
      roughness: 0.2,
      metalness: 0.03,
      clearcoat: 0.9,
      clearcoatRoughness: 0.1,
      sheen: 0.35,
      sheenHex: '#FCA5A5',
    },
  };

  const cfg = presets[style];
  const baseColor = new THREE.Color(cfg.hex);
  const mat = new THREE.MeshPhysicalMaterial({
    color: baseColor.clone(),
    roughness: cfg.roughness,
    metalness: cfg.metalness,
    clearcoat: cfg.clearcoat,
    clearcoatRoughness: cfg.clearcoatRoughness,
    sheen: cfg.sheen,
    sheenRoughness: 0.52,
    sheenColor: new THREE.Color(cfg.sheenHex),
  });
  return { mat, baseColor };
}

watch(
  () => [
    props.exploded,
    props.explodeProgress,
    props.viewMode,
    props.visibleSystems,
    props.selectedPart,
    props.focusedOrganKey,
    props.alertParts,
    props.alertOrganKeys,
    props.growthScale,
    props.darkTheater,
  ],
  () => {
    syncStateFn?.();
  },
  { deep: true },
);

onMounted(async () => {
  const wrap = wrapRef.value;
  if (!wrap || !canUseWebGL()) return;

  let renderer: THREE.WebGLRenderer | null = null;
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: true,
      antialias: true,
      powerPreference: 'high-performance',
    });
  } catch {
    return;
  }

  webglReady.value = true;
  let unmounted = false;

  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const initW = wrap.clientWidth || 720;
  const initH = wrap.clientHeight || 480;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(initW, initH);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = props.darkTheater ? 1.22 : 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  wrap.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(28, initW / Math.max(1, initH), 0.1, 100);

  let currentAspectFit = 1.0;
  const updateCameraAspect = (w: number, h: number) => {
    const aspect = w / Math.max(1, h);
    camera.aspect = aspect;
    currentAspectFit = Math.max(0.58, Math.min(1.06, aspect / 1.32));
    camera.updateProjectionMatrix();
  };
  updateCameraAspect(initW, initH);

  // 医疗手术无影灯 + 博物馆环形柔光环境贴图
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  scene.environmentIntensity = props.darkTheater ? 0.72 : 0.6;

  const hemiLight = new THREE.HemisphereLight(
    0xffffff,
    props.darkTheater ? 0x1e293b : 0xe2e8f0,
    props.darkTheater ? 1.15 : 1.32,
  );
  scene.add(hemiLight);

  const keyLight = new THREE.DirectionalLight(0xffffff, props.darkTheater ? 2.1 : 1.65);
  keyLight.position.set(3.8, 5.6, 4.8);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.bias = -0.0005;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(
    props.darkTheater ? 0x38bdf8 : 0xe0f2fe,
    props.darkTheater ? 1.45 : 1.0,
  );
  rimLight.position.set(-4.0, 2.8, -3.8);
  scene.add(rimLight);

  const fillFrontLight = new THREE.DirectionalLight(0xfff1f2, props.darkTheater ? 0.95 : 0.55);
  fillFrontLight.position.set(0.5, -1.2, 5.2);
  scene.add(fillFrontLight);

  // 底部医疗级全息光学测绘圆盘与精密刻度圈
  const pedestalGroup = new THREE.Group();
  pedestalGroup.position.y = -0.855;
  scene.add(pedestalGroup);

  const shadowMat = new THREE.MeshStandardMaterial({
    color: props.darkTheater ? 0x0f172a : 0xdbe3ec,
    roughness: 0.85,
    transparent: true,
    opacity: props.darkTheater ? 0.55 : 0.32,
  });
  const shadowPlane = new THREE.Mesh(new THREE.CircleGeometry(2.15, 72), shadowMat);
  shadowPlane.rotation.x = -Math.PI * 0.5;
  shadowPlane.receiveShadow = true;
  pedestalGroup.add(shadowPlane);

  const outerScanRing = new THREE.Mesh(
    new THREE.RingGeometry(1.78, 1.805, 108),
    new THREE.MeshBasicMaterial({
      color: 0x10b981,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: props.darkTheater ? 0.48 : 0.3,
    }),
  );
  outerScanRing.rotation.x = -Math.PI * 0.5;
  outerScanRing.position.y = 0.004;
  pedestalGroup.add(outerScanRing);

  const innerScanRing = new THREE.Mesh(
    new THREE.RingGeometry(1.22, 1.232, 96),
    new THREE.MeshBasicMaterial({
      color: 0x38bdf8,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: props.darkTheater ? 0.28 : 0.16,
    }),
  );
  innerScanRing.rotation.x = -Math.PI * 0.5;
  innerScanRing.position.y = 0.005;
  pedestalGroup.add(innerScanRing);

  const pigRoot = new THREE.Group();
  scene.add(pigRoot);

  // 瑞士制表级同轴平行导轨层（4根四角等距水平激光滑轨 + 器官微距定位销）
  const horologyRailsGroup = new THREE.Group();
  horologyRailsGroup.visible = false;
  pigRoot.add(horologyRailsGroup);

  const extraDisposables: Array<{ dispose: () => void }> = [shadowMat];

  // 四条平行贯穿 Z 轴的同轴层析滑轨线 (连接表皮壳 <-> 真骨骼层 <-> 脏器机芯层 <-> 底座层)
  const railAnchorXY = [
    [0.88, 0.26],
    [0.26, 0.38],
    [-0.45, 0.36],
    [-0.45, -0.22],
  ];
  const railPts: number[] = [];
  for (const [rx, ry] of railAnchorXY) {
    railPts.push(rx, ry, -0.88, rx, ry, 1.05);
  }
  const railGeo = new THREE.BufferGeometry();
  railGeo.setAttribute('position', new THREE.Float32BufferAttribute(railPts, 3));
  const railMat = new THREE.LineBasicMaterial({
    color: 0x38bdf8,
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  horologyRailsGroup.add(new THREE.LineSegments(railGeo, railMat));
  extraDisposables.push(railGeo, railMat);

  interface ShellEntry {
    key: 'shell_left' | 'shell_right';
    mesh: THREE.Mesh;
    mat: THREE.MeshPhysicalMaterial;
    layerOffsetZ: number;
  }

  interface OrganEntry {
    key: string;
    partId: PigPartId;
    system: Exclude<AnatomySystemId, 'skin'>;
    label: string;
    latin: string;
    style: OrganStyle;
    mesh: THREE.Mesh;
    mat: THREE.MeshPhysicalMaterial;
    baseColor: THREE.Color;
    centroid: THREE.Vector3;
    layerOffsetZ: number;
    microExplode: THREE.Vector3;
  }

  const shellEntries: ShellEntry[] = [];
  const organEntries: OrganEntry[] = [];
  let partAnchors: Record<PigPartId, THREE.Vector3> | null = null;
  let pinLinesGeo: THREE.BufferGeometry | null = null;
  let pinLinesMat: THREE.LineBasicMaterial | null = null;

  // 三维病灶锁定双环脉冲光标 + 局部热成像体积柔光球
  const lockRingGroup = new THREE.Group();
  lockRingGroup.visible = false;
  pigRoot.add(lockRingGroup);

  const innerLockRing = new THREE.Mesh(
    new THREE.RingGeometry(0.24, 0.268, 64),
    new THREE.MeshBasicMaterial({
      color: 0xff3b30,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.9,
      depthTest: false,
    }),
  );
  const outerLockRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.34, 0.007, 12, 64),
    new THREE.MeshBasicMaterial({
      color: 0xff3b30,
      transparent: true,
      opacity: 0.52,
      depthTest: false,
    }),
  );
  lockRingGroup.add(innerLockRing, outerLockRing);

  const alertHotspotGlow = new THREE.PointLight(0xff2d20, 0, 1.35);
  pigRoot.add(alertHotspotGlow);

  try {
    const asset = await loadRealJinhuaPigAsset();
    if (unmounted) {
      renderer.dispose();
      return;
    }

    partAnchors = asset.partCentroids;

    for (const sSpec of asset.shells) {
      const mat = new THREE.MeshPhysicalMaterial({
        map: asset.skinTexture,
        roughnessMap: asset.roughnessTexture,
        vertexColors: Boolean(sSpec.geometry.getAttribute('color')),
        color: new THREE.Color('#FFFFFF'),
        roughness: 0.62,
        metalness: 0.02,
        sheen: 0.28,
        sheenRoughness: 0.68,
        sheenColor: new THREE.Color('#FFF1F2'),
        clearcoat: 0.12,
        clearcoatRoughness: 0.35,
        side: THREE.DoubleSide,
      });

      const mesh = new THREE.Mesh(sSpec.geometry, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData = { isShell: true, shellKey: sSpec.key };
      pigRoot.add(mesh);

      shellEntries.push({
        key: sSpec.key,
        mesh,
        mat,
        layerOffsetZ: sSpec.layerOffsetZ,
      });
    }

    for (const oSpec of asset.organs) {
      const { mat, baseColor } = createOrganMaterial(oSpec.style);
      const mesh = new THREE.Mesh(oSpec.geometry, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.visible = false;
      mesh.userData = {
        isShell: false,
        organKey: oSpec.key,
        partId: oSpec.partId,
        label: oSpec.label,
        latin: oSpec.latin,
      };
      pigRoot.add(mesh);

      organEntries.push({
        key: oSpec.key,
        partId: oSpec.partId,
        system: oSpec.system,
        label: oSpec.label,
        latin: oSpec.latin,
        style: oSpec.style,
        mesh,
        mat,
        baseColor,
        centroid: oSpec.centroid.clone(),
        layerOffsetZ: oSpec.layerOffsetZ,
        microExplode: oSpec.microExplode.clone(),
      });
    }

    pinLinesGeo = new THREE.BufferGeometry();
    pinLinesGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(new Float32Array(organEntries.length * 2 * 3), 3),
    );
    pinLinesMat = new THREE.LineBasicMaterial({
      color: 0x10b981,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    horologyRailsGroup.add(new THREE.LineSegments(pinLinesGeo, pinLinesMat));
    extraDisposables.push(pinLinesGeo, pinLinesMat);

    modelLoaded.value = true;
  } catch (err) {
    console.error('[AnatomyPig3D] 加载 v3.0 博物馆级三维解剖资产失败:', err);
  }

  const PART_ANGLES: Record<PigPartId, { yaw: number; pitch: number }> = {
    head: { yaw: -0.46, pitch: 0.1 },
    thorax: { yaw: -0.32, pitch: 0.12 },
    dorsal: { yaw: -0.25, pitch: 0.26 },
    abdomen: { yaw: -0.18, pitch: 0.1 },
    limbs: { yaw: -0.35, pitch: -0.04 },
    caudal: { yaw: 0.42, pitch: 0.12 },
  };

  let curExplode = effectiveExplode.value;
  let curYaw = -0.36;
  let curPitch = 0.11;
  let targetYaw = -0.36;
  let targetPitch = 0.11;
  let velYaw = 0;
  let velPitch = 0;
  let zoomDistMul = 1.0;
  let targetZoomMul = 1.0;
  const curLookAt = new THREE.Vector3(0, -0.04, 0);
  const targetLookAt = new THREE.Vector3(0, -0.04, 0);
  let autoSpin = !props.darkTheater;
  let idleTimer: ReturnType<typeof setTimeout> | null = null;

  resetCameraFn = () => {
    targetYaw = -0.38;
    targetPitch = 0.12;
    targetZoomMul = 1.0;
    targetLookAt.set(0, -0.04, 0);
  };

  syncStateFn = () => {
    const gScale = Math.max(0.75, Math.min(1.15, props.growthScale || 1));
    pigRoot.scale.setScalar(gScale);
    if (renderer) {
      renderer.toneMappingExposure = props.darkTheater ? 1.22 : 1.08;
    }

    // 若锁定了具体单颗器官，镜头焦点平滑飞向该器官并提供适度推进特写！
    if (props.focusedOrganKey) {
      const targetOrg = organEntries.find((o) => o.key === props.focusedOrganKey);
      if (targetOrg) {
        autoSpin = false;
        targetYaw = PART_ANGLES[targetOrg.partId]?.yaw ?? -0.34;
        targetPitch = PART_ANGLES[targetOrg.partId]?.pitch ?? 0.12;
        if (props.enableZoom) {
          targetZoomMul = 0.76;
        }
        return;
      }
    }

    targetZoomMul = 1.0;
    targetLookAt.set(0, -0.04, 0);

    if (props.selectedPart && PART_ANGLES[props.selectedPart]) {
      autoSpin = false;
      targetYaw = PART_ANGLES[props.selectedPart].yaw;
      targetPitch = PART_ANGLES[props.selectedPart].pitch;
      if (!props.darkTheater) {
        if (idleTimer) clearTimeout(idleTimer);
        idleTimer = setTimeout(() => {
          autoSpin = true;
        }, 6500);
      }
    }
  };
  syncStateFn();

  // 射线拾取：优先拾取可见的内部立体器官/真骨骼，活体闭合模式下精准将外皮坐标映射至 6 大分区！
  const raycaster = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  const invRootMat = new THREE.Matrix4();
  const localHitPt = new THREE.Vector3();
  let down = false;
  let moved = false;
  let lx = 0;
  let ly = 0;

  const pickAt = (clientX: number, clientY: number) => {
    const rect = wrap.getBoundingClientRect();
    if (!rect.width || !rect.height) return null;
    ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(ndc, camera);

    const visibleOrgans = organEntries.filter((o) => o.mesh.visible).map((o) => o.mesh);
    if (visibleOrgans.length > 0) {
      const oHits = raycaster.intersectObjects(visibleOrgans, false);
      if (oHits.length > 0) {
        const ud = oHits[0].object.userData;
        return {
          organKey: ud.organKey as string,
          partId: ud.partId as PigPartId,
          label: ud.label as string,
          latin: ud.latin as string,
        };
      }
    }

    // 活体闭合态下拾取完整真猪外皮
    const opaqueShells = shellEntries
      .filter((s) => s.mesh.visible && s.mat.opacity > 0.45)
      .map((s) => s.mesh);
    if (opaqueShells.length > 0) {
      const sHits = raycaster.intersectObjects(opaqueShells, false);
      if (sHits.length > 0) {
        invRootMat.copy(pigRoot.matrixWorld).invert();
        localHitPt.copy(sHits[0].point).applyMatrix4(invRootMat);
        const pid = classifyOuterPointToPart(localHitPt);
        const pMeta = PIG_ANATOMY_PARTS.find((p) => p.id === pid);
        return {
          organKey: null,
          partId: pid,
          label: pMeta?.name || pid,
          latin: pMeta?.enName,
        };
      }
    }
    return null;
  };

  const onPointerDown = (e: PointerEvent) => {
    if (e.button !== 0) return;
    down = true;
    moved = false;
    autoSpin = false;
    lx = e.clientX;
    ly = e.clientY;
    velYaw = 0;
    velPitch = 0;
    try {
      wrap.setPointerCapture(e.pointerId);
    } catch {
      // ignore
    }
  };

  const onPointerMove = (e: PointerEvent) => {
    if (down) {
      const dx = e.clientX - lx;
      const dy = e.clientY - ly;
      if (Math.abs(dx) + Math.abs(dy) > 4) moved = true;
      lx = e.clientX;
      ly = e.clientY;
      if (moved) {
        velYaw = dx * 0.009;
        velPitch = dy * 0.0065;
        targetYaw += velYaw;
        targetPitch = Math.max(-0.48, Math.min(0.68, targetPitch + velPitch));
      }
      return;
    }

    const hit = pickAt(e.clientX, e.clientY);
    hoveredInfo.value = hit
      ? { partId: hit.partId, label: hit.label, latin: hit.latin }
      : null;
    wrap.style.cursor = hit ? 'pointer' : 'grab';
  };

  const onPointerUp = (e: PointerEvent) => {
    if (!down) return;
    down = false;
    wrap.style.cursor = 'grab';

    if (!moved) {
      const hit = pickAt(e.clientX, e.clientY);
      if (hit) {
        emit('selectPart', hit.partId);
        if (hit.organKey) {
          emit('selectOrgan', {
            key: hit.organKey,
            partId: hit.partId,
            label: hit.label,
            latin: hit.latin || '',
          });
        }
        return;
      }
    }

    if (!props.darkTheater) {
      if (idleTimer) clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        autoSpin = true;
      }, 5500);
    }
  };

  const onWheel = (e: WheelEvent) => {
    if (!props.enableZoom) return;
    e.preventDefault();
    const delta = e.deltaY * 0.0009;
    targetZoomMul = Math.max(0.42, Math.min(1.55, targetZoomMul + delta));
  };

  wrap.addEventListener('pointerdown', onPointerDown);
  wrap.addEventListener('pointermove', onPointerMove, { passive: true });
  window.addEventListener('pointerup', onPointerUp, { passive: true });
  wrap.addEventListener('wheel', onWheel, { passive: false });

  const onResize = () => {
    if (!renderer || !wrap) return;
    const w = wrap.clientWidth || 720;
    const h = wrap.clientHeight || 480;
    updateCameraAspect(w, h);
    renderer.setSize(w, h);
  };
  window.addEventListener('resize', onResize, { passive: true });

  let inView = true;
  let io: IntersectionObserver | null = null;
  if ('IntersectionObserver' in window) {
    io = new IntersectionObserver(
      (entries) => {
        inView = Boolean(entries[0]?.isIntersecting);
      },
      { threshold: 0.02 },
    );
    io.observe(wrap);
  }

  const ALERT_ORGAN_COLOR = new THREE.Color('#FF2438');
  const ALERT_EMISSIVE = new THREE.Color('#FF1E2D');
  const FOCUS_EMISSIVE = new THREE.Color('#10B981');
  const BLACK = new THREE.Color('#000000');
  const WHITE = new THREE.Color('#FFFFFF');
  const XRAY_TINT = new THREE.Color('#BAE6FD');

  let rafId: number | null = null;
  let prevNow = performance.now();
  const tempA = new THREE.Vector3();
  const tempB = new THREE.Vector3();

  const animate = (now: number) => {
    rafId = requestAnimationFrame(animate);
    if (!inView || !renderer) return;

    const dt = Math.min(0.08, Math.max(0.001, (now - prevNow) / 1000));
    prevNow = now;
    const t = now * 0.001;
    const damp = 1.0 - Math.exp(-dt * 8.5);

    const mode = effectiveMode.value;
    const targetEx =
      mode === 'living'
        ? 0
        : mode === 'xray'
          ? Math.min(0.35, Math.max(0.18, effectiveExplode.value))
          : Math.max(0.45, effectiveExplode.value);

    curExplode += (targetEx - curExplode) * damp;
    if (targetEx === 0 && curExplode < 0.004) curExplode = 0;

    zoomDistMul += (targetZoomMul - zoomDistMul) * damp;

    // 当聚焦单颗器官时，平滑追踪移动后的器官世界锚点
    if (props.focusedOrganKey) {
      const fOrg = organEntries.find((o) => o.key === props.focusedOrganKey);
      if (fOrg) {
        tempA.copy(fOrg.centroid).add(fOrg.mesh.position);
        targetLookAt.copy(tempA).multiplyScalar(0.55);
      }
    }
    curLookAt.lerp(targetLookAt, damp);

    const baseZ = props.compact ? 5.45 : props.darkTheater ? 7.85 : 5.35;
    const horologySpreadZoom = mode === 'horology' ? 1.0 + curExplode * 0.18 : 1.0;
    camera.position.set(
      curLookAt.x + 0.06,
      curLookAt.y + 0.28 + (mode === 'horology' ? curExplode * 0.14 : 0),
      (baseZ * horologySpreadZoom * zoomDistMul) / currentAspectFit,
    );
    camera.lookAt(curLookAt);

    if (!down) {
      velYaw *= 0.92;
      velPitch *= 0.9;
      if (autoSpin && !reducedMotion) {
        const gentleSway = Math.sin(t * 0.42) * 0.44 - 0.24;
        targetYaw += (gentleSway - targetYaw) * 0.016;
      } else {
        targetYaw += velYaw;
      }
      targetPitch += velPitch;
    }

    // 在钟表同轴层析模式下，自动微调至最具层次感的等轴测斜前角（若用户未手动拖拽偏离太远）
    curYaw += (targetYaw - curYaw) * 0.09;
    curPitch += (targetPitch - curPitch) * 0.09;
    pigRoot.rotation.y = curYaw;
    pigRoot.rotation.x = curPitch;

    const breathWave = reducedMotion ? 0 : Math.sin(t * 2.1);
    pigRoot.position.y = breathWave * 0.01;

    const sysSet = new Set(props.visibleSystems || ALL_SYSTEMS);
    const skinEnabled = sysSet.has('skin');
    const alertPartSet = new Set(props.alertParts || []);
    const alertKeySet = new Set(props.alertOrganKeys || []);
    const redPulse = 0.4 + (Math.sin(t * 5.2) * 0.5 + 0.5) * 0.6;

    // 74 BPM 真实生理双峰心跳 (Lub-Dub)
    const beatPhase = (t * 1.23) % 1.0;
    const systole =
      Math.exp(-Math.pow((beatPhase - 0.14) / 0.055, 2)) +
      0.55 * Math.exp(-Math.pow((beatPhase - 0.30) / 0.065, 2));
    const heartScale = reducedMotion ? 1.0 : 1.0 + systole * 0.075;
    const lungScale = reducedMotion ? 1.0 : 1.0 + breathWave * 0.036;

    // 计算钟表级骨骼与全套脏器径向/轴向精密分离量 (microFactor)
    const horologyFactor = mode === 'horology' ? smoothstep(0.25, 1.0, curExplode) : 0;
    const microFactor = mode === 'horology' ? smoothstep(0.22, 1.0, curExplode) : 0;
    const internalsActive = !skinEnabled || mode !== 'living' || curExplode > 0.02;

    // 1. 更新左右两半完整流线真猪外壳（0% 严丝合缝水密闭合；X光与钟表层析态化作蓝宝石幽灵水晶罩，360° 零视线遮挡！）
    for (const sEntry of shellEntries) {
      sEntry.mesh.visible = skinEnabled;
      if (!skinEnabled) continue;

      if (mode === 'living' && curExplode <= 0.02) {
        sEntry.mesh.position.set(0, 0, 0);
        sEntry.mat.transparent = false;
        sEntry.mat.opacity = 1.0;
        sEntry.mat.depthWrite = true;
        sEntry.mat.color.copy(WHITE);
        sEntry.mat.emissive.copy(BLACK);
        sEntry.mat.emissiveIntensity = 0;
      } else if (mode === 'xray') {
        const isFrontHalf = sEntry.key === 'shell_left';
        sEntry.mesh.position.set(0, 0, isFrontHalf ? 0.02 : -0.01);
        sEntry.mat.transparent = true;
        sEntry.mat.depthWrite = false;
        sEntry.mat.opacity = isFrontHalf ? 0.13 : props.darkTheater ? 0.26 : 0.36;
        sEntry.mat.color.copy(isFrontHalf ? XRAY_TINT : WHITE);
        sEntry.mat.emissive.setHex(isFrontHalf ? 0x0ea5e9 : 0x000000);
        sEntry.mat.emissiveIntensity = isFrontHalf ? 0.07 : 0;
      } else {
        // 瑞士制表三维机芯拆解模式：左右两半水晶外壳向两侧微展并保持高透幽灵轮廓，360° 任意旋转绝不遮挡中央悬浮骨骼与9大内脏！
        const zGlassShift = (sEntry.key === 'shell_left' ? 0.36 : -0.36) * horologyFactor;
        sEntry.mesh.position.set(0, 0, zGlassShift);
        sEntry.mat.transparent = true;
        sEntry.mat.depthWrite = false;
        sEntry.mat.opacity = props.darkTheater ? 0.11 : 0.18;
        sEntry.mat.color.copy(XRAY_TINT);
        sEntry.mat.emissive.setHex(0x38bdf8);
        sEntry.mat.emissiveIntensity = 0.06;
      }
    }

    // 2. 更新 Z-PIG 真实扫描全身骨骼与 9 大饱满立体内脏动静脉机芯
    let lockTargetPos: THREE.Vector3 | null = null;
    let lockIsAlert = false;
    const pinAttr = pinLinesGeo?.getAttribute('position') as THREE.BufferAttribute | undefined;

    organEntries.forEach((oEntry, idx) => {
      const sysVisible = sysSet.has(oEntry.system);
      oEntry.mesh.visible = internalsActive && sysVisible;
      if (!oEntry.mesh.visible) {
        if (pinAttr) {
          pinAttr.setXYZ(idx * 2, 0, 0, 0);
          pinAttr.setXYZ(idx * 2 + 1, 0, 0, 0);
        }
        return;
      }

      // 精密钟表径向/轴向三维空间分层展开
      const layerZ = oEntry.layerOffsetZ * horologyFactor;
      oEntry.mesh.position.set(
        oEntry.microExplode.x * microFactor,
        oEntry.microExplode.y * microFactor,
        layerZ + oEntry.microExplode.z * microFactor,
      );

      // 生理双峰心跳与双肺呼吸节律
      if (oEntry.key === 'organ_heart') {
        oEntry.mesh.scale.setScalar(heartScale);
        oEntry.mesh.position.addScaledVector(oEntry.centroid, 1.0 - heartScale);
      } else if (oEntry.key === 'organ_lungs') {
        oEntry.mesh.scale.set(1.0 + (lungScale - 1.0) * 0.45, lungScale, lungScale);
        oEntry.mesh.position.y += oEntry.centroid.y * (1.0 - lungScale);
      }

      const isExplicitOrganAlert = alertKeySet.has(oEntry.key);
      const isPartAlert =
        alertKeySet.size === 0 &&
        alertPartSet.has(oEntry.partId) &&
        // 当存在胸腹脏器告警时，优先高亮内部病变软组织器官而非肋骨，保证病灶一目了然
        (oEntry.system !== 'skeletal' || oEntry.partId === 'limbs' || oEntry.partId === 'dorsal');
      const isAlert = isExplicitOrganAlert || isPartAlert;

      const isFocused =
        props.focusedOrganKey === oEntry.key ||
        (!props.focusedOrganKey && props.selectedPart === oEntry.partId && oEntry.system !== 'skeletal');
      const isHovered = hoveredInfo.value?.label === oEntry.label;

      // 当在 X-Ray 透视下检视胸腹内部脏器时，胸肋骨笼微微半透玉化以防遮挡心脏与肝脏细节
      if (oEntry.key === 'skel_axial' && mode === 'xray' && sysSet.has('cardiovascular')) {
        oEntry.mat.transparent = true;
        oEntry.mat.opacity = 0.72;
      } else {
        oEntry.mat.transparent = false;
        oEntry.mat.opacity = 1.0;
      }

      if (isAlert) {
        oEntry.mat.color.copy(oEntry.baseColor).lerp(ALERT_ORGAN_COLOR, 0.62);
        oEntry.mat.emissive.copy(ALERT_EMISSIVE);
        oEntry.mat.emissiveIntensity = redPulse * 0.88;
      } else if (isHovered || props.focusedOrganKey === oEntry.key) {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(FOCUS_EMISSIVE);
        oEntry.mat.emissiveIntensity = 0.36;
      } else if (isFocused) {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(FOCUS_EMISSIVE);
        oEntry.mat.emissiveIntensity = 0.16;
      } else {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(BLACK);
        oEntry.mat.emissiveIntensity = 0;
      }

      if (props.focusedOrganKey === oEntry.key || (!lockTargetPos && isAlert)) {
        lockTargetPos = oEntry.centroid.clone().add(oEntry.mesh.position);
        lockIsAlert = isAlert;
      }

      if (pinAttr) {
        tempA.copy(oEntry.centroid);
        tempB.copy(oEntry.centroid).add(oEntry.mesh.position);
        pinAttr.setXYZ(idx * 2, tempA.x, tempA.y, tempA.z);
        pinAttr.setXYZ(idx * 2 + 1, tempB.x, tempB.y, tempB.z);
      }
    });

    if (pinAttr) pinAttr.needsUpdate = true;

    // 活体闭合态下的部位锚点锁定与局部热成像红晕照明
    if (!lockTargetPos && partAnchors) {
      const pid =
        props.selectedPart || (props.alertParts && props.alertParts.length ? props.alertParts[0] : null);
      if (pid && partAnchors[pid]) {
        lockTargetPos = partAnchors[pid].clone();
        lockIsAlert = alertPartSet.has(pid);
      }
    }

    if (lockTargetPos && lockIsAlert) {
      alertHotspotGlow.position.copy(lockTargetPos).add(new THREE.Vector3(0, 0, 0.28));
      alertHotspotGlow.intensity = redPulse * 2.2;
    } else {
      alertHotspotGlow.intensity = 0;
    }

    // 同轴平行滑轨显隐
    horologyRailsGroup.visible = horologyFactor > 0.02;
    if (horologyRailsGroup.visible) {
      railMat.opacity = horologyFactor * (props.darkTheater ? 0.38 : 0.28);
      if (pinLinesMat) {
        pinLinesMat.opacity = microFactor * (props.darkTheater ? 0.52 : 0.38);
      }
    }

    if (lockTargetPos) {
      lockRingGroup.visible = true;
      lockRingGroup.position.lerp(lockTargetPos, 0.22);
      lockRingGroup.lookAt(camera.position);
      const hex = lockIsAlert ? 0xff3b30 : 0x10b981;
      (innerLockRing.material as THREE.MeshBasicMaterial).color.setHex(hex);
      (outerLockRing.material as THREE.MeshBasicMaterial).color.setHex(hex);
      innerLockRing.scale.setScalar(0.92 + Math.sin(t * 4.2) * 0.08);
      outerLockRing.rotation.z = t * 1.4;
    } else {
      lockRingGroup.visible = false;
    }

    outerScanRing.scale.setScalar(0.985 + Math.sin(t * 1.6) * 0.015);
    innerScanRing.rotation.z = -t * 0.35;

    renderer.render(scene, camera);
  };

  rafId = requestAnimationFrame(animate);

  cleanupFn = () => {
    unmounted = true;
    if (rafId !== null) cancelAnimationFrame(rafId);
    if (idleTimer) clearTimeout(idleTimer);
    io?.disconnect();
    wrap.removeEventListener('pointerdown', onPointerDown);
    wrap.removeEventListener('pointermove', onPointerMove);
    window.removeEventListener('pointerup', onPointerUp);
    wrap.removeEventListener('wheel', onWheel);
    window.removeEventListener('resize', onResize);
    shellEntries.forEach((e) => e.mat.dispose());
    organEntries.forEach((e) => e.mat.dispose());
    extraDisposables.forEach((d) => d.dispose());
    envTex.dispose();
    pmrem.dispose();
    renderer?.dispose();
  };
});

onBeforeUnmount(() => {
  cleanupFn?.();
});
</script>

<template>
  <div
    ref="wrapRef"
    data-cursor="drag"
    class="relative w-full h-full select-none overflow-hidden flex items-center justify-center"
  >
    <!-- 悬停器官或传感区的精密玻璃胶囊浮标（自动适配深空暗场与极光白场） -->
    <Transition
      enter-active-class="transition duration-200 ease-apple-spring"
      enter-from-class="opacity-0 scale-90 translate-y-1"
      enter-to-class="opacity-100 scale-100 translate-y-0"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0 scale-95"
    >
      <div
        v-if="hoveredInfo"
        class="pointer-events-none absolute top-3.5 left-1/2 -translate-x-1/2 z-20 rounded-full py-1.5 px-4 text-[11px] whitespace-nowrap flex items-center gap-2 backdrop-blur-xl border shadow-lg"
        :class="
          darkTheater
            ? 'bg-slate-900/85 border-white/15 text-white'
            : 'apple-pill !py-1.5 !px-3.5 text-[#1D1D1F]'
        "
      >
        <span
          class="w-2 h-2 rounded-full shrink-0"
          :class="alertParts.includes(hoveredInfo.partId) ? 'bg-[#FF3B30] animate-ping' : 'bg-[#34C759]'"
        ></span>
        <span class="font-bold">{{ hoveredInfo.label }}</span>
        <span
          v-if="hoveredInfo.latin"
          class="font-mono text-[10px] opacity-70 hidden sm:inline"
        >
          ({{ hoveredInfo.latin }})
        </span>
      </div>
    </Transition>

    <!-- 异步加载瞬间或无 WebGL/单测环境的高清真猪摄影标本兜底 -->
    <img
      v-if="!webglReady || !modelLoaded"
      :src="fallbackImgUrl"
      alt="金华两头乌三维标本"
      class="max-w-[78%] max-h-[78%] object-contain pointer-events-none transition-opacity duration-300"
      :class="webglReady && !modelLoaded ? 'opacity-60 animate-pulse' : 'opacity-95'"
    />
  </div>
</template>
