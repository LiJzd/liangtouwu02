import type { Directive } from 'vue';

/**
 * 物理阻尼弹簧求解器（源自 immersive-motion-web 六维时间系统）
 */
class DampedSpring {
  value: number;
  target: number;
  velocity = 0;
  stiffness: number;
  damping: number;

  constructor(initial = 0, stiffness = 175, damping = 22) {
    this.value = initial;
    this.target = initial;
    this.stiffness = stiffness;
    this.damping = damping;
  }

  step(dt: number): number {
    const safeDt = Math.min(0.05, Math.max(0.001, dt));
    const force = -this.stiffness * (this.value - this.target);
    const damp = -this.damping * this.velocity;
    this.velocity += (force + damp) * safeDt;
    this.value += this.velocity * safeDt;
    return this.value;
  }

  isSettled(): boolean {
    return (
      Math.abs(this.value - this.target) < 0.0015 &&
      Math.abs(this.velocity) < 0.0015
    );
  }
}

function shouldSkipMotion(): boolean {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return true;
  if (/jsdom/i.test(navigator.userAgent || '')) return true;
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return true;
  if (window.innerWidth < 820) return true;
  return false;
}

/**
 * v-spring-tilt 指令：
 * 为苹果液态玻璃卡片赋予 3D 物理弹簧透视微倾 + 表面镜面高光追光（--mx / --my）
 */
export const springTiltDirective: Directive<HTMLElement, { maxTilt?: number; lift?: number } | undefined> = {
  mounted(el, binding) {
    if (shouldSkipMotion()) return;

    const maxTilt = binding.value?.maxTilt ?? 4.8;
    const lift = binding.value?.lift ?? 5;

    const sx = new DampedSpring(0, 180, 22);
    const sy = new DampedSpring(0, 180, 22);
    const sz = new DampedSpring(0, 200, 24);

    let rafId: number | null = null;
    let lastTime = performance.now();

    const loop = (now: number) => {
      const dt = (now - lastTime) / 1000;
      lastTime = now;

      const nx = sx.step(dt);
      const ny = sy.step(dt);
      const nz = sz.step(dt);

      el.style.transform = `perspective(1100px) rotateY(${(nx * maxTilt).toFixed(2)}deg) rotateX(${(-ny * maxTilt).toFixed(2)}deg) translate3d(${(nx * 3.5).toFixed(1)}px, ${(ny * 3.5 - nz * lift).toFixed(1)}px, 0)`;

      if (!sx.isSettled() || !sy.isSettled() || !sz.isSettled()) {
        rafId = requestAnimationFrame(loop);
      } else {
        rafId = null;
        if (sz.target === 0) {
          el.style.transform = '';
        }
      }
    };

    const startLoop = () => {
      if (rafId === null) {
        lastTime = performance.now();
        rafId = requestAnimationFrame(loop);
      }
    };

    const onPointerMove = (e: PointerEvent) => {
      const rect = el.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const px = e.clientX - rect.left;
      const py = e.clientY - rect.top;
      sx.target = Math.max(-1, Math.min(1, (px / rect.width - 0.5) * 2));
      sy.target = Math.max(-1, Math.min(1, (py / rect.height - 0.5) * 2));
      sz.target = 1;

      el.style.setProperty('--mx', `${px.toFixed(0)}px`);
      el.style.setProperty('--my', `${py.toFixed(0)}px`);
      el.style.setProperty('--glare-opacity', '1');
      startLoop();
    };

    const onPointerLeave = () => {
      sx.target = 0;
      sy.target = 0;
      sz.target = 0;
      el.style.setProperty('--glare-opacity', '0');
      startLoop();
    };

    el.addEventListener('pointermove', onPointerMove, { passive: true });
    el.addEventListener('pointerleave', onPointerLeave, { passive: true });

    (el as any).__springCleanup = () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      el.removeEventListener('pointermove', onPointerMove);
      el.removeEventListener('pointerleave', onPointerLeave);
    };
  },
  unmounted(el) {
    (el as any).__springCleanup?.();
  },
};

/**
 * v-magnetic 指令：
 * 磁吸胶囊按钮手感（指针靠近时轻微牵引，离开后丝滑弹回）
 */
export const magneticDirective: Directive<HTMLElement, number | undefined> = {
  mounted(el, binding) {
    if (shouldSkipMotion()) return;
    const strength = binding.value ?? 8;

    const onMove = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      const dx = ((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * strength;
      const dy = ((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * (strength * 0.65);
      el.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0)`;
    };

    const onLeave = () => {
      el.style.transform = '';
    };

    el.addEventListener('pointermove', onMove, { passive: true });
    el.addEventListener('pointerleave', onLeave, { passive: true });
    (el as any).__magCleanup = () => {
      el.removeEventListener('pointermove', onMove);
      el.removeEventListener('pointerleave', onLeave);
    };
  },
  unmounted(el) {
    (el as any).__magCleanup?.();
  },
};
