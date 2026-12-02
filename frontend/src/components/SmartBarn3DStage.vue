<script setup lang="ts">
/**
 * SmartBarn3DStage.vue
 * ============================================================
 * Three.js PBR 实时交互「3D 可透视分层智慧猪舍数字沙盘」
 * - 栏位内直接加载真实三维扫描金华两头乌生猪模型（带写实毛皮贴图）！
 * - 实时物理联动风机转速、新风流线、节律暖光灯、琥珀下料管线、蓝色恒压水管与栏位异常标红。
 */
import { onBeforeUnmount, onMounted, ref } from 'vue';
import * as THREE from 'three';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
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
    lightActive: false,
    tempValue: 24,
    alertPenIndex: 0,
  },
);

const wrapRef = ref<HTMLDivElement | null>(null);
const webglReady = ref(false);

let cleanupFn: (() => void) | null = null;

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

  const initW = wrap.clientWidth || 680;
  const initH = wrap.clientHeight || 360;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(initW, initH);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.12;
  wrap.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, initW / Math.max(1, initH), 0.1, 100);
  camera.position.set(4.9, 3.7, 5.7);
  camera.lookAt(0, 0.05, 0);

  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  scene.environmentIntensity = 0.55;

  scene.add(new THREE.HemisphereLight(0xffffff, 0xe2e8f0, 1.2));

  const dirLight = new THREE.DirectionalLight(0xffffff, 1.7);
  dirLight.position.set(5, 8, 6);
  scene.add(dirLight);

  const barnWarmLight = new THREE.PointLight(0xffb340, 0, 8);
  barnWarmLight.position.set(0, 1.25, 0);
  scene.add(barnWarmLight);

  const hvacLight = new THREE.PointLight(0x38bdf8, 1.6, 9);
  hvacLight.position.set(-1.5, 1.1, 0);
  scene.add(hvacLight);

  const barnGroup = new THREE.Group();
  scene.add(barnGroup);

  const slabMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#F8FAFC'),
    roughness: 0.28,
    clearcoat: 0.5,
  });
  const slab = new THREE.Mesh(new THREE.BoxGeometry(4.4, 0.18, 2.8), slabMat);
  slab.position.y = -0.55;
  barnGroup.add(slab);

  const wallGlassMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#E2E8F0'),
    transmission: 0.78,
    roughness: 0.08,
    thickness: 0.4,
    ior: 1.45,
    transparent: true,
    opacity: 0.85,
  });
  const backWall = new THREE.Mesh(new THREE.BoxGeometry(4.3, 1.15, 0.06), wallGlassMat);
  backWall.position.set(0, 0.1, -1.35);
  barnGroup.add(backWall);

  const leftWall = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.15, 2.7), slabMat);
  leftWall.position.set(-2.14, 0.1, 0);
  barnGroup.add(leftWall);

  const penMats: THREE.MeshPhysicalMaterial[] = [];
  const fenceMat = new THREE.MeshStandardMaterial({ color: 0xcbd5e1, metalness: 0.35, roughness: 0.38 });
  const darkMetalMat = new THREE.MeshStandardMaterial({ color: 0x1a1d24, roughness: 0.3 });

  for (let i = 0; i < 4; i++) {
    const px = -1.35 + i * 0.92;
    const penMat = new THREE.MeshPhysicalMaterial({
      color: new THREE.Color('#EEF2F6'),
      emissive: new THREE.Color('#000000'),
      emissiveIntensity: 0,
      roughness: 0.35,
    });
    penMats.push(penMat);

    const floorPad = new THREE.Mesh(new THREE.BoxGeometry(0.8, 0.04, 1.85), penMat);
    floorPad.position.set(px, -0.43, -0.15);
    barnGroup.add(floorPad);

    if (i < 3) {
      const divider = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.42, 1.85), fenceMat);
      divider.position.set(px + 0.45, -0.22, -0.15);
      barnGroup.add(divider);
    }
  }

  // 将真实三维扫描金华两头乌模型微缩放入 4 个智能栏位中！
  loadRealJinhuaPigAsset()
    .then((asset) => {
      if (unmounted) return;
      const miniPigSkinMat = new THREE.MeshStandardMaterial({
        map: asset.skinTexture,
        roughnessMap: asset.roughnessTexture,
        vertexColors: true,
        roughness: 0.62,
      });

      const protoPig = new THREE.Group();
      asset.shellGeometries.forEach((geo) => {
        protoPig.add(new THREE.Mesh(geo, miniPigSkinMat));
      });

      for (let i = 0; i < 4; i++) {
        const px = -1.35 + i * 0.92;
        for (let p = 0; p < 2; p++) {
          const pigClone = protoPig.clone();
          pigClone.scale.setScalar(0.165);
          pigClone.position.set(px + (p === 0 ? -0.15 : 0.16), -0.27, p === 0 ? -0.42 : 0.22);
          pigClone.rotation.y = p === 0 ? 1.25 : -1.45;
          barnGroup.add(pigClone);
        }
      }
    })
    .catch(() => {
      // ignore fallback
    });

  // 自动饲喂琥珀管线 + 食槽
  const feedPipeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#F59E0B'),
    emissive: new THREE.Color('#D97706'),
    emissiveIntensity: 0.15,
    roughness: 0.25,
  });
  const feedMainPipe = new THREE.Mesh(
    new THREE.CylinderGeometry(0.042, 0.042, 4.1, 20),
    feedPipeMat,
  );
  feedMainPipe.rotation.z = Math.PI * 0.5;
  feedMainPipe.position.set(0, 0.42, 0.75);
  barnGroup.add(feedMainPipe);

  for (let i = 0; i < 4; i++) {
    const px = -1.35 + i * 0.92;
    const dropPipe = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.025, 0.78, 12), feedPipeMat);
    dropPipe.position.set(px, 0.02, 0.75);
    const trough = new THREE.Mesh(new THREE.BoxGeometry(0.46, 0.12, 0.18), feedPipeMat);
    trough.position.set(px, -0.36, 0.75);
    barnGroup.add(dropPipe, trough);
  }

  // 恒压供水天青管网
  const waterPipeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#0EA5E9'),
    emissive: new THREE.Color('#0284C7'),
    emissiveIntensity: 0.4,
    roughness: 0.2,
  });
  const waterPipe = new THREE.Mesh(
    new THREE.CylinderGeometry(0.035, 0.035, 4.1, 20),
    waterPipeMat,
  );
  waterPipe.rotation.z = Math.PI * 0.5;
  waterPipe.position.set(0, -0.12, -1.18);
  barnGroup.add(waterPipe);

  // 山墙双涡轮风机
  const fanRotors: THREE.Group[] = [];
  const fanBladeMat = new THREE.MeshStandardMaterial({ color: 0x10b981, metalness: 0.4, roughness: 0.25 });
  [-0.55, 0.55].forEach((fz) => {
    const housing = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, 0.12, 24), darkMetalMat);
    housing.rotation.z = Math.PI * 0.5;
    housing.position.set(-2.16, 0.12, fz);
    barnGroup.add(housing);

    const rotor = new THREE.Group();
    rotor.position.set(-2.21, 0.12, fz);
    for (let b = 0; b < 4; b++) {
      const blade = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.42, 0.09), fanBladeMat);
      blade.rotation.x = (b * Math.PI) / 4;
      rotor.add(blade);
    }
    fanRotors.push(rotor);
    barnGroup.add(rotor);
  });

  // 新风粒子流
  const AIR_COUNT = 55;
  const airPos = new Float32Array(AIR_COUNT * 3);
  for (let i = 0; i < AIR_COUNT; i++) {
    airPos[i * 3] = (Math.random() - 0.5) * 3.8;
    airPos[i * 3 + 1] = -0.2 + Math.random() * 0.7;
    airPos[i * 3 + 2] = (Math.random() - 0.5) * 2.1;
  }
  const airGeo = new THREE.BufferGeometry();
  airGeo.setAttribute('position', new THREE.BufferAttribute(airPos, 3));
  const airMat = new THREE.PointsMaterial({
    color: 0x10b981,
    size: 0.052,
    transparent: true,
    opacity: 0.65,
  });
  const airParticles = new THREE.Points(airGeo, airMat);
  barnGroup.add(airParticles);

  // 可升降掀开式双坡玻璃屋顶
  const roofGroup = new THREE.Group();
  barnGroup.add(roofGroup);

  const roofSlopeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color('#FFFFFF'),
    transmission: 0.72,
    roughness: 0.12,
    thickness: 0.5,
    transparent: true,
    opacity: 0.88,
  });
  const slopeL = new THREE.Mesh(new THREE.BoxGeometry(4.5, 0.06, 1.62), roofSlopeMat);
  slopeL.position.set(0, 0.96, -0.68);
  slopeL.rotation.x = 0.36;
  const slopeR = new THREE.Mesh(new THREE.BoxGeometry(4.5, 0.06, 1.62), roofSlopeMat);
  slopeR.position.set(0, 0.96, 0.68);
  slopeR.rotation.x = -0.36;
  roofGroup.add(slopeL, slopeR);

  let dragging = false;
  let lx = 0;
  let curYaw = -0.32;
  let targetYaw = -0.32;
  let curRoofY = props.roofOpen ? 1.35 : 0;

  const onDown = (e: PointerEvent) => {
    dragging = true;
    lx = e.clientX;
    try {
      wrap.setPointerCapture(e.pointerId);
    } catch {
      // ignore
    }
  };
  const onMove = (e: PointerEvent) => {
    if (!dragging) return;
    const dx = e.clientX - lx;
    lx = e.clientX;
    targetYaw += dx * 0.008;
  };
  const onUp = () => {
    dragging = false;
  };

  wrap.addEventListener('pointerdown', onDown);
  window.addEventListener('pointermove', onMove, { passive: true });
  window.addEventListener('pointerup', onUp, { passive: true });

  const onResize = () => {
    if (!renderer || !wrap) return;
    const w = wrap.clientWidth || 680;
    const h = wrap.clientHeight || 360;
    camera.aspect = w / Math.max(1, h);
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
  };
  window.addEventListener('resize', onResize, { passive: true });

  let rafId: number | null = null;
  let prev = performance.now();
  const ALERT_RED = new THREE.Color('#FF3B30');
  const BASE_FLOOR = new THREE.Color('#EEF2F6');

  const animate = (now: number) => {
    rafId = requestAnimationFrame(animate);
    if (!renderer) return;

    const dt = Math.min(0.05, (now - prev) / 1000);
    prev = now;
    const t = now * 0.001;

    if (!dragging) {
      targetYaw += Math.sin(t * 0.35) * 0.0008;
    }
    curYaw += (targetYaw - curYaw) * 0.08;
    barnGroup.rotation.y = curYaw;

    const goalRoofY = props.roofOpen ? 1.45 : 0;
    curRoofY += (goalRoofY - curRoofY) * 0.09;
    roofGroup.position.y = curRoofY;
    roofSlopeMat.opacity = props.roofOpen ? 0.16 : 0.88;

    barnWarmLight.intensity += ((props.lightActive ? 6.5 : 0) - barnWarmLight.intensity) * 0.12;

    const tempVal = props.tempValue ?? 24;
    hvacLight.color.setHex(tempVal <= 23 ? 0x38bdf8 : tempVal >= 27 ? 0xfb923c : 0x34d399);

    feedPipeMat.emissiveIntensity = props.feedingActive ? 0.65 + Math.sin(t * 8) * 0.35 : 0.12;
    waterPipeMat.emissiveIntensity = props.waterActive ? 0.45 + Math.sin(t * 4) * 0.2 : 0.04;

    const fanSpeed = props.fanActive ? (Math.max(15, props.fanPower) / 100) * 14 : 0;
    fanRotors.forEach((r) => {
      r.rotation.x += fanSpeed * dt;
    });
    airParticles.visible = props.fanActive;
    if (props.fanActive) {
      const posArr = airGeo.getAttribute('position') as THREE.BufferAttribute;
      for (let i = 0; i < AIR_COUNT; i++) {
        let x = posArr.getX(i) - dt * (1.2 + (props.fanPower / 100) * 2.2);
        if (x < -1.95) x = 1.95;
        posArr.setX(i, x);
      }
      posArr.needsUpdate = true;
    }

    const redPulse = 0.35 + (Math.sin(t * 4.5) * 0.5 + 0.5) * 0.45;
    penMats.forEach((m, idx) => {
      if (props.alertPenIndex === idx) {
        m.color.copy(BASE_FLOOR).lerp(ALERT_RED, 0.55);
        m.emissive.copy(ALERT_RED);
        m.emissiveIntensity = redPulse;
      } else {
        m.color.copy(BASE_FLOOR);
        m.emissive.setHex(0x000000);
        m.emissiveIntensity = 0;
      }
    });

    renderer.render(scene, camera);
  };

  rafId = requestAnimationFrame(animate);

  cleanupFn = () => {
    unmounted = true;
    if (rafId !== null) cancelAnimationFrame(rafId);
    wrap.removeEventListener('pointerdown', onDown);
    window.removeEventListener('pointermove', onMove);
    window.removeEventListener('pointerup', onUp);
    window.removeEventListener('resize', onResize);
    airGeo.dispose();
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
    class="relative w-full h-full select-none cursor-grab active:cursor-grabbing overflow-hidden flex items-center justify-center"
  >
    <div
      v-if="!webglReady"
      class="px-5 py-3 rounded-full bg-white/70 text-xs font-medium text-slate-600"
    >
      3D 智慧猪舍数字沙盘
    </div>
  </div>
</template>
