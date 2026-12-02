<script lang="ts">
import * as THREE from 'three';

export type PigPartId = 'head' | 'thorax' | 'abdomen' | 'dorsal' | 'limbs' | 'caudal';

export type OrganStyle =
  | 'bone'
  | 'brain'
  | 'trachea'
  | 'heart'
  | 'lung'
  | 'liver'
  | 'stomach'
  | 'intestine'
  | 'kidney';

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
    sensor: 'RFID 超高频耳标 + 红外热成像点',
    metricLabel: '实时耳根体温',
    metricValue: '38.6 °C',
    normalRange: '38.0 – 39.5 °C',
    desc: '内含双半球沟回大脑与颅内热感中枢，持续高热时第一时间触发红色发热预警。',
  },
  {
    id: 'thorax',
    name: '心肺呼吸胸腔机芯',
    shortName: '心肺胸腔',
    enName: 'CARDIOPULMONARY MOVEMENT',
    sensor: '声学咳嗽阵列 + 胸廓起伏视觉监测',
    metricLabel: '呼吸频率 / 心率耦合',
    metricValue: '22 次/分 · 74 BPM',
    normalRange: '18 – 30 次/分',
    desc: '完整封装搏动心脏、升主动脉弓、环状软骨气管与左右分叶双肺，联动舍内氨气监测。',
  },
  {
    id: 'dorsal',
    name: '雪白背膘与脊柱肋笼',
    shortName: '雪白背膘',
    enName: 'DORSAL CARAPACE & RIBCAGE',
    sensor: '双目深度相机 3D 点云估重',
    metricLabel: 'Gompertz 拟合背膘厚',
    metricValue: '24.8 mm',
    normalRange: '22.0 – 28.0 mm',
    desc: '两头乌标志性厚实雪白背膘盖板，下方承托 24 节棘突脊柱与 26 根弧形胸肋骨笼。',
  },
  {
    id: 'abdomen',
    name: '肝胃与螺旋肠道总成',
    shortName: '肝胃肠道',
    enName: 'HEPATIC & SPIRAL GI CORE',
    sensor: '精准饲喂站采食频次 + 流量计',
    metricLabel: '日采食 / 饮水转化',
    metricValue: '2.48 kg/日',
    normalRange: '料肉比 1.5:1',
    desc: '精密排布四叶穹窿肝脏、J型胃囊、脾脏及生猪特有的圆锥螺旋结肠与盘绕小肠团。',
  },
  {
    id: 'limbs',
    name: '肩胛骨盆与四肢步态系',
    shortName: '肩胛四肢',
    enName: 'SCAPULA, PELVIS & LIMBS',
    sensor: '骨骼关键点步态追踪 (Pose AI)',
    metricLabel: '步态对称度评分',
    metricValue: '96.4 分',
    normalRange: '≥ 85 分正常',
    desc: '涵盖扇形肩胛骨、骨盆髋环与四肢长骨关节轴承，全天候捕捉跛行或卧地异常。',
  },
  {
    id: 'caudal',
    name: '乌金后臀与双肾盆腔区',
    shortName: '乌金尾臀',
    enName: 'CAUDAL HAM & RENAL AXIS',
    sensor: '行为姿态识别视觉模型',
    metricLabel: '活跃度与泌尿代谢',
    metricValue: '活跃正常',
    normalRange: '无夹尾 / 应激',
    desc: '外覆金华火腿核心乌金后臀壳体，内嵌左右对称腰部蚕豆双肾、输尿管与盆腔总成。',
  },
];

export interface LoadedShellSpec {
  key: string;
  partId: PigPartId;
  geometry: THREE.BufferGeometry;
  centroid: THREE.Vector3;
  explodeVec: THREE.Vector3;
}

export interface LoadedOrganSpec {
  key: string;
  partId: PigPartId;
  label: string;
  style: OrganStyle;
  geometry: THREE.BufferGeometry;
  centroid: THREE.Vector3;
  explodeVec: THREE.Vector3;
}

export interface CachedPigAsset {
  shells: LoadedShellSpec[];
  organs: LoadedOrganSpec[];
  shellGeometries: THREE.BufferGeometry[];
  partCentroids: Record<PigPartId, THREE.Vector3>;
  skinTexture: THREE.Texture;
}

let sharedAssetPromise: Promise<CachedPigAsset> | null = null;

/**
 * 全局单例加载并缓存：
 * 1. 8 块 BSP 激光精切 + 实心雪白皮脂封盖的金华两头乌双开猎表壳 (Zero-Jagged Solid Shells)
 * 2. 10 大高精度三维解剖内脏与立体骨骼机芯 (Horological Internal Movement)
 * 3. 摄影棚级真猪毛皮贴图与象牙脂玉切面色板
 */
export function loadRealJinhuaPigAsset(): Promise<CachedPigAsset> {
  if (sharedAssetPromise) return sharedAssetPromise;

  sharedAssetPromise = (async () => {
    const [metaResp, binResp, skinTexture] = await Promise.all([
      fetch('/models/jinhua_pig_meta.json'),
      fetch('/models/jinhua_pig_3d.bin'),
      new Promise<THREE.Texture>((resolve, reject) => {
        new THREE.TextureLoader().load(
          '/models/jinhua_pig_skin.jpg',
          (tex) => {
            tex.colorSpace = THREE.SRGBColorSpace;
            tex.anisotropy = 8;
            tex.wrapS = THREE.ClampToEdgeWrapping;
            tex.wrapT = THREE.ClampToEdgeWrapping;
            resolve(tex);
          },
          undefined,
          reject,
        );
      }),
    ]);

    const meta = await metaResp.json();
    const arrayBuffer = await binResp.arrayBuffer();

    const readIndexAttr = (info: { indexType?: string; index: { offset: number; count: number } }) => {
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
      geo.setIndex(readIndexAttr(info));
      geo.computeBoundingSphere();

      shells.push({
        key,
        partId: info.partId as PigPartId,
        geometry: geo,
        centroid: new THREE.Vector3(info.centroid[0], info.centroid[1], info.centroid[2]),
        explodeVec: new THREE.Vector3(info.explodeVec[0], info.explodeVec[1], info.explodeVec[2]),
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
      geo.setIndex(readIndexAttr(info));
      geo.computeBoundingSphere();

      organs.push({
        key,
        partId: info.partId as PigPartId,
        label: info.label as string,
        style: info.style as OrganStyle,
        geometry: geo,
        centroid: new THREE.Vector3(info.centroid[0], info.centroid[1], info.centroid[2]),
        explodeVec: new THREE.Vector3(info.explodeVec[0], info.explodeVec[1], info.explodeVec[2]),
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
    };
  })();

  return sharedAssetPromise;
}
</script>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const props = withDefaults(
  defineProps<{
    exploded?: boolean;
    explodeProgress?: number;
    selectedPart?: PigPartId | null;
    alertParts?: PigPartId[];
    growthScale?: number;
    compact?: boolean;
  }>(),
  {
    exploded: false,
    explodeProgress: undefined,
    selectedPart: null,
    alertParts: () => [],
    growthScale: 1.0,
    compact: false,
  },
);

const emit = defineEmits<{
  (e: 'selectPart', partId: PigPartId): void;
  (e: 'update:exploded', val: boolean): void;
}>();

const wrapRef = ref<HTMLDivElement | null>(null);
const webglReady = ref(false);
const modelLoaded = ref(false);
const hoveredPart = ref<PigPartId | null>(null);
const hoveredSubLabel = ref<string | null>(null);
const fallbackImgUrl = '/models/jinhua_pig_cutout.png';

const targetExplode = computed(() => {
  if (typeof props.explodeProgress === 'number') {
    return Math.max(0, Math.min(1, props.explodeProgress));
  }
  return props.exploded ? 1 : 0;
});

let cleanupFn: (() => void) | null = null;
let syncStateFn: (() => void) | null = null;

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
 * 构建带 36 道放射微米刻线的瑞士制表级解剖截面游标环 (Horological Vernier Ring)
 */
function createVernierCaliberRing(
  xPos: number,
  yPos: number,
  radius: number,
  withSapphireBridge: boolean,
): {
  group: THREE.Group;
  disposables: Array<{ dispose: () => void }>;
  setOpacity: (alpha: number, isAlert: boolean) => void;
} {
  const group = new THREE.Group();
  group.position.set(xPos, yPos, 0);
  const disposables: Array<{ dispose: () => void }> = [];

  // 外圈精密金属细环 (位于 YZ 截面)
  const ringGeo = new THREE.RingGeometry(radius - 0.0045, radius, 72);
  const ringMat = new THREE.MeshBasicMaterial({
    color: 0x0f766e,
    side: THREE.DoubleSide,
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  const ringMesh = new THREE.Mesh(ringGeo, ringMat);
  ringMesh.rotation.y = Math.PI * 0.5;
  group.add(ringMesh);
  disposables.push(ringGeo, ringMat);

  // 36 道放射状游标分度刻线 (每 10° 一格，每 90° 加长主刻度)
  const tickPts: number[] = [];
  for (let i = 0; i < 36; i++) {
    const ang = (i / 36) * Math.PI * 2;
    const isMajor = i % 9 === 0;
    const r0 = radius + 0.004;
    const r1 = radius + (isMajor ? 0.032 : 0.015);
    tickPts.push(
      0,
      Math.cos(ang) * r0,
      Math.sin(ang) * r0,
      0,
      Math.cos(ang) * r1,
      Math.sin(ang) * r1,
    );
  }
  const tickGeo = new THREE.BufferGeometry();
  tickGeo.setAttribute('position', new THREE.Float32BufferAttribute(tickPts, 3));
  const tickMat = new THREE.LineBasicMaterial({
    color: 0x10b981,
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  group.add(new THREE.LineSegments(tickGeo, tickMat));
  disposables.push(tickGeo, tickMat);

  let bridgeMat: THREE.MeshPhysicalMaterial | null = null;
  if (withSapphireBridge) {
    // 横膈膜蓝宝石水晶透视夹板 (Sapphire Diaphragm Bridge Plate)
    const bridgeGeo = new THREE.CircleGeometry(radius - 0.008, 64);
    bridgeMat = new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#E0F2FE'),
      roughness: 0.12,
      metalness: 0.05,
      clearcoat: 1.0,
      transparent: true,
      opacity: 0,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const bridgeMesh = new THREE.Mesh(bridgeGeo, bridgeMat);
    bridgeMesh.rotation.y = Math.PI * 0.5;
    group.add(bridgeMesh);
    disposables.push(bridgeGeo, bridgeMat);
  }

  return {
    group,
    disposables,
    setOpacity: (alpha: number, isAlert: boolean) => {
      const hex = isAlert ? 0xff3b30 : 0x10b981;
      ringMat.color.setHex(isAlert ? 0xdc2626 : 0x0d9488);
      tickMat.color.setHex(hex);
      ringMat.opacity = alpha * 0.55;
      tickMat.opacity = alpha * 0.68;
      if (bridgeMat) {
        bridgeMat.opacity = alpha * 0.14;
      }
    },
  };
}

/**
 * 为 9 大解剖内脏与骨骼机芯赋予博物馆级湿润浆膜 / 象牙骨瓷 PBR 物理材质
 */
function createOrganPBRMaterial(style: OrganStyle): {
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
      hex: '#E5D8BF',
      roughness: 0.36,
      metalness: 0.08,
      clearcoat: 0.38,
      clearcoatRoughness: 0.22,
      sheen: 0.24,
      sheenHex: '#FFFBEB',
    },
    heart: {
      hex: '#9E1422',
      roughness: 0.2,
      metalness: 0.03,
      clearcoat: 0.94,
      clearcoatRoughness: 0.1,
      sheen: 0.45,
      sheenHex: '#FDA4AF',
    },
    lung: {
      hex: '#DA7272',
      roughness: 0.32,
      metalness: 0.01,
      clearcoat: 0.65,
      clearcoatRoughness: 0.18,
      sheen: 0.58,
      sheenHex: '#FFE4E6',
    },
    trachea: {
      hex: '#D8C5BF',
      roughness: 0.28,
      metalness: 0.05,
      clearcoat: 0.7,
      clearcoatRoughness: 0.16,
      sheen: 0.25,
      sheenHex: '#FFFFFF',
    },
    liver: {
      hex: '#69171E',
      roughness: 0.17,
      metalness: 0.04,
      clearcoat: 0.96,
      clearcoatRoughness: 0.08,
      sheen: 0.35,
      sheenHex: '#F87171',
    },
    stomach: {
      hex: '#CE7E6D',
      roughness: 0.28,
      metalness: 0.01,
      clearcoat: 0.78,
      clearcoatRoughness: 0.15,
      sheen: 0.42,
      sheenHex: '#FFEDD5',
    },
    intestine: {
      hex: '#D58F82',
      roughness: 0.26,
      metalness: 0.01,
      clearcoat: 0.82,
      clearcoatRoughness: 0.14,
      sheen: 0.45,
      sheenHex: '#FFE4E6',
    },
    brain: {
      hex: '#DE9F9C',
      roughness: 0.3,
      metalness: 0.01,
      clearcoat: 0.76,
      clearcoatRoughness: 0.16,
      sheen: 0.48,
      sheenHex: '#FCE7F3',
    },
    kidney: {
      hex: '#84242B',
      roughness: 0.22,
      metalness: 0.02,
      clearcoat: 0.9,
      clearcoatRoughness: 0.11,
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
    sheenRoughness: 0.55,
    sheenColor: new THREE.Color(cfg.sheenHex),
  });
  return { mat, baseColor };
}

watch(
  () => [props.exploded, props.explodeProgress, props.selectedPart, props.alertParts, props.growthScale],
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
  const initW = wrap.clientWidth || 640;
  const initH = wrap.clientHeight || 420;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(initW, initH);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.09;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  wrap.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, initW / Math.max(1, initH), 0.1, 100);

  let currentAspectFit = 1.0;
  const updateCameraAspect = (w: number, h: number) => {
    const aspect = w / Math.max(1, h);
    camera.aspect = aspect;
    currentAspectFit = Math.max(0.56, Math.min(1.0, aspect / 1.28));
    camera.updateProjectionMatrix();
  };
  updateCameraAspect(initW, initH);

  // 摄影棚级环形软箱环境光 + 内腔医学级冷暖双补光（照亮胸腹腔深处的立体心脏与螺旋肠道！）
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  scene.environmentIntensity = 0.62;

  const hemiLight = new THREE.HemisphereLight(0xffffff, 0xe2e8f0, 1.32);
  scene.add(hemiLight);

  const keyLight = new THREE.DirectionalLight(0xffffff, 1.68);
  keyLight.position.set(3.5, 5.5, 4.6);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.bias = -0.0006;
  scene.add(keyLight);

  const rimLight = new THREE.DirectionalLight(0xe0f2fe, 1.05);
  rimLight.position.set(-3.8, 2.6, -3.6);
  scene.add(rimLight);

  // 胸腹机芯内腔柔和照明灯（拆解展开时渐亮，让肝脏、心肺、肋骨笼呈现湿润通透高光）
  const cavityWarmLight = new THREE.PointLight(0xfff1f2, 0, 3.2);
  cavityWarmLight.position.set(0.08, 0.12, 0.35);

  // 底部光学精密测绘台与双圈刻度底座
  const pedestalGroup = new THREE.Group();
  pedestalGroup.position.y = -0.63;
  scene.add(pedestalGroup);

  const shadowPlane = new THREE.Mesh(
    new THREE.CircleGeometry(1.88, 64),
    new THREE.MeshStandardMaterial({
      color: 0xdbe3ec,
      roughness: 0.9,
      transparent: true,
      opacity: 0.34,
    }),
  );
  shadowPlane.rotation.x = -Math.PI * 0.5;
  shadowPlane.receiveShadow = true;
  pedestalGroup.add(shadowPlane);

  const scanRing = new THREE.Mesh(
    new THREE.RingGeometry(1.56, 1.585, 96),
    new THREE.MeshBasicMaterial({
      color: 0x10b981,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.32,
    }),
  );
  scanRing.rotation.x = -Math.PI * 0.5;
  scanRing.position.y = 0.005;
  pedestalGroup.add(scanRing);

  const pigRoot = new THREE.Group();
  pigRoot.add(cavityWarmLight);
  scene.add(pigRoot);

  // 瑞士制表级机芯导轨层 (Horological Coaxial Spindle + 3 Vernier Section Rings + Dynamic Guide Pins)
  const horologyGroup = new THREE.Group();
  horologyGroup.visible = false;
  pigRoot.add(horologyGroup);

  const extraDisposables: Array<{ dispose: () => void }> = [];

  // 中央贯穿钛银主轴杆 (Central Horological Spindle)
  const spindleGeo = new THREE.BufferGeometry().setFromPoints([
    new THREE.Vector3(-1.12, 0.16, 0),
    new THREE.Vector3(1.18, 0.16, 0),
  ]);
  const spindleMat = new THREE.LineBasicMaterial({
    color: 0x64748b,
    transparent: true,
    opacity: 0,
    depthWrite: false,
  });
  horologyGroup.add(new THREE.Line(spindleGeo, spindleMat));
  extraDisposables.push(spindleGeo, spindleMat);

  // 三道解剖切面精密游标分度环：颈颅环 (x=+0.71)、横膈膜蓝宝石夹板环 (x=+0.07)、腰荐骨盆环 (x=-0.69)
  const vernierRings = [
    createVernierCaliberRing(0.71, 0.22, 0.25, false),
    createVernierCaliberRing(0.07, 0.15, 0.32, true),
    createVernierCaliberRing(-0.69, 0.22, 0.25, false),
  ];
  vernierRings.forEach((vr) => {
    horologyGroup.add(vr.group);
    extraDisposables.push(...vr.disposables);
  });

  interface ShellRuntimeEntry {
    key: string;
    partId: PigPartId;
    mesh: THREE.Mesh;
    mat: THREE.MeshPhysicalMaterial;
    centroid: THREE.Vector3;
    explodeVec: THREE.Vector3;
  }

  interface OrganRuntimeEntry {
    key: string;
    partId: PigPartId;
    label: string;
    style: OrganStyle;
    mesh: THREE.Mesh;
    mat: THREE.MeshPhysicalMaterial;
    baseColor: THREE.Color;
    centroid: THREE.Vector3;
    explodeVec: THREE.Vector3;
  }

  const shellEntries: ShellRuntimeEntry[] = [];
  const organEntries: OrganRuntimeEntry[] = [];
  const pickableMeshes: THREE.Object3D[] = [];
  let partCentroidsMap: Record<PigPartId, THREE.Vector3> | null = null;

  // 动态同轴爆炸导针缓冲 (连接每个拆解零件原位锚点 <-> 当前悬浮位)
  let pinLinesGeo: THREE.BufferGeometry | null = null;
  let pinLinesMat: THREE.LineBasicMaterial | null = null;
  let pinDotsGeo: THREE.BufferGeometry | null = null;
  let pinDotsMat: THREE.PointsMaterial | null = null;

  // 病灶锁定 3D 双层靶心光环
  const lockRingGroup = new THREE.Group();
  lockRingGroup.visible = false;
  pigRoot.add(lockRingGroup);

  const innerLockRing = new THREE.Mesh(
    new THREE.RingGeometry(0.28, 0.308, 64),
    new THREE.MeshBasicMaterial({
      color: 0xff3b30,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.88,
      depthTest: false,
    }),
  );
  const outerLockRing = new THREE.Mesh(
    new THREE.TorusGeometry(0.37, 0.008, 12, 64),
    new THREE.MeshBasicMaterial({
      color: 0xff3b30,
      transparent: true,
      opacity: 0.48,
      depthTest: false,
    }),
  );
  lockRingGroup.add(innerLockRing, outerLockRing);

  try {
    const asset = await loadRealJinhuaPigAsset();
    if (unmounted) {
      renderer.dispose();
      return;
    }

    partCentroidsMap = asset.partCentroids;

    // 1. 挂载 8 块实心封边精铣双层金华两头乌外壳
    for (const spec of asset.shells) {
      const mat = new THREE.MeshPhysicalMaterial({
        map: asset.skinTexture,
        color: new THREE.Color('#FFFFFF'),
        roughness: 0.54,
        metalness: 0.02,
        sheen: 0.32,
        sheenRoughness: 0.65,
        sheenColor: new THREE.Color('#FFE4E6'),
        clearcoat: 0.1,
        clearcoatRoughness: 0.32,
      });

      const mesh = new THREE.Mesh(spec.geometry, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.userData = { partId: spec.partId, subLabel: null };
      pigRoot.add(mesh);
      pickableMeshes.push(mesh);

      shellEntries.push({
        key: spec.key,
        partId: spec.partId,
        mesh,
        mat,
        centroid: spec.centroid.clone(),
        explodeVec: spec.explodeVec.clone(),
      });
    }

    // 2. 挂载内部 10 大立体骨骼与内脏器官钟表机芯！
    for (const oSpec of asset.organs) {
      const { mat, baseColor } = createOrganPBRMaterial(oSpec.style);
      const mesh = new THREE.Mesh(oSpec.geometry, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.visible = false;
      mesh.userData = { partId: oSpec.partId, subLabel: oSpec.label };
      pigRoot.add(mesh);
      pickableMeshes.push(mesh);

      organEntries.push({
        key: oSpec.key,
        partId: oSpec.partId,
        label: oSpec.label,
        style: oSpec.style,
        mesh,
        mat,
        baseColor,
        centroid: oSpec.centroid.clone(),
        explodeVec: oSpec.explodeVec.clone(),
      });
    }

    // 3. 初始化 18 组动态同轴爆炸定位导引针 (8 外壳 + 10 器官)
    const totalTracked = shellEntries.length + organEntries.length;
    pinLinesGeo = new THREE.BufferGeometry();
    pinLinesGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(new Float32Array(totalTracked * 2 * 3), 3),
    );
    pinLinesMat = new THREE.LineBasicMaterial({
      color: 0x0d9488,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    horologyGroup.add(new THREE.LineSegments(pinLinesGeo, pinLinesMat));

    pinDotsGeo = new THREE.BufferGeometry();
    pinDotsGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(new Float32Array(totalTracked * 2 * 3), 3),
    );
    pinDotsMat = new THREE.PointsMaterial({
      color: 0x10b981,
      size: 0.026,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    horologyGroup.add(new THREE.Points(pinDotsGeo, pinDotsMat));
    extraDisposables.push(pinLinesGeo, pinLinesMat, pinDotsGeo, pinDotsMat);

    modelLoaded.value = true;
  } catch (err) {
    console.error('[AnatomyPig3D] 加载三维钟表解剖生猪资产失败:', err);
  }

  // 各解剖部位最佳相机立体观察角度（3/4 透视斜角最显双翼猎表壳与立体内脏层次！）
  const PART_ANGLES: Record<PigPartId, { yaw: number; pitch: number }> = {
    head: { yaw: -0.38, pitch: 0.12 },
    thorax: { yaw: -0.28, pitch: 0.14 },
    dorsal: { yaw: -0.22, pitch: 0.32 },
    abdomen: { yaw: 0.26, pitch: 0.12 },
    limbs: { yaw: -0.3, pitch: -0.05 },
    caudal: { yaw: 0.56, pitch: 0.14 },
  };

  let curExplode = targetExplode.value;
  let curYaw = -0.32;
  let curPitch = 0.12;
  let targetYaw = -0.32;
  let targetPitch = 0.12;
  let velYaw = 0;
  let velPitch = 0;
  let autoSpin = true;
  let idleTimer: ReturnType<typeof setTimeout> | null = null;

  const SHELL_ALERT_TINT = new THREE.Color('#FFACA6');
  const SHELL_ALERT_EMISSIVE = new THREE.Color('#E11D48');
  const ORGAN_ALERT_COLOR = new THREE.Color('#FF2D3B');
  const ORGAN_ALERT_EMISSIVE = new THREE.Color('#FF1E1E');
  const SELECT_EMISSIVE = new THREE.Color('#10B981');
  const WHITE = new THREE.Color('#FFFFFF');
  const BLACK = new THREE.Color('#000000');

  syncStateFn = () => {
    const gScale = Math.max(0.75, Math.min(1.15, props.growthScale || 1));
    pigRoot.scale.setScalar(gScale);

    if (props.selectedPart && PART_ANGLES[props.selectedPart]) {
      autoSpin = false;
      targetYaw = PART_ANGLES[props.selectedPart].yaw;
      targetPitch = PART_ANGLES[props.selectedPart].pitch;
      if (idleTimer) clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        autoSpin = true;
      }, 6500);
    }
  };
  syncStateFn();

  // 360° 惯性拖拽旋转 + 射线点击拾取任意外壳或单颗内脏器官
  const raycaster = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  let down = false;
  let moved = false;
  let lx = 0;
  let ly = 0;

  const pickAt = (
    clientX: number,
    clientY: number,
  ): { partId: PigPartId; subLabel: string | null } | null => {
    const rect = wrap.getBoundingClientRect();
    if (!rect.width || !rect.height || !pickableMeshes.length) return null;
    ndc.x = ((clientX - rect.left) / rect.width) * 2 - 1;
    ndc.y = -((clientY - rect.top) / rect.height) * 2 + 1;
    raycaster.setFromCamera(ndc, camera);
    const activePickables = pickableMeshes.filter((m) => m.visible);
    const hits = raycaster.intersectObjects(activePickables, false);
    if (hits.length > 0) {
      const ud = hits[0].object.userData;
      if (ud?.partId) {
        return {
          partId: ud.partId as PigPartId,
          subLabel: (ud.subLabel as string | null) || null,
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
        velYaw = dx * 0.0095;
        velPitch = dy * 0.0065;
        targetYaw += velYaw;
        targetPitch = Math.max(-0.42, Math.min(0.62, targetPitch + velPitch));
      }
      return;
    }

    const hit = pickAt(e.clientX, e.clientY);
    hoveredPart.value = hit?.partId || null;
    hoveredSubLabel.value = hit?.subLabel || null;
    wrap.style.cursor = hit ? 'pointer' : 'grab';
  };

  const onPointerUp = (e: PointerEvent) => {
    if (!down) return;
    down = false;
    wrap.style.cursor = 'grab';

    if (!moved) {
      const hit = pickAt(e.clientX, e.clientY);
      if (hit?.partId) {
        emit('selectPart', hit.partId);
        return;
      }
    }

    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = setTimeout(() => {
      autoSpin = true;
    }, 5000);
  };

  wrap.addEventListener('pointerdown', onPointerDown);
  wrap.addEventListener('pointermove', onPointerMove, { passive: true });
  window.addEventListener('pointerup', onPointerUp, { passive: true });

  const onResize = () => {
    if (!renderer || !wrap) return;
    const w = wrap.clientWidth || 640;
    const h = wrap.clientHeight || 420;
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

  let rafId: number | null = null;
  let prevNow = performance.now();
  const tempAnchor = new THREE.Vector3();
  const tempMoved = new THREE.Vector3();

  const animate = (now: number) => {
    rafId = requestAnimationFrame(animate);
    if (!inView || !renderer) return;

    const dt = Math.min(0.08, Math.max(0.001, (now - prevNow) / 1000));
    prevNow = now;
    const t = now * 0.001;

    // 帧率无关指数阻尼 + 0% 精密磁吸锁扣归零（任何帧率下均在 0.6s 内丝滑严丝合缝闭合！）
    const damp = 1.0 - Math.exp(-dt * 8.5);
    curExplode += (targetExplode.value - curExplode) * damp;
    if (targetExplode.value === 0 && curExplode < 0.005) {
      curExplode = 0;
    }

    // 随拆解幅度自适应微推景深，确保双翼猎表壳与悬浮内脏 100% 居中完整入画
    const baseZ = props.compact ? 4.88 : 4.95;
    const explodeZoomOut = 1.0 + curExplode * 0.19;
    camera.position.set(0.04, 0.3 + curExplode * 0.08, (baseZ * explodeZoomOut) / currentAspectFit);
    camera.lookAt(0, 0.01, 0);

    if (!down) {
      velYaw *= 0.92;
      velPitch *= 0.9;
      if (autoSpin && !reducedMotion) {
        // 3/4 黄金观察扇区柔和钟摆漫游，完美展示打开的表壳断面与立体胸腹机芯
        const gentleSway = Math.sin(t * 0.45) * 0.46 - 0.18;
        targetYaw += (gentleSway - targetYaw) * 0.016;
      } else {
        targetYaw += velYaw;
      }
      targetPitch += velPitch;
    }

    curYaw += (targetYaw - curYaw) * 0.09;
    curPitch += (targetPitch - curPitch) * 0.09;

    pigRoot.rotation.y = curYaw;
    pigRoot.rotation.x = curPitch;

    const breathWave = reducedMotion ? 0 : Math.sin(t * 2.2);
    pigRoot.position.y = breathWave * 0.011;

    // 两段式钟表级分相爆炸曲线：
    // Phase 1 (0 -> 50%): 双开猎表壳率先滑开，展露中央完好组装的立体骨骼与全套内脏总成！
    // Phase 2 (35% -> 100%): 胸肋骨笼上抬，心、肺、肝、胃、螺旋结肠、大脑、双肾沿同轴导轨分层悬浮！
    const shellStage =
      smoothstep(0.0, 0.52, curExplode) * 0.72 + smoothstep(0.52, 1.0, curExplode) * 0.28;
    const organStage = smoothstep(0.34, 1.0, curExplode);
    const showInternals = curExplode > 0.032;

    cavityWarmLight.intensity = smoothstep(0.05, 0.45, curExplode) * 1.45;

    const alertSet = new Set(props.alertParts || []);
    const hasAnyAlert = alertSet.size > 0;
    const redPulse = 0.36 + (Math.sin(t * 5.2) * 0.5 + 0.5) * 0.64;

    // 真实双峰生理心跳节律 (74 BPM Systole-Diastole Lub-Dub)
    const beatPhase = (t * 1.23) % 1.0;
    const systole =
      Math.exp(-Math.pow((beatPhase - 0.14) / 0.055, 2)) +
      0.55 * Math.exp(-Math.pow((beatPhase - 0.30) / 0.065, 2));
    const heartScale = reducedMotion ? 1.0 : 1.0 + systole * 0.065;
    const lungScale = reducedMotion ? 1.0 : 1.0 + breathWave * 0.032;

    const pinAttr = pinLinesGeo?.getAttribute('position') as THREE.BufferAttribute | undefined;
    const dotAttr = pinDotsGeo?.getAttribute('position') as THREE.BufferAttribute | undefined;
    let pinCursor = 0;

    // 更新 8 块实心封边真猪外壳（近侧双翼猎表壳伴随优雅外翻倾角，100% 让出胸腹内脏视野！）
    for (const sEntry of shellEntries) {
      sEntry.mesh.position.copy(sEntry.explodeVec).multiplyScalar(shellStage);
      if (sEntry.key === 'thorax_L' || sEntry.key === 'abdomen_L') {
        sEntry.mesh.rotation.x = shellStage * 0.44;
      } else if (sEntry.key === 'thorax_R' || sEntry.key === 'abdomen_R') {
        sEntry.mesh.rotation.x = -shellStage * 0.18;
      }

      const isAlert = alertSet.has(sEntry.partId);
      const isSelected = props.selectedPart === sEntry.partId;
      const isHovered = hoveredPart.value === sEntry.partId && !hoveredSubLabel.value;

      if (isAlert) {
        sEntry.mat.color.copy(SHELL_ALERT_TINT);
        sEntry.mat.emissive.copy(SHELL_ALERT_EMISSIVE);
        sEntry.mat.emissiveIntensity = redPulse * 0.52;
      } else if (isSelected || isHovered) {
        // 保持两头乌纯正乌金黑毛与雪白中躯本色，仅微提温润高光，不染绿黑毛！
        sEntry.mat.color.copy(WHITE);
        sEntry.mat.emissive.setHex(0xffffff);
        sEntry.mat.emissiveIntensity = isSelected ? 0.04 : 0.025;
      } else {
        sEntry.mat.color.copy(WHITE);
        sEntry.mat.emissive.copy(BLACK);
        sEntry.mat.emissiveIntensity = 0;
      }

      if (pinAttr && dotAttr) {
        tempAnchor.copy(sEntry.centroid);
        tempMoved.copy(sEntry.centroid).add(sEntry.mesh.position);
        pinAttr.setXYZ(pinCursor * 2, tempAnchor.x, tempAnchor.y, tempAnchor.z);
        pinAttr.setXYZ(pinCursor * 2 + 1, tempMoved.x, tempMoved.y, tempMoved.z);
        dotAttr.setXYZ(pinCursor * 2, tempAnchor.x, tempAnchor.y, tempAnchor.z);
        dotAttr.setXYZ(pinCursor * 2 + 1, tempMoved.x, tempMoved.y, tempMoved.z);
        pinCursor++;
      }
    }

    let lockAnchor: THREE.Vector3 | null = null;
    let lockIsAlert = false;

    // 更新内部 10 大立体骨骼与内脏器官机芯
    for (const oEntry of organEntries) {
      oEntry.mesh.visible = showInternals;
      if (!showInternals) continue;

      oEntry.mesh.position.copy(oEntry.explodeVec).multiplyScalar(organStage);

      // 心脏双峰搏动与双肺呼吸律动（绕自身解剖质心原位缩放）
      if (oEntry.key === 'organ_heart') {
        oEntry.mesh.scale.setScalar(heartScale);
        // 补偿缩放引起的质心微移: pos' = pos + centroid * (1 - s)
        oEntry.mesh.position.addScaledVector(oEntry.centroid, 1.0 - heartScale);
      } else if (oEntry.key === 'organ_lungs') {
        oEntry.mesh.scale.set(1.0 + (lungScale - 1.0) * 0.5, lungScale, lungScale);
        oEntry.mesh.position.y += oEntry.centroid.y * (1.0 - lungScale);
      }

      const isAlert = alertSet.has(oEntry.partId);
      const isSelected = props.selectedPart === oEntry.partId;
      const isDirectHover = hoveredSubLabel.value === oEntry.label;

      if (isAlert) {
        // 异常部位对应的内部器官如红宝石擒纵轮般通透高亮脉冲标红！
        oEntry.mat.color.copy(oEntry.baseColor).lerp(ORGAN_ALERT_COLOR, 0.58);
        oEntry.mat.emissive.copy(ORGAN_ALERT_EMISSIVE);
        oEntry.mat.emissiveIntensity = redPulse * 0.78;
      } else if (isDirectHover) {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(SELECT_EMISSIVE);
        oEntry.mat.emissiveIntensity = 0.34;
      } else if (isSelected) {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(SELECT_EMISSIVE);
        oEntry.mat.emissiveIntensity = 0.18;
      } else {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(BLACK);
        oEntry.mat.emissiveIntensity = 0;
      }

      if (showInternals && (isSelected || (!props.selectedPart && isAlert && !lockAnchor))) {
        // 拆解开启时，3D 靶心光环直接精准锁定在内部核心病灶器官（如心脏、胃肠、大脑）之上！
        if (
          oEntry.key === 'organ_heart' ||
          oEntry.key === 'organ_stomach' ||
          oEntry.key === 'organ_brain' ||
          oEntry.key === 'organ_kidneys' ||
          oEntry.key === 'skeleton_axial' ||
          oEntry.key === 'skeleton_limbs'
        ) {
          lockAnchor = oEntry.centroid.clone().add(oEntry.mesh.position);
          lockIsAlert = isAlert;
        }
      }

      if (pinAttr && dotAttr) {
        tempAnchor.copy(oEntry.centroid);
        tempMoved.copy(oEntry.centroid).add(oEntry.mesh.position);
        pinAttr.setXYZ(pinCursor * 2, tempAnchor.x, tempAnchor.y, tempAnchor.z);
        pinAttr.setXYZ(pinCursor * 2 + 1, tempMoved.x, tempMoved.y, tempMoved.z);
        dotAttr.setXYZ(pinCursor * 2, tempAnchor.x, tempAnchor.y, tempAnchor.z);
        dotAttr.setXYZ(pinCursor * 2 + 1, tempMoved.x, tempMoved.y, tempMoved.z);
        pinCursor++;
      }
    }

    if (pinAttr && dotAttr) {
      pinAttr.needsUpdate = true;
      dotAttr.needsUpdate = true;
    }

    // 闭合状态下若存在选中/告警部位，靶心锚定到外壳解剖中心
    if (!lockAnchor && partCentroidsMap) {
      const targetPid =
        props.selectedPart || (props.alertParts && props.alertParts.length ? props.alertParts[0] : null);
      if (targetPid && partCentroidsMap[targetPid]) {
        const repShell = shellEntries.find((s) => s.partId === targetPid);
        lockAnchor = partCentroidsMap[targetPid].clone();
        if (repShell) lockAnchor.add(repShell.mesh.position);
        lockIsAlert = alertSet.has(targetPid);
      }
    }

    // 更新瑞士制表级同轴导轨与游标分度环
    const horologyAlpha = smoothstep(0.06, 0.36, curExplode);
    horologyGroup.visible = horologyAlpha > 0.01;
    if (horologyGroup.visible) {
      spindleMat.opacity = horologyAlpha * 0.42;
      if (pinLinesMat && pinDotsMat) {
        pinLinesMat.opacity = horologyAlpha * 0.46;
        pinDotsMat.opacity = horologyAlpha * 0.72;
        pinLinesMat.color.setHex(hasAnyAlert ? 0xe11d48 : 0x0d9488);
        pinDotsMat.color.setHex(hasAnyAlert ? 0xff3b30 : 0x10b981);
      }
      vernierRings.forEach((vr, idx) => {
        vr.setOpacity(horologyAlpha, hasAnyAlert);
        if (!reducedMotion) {
          vr.group.rotation.x = t * (idx % 2 === 0 ? 0.22 : -0.18);
        }
      });
    }

    if (lockAnchor) {
      lockRingGroup.visible = true;
      lockRingGroup.position.lerp(lockAnchor, 0.22);
      lockRingGroup.lookAt(camera.position);
      const hex = lockIsAlert ? 0xff3b30 : 0x10b981;
      (innerLockRing.material as THREE.MeshBasicMaterial).color.setHex(hex);
      (outerLockRing.material as THREE.MeshBasicMaterial).color.setHex(hex);
      innerLockRing.scale.setScalar(0.92 + Math.sin(t * 4.2) * 0.08);
      outerLockRing.rotation.z = t * 1.5;
    } else {
      lockRingGroup.visible = false;
    }

    scanRing.scale.setScalar(0.985 + Math.sin(t * 1.8) * 0.015);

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
    <!-- 悬停外壳或单颗立体内脏的苹果液态玻璃精密浮标 -->
    <Transition
      enter-active-class="transition duration-200 ease-apple-spring"
      enter-from-class="opacity-0 scale-90 translate-y-1"
      enter-to-class="opacity-100 scale-100 translate-y-0"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0 scale-95"
    >
      <div
        v-if="hoveredPart"
        class="pointer-events-none absolute top-3 left-1/2 -translate-x-1/2 z-20 apple-pill !py-1.5 !px-3.5 text-[11px] whitespace-nowrap"
      >
        <span
          class="w-2 h-2 rounded-full shrink-0"
          :class="alertParts.includes(hoveredPart) ? 'bg-[#FF3B30] animate-ping' : 'bg-[#34C759]'"
        ></span>
        <span class="font-semibold text-[#1D1D1F]">
          {{ PIG_ANATOMY_PARTS.find((p) => p.id === hoveredPart)?.name }}
        </span>
        <span v-if="hoveredSubLabel" class="text-[#0F766E] font-medium">
          · {{ hoveredSubLabel }}
        </span>
        <span class="text-[#6E6E73]">· 点击锁定</span>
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
