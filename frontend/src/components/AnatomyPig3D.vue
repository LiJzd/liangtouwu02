<script lang="ts">
import * as THREE from 'three';
import { assetUrl } from '../utils';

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

export type DiagnosisViewMode = 'blueprint' | 'living' | 'xray' | 'horology';

export interface ProjectedAnchor {
  key: string;
  partId: PigPartId;
  label: string;
  enLabel: string;
  nx: number; // 0..1 screen X
  ny: number; // 0..1 screen Y
  side: 'left' | 'right';
  isAlert: boolean;
  visible: boolean;
}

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
    sensor: 'RFID 超高频耳标 + 红外热成像',
    metricLabel: '实时耳根体温',
    metricValue: '38.6 °C',
    normalRange: '38.0 – 39.5 °C',
    desc: '内嵌扫描颅骨、下颌齿列与双半球沟回大脑，稽留高热时触发红宝石预警。',
  },
  {
    id: 'thorax',
    name: '心肺血管胸腔机芯',
    shortName: '心肺胸腔',
    enName: 'CARDIOPULMONARY ENGINE',
    sensor: '声学咳嗽阵列 + 胸廓视觉监测',
    metricLabel: '呼吸 / 心率耦合',
    metricValue: '22 /MIN · 74 BPM',
    normalRange: '18 – 30 次/分',
    desc: '15 对肋骨笼护卫下的双峰搏动心脏、主干动静脉网、环状气管与六叶双肺。',
  },
  {
    id: 'dorsal',
    name: '玉雪背膘与中轴脊柱',
    shortName: '雪白背膘',
    enName: 'DORSAL & VERTEBRAL AXIS',
    sensor: '双目深度相机 3D 点云估重',
    metricLabel: 'Gompertz 背膘厚',
    metricValue: '24.8 mm',
    normalRange: '22.0 – 28.0 mm',
    desc: '金华两头乌标志性玉雪中躯，下方贯穿全段颈胸腰骶尾椎与中枢脊髓束。',
  },
  {
    id: 'abdomen',
    name: '肝胆胃脾与螺旋结肠',
    shortName: '肝胃肠道',
    enName: 'HEPATIC & SPIRAL COLON',
    sensor: '精准饲喂站采食 + 饮水流量计',
    metricLabel: '日采食 / 料肉比',
    metricValue: '2.48 kg/日',
    normalRange: 'FCR 1.5:1',
    desc: '精密咬合四叶穹窿肝脏、J型胃囊、脾脏及生猪特有的圆锥螺旋结肠团。',
  },
  {
    id: 'limbs',
    name: '肩胛骨盆与四肢偶蹄',
    shortName: '肩胛四肢',
    enName: 'APPENDICULAR SKELETON',
    sensor: 'Pose AI 步态关键点追踪',
    metricLabel: '步态对称度',
    metricValue: '96.4 PT',
    normalRange: '≥ 85 PT',
    desc: '完整配准肩胛骨、髋骨骨盆、肱骨、股骨、胫腓骨与分趾偶蹄关节。',
  },
  {
    id: 'caudal',
    name: '乌金丰臀与双肾泌尿系',
    shortName: '乌金尾臀',
    enName: 'CAUDAL & RENAL SYSTEM',
    sensor: '行为姿态识别 + 饮水代谢监测',
    metricLabel: '活跃与代谢态',
    metricValue: 'NOMINAL',
    normalRange: '无应激 / 脱水',
    desc: '外覆乌金圆臀，内藏左右对称蚕豆双肾、双侧输尿管与盆腔膀胱总成。',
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
  visceraAlbedo: THREE.Texture;
  visceraNormal: THREE.Texture;
}

let sharedAssetPromise: Promise<CachedPigAsset> | null = null;

function loadTex(
  url: string,
  opts: { srgb?: boolean; flipY?: boolean; repeat?: number } = {},
): Promise<THREE.Texture> {
  return new Promise((resolve, reject) => {
    new THREE.TextureLoader().load(
      url,
      (tex) => {
        tex.flipY = opts.flipY ?? false;
        tex.colorSpace = opts.srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
        tex.anisotropy = 8;
        if (opts.repeat) {
          tex.wrapS = THREE.RepeatWrapping;
          tex.wrapT = THREE.RepeatWrapping;
          tex.repeat.set(opts.repeat, opts.repeat);
        } else {
          tex.wrapS = THREE.ClampToEdgeWrapping;
          tex.wrapT = THREE.ClampToEdgeWrapping;
        }
        tex.needsUpdate = true;
        resolve(tex);
      },
      undefined,
      reject,
    );
  });
}

export function loadRealJinhuaPigAsset(): Promise<CachedPigAsset> {
  if (sharedAssetPromise) return sharedAssetPromise;

  sharedAssetPromise = (async () => {
    const [metaResp, binResp, skinTexture, roughnessTexture, visceraAlbedo, visceraNormal] =
      await Promise.all([
        fetch(assetUrl('models/jinhua_pig_meta.json')),
        fetch(assetUrl('models/jinhua_pig_3d.bin')),
        loadTex(assetUrl('models/jinhua_pig_skin.jpg'), { srgb: true, flipY: false }),
        loadTex(assetUrl('models/jinhua_pig_roughness.jpg'), { srgb: false, flipY: false }),
        loadTex(assetUrl('models/viscera_albedo.jpg'), { srgb: true, flipY: true, repeat: 2.5 }),
        loadTex(assetUrl('models/viscera_normal.jpg'), { srgb: false, flipY: true, repeat: 2.5 }),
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
      const nrmArr = new Float32Array(arrayBuffer, info.normal.offset, info.normal.count);
      // 净化扫描网格简化残留的零长度法线顶点，彻底杜绝 WebGL normalize(0)=NaN 传染全屏 Bloom 帧缓冲！
      for (let i = 0; i < nrmArr.length; i += 3) {
        const nx = nrmArr[i];
        const ny = nrmArr[i + 1];
        const nz = nrmArr[i + 2];
        const lenSq = nx * nx + ny * ny + nz * nz;
        if (!(lenSq > 1e-6)) {
          nrmArr[i] = 0;
          nrmArr[i + 1] = 1;
          nrmArr[i + 2] = 0;
        }
      }
      geo.setAttribute('normal', new THREE.BufferAttribute(nrmArr, 3));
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
      const nrmArr = new Float32Array(arrayBuffer, info.normal.offset, info.normal.count);
      // 净化扫描网格简化残留的零长度法线顶点，彻底杜绝 WebGL normalize(0)=NaN 传染全屏 Bloom 帧缓冲！
      for (let i = 0; i < nrmArr.length; i += 3) {
        const nx = nrmArr[i];
        const ny = nrmArr[i + 1];
        const nz = nrmArr[i + 2];
        const lenSq = nx * nx + ny * ny + nz * nz;
        if (!(lenSq > 1e-6)) {
          nrmArr[i] = 0;
          nrmArr[i + 1] = 1;
          nrmArr[i + 2] = 0;
        }
      }
      geo.setAttribute('normal', new THREE.BufferAttribute(nrmArr, 3));
      if (info.uv) {
        geo.setAttribute(
          'uv',
          new THREE.BufferAttribute(
            new Float32Array(arrayBuffer, info.uv.offset, info.uv.count),
            2,
          ),
        );
      }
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

      organs.push({
        key,
        partId: info.partId as PigPartId,
        system: info.system as Exclude<AnatomySystemId, 'skin'>,
        label: info.label as string,
        latin: info.latin as string,
        style: info.style as OrganStyle,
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
      visceraAlbedo,
      visceraNormal,
    };
  })().catch((err) => {
    sharedAssetPromise = null;
    throw err;
  });

  return sharedAssetPromise;
}
</script>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';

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
    scrollProgress?: number; // 0..1 滚轮叙事驱动进度（Prägen 级镜头旋转与层析联动）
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
    hideInternalTooltip?: boolean;
  }>(),
  {
    exploded: false,
    explodeProgress: undefined,
    scrollProgress: undefined,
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
    hideInternalTooltip: false,
  },
);

const emit = defineEmits<{
  (e: 'selectPart', partId: PigPartId): void;
  (e: 'selectOrgan', payload: { key: string; partId: PigPartId; label: string; latin: string }): void;
  (e: 'anchorsUpdate', anchors: ProjectedAnchor[]): void;
  (e: 'update:exploded', val: boolean): void;
}>();

const wrapRef = ref<HTMLDivElement | null>(null);
const webglReady = ref(false);
const modelLoaded = ref(false);
const hoveredInfo = ref<{ partId: PigPartId; label: string } | null>(null);
const fallbackImgUrl = assetUrl('models/jinhua_pig_cutout.png');

const effectiveExplode = computed(() => {
  if (typeof props.scrollProgress === 'number') {
    // 滚轮 0..0.18 为活体，0.18..0.52 进入蓝宝石骨骼透视，0.52..1.0 进入精密机芯全爆炸！
    return Math.max(0, Math.min(1, (props.scrollProgress - 0.14) / 0.82));
  }
  if (typeof props.explodeProgress === 'number') {
    return Math.max(0, Math.min(1, props.explodeProgress));
  }
  return props.exploded ? 0.88 : 0;
});

const effectiveMode = computed<DiagnosisViewMode>(() => {
  if (props.viewMode) return props.viewMode;
  const ex = effectiveExplode.value;
  if (ex <= 0.02) return 'living';
  if (ex <= 0.46) return 'xray';
  return 'horology';
});

let cleanupFn: (() => void) | null = null;
let syncStateFn: (() => void) | null = null;
let resetCameraFn: (() => void) | null = null;
let isUnmounted = false;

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

function classifyOuterPointToPart(localPt: THREE.Vector3): PigPartId {
  if (localPt.x > 0.46) return 'head';
  if (localPt.x < -0.76 && localPt.y > -0.22) return 'caudal';
  if (localPt.y < -0.26) return 'limbs';
  if (localPt.y > 0.24) return 'dorsal';
  if (localPt.x > 0.02) return 'thorax';
  return 'abdomen';
}

/**
 * 自定义 GLSL 瑞士蓝宝石表镜边缘光与工程线框扫描着色器 (Zero Center Fog, Pure Sapphire Rim!)
 * 中心正对视线处 alpha=0 (100% 清澈显露内部骨雕 AO 与红宝石脏器)，轮廓掠射角处折射冷银冰晶高光！
 */
function createSapphireCrystalShader(darkMode: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uTime: { value: 0 },
      uIntensity: { value: darkMode ? 0.85 : 0.55 },
      uRimColor: { value: new THREE.Color(darkMode ? '#93C5FD' : '#0284C7') },
      uScanColor: { value: new THREE.Color(darkMode ? '#E2E8F0' : '#0F172A') },
      uBlueprintMix: { value: 0 },
      uGridFade: { value: 1.0 },
    },
    vertexShader: `
      varying vec3 vNormalView;
      varying vec3 vPosView;
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
        vPosView = -mvPos.xyz;
        vNormalView = normalize(normalMatrix * normal);
        gl_Position = projectionMatrix * mvPos;
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform float uIntensity;
      uniform vec3 uRimColor;
      uniform vec3 uScanColor;
      uniform float uBlueprintMix;
      uniform float uGridFade;
      varying vec3 vNormalView;
      varying vec3 vPosView;
      varying vec3 vLocalPos;

      void main() {
        vec3 N = normalize(vNormalView + vec3(0.0, 0.0, 1e-5));
        vec3 V = normalize(vPosView + vec3(0.0, 0.0, 1e-5));
        float ndotv = clamp(abs(dot(N, V)), 0.0, 1.0);

        // 刀锋般锐利的蓝宝石水晶菲涅尔轮廓光 (中心 0.0 零雾化！)
        float fresnel = pow(1.0 - ndotv, 4.0);

        // 精密建筑等高线微网格 (机芯全爆炸时自动淡出网格，凸显内部骨雕与脏器纯粹感)
        float gridX = smoothstep(0.972, 0.996, abs(sin(vLocalPos.x * 26.0)));
        float gridY = smoothstep(0.978, 0.996, abs(sin(vLocalPos.y * 26.0)));
        float contour = max(gridX, gridY) * (0.05 * uGridFade + 0.55 * uBlueprintMix);

        // 缓慢流淌的微米激光扫描波
        float scanPos = sin(uTime * 0.75) * 1.35;
        float scanLine = exp(-pow((vLocalPos.x - scanPos) / 0.06, 2.0)) * 0.22 * uGridFade;

        float alpha = clamp((fresnel * 0.82 + contour + scanLine * fresnel * 2.2) * uIntensity, 0.0, 0.85);
        vec3 col = mix(uRimColor, uScanColor, clamp(scanLine * 2.0 + uBlueprintMix * 0.5, 0.0, 1.0));
        gl_FragColor = vec4(col * (0.45 + alpha * 1.15), alpha);
      }
    `,
    transparent: true,
    depthWrite: false,
    blending: darkMode ? THREE.AdditiveBlending : THREE.NormalBlending,
    side: THREE.FrontSide,
  });
}

/**
 * 奢华制表/博物馆塑化标本级低饱和高质感 PBR 材质
 * 注意：采用预烘焙三维体素 AO 顶点色 + 标量微血管/浆膜粗糙度调制贴图，
 * 彻底杜绝柱面 UV 接缝处片元偏导 dFdx(vUv)=0 引发的切线空间 NaN 泛光黑屏！
 */
function createLuxuryOrganMaterial(
  style: OrganStyle,
  visceraAlbedo: THREE.Texture,
  _visceraNormal: THREE.Texture,
): {
  mat: THREE.MeshPhysicalMaterial;
  baseColor: THREE.Color;
} {
  if (style === 'bone') {
    // 159 块真实扫描骨骼：自带预烘焙骨缝凹槽与体素 AO 顶点色，叠加暖铂金骨瓷清漆高光
    const baseColor = new THREE.Color('#FFFDF9');
    const mat = new THREE.MeshPhysicalMaterial({
      color: baseColor.clone(),
      vertexColors: true,
      roughness: 0.34,
      metalness: 0.14,
      clearcoat: 0.42,
      clearcoatRoughness: 0.2,
    });
    return { mat, baseColor };
  }

  const presets: Record<
    Exclude<OrganStyle, 'bone'>,
    {
      hex: string;
      roughness: number;
      metalness: number;
      clearcoat: number;
      useVesselMap: boolean;
    }
  > = {
    heart: {
      hex: '#9E1B32', // 深勃艮第动脉心肌红宝石色
      roughness: 0.24,
      metalness: 0.08,
      clearcoat: 0.94,
      useVesselMap: true,
    },
    vein: {
      hex: '#2563EB', // 皇家钴蓝腔静脉支干
      roughness: 0.26,
      metalness: 0.22,
      clearcoat: 0.86,
      useVesselMap: false,
    },
    lung: {
      hex: '#B86B77', // 沉稳灰玫瑰塑化肺叶质感 + 微血管小叶网纹
      roughness: 0.34,
      metalness: 0.05,
      clearcoat: 0.72,
      useVesselMap: true,
    },
    trachea: {
      hex: '#DBD5CA', // 冷调软骨环钛灰象牙色
      roughness: 0.28,
      metalness: 0.16,
      clearcoat: 0.65,
      useVesselMap: false,
    },
    liver: {
      hex: '#6E1E2A', // 醇厚黑樱桃绛红镜面肝包膜
      roughness: 0.18,
      metalness: 0.08,
      clearcoat: 0.98,
      useVesselMap: true,
    },
    stomach: {
      hex: '#B47D70', // 温润暖古铜肌胃壁
      roughness: 0.28,
      metalness: 0.06,
      clearcoat: 0.82,
      useVesselMap: true,
    },
    intestine: {
      hex: '#AD786E', // 博物馆塑化级沉稳暖玫瑰褐螺旋结肠质感
      roughness: 0.28,
      metalness: 0.06,
      clearcoat: 0.84,
      useVesselMap: true,
    },
    brain: {
      hex: '#CCA0A4', // 细腻冷粉灰皮质层 + 脊髓香槟丝泽
      roughness: 0.3,
      metalness: 0.08,
      clearcoat: 0.78,
      useVesselMap: true,
    },
    kidney: {
      hex: '#7F2330', // 深暗红肾皮质
      roughness: 0.22,
      metalness: 0.08,
      clearcoat: 0.9,
      useVesselMap: true,
    },
  };

  const cfg = presets[style];
  const baseColor = new THREE.Color(cfg.hex);
  const mat = new THREE.MeshPhysicalMaterial({
    color: baseColor.clone(),
    vertexColors: true,
    map: cfg.useVesselMap ? visceraAlbedo : null,
    roughnessMap: cfg.useVesselMap ? visceraAlbedo : null,
    roughness: cfg.roughness,
    metalness: cfg.metalness,
    clearcoat: cfg.clearcoat,
    clearcoatRoughness: 0.11,
  });
  return { mat, baseColor };
}

watch(
  () => [
    props.exploded,
    props.explodeProgress,
    props.scrollProgress,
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
  isUnmounted = false;

  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const initW = wrap.clientWidth || 720;
  const initH = wrap.clientHeight || 480;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  renderer.setPixelRatio(dpr);
  renderer.setSize(initW, initH);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = props.darkTheater ? 1.06 : 1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  wrap.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(26, initW / Math.max(1, initH), 0.1, 100);

  let currentAspectFit = 1.0;
  const updateCameraAspect = (w: number, h: number) => {
    const aspect = w / Math.max(1, h);
    camera.aspect = aspect;
    currentAspectFit = Math.max(0.38, Math.min(1.08, aspect / 1.42));
    camera.updateProjectionMatrix();
  };
  updateCameraAspect(initW, initH);

  // 电影级后处理管线：仅对超阈值高光与红宝石病灶核心施加克制微辉光 (threshold=0.98 杜绝白毛雾化过曝！)
  let composer: EffectComposer | null = null;
  let bloomPass: UnrealBloomPass | null = null;
  if (props.darkTheater) {
    scene.background = new THREE.Color('#0A0C10');
    composer = new EffectComposer(renderer);
    composer.setPixelRatio(dpr);
    composer.setSize(initW, initH);
    composer.addPass(new RenderPass(scene, camera));
    bloomPass = new UnrealBloomPass(new THREE.Vector2(initW, initH), 0.14, 0.32, 0.98);
    composer.addPass(bloomPass);
    composer.addPass(new OutputPass());
  }

  // 奢侈品腕表摄影棚级高反差戏剧布光 (Chiaroscuro Lighting — 极低环境光 + 锐利主光 + 双色刀锋轮廓逆光！)
  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  scene.environmentIntensity = props.darkTheater ? 0.24 : 0.42;

  const hemiLight = new THREE.HemisphereLight(
    0xf8fafc,
    props.darkTheater ? 0x090d14 : 0xcbd5e1,
    props.darkTheater ? 0.32 : 0.78,
  );
  scene.add(hemiLight);

  // 主雕塑顶侧聚光灯：雕刻强烈的立体明暗交界线与骨缝深影，同时保证雪白背毛层次分明不过曝
  const keyLight = new THREE.DirectionalLight(0xfffaf0, props.darkTheater ? 1.88 : 1.75);
  keyLight.position.set(2.8, 5.2, 3.6);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.bias = -0.0005;
  scene.add(keyLight);

  // 左后方冰银蓝刀锋轮廓光 (勾勒头骨、脊柱棘突与表皮边缘)
  const coolRimLight = new THREE.DirectionalLight(0x93c5fd, props.darkTheater ? 1.65 : 0.95);
  coolRimLight.position.set(-4.2, 2.6, -3.8);
  scene.add(coolRimLight);

  // 右下方微暖香槟金反射补光 (赋予心脏与肝脏底部温润次表面血色反光)
  const warmBounceLight = new THREE.DirectionalLight(0xfde68a, props.darkTheater ? 0.62 : 0.35);
  warmBounceLight.position.set(2.2, -3.0, -2.0);
  scene.add(warmBounceLight);

  // 极简克制的地面径向消隐暗影台（绝不画俗气的绿圈！）
  const floorGroup = new THREE.Group();
  floorGroup.position.y = -0.855;
  scene.add(floorGroup);

  const ringLineGeo = new THREE.BufferGeometry();
  const ringPts: number[] = [];
  for (let i = 0; i <= 128; i++) {
    const a = (i / 128) * Math.PI * 2;
    ringPts.push(Math.cos(a) * 1.65, 0, Math.sin(a) * 0.95);
  }
  ringLineGeo.setAttribute('position', new THREE.Float32BufferAttribute(ringPts, 3));
  const ringLineMat = new THREE.LineBasicMaterial({
    color: props.darkTheater ? 0x334155 : 0x94a3b8,
    transparent: true,
    opacity: props.darkTheater ? 0.28 : 0.22,
  });
  floorGroup.add(new THREE.Line(ringLineGeo, ringLineMat));

  const pigRoot = new THREE.Group();
  scene.add(pigRoot);

  // 内部病灶红宝石点光源（当某颗器官异常时，从胸腹腔内部透出柔和绯红次表面血光照明邻近肋骨！）
  const rubyInternalLight = new THREE.PointLight(0xff1e38, 0, 1.6);
  pigRoot.add(rubyInternalLight);

  const sapphireMat = createSapphireCrystalShader(props.darkTheater);
  const extraDisposables: Array<{ dispose: () => void }> = [ringLineGeo, ringLineMat, sapphireMat];

  interface ShellEntry {
    key: 'shell_left' | 'shell_right';
    solidMesh: THREE.Mesh;
    crystalMesh: THREE.Mesh;
    solidMat: THREE.MeshPhysicalMaterial;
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
    microExplode: THREE.Vector3;
  }

  const shellEntries: ShellEntry[] = [];
  const organEntries: OrganEntry[] = [];

  // 精密拉丝钛丝爆炸轴线 (连接分离的器官质心与原解剖锚点)
  let pinLinesGeo: THREE.BufferGeometry | null = null;
  let pinLinesMat: THREE.LineBasicMaterial | null = null;
  let pinMesh: THREE.LineSegments | null = null;

  // 需要实时投射输出 2D 屏幕坐标供 Prägen 风格 `[+]` 水平引线浮动字追踪的核心结构表
  const CALLOUT_DEFS: Array<{
    key: string;
    label: string;
    enLabel: string;
    side: 'left' | 'right';
  }> = [
    { key: 'skel_skull', label: '颅骨与热感中枢', enLabel: 'CRANIUM & NEURAL', side: 'right' },
    { key: 'organ_lungs', label: '左右六叶呼吸双肺', enLabel: 'PULMONARY LOBES', side: 'right' },
    { key: 'organ_heart', label: '搏动心脏与主动脉', enLabel: 'COR & AORTIC ARCH', side: 'right' },
    { key: 'skel_axial', label: '15对胸肋与中轴脊柱', enLabel: 'THORACIC RIBCAGE', side: 'left' },
    { key: 'organ_liver', label: '四叶穹窿肝脏', enLabel: 'HEPATIC DOME', side: 'left' },
    { key: 'organ_intestines', label: '圆锥螺旋结肠团', enLabel: 'SPIRAL COLON', side: 'left' },
    { key: 'organ_kidneys', label: '腰部蚕豆双肾', enLabel: 'RENAL SYSTEM', side: 'left' },
  ];

  try {
    const asset = await loadRealJinhuaPigAsset();
    if (isUnmounted) {
      extraDisposables.forEach((d) => d.dispose());
      composer?.dispose();
      envTex.dispose();
      pmrem.dispose();
      try {
        renderer.forceContextLoss();
        renderer.domElement.remove();
      } catch {
        // ignore
      }
      renderer.dispose();
      return;
    }

    for (const sSpec of asset.shells) {
      const solidMat = new THREE.MeshPhysicalMaterial({
        map: asset.skinTexture,
        roughnessMap: asset.roughnessTexture,
        vertexColors: Boolean(sSpec.geometry.getAttribute('color')),
        color: new THREE.Color('#FFFFFF'),
        roughness: 0.68,
        metalness: 0.02,
        sheen: 0.14,
        sheenRoughness: 0.68,
        sheenColor: new THREE.Color('#CBD5E1'),
        clearcoat: 0.08,
        clearcoatRoughness: 0.35,
        side: THREE.DoubleSide,
      });

      const solidMesh = new THREE.Mesh(sSpec.geometry, solidMat);
      solidMesh.castShadow = true;
      solidMesh.receiveShadow = true;
      solidMesh.userData = { isShell: true };
      pigRoot.add(solidMesh);

      const crystalMesh = new THREE.Mesh(sSpec.geometry, sapphireMat);
      crystalMesh.visible = false;
      crystalMesh.renderOrder = 4;
      pigRoot.add(crystalMesh);

      shellEntries.push({
        key: sSpec.key,
        solidMesh,
        crystalMesh,
        solidMat,
      });
    }

    for (const oSpec of asset.organs) {
      const { mat, baseColor } = createLuxuryOrganMaterial(
        oSpec.style,
        asset.visceraAlbedo,
        asset.visceraNormal,
      );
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
        microExplode: oSpec.microExplode.clone(),
      });
    }

    pinLinesGeo = new THREE.BufferGeometry();
    pinLinesGeo.setAttribute(
      'position',
      new THREE.BufferAttribute(new Float32Array(organEntries.length * 2 * 3), 3),
    );
    pinLinesMat = new THREE.LineBasicMaterial({
      color: 0x94a3b8,
      transparent: true,
      opacity: 0,
      depthWrite: false,
    });
    pinMesh = new THREE.LineSegments(pinLinesGeo, pinLinesMat);
    pigRoot.add(pinMesh);
    extraDisposables.push(pinLinesGeo, pinLinesMat);

    modelLoaded.value = true;
  } catch (err) {
    console.error('[AnatomyPig3D] 加载 v4.0 电影级 AO 解剖资产失败:', err);
  }

  const PART_ANGLES: Record<PigPartId, { yaw: number; pitch: number }> = {
    head: { yaw: -0.58, pitch: 0.1 },
    thorax: { yaw: -0.52, pitch: 0.14 },
    dorsal: { yaw: -0.38, pitch: 0.24 },
    abdomen: { yaw: -0.44, pitch: 0.12 },
    limbs: { yaw: -0.48, pitch: -0.02 },
    caudal: { yaw: 0.42, pitch: 0.14 },
  };

  const initSp = typeof props.scrollProgress === 'number'
    ? Math.max(0, Math.min(1, props.scrollProgress))
    : null;
  let curExplode = effectiveExplode.value;
  let curYaw = initSp !== null ? -0.22 - smoothstep(0.08, 0.85, initSp) * 0.48 : -0.35;
  let curPitch = initSp !== null ? 0.05 + smoothstep(0.15, 0.85, initSp) * 0.16 : 0.08;
  let userYawOffset = 0;
  let userPitchOffset = 0;
  let targetYaw = curYaw;
  let targetPitch = curPitch;
  let mouseNormX = 0;
  let mouseNormY = 0;
  let zoomDistMul = 1.0;
  let targetZoomMul = 1.0;
  const curLookAt = new THREE.Vector3(0, -0.02, 0);
  const targetLookAt = new THREE.Vector3(0, -0.02, 0);
  let autoSpin = !props.darkTheater;
  let idleTimer: ReturnType<typeof setTimeout> | null = null;

  resetCameraFn = () => {
    userYawOffset = 0;
    userPitchOffset = 0;
    targetYaw = -0.42;
    targetPitch = 0.12;
    targetZoomMul = 1.0;
    targetLookAt.set(0, -0.02, 0);
  };

  syncStateFn = () => {
    const gScale = Math.max(0.75, Math.min(1.15, props.growthScale || 1));
    pigRoot.scale.setScalar(gScale);

    if (props.focusedOrganKey) {
      const targetOrg = organEntries.find((o) => o.key === props.focusedOrganKey);
      if (targetOrg) {
        autoSpin = false;
        targetYaw = PART_ANGLES[targetOrg.partId]?.yaw ?? -0.5;
        targetPitch = PART_ANGLES[targetOrg.partId]?.pitch ?? 0.14;
        targetZoomMul = 0.78;
        return;
      }
    }

    targetZoomMul = 1.0;
    targetLookAt.set(0, -0.02, 0);

    if (typeof props.scrollProgress !== 'number' && props.selectedPart && PART_ANGLES[props.selectedPart]) {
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

    const solidShells = shellEntries.filter((s) => s.solidMesh.visible).map((s) => s.solidMesh);
    if (solidShells.length > 0) {
      const sHits = raycaster.intersectObjects(solidShells, false);
      if (sHits.length > 0) {
        invRootMat.copy(pigRoot.matrixWorld).invert();
        localHitPt.copy(sHits[0].point).applyMatrix4(invRootMat);
        const pid = classifyOuterPointToPart(localHitPt);
        const pMeta = PIG_ANATOMY_PARTS.find((p) => p.id === pid);
        return {
          organKey: null,
          partId: pid,
          label: pMeta?.name || pid,
          latin: pMeta?.enName || '',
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
    try {
      wrap.setPointerCapture(e.pointerId);
    } catch {
      // ignore
    }
  };

  const onPointerMove = (e: PointerEvent) => {
    const rect = wrap.getBoundingClientRect();
    if (rect.width && rect.height) {
      mouseNormX = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      mouseNormY = ((e.clientY - rect.top) / rect.height) * 2 - 1;
    }

    if (down) {
      const dx = e.clientX - lx;
      const dy = e.clientY - ly;
      if (Math.abs(dx) + Math.abs(dy) > 4) moved = true;
      lx = e.clientX;
      ly = e.clientY;
      if (moved) {
        if (typeof props.scrollProgress === 'number') {
          userYawOffset += dx * 0.0085;
          userPitchOffset = Math.max(-0.4, Math.min(0.45, userPitchOffset + dy * 0.006));
        } else {
          targetYaw += dx * 0.0085;
          targetPitch = Math.max(-0.45, Math.min(0.62, targetPitch + dy * 0.006));
        }
      }
      return;
    }

    const hit = pickAt(e.clientX, e.clientY);
    hoveredInfo.value = hit ? { partId: hit.partId, label: hit.label } : null;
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
            latin: hit.latin,
          });
        }
        return;
      }
    }
  };

  const onWheel = (e: WheelEvent) => {
    // 若由外部滚轮叙事容器驱动 (scrollProgress)，不拦截原生滚轮以便丝滑驱动章节推进！
    if (!props.enableZoom || typeof props.scrollProgress === 'number') return;
    e.preventDefault();
    targetZoomMul = Math.max(0.48, Math.min(1.5, targetZoomMul + e.deltaY * 0.0009));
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
    composer?.setSize(w, h);
    bloomPass?.setSize(w, h);
  };
  window.addEventListener('resize', onResize, { passive: true });
  let ro: ResizeObserver | null = null;
  if (typeof ResizeObserver !== 'undefined') {
    ro = new ResizeObserver(() => onResize());
    ro.observe(wrap);
  }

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

  const RUBY_ALERT_COLOR = new THREE.Color('#E11D48');
  const RUBY_EMISSIVE = new THREE.Color('#BE123C');
  const GOLD_FOCUS_EMISSIVE = new THREE.Color('#64748B');
  const BLACK = new THREE.Color('#000000');

  let rafId: number | null = null;
  let prevNow = performance.now();
  let frameCounter = 0;
  const tempA = new THREE.Vector3();
  const tempB = new THREE.Vector3();
  const projVec = new THREE.Vector3();

  const animate = (now: number) => {
    rafId = requestAnimationFrame(animate);
    if (!inView || !renderer) return;

    const dt = Math.min(0.08, Math.max(0.001, (now - prevNow) / 1000));
    prevNow = now;
    const t = now * 0.001;
    const damp = 1.0 - Math.exp(-dt * 7.5);

    sapphireMat.uniforms.uTime.value = t;

    const mode = effectiveMode.value;
    const targetEx =
      mode === 'living' || mode === 'blueprint'
        ? 0
        : mode === 'xray'
          ? Math.min(0.32, Math.max(0.15, effectiveExplode.value))
          : Math.max(0.42, effectiveExplode.value);

    curExplode += (targetEx - curExplode) * damp;
    if (targetEx === 0 && curExplode < 0.004) curExplode = 0;

    // Prägen Hätlen 式滚轮驱动黄金角度运镜：从侧身雕塑 (-0.24 rad) 丝滑转向最具机械纵深感的 42° 腕表爆炸斜角 (-0.68 rad)！
    if (typeof props.scrollProgress === 'number' && !props.focusedOrganKey) {
      const sp = Math.max(0, Math.min(1, props.scrollProgress));
      const choreoYaw = -0.22 - smoothstep(0.08, 0.85, sp) * 0.48 + userYawOffset;
      const choreoPitch = 0.05 + smoothstep(0.15, 0.85, sp) * 0.16 + userPitchOffset;
      targetYaw = choreoYaw;
      targetPitch = choreoPitch;
    } else if (!down && autoSpin && !reducedMotion) {
      targetYaw += (Math.sin(t * 0.38) * 0.36 - 0.28 - targetYaw) * 0.015;
    }

    // 叠加上细腻克制的鼠标微视差镜头呼吸 (Mouse Parallax Sway)
    const parallaxYaw = reducedMotion ? 0 : mouseNormX * 0.045;
    const parallaxPitch = reducedMotion ? 0 : mouseNormY * 0.028;

    curYaw += (targetYaw + parallaxYaw - curYaw) * damp;
    curPitch += (targetPitch + parallaxPitch - curPitch) * damp;
    pigRoot.rotation.y = curYaw;
    pigRoot.rotation.x = curPitch;

    zoomDistMul += (targetZoomMul - zoomDistMul) * damp;

    if (props.focusedOrganKey) {
      const fOrg = organEntries.find((o) => o.key === props.focusedOrganKey);
      if (fOrg) {
        tempA.copy(fOrg.centroid).add(fOrg.mesh.position);
        targetLookAt.copy(tempA).multiplyScalar(0.5);
      }
    }
    curLookAt.lerp(targetLookAt, damp);

    const baseZ = props.compact ? 5.5 : props.darkTheater ? 7.65 : 5.35;
    const spreadZoom = 1.0 + curExplode * 0.16;
    camera.position.set(
      curLookAt.x,
      curLookAt.y + 0.16 + curExplode * 0.08,
      (baseZ * spreadZoom * zoomDistMul) / currentAspectFit,
    );
    camera.lookAt(curLookAt);

    const breathWave = reducedMotion ? 0 : Math.sin(t * 2.0);
    pigRoot.position.y = breathWave * 0.008;

    const sysSet = new Set(props.visibleSystems || ALL_SYSTEMS);
    const skinEnabled = sysSet.has('skin');
    const alertPartSet = new Set(props.alertParts || []);
    const alertKeySet = new Set(props.alertOrganKeys || []);
    const rubyPulse = 0.45 + (Math.sin(t * 3.8) * 0.5 + 0.5) * 0.55;

    const beatPhase = (t * 1.22) % 1.0;
    const systole =
      Math.exp(-Math.pow((beatPhase - 0.14) / 0.055, 2)) +
      0.5 * Math.exp(-Math.pow((beatPhase - 0.30) / 0.065, 2));
    const heartScale = reducedMotion ? 1.0 : 1.0 + systole * 0.065;
    const lungScale = reducedMotion ? 1.0 : 1.0 + breathWave * 0.028;

    const microFactor = smoothstep(0.28, 1.0, curExplode);
    const isCrystalState = mode === 'blueprint' || mode === 'xray' || mode === 'horology' || curExplode > 0.03;
    const internalsActive = !skinEnabled || (mode !== 'living' && mode !== 'blueprint') || curExplode > 0.03;

    sapphireMat.uniforms.uBlueprintMix.value = mode === 'blueprint' ? 1.0 : 0.0;
    sapphireMat.uniforms.uGridFade.value = Math.max(0.0, 1.0 - microFactor * 1.15);
    sapphireMat.uniforms.uIntensity.value =
      mode === 'blueprint'
        ? 0.95
        : props.darkTheater
          ? 0.72 - microFactor * 0.48
          : 0.48;

    for (const sEntry of shellEntries) {
      if (!skinEnabled) {
        sEntry.solidMesh.visible = false;
        sEntry.crystalMesh.visible = false;
        continue;
      }
      if (!isCrystalState) {
        sEntry.solidMesh.visible = true;
        sEntry.crystalMesh.visible = false;
        sEntry.solidMesh.position.set(0, 0, 0);
      } else {
        // 切换为 0 中心灰雾的 GLSL 蓝宝石边缘光轮廓壳！
        sEntry.solidMesh.visible = false;
        sEntry.crystalMesh.visible = true;
        const zSplit = (sEntry.key === 'shell_left' ? 0.18 : -0.18) * microFactor;
        sEntry.crystalMesh.position.set(0, 0, zSplit);
      }
    }

    let alertLightAnchor: THREE.Vector3 | null = null;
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

      oEntry.mesh.position.copy(oEntry.microExplode).multiplyScalar(microFactor * 1.24);

      if (oEntry.key === 'organ_heart') {
        oEntry.mesh.scale.setScalar(heartScale);
        oEntry.mesh.position.addScaledVector(oEntry.centroid, 1.0 - heartScale);
      } else if (oEntry.key === 'organ_lungs') {
        oEntry.mesh.scale.set(1.0 + (lungScale - 1.0) * 0.45, lungScale, lungScale);
        oEntry.mesh.position.y += oEntry.centroid.y * (1.0 - lungScale);
      }

      const isExplicitAlert = alertKeySet.has(oEntry.key);
      const isPartAlert =
        alertKeySet.size === 0 &&
        alertPartSet.has(oEntry.partId) &&
        (oEntry.system !== 'skeletal' || oEntry.partId === 'limbs' || oEntry.partId === 'dorsal');
      const isAlert = isExplicitAlert || isPartAlert;
      const isFocused = props.focusedOrganKey === oEntry.key;
      const isHovered = hoveredInfo.value?.label === oEntry.label;

      // 当处于单器官微距检视时，非目标器官柔和降暗突出主角！
      const dimOthers = Boolean(props.focusedOrganKey && !isFocused);
      oEntry.mat.transparent = dimOthers;
      oEntry.mat.opacity = dimOthers ? 0.28 : 1.0;

      if (isAlert) {
        oEntry.mat.color.copy(oEntry.baseColor).lerp(RUBY_ALERT_COLOR, 0.58);
        oEntry.mat.emissive.copy(RUBY_EMISSIVE);
        oEntry.mat.emissiveIntensity = rubyPulse * 1.18;
        if (!alertLightAnchor) {
          alertLightAnchor = oEntry.centroid.clone().add(oEntry.mesh.position);
        }
      } else if (isFocused || isHovered) {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(GOLD_FOCUS_EMISSIVE);
        oEntry.mat.emissiveIntensity = 0.38;
      } else {
        oEntry.mat.color.copy(oEntry.baseColor);
        oEntry.mat.emissive.copy(BLACK);
        oEntry.mat.emissiveIntensity = 0;
      }

      if (pinAttr) {
        tempA.copy(oEntry.centroid);
        tempB.copy(oEntry.centroid).add(oEntry.mesh.position);
        pinAttr.setXYZ(idx * 2, tempA.x, tempA.y, tempA.z);
        pinAttr.setXYZ(idx * 2 + 1, tempB.x, tempB.y, tempB.z);
      }
    });

    if (pinAttr) pinAttr.needsUpdate = true;
    if (pinLinesMat && pinMesh) {
      pinMesh.visible = microFactor > 0.05;
      pinLinesMat.opacity = microFactor * 0.42;
    }

    if (alertLightAnchor) {
      rubyInternalLight.position.copy(alertLightAnchor);
      rubyInternalLight.intensity = rubyPulse * 2.4;
    } else {
      rubyInternalLight.intensity = 0;
    }

    if (composer) {
      composer.render();
    } else {
      renderer.render(scene, camera);
    }

    // 实时输出 Prägen Hätlen 风格 3D 屏幕投影坐标供外部 SVG 引出线与浮动字阻尼追踪！
    frameCounter++;
    if (props.darkTheater && frameCounter % 2 === 0 && organEntries.length > 0) {
      pigRoot.updateMatrixWorld();
      const projected: ProjectedAnchor[] = [];
      for (const def of CALLOUT_DEFS) {
        const entry = organEntries.find((o) => o.key === def.key);
        if (!entry) continue;
        projVec.copy(entry.centroid).add(entry.mesh.position).applyMatrix4(pigRoot.matrixWorld);
        projVec.project(camera);
        const nx = (projVec.x + 1) * 0.5;
        const ny = (-projVec.y + 1) * 0.5;
        const isAlert =
          alertKeySet.has(entry.key) ||
          (alertKeySet.size === 0 && alertPartSet.has(entry.partId));
        projected.push({
          key: def.key,
          partId: entry.partId,
          label: def.label,
          enLabel: def.enLabel,
          nx,
          ny,
          side: def.side,
          isAlert,
          visible: internalsActive && entry.mesh.visible && projVec.z < 1,
        });
      }
      emit('anchorsUpdate', projected);
    }
  };

  rafId = requestAnimationFrame(animate);

  cleanupFn = () => {
    isUnmounted = true;
    if (rafId !== null) cancelAnimationFrame(rafId);
    if (idleTimer) clearTimeout(idleTimer);
    io?.disconnect();
    ro?.disconnect();
    wrap.removeEventListener('pointerdown', onPointerDown);
    wrap.removeEventListener('pointermove', onPointerMove);
    window.removeEventListener('pointerup', onPointerUp);
    wrap.removeEventListener('wheel', onWheel);
    window.removeEventListener('resize', onResize);
    shellEntries.forEach((e) => e.solidMat.dispose());
    organEntries.forEach((e) => e.mat.dispose());
    extraDisposables.forEach((d) => d.dispose());
    composer?.dispose();
    envTex.dispose();
    pmrem.dispose();
    try {
      renderer?.forceContextLoss();
      renderer?.domElement?.remove();
    } catch {
      // ignore
    }
    renderer?.dispose();
  };
});

onBeforeUnmount(() => {
  isUnmounted = true;
  cleanupFn?.();
});
</script>

<template>
  <div
    ref="wrapRef"
    data-cursor="drag"
    class="relative w-full h-full select-none overflow-hidden flex items-center justify-center"
  >
    <Transition
      enter-active-class="transition duration-200 ease-apple-spring"
      enter-from-class="opacity-0 scale-95"
      enter-to-class="opacity-100 scale-100"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0 scale-95"
    >
      <div
        v-if="hoveredInfo && !hideInternalTooltip"
        class="pointer-events-none absolute top-3.5 left-1/2 -translate-x-1/2 z-20 apple-pill !py-1.5 !px-3.5 text-xs whitespace-nowrap"
      >
        <span
          class="w-1.5 h-1.5 rounded-full"
          :class="alertParts.includes(hoveredInfo.partId) ? 'bg-[#FF3B30]' : 'bg-[#10B981]'"
        ></span>
        <span class="font-semibold text-[#1D1D1F]">{{ hoveredInfo.label }}</span>
      </div>
    </Transition>

    <img
      v-if="!webglReady || !modelLoaded"
      :src="fallbackImgUrl"
      alt="金华两头乌三维标本"
      class="max-w-[78%] max-h-[78%] object-contain pointer-events-none transition-opacity duration-300"
      :class="webglReady && !modelLoaded ? 'opacity-40 animate-pulse' : 'opacity-95'"
    />
  </div>
</template>
