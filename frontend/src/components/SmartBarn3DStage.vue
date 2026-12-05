<script setup lang="ts">
/**
 * SmartBarn3DStage.vue — 工业建筑精工级微缩轴测「智慧猪舍数字沙盘」
 * =====================================================================
 * - 深空黑曜石聚光舞台 + PCF 软阴影 + UnrealBloom 光学微辉光；
 * - 精细建筑构件：重钢拉丝铝门式刚架与三角屋顶钢桁架、舍外锥底镀锌不锈钢自动料塔、
 *   程序化漏缝水泥地板肌理、多横杆 304 不锈钢栏栅、双联导流筒负压风机、暖金圆锥体积光束；
 * - 栏位内搭载 v4.0 真实金华两头乌三维猪群，与下方全部智控开关双向物理联动。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { loadRealJinhuaPigAsset } from './AnatomyPig3D.vue';

const props = withDefaults(
  defineProps<{
    roofOpen?: boolean;
    feedingActive?: boolean;
    waterActive?: boolean;
    fanActive?: boolean;
    fanPower?: number;
    lightActive?: boolean;
    tempValue?: number;
    alertPenIndex?: number | null;
  }>(),
  {
    roofOpen: true,
    feedingActive: false,
    waterActive: true,
    fanActive: true,
    fanPower: 65,
    lightActive: true,
    tempValue: 24,
    alertPenIndex: 0,
  },
);

const wrapRef = ref<HTMLDivElement | null>(null);
const webglReady = ref(false);

let cleanupFn: (() => void) | null = null;
let isUnmounted = false;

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

/**
 * 程序化生成工业级漏缝混凝土猪栏地板纹理 (Slatted Concrete Floor Albedo & Bump)
 */
function createSlattedFloorTexture(): THREE.CanvasTexture {
  const c = document.createElement('canvas');
  c.width = 512;
  c.height = 512;
  const ctx = c.getContext('2d')!;
  ctx.fillStyle = '#242B35';
  ctx.fillRect(0, 0, 512, 512);

  // 预制混凝土漏缝板条与排水暗槽
  for (let y = 0; y < 512; y += 16) {
    ctx.fillStyle = '#2F3846';
    ctx.fillRect(0, y, 512, 11);
    ctx.fillStyle = '#384354';
    ctx.fillRect(0, y, 512, 2);
    ctx.fillStyle = '#12161C';
    ctx.fillRect(0, y + 11, 512, 5);
  }
  // 横向承重梁分隔线
  ctx.fillStyle = '#3B4656';
  for (let x = 0; x < 512; x += 128) {
    ctx.fillRect(x, 0, 6, 512);
  }

  const tex = new THREE.CanvasTexture(c);
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(3, 3);
  tex.anisotropy = 8;
  return tex;
}

onMounted(async () => {
  const wrap = wrapRef.value;
  if (!wrap || !canUseWebGL()) return;

  let renderer: THREE.WebGLRenderer | null = null;
  try {
    renderer = new THREE.WebGLRenderer({
      alpha: false,
      antialias: true,
      powerPreference: 'high-performance',
    });
  } catch {
    return;
  }

  webglReady.value = true;
  isUnmounted = false;

  const initW = wrap.clientWidth || 960;
  const initH = wrap.clientHeight || 440;
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  renderer.setPixelRatio(dpr);
  renderer.setSize(initW, initH);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.08;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  wrap.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#0B0E14');
  scene.fog = new THREE.FogExp2(0x0b0e14, 0.042);

  // 21° 长焦建筑微距轴测镜头：让整座精细沙盘饱满占据中央视场！
  const camera = new THREE.PerspectiveCamera(21, initW / Math.max(1, initH), 0.1, 100);
  const updateCam = (w: number, h: number) => {
    const aspect = w / Math.max(1, h);
    camera.aspect = aspect;
    const fit = Math.max(0.72, Math.min(1.12, aspect / 2.05));
    camera.position.set(6.4 / fit, 4.65 / fit, 7.6 / fit);
    camera.lookAt(-0.15, 0.02, 0);
    camera.updateProjectionMatrix();
  };
  updateCam(initW, initH);

  const composer = new EffectComposer(renderer);
  composer.setPixelRatio(dpr);
  composer.setSize(initW, initH);
  composer.addPass(new RenderPass(scene, camera));
  const bloomPass = new UnrealBloomPass(new THREE.Vector2(initW, initH), 0.12, 0.3, 0.98);
  composer.addPass(bloomPass);
  composer.addPass(new OutputPass());

  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  scene.environmentIntensity = 0.28;

  scene.add(new THREE.HemisphereLight(0xe2e8f0, 0x090d14, 0.42));

  const keyLight = new THREE.DirectionalLight(0xfffbeb, 1.65);
  keyLight.position.set(-2.8, 8.8, 5.4);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.camera.near = 1;
  keyLight.shadow.camera.far = 24;
  keyLight.shadow.camera.left = -4.5;
  keyLight.shadow.camera.right = 4.5;
  keyLight.shadow.camera.top = 3.5;
  keyLight.shadow.camera.bottom = -3.5;
  keyLight.shadow.bias = -0.0006;
  scene.add(keyLight);

  const coolRim = new THREE.DirectionalLight(0x60a5fa, 0.72);
  coolRim.position.set(-4.5, 6.5, 4.2);
  scene.add(coolRim);

  const hvacGlowLight = new THREE.PointLight(0x38bdf8, 0.42, 6.5);
  hvacGlowLight.position.set(-1.95, 1.15, 0);

  const barnWarmLight = new THREE.PointLight(0xffb84d, 0, 7.5);
  barnWarmLight.position.set(0, 1.15, 0);

  const barnGroup = new THREE.Group();
  barnGroup.add(hvacGlowLight, barnWarmLight);
  scene.add(barnGroup);

  // 1. 建筑测绘级黑曜石底座与微米网格线
  const gridHelper = new THREE.GridHelper(11, 22, 0x334155, 0x1e293b);
  gridHelper.position.y = -0.66;
  (gridHelper.material as THREE.Material).transparent = true;
  (gridHelper.material as THREE.Material).opacity = 0.32;
  scene.add(gridHelper);

  const plinthMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#161B24'),
    roughness: 0.78,
    metalness: 0.12,
    clearcoat: 0,
  });
  const plinth = new THREE.Mesh(new THREE.BoxGeometry(5.3, 0.22, 3.25), plinthMat);
  plinth.position.set(-0.15, -0.55, 0);
  plinth.castShadow = true;
  plinth.receiveShadow = true;
  barnGroup.add(plinth);

  // 混凝土底座装饰亮边
  const trimMat = new THREE.MeshStandardMaterial({
    color: 0x475569,
    metalness: 0.75,
    roughness: 0.28,
  });
  const baseTrim = new THREE.Mesh(new THREE.BoxGeometry(5.34, 0.025, 3.29), trimMat);
  baseTrim.position.set(-0.15, -0.44, 0);
  barnGroup.add(baseTrim);

  // 2. 4 个精密漏缝地板猪栏 + 多横杆 304 不锈钢圆管护栏 + 门栓
  const slattedTex = createSlattedFloorTexture();
  const steelMat = new THREE.MeshStandardMaterial({
    color: 0xb8c4d4,
    metalness: 0.72,
    roughness: 0.34,
  });
  const darkAnodizedMat = new THREE.MeshStandardMaterial({
    color: 0x1e2530,
    metalness: 0.65,
    roughness: 0.32,
  });

  const penMats: THREE.MeshStandardMaterial[] = [];
  for (let i = 0; i < 4; i++) {
    const px = -1.42 + i * 0.96;
    const pMat = new THREE.MeshStandardMaterial({
      map: slattedTex,
      color: new THREE.Color('#FFFFFF'),
      emissive: new THREE.Color('#000000'),
      emissiveIntensity: 0,
      roughness: 0.68,
      metalness: 0.12,
    });
    penMats.push(pMat);

    const pad = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.035, 2.15), pMat);
    pad.position.set(px, -0.425, -0.12);
    pad.receiveShadow = true;
    barnGroup.add(pad);

    // 前走廊不锈钢多横杆栏门
    for (let r = 0; r < 4; r++) {
      const rail = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.9, 10), steelMat);
      rail.rotation.z = Math.PI * 0.5;
      rail.position.set(px, -0.35 + r * 0.085, 0.95);
      rail.castShadow = true;
      barnGroup.add(rail);
    }

    // 栏间多横杆金属隔栏 + 立柱
    if (i <= 4) {
      const divX = -1.9 + i * 0.96;
      for (const zPost of [-1.18, -0.12, 0.95]) {
        const post = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.42, 12), steelMat);
        post.position.set(divX, -0.22, zPost);
        post.castShadow = true;
        barnGroup.add(post);
      }
      for (let r = 0; r < 4; r++) {
        const sideRail = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 2.13, 10), steelMat);
        sideRail.rotation.x = Math.PI * 0.5;
        sideRail.position.set(divX, -0.35 + r * 0.085, -0.12);
        barnGroup.add(sideRail);
      }
    }
  }
  // 补齐最右侧隔栏
  for (const zPost of [-1.18, -0.12, 0.95]) {
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.42, 12), steelMat);
    post.position.set(1.94, -0.22, zPost);
    barnGroup.add(post);
  }
  for (let r = 0; r < 4; r++) {
    const sideRail = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 2.13, 10), steelMat);
    sideRail.rotation.x = Math.PI * 0.5;
    sideRail.position.set(1.94, -0.35 + r * 0.085, -0.12);
    barnGroup.add(sideRail);
  }

  // 3. 重钢拉丝门式刚架立柱 + 后侧湿帘玻璃幕墙 + 左山墙工业负压风机墙
  const backCurtainGlass = new THREE.Mesh(
    new THREE.BoxGeometry(4.15, 1.28, 0.04),
    new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#38BDF8'),
      transmission: 0.72,
      roughness: 0.15,
      metalness: 0.1,
      transparent: true,
      opacity: 0.24,
    }),
  );
  backCurtainGlass.position.set(0.02, 0.22, -1.35);
  barnGroup.add(backCurtainGlass);

  // 5 榀门式钢刚架 H 型立柱
  for (let k = 0; k < 5; k++) {
    const gx = -1.92 + k * 0.97;
    for (const gz of [-1.36, 1.32]) {
      const col = new THREE.Mesh(new THREE.BoxGeometry(0.055, 1.32, 0.055), darkAnodizedMat);
      col.position.set(gx, 0.23, gz);
      col.castShadow = true;
      barnGroup.add(col);
    }
  }

  // 左侧山墙实体暗钛板 + 双联导流锥筒负压排风机组
  const leftGableWall = new THREE.Mesh(new THREE.BoxGeometry(0.09, 1.3, 2.68), darkAnodizedMat);
  leftGableWall.position.set(-2.0, 0.22, -0.02);
  leftGableWall.castShadow = true;
  leftGableWall.receiveShadow = true;
  barnGroup.add(leftGableWall);

  const fanRotors: THREE.Group[] = [];
  for (const fz of [-0.58, 0.54]) {
    // 导流风筒外壳
    const shroud = new THREE.Mesh(
      new THREE.CylinderGeometry(0.32, 0.35, 0.2, 32, 1, true),
      steelMat,
    );
    shroud.rotation.z = Math.PI * 0.5;
    shroud.position.set(-2.08, 0.22, fz);
    barnGroup.add(shroud);

    const bezel = new THREE.Mesh(new THREE.TorusGeometry(0.32, 0.022, 12, 32), trimMat);
    bezel.rotation.y = Math.PI * 0.5;
    bezel.position.set(-1.94, 0.22, fz);
    barnGroup.add(bezel);

    const rotor = new THREE.Group();
    rotor.position.set(-1.98, 0.22, fz);
    const hub = new THREE.Mesh(new THREE.CylinderGeometry(0.065, 0.065, 0.08, 16), steelMat);
    hub.rotation.z = Math.PI * 0.5;
    rotor.add(hub);

    for (let b = 0; b < 7; b++) {
      const blade = new THREE.Mesh(new THREE.BoxGeometry(0.015, 0.25, 0.075), steelMat);
      const ang = (b / 7) * Math.PI * 2;
      blade.position.set(0, Math.cos(ang) * 0.15, Math.sin(ang) * 0.15);
      blade.rotation.x = ang;
      blade.rotation.y = 0.42;
      rotor.add(blade);
    }
    barnGroup.add(rotor);
    fanRotors.push(rotor);
  }

  // 4. 舍外立式锥底镀锌不锈钢自动料塔 (External Galvanized Feed Silo!) + 螺旋绞龙输料管网
  const siloGroup = new THREE.Group();
  siloGroup.position.set(2.38, -0.05, 0.68);
  barnGroup.add(siloGroup);

  const siloBody = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, 0.92, 32), steelMat);
  siloBody.position.y = 0.36;
  siloBody.castShadow = true;
  siloGroup.add(siloBody);

  // 料塔环向加强筋
  for (const ry of [0.05, 0.35, 0.65]) {
    const rib = new THREE.Mesh(new THREE.TorusGeometry(0.345, 0.01, 8, 32), trimMat);
    rib.rotation.x = Math.PI * 0.5;
    rib.position.y = ry;
    siloGroup.add(rib);
  }

  const siloTopCone = new THREE.Mesh(new THREE.ConeGeometry(0.36, 0.24, 32), steelMat);
  siloTopCone.position.y = 0.94;
  siloGroup.add(siloTopCone);

  const siloHopper = new THREE.Mesh(new THREE.ConeGeometry(0.34, 0.38, 32), steelMat);
  siloHopper.rotation.x = Math.PI;
  siloHopper.position.y = -0.29;
  siloGroup.add(siloHopper);

  for (let lg = 0; lg < 4; lg++) {
    const a = (lg / 4) * Math.PI * 2 + 0.78;
    const sLeg = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.018, 0.76, 8), darkAnodizedMat);
    sLeg.position.set(Math.cos(a) * 0.25, -0.02, Math.sin(a) * 0.25);
    siloGroup.add(sLeg);
  }

  // 琥珀精料输送管网与不锈钢圆弧食槽
  const feedPipeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#D97706'),
    emissive: new THREE.Color('#B45309'),
    emissiveIntensity: 0.18,
    roughness: 0.25,
    metalness: 0.3,
  });
  const feedHeader = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.032, 4.45, 18), feedPipeMat);
  feedHeader.rotation.z = Math.PI * 0.5;
  feedHeader.position.set(0.18, 0.56, 0.68);
  barnGroup.add(feedHeader);

  for (let i = 0; i < 4; i++) {
    const px = -1.42 + i * 0.96;
    const drop = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, 0.88, 12), feedPipeMat);
    drop.position.set(px, 0.12, 0.68);
    const trough = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.1, 0.2), steelMat);
    trough.position.set(px, -0.36, 0.68);
    trough.castShadow = true;
    barnGroup.add(drop, trough);
  }

  // 恒压天青饮水管网
  const waterPipeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#0284C7'),
    emissive: new THREE.Color('#0369A1'),
    emissiveIntensity: 0.3,
    roughness: 0.2,
    metalness: 0.25,
  });
  const waterHeader = new THREE.Mesh(new THREE.CylinderGeometry(0.024, 0.024, 4.05, 16), waterPipeMat);
  waterHeader.rotation.z = Math.PI * 0.5;
  waterHeader.position.set(0.02, 0.32, -1.16);
  barnGroup.add(waterHeader);

  // 5. 保育舍顶部工矿灯罩 + 真实半透明圆锥体积光束 (Volumetric Light Cones!)
  const coneMat = new THREE.MeshBasicMaterial({
    color: 0xffc864,
    transparent: true,
    opacity: 0,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  for (let i = 0; i < 4; i++) {
    const px = -1.42 + i * 0.96;
    const lampHood = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.09, 20), darkAnodizedMat);
    lampHood.position.set(px, 0.78, -0.1);
    const volCone = new THREE.Mesh(new THREE.ConeGeometry(0.52, 1.18, 28, 1, true), coneMat);
    volCone.position.set(px, 0.16, -0.1);
    barnGroup.add(lampHood, volCone);
  }

  // 6. 可掀顶透视双坡钢桁架玻璃屋盖 (Roof Truss Assembly)
  const roofGroup = new THREE.Group();
  barnGroup.add(roofGroup);

  const roofGlassMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#94A3B8'),
    transmission: 0.78,
    roughness: 0.14,
    metalness: 0.1,
    transparent: true,
    opacity: 0.42,
  });
  const slopeL = new THREE.Mesh(new THREE.BoxGeometry(4.15, 0.035, 1.56), roofGlassMat);
  slopeL.position.set(0.02, 1.15, -0.68);
  slopeL.rotation.x = 0.34;
  const slopeR = new THREE.Mesh(new THREE.BoxGeometry(4.15, 0.035, 1.56), roofGlassMat);
  slopeR.position.set(0.02, 1.15, 0.66);
  slopeR.rotation.x = -0.34;
  const ridgeBeam = new THREE.Mesh(new THREE.BoxGeometry(4.2, 0.06, 0.08), steelMat);
  ridgeBeam.position.set(0.02, 1.4, -0.01);
  roofGroup.add(slopeL, slopeR, ridgeBeam);

  // 5 榀人字形钢屋架斜梁
  for (let k = 0; k < 5; k++) {
    const gx = -1.92 + k * 0.97;
    const rafterA = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.045, 1.54), darkAnodizedMat);
    rafterA.position.set(gx, 1.14, -0.68);
    rafterA.rotation.x = 0.34;
    const rafterB = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.045, 1.54), darkAnodizedMat);
    rafterB.position.set(gx, 1.14, 0.66);
    rafterB.rotation.x = -0.34;
    roofGroup.add(rafterA, rafterB);
  }

  // 7. 新风流线微光粒子束
  const particleCount = 64;
  const pPos = new Float32Array(particleCount * 3);
  for (let i = 0; i < particleCount; i++) {
    pPos[i * 3] = -1.8 + Math.random() * 3.7;
    pPos[i * 3 + 1] = -0.25 + Math.random() * 0.85;
    pPos[i * 3 + 2] = -1.05 + Math.random() * 1.95;
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute('position', new THREE.BufferAttribute(pPos, 3));
  const pMat = new THREE.PointsMaterial({
    color: 0x7dd3fc,
    size: 0.045,
    transparent: true,
    opacity: 0.55,
  });
  const airParticles = new THREE.Points(pGeo, pMat);
  barnGroup.add(airParticles);

  // 8. 栏位内加载真实 v4.0 金华两头乌猪群
  const miniPigs: THREE.Group[] = [];
  const sharedGeos = new Set<THREE.BufferGeometry>();
  let localMiniPigMat: THREE.Material | null = null;
  loadRealJinhuaPigAsset()
    .then((asset) => {
      if (isUnmounted) return;
      const miniPigSkinMat = new THREE.MeshStandardMaterial({
        map: asset.skinTexture,
        roughnessMap: asset.roughnessTexture,
        vertexColors: true,
        roughness: 0.58,
      });
      localMiniPigMat = miniPigSkinMat;

      const protoPig = new THREE.Group();
      asset.shellGeometries.forEach((geo) => {
        sharedGeos.add(geo);
        const m = new THREE.Mesh(geo, miniPigSkinMat);
        m.castShadow = true;
        protoPig.add(m);
      });

      const poses = [
        [-0.18, -0.45, 1.15],
        [0.16, 0.25, -1.35],
        [-0.12, -0.32, 0.65],
        [0.18, 0.34, -1.85],
        [-0.16, -0.48, 1.42],
        [0.14, 0.22, -0.95],
        [-0.15, -0.36, 0.88],
        [0.17, 0.3, -1.55],
      ];

      for (let i = 0; i < 4; i++) {
        const px = -1.42 + i * 0.96;
        for (let p = 0; p < 2; p++) {
          const [ox, oz, ry] = poses[i * 2 + p];
          const pigClone = protoPig.clone();
          pigClone.scale.setScalar(0.185);
          pigClone.position.set(px + ox, -0.25, oz);
          pigClone.rotation.y = ry;
          barnGroup.add(pigClone);
          miniPigs.push(pigClone);
        }
      }
    })
    .catch(() => {
      // fallback silently
    });

  // 水平拖拽微转观察沙盘
  let curYaw = -0.06;
  let targetYaw = -0.06;
  let down = false;
  let lx = 0;

  const onDown = (e: PointerEvent) => {
    down = true;
    lx = e.clientX;
  };
  const onMove = (e: PointerEvent) => {
    if (!down) return;
    const dx = e.clientX - lx;
    lx = e.clientX;
    targetYaw = Math.max(-0.68, Math.min(0.68, targetYaw + dx * 0.006));
  };
  const onUp = () => {
    down = false;
  };

  wrap.addEventListener('pointerdown', onDown);
  window.addEventListener('pointermove', onMove, { passive: true });
  window.addEventListener('pointerup', onUp, { passive: true });

  const onResize = () => {
    if (!renderer || !wrap) return;
    const w = wrap.clientWidth || 960;
    const h = wrap.clientHeight || 440;
    updateCam(w, h);
    renderer.setSize(w, h);
    composer.setSize(w, h);
    bloomPass.setSize(w, h);
  };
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

  let rafId: number | null = null;
  let roofLift = props.roofOpen ? 1 : 0;

  const animate = (now: number) => {
    rafId = requestAnimationFrame(animate);
    if (!inView || !renderer) return;
    const t = now * 0.001;

    if (!down) {
      targetYaw += (Math.sin(t * 0.28) * 0.1 - 0.04 - targetYaw) * 0.01;
    }
    curYaw += (targetYaw - curYaw) * 0.08;
    barnGroup.rotation.y = curYaw;

    // 屋顶平滑抬升与水晶化透视
    const targetRoof = props.roofOpen ? 1 : 0;
    roofLift += (targetRoof - roofLift) * 0.09;
    roofGroup.position.y = roofLift * 0.92;
    roofGlassMat.opacity = 0.44 - roofLift * 0.34;
    roofGroup.visible = roofLift < 0.96;

    // 负压风机旋转与新风流线
    const fanSpeed = props.fanActive ? 0.05 + (props.fanPower / 100) * 0.28 : 0;
    fanRotors.forEach((r) => {
      r.rotation.x += fanSpeed;
    });

    pMat.opacity = props.fanActive ? 0.18 + (props.fanPower / 100) * 0.45 : 0.04;
    const arr = pGeo.attributes.position.array as Float32Array;
    for (let i = 0; i < particleCount; i++) {
      arr[i * 3] -= fanSpeed * 0.38;
      if (arr[i * 3] < -1.9) arr[i * 3] = 1.85;
    }
    pGeo.attributes.position.needsUpdate = true;

    // 保育暖光体积光锥与环控温度色温联动
    const targetLight = props.lightActive ? 1.5 : 0;
    barnWarmLight.intensity += (targetLight - barnWarmLight.intensity) * 0.1;
    coneMat.opacity += ((props.lightActive ? 0.095 : 0) - coneMat.opacity) * 0.1;

    const isWarm = (props.tempValue ?? 24) >= 26;
    hvacGlowLight.color.setHex(isWarm ? 0xfb923c : 0x38bdf8);

    // 料线与水线流光响应
    feedPipeMat.emissiveIntensity = props.feedingActive
      ? 0.55 + Math.sin(t * 8) * 0.35
      : 0.14;
    waterPipeMat.emissiveIntensity = props.waterActive
      ? 0.42 + Math.sin(t * 4) * 0.16
      : 0.06;

    // 栏位发热异常红宝石高亮
    penMats.forEach((m, idx) => {
      if (props.alertPenIndex === idx) {
        m.emissive.setHex(0xe11d48);
        m.emissiveIntensity = 0.25 + (Math.sin(t * 4.5) * 0.5 + 0.5) * 0.38;
      } else {
        m.emissiveIntensity = 0;
      }
    });

    // 栏内猪群轻微生动呼吸摆头
    miniPigs.forEach((p, idx) => {
      p.position.y = -0.25 + Math.sin(t * 2.2 + idx) * 0.004;
    });

    composer.render();
  };

  rafId = requestAnimationFrame(animate);

  cleanupFn = () => {
    isUnmounted = true;
    if (rafId !== null) cancelAnimationFrame(rafId);
    io?.disconnect();
    ro?.disconnect();
    wrap.removeEventListener('pointerdown', onDown);
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    // 释放本沙盘自建几何体与材质（保留共享两头乌资产缓存）
    scene.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (mesh.geometry && !sharedGeos.has(mesh.geometry)) {
        mesh.geometry.dispose();
      }
      if (mesh.material) {
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        mats.forEach((m) => m.dispose());
      }
    });
    localMiniPigMat?.dispose();
    slattedTex.dispose();
    composer.dispose();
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
    class="relative w-full h-full select-none overflow-hidden flex items-center justify-center bg-[#0B0E14]"
  >
    <div
      v-if="!webglReady"
      class="flex flex-col items-center gap-2 text-center p-6 text-slate-400"
    >
      <p class="text-xs tabular-nums text-emerald-400">
        3D ARCHITECTURAL BARN TWIN READY
      </p>
      <p class="text-xs">下方饲喂、供水、风机、照明与温控开关实时同步至此 3D 猪舍沙盘</p>
    </div>
  </div>
</template>
