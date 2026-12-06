import type { Directive } from 'vue';

/**
 * 定稿（Dinggao）二阶欠阻尼物理弹簧求解器（帧率无关 dt 积分）
 */
export class DampedSpring {
  value: number;
  target: number;
  velocity = 0;
  stiffness: number;
  damping: number;

  constructor(initial = 0, stiffness = 210, damping = 24.5) {
    this.value = initial;
    this.target = initial;
    this.stiffness = stiffness;
    this.damping = damping;
  }

  step(dt: number): number {
    const safeDt = Math.min(0.033, Math.max(0.001, dt));
    const acc = (this.target - this.value) * this.stiffness - this.velocity * this.damping;
    this.velocity += acc * safeDt;
    this.value += this.velocity * safeDt;
    return this.value;
  }

  isSettled(): boolean {
    return (
      Math.abs(this.value - this.target) < 0.0012 &&
      Math.abs(this.velocity) < 0.0012
    );
  }
}

/**
 * 帧率无关指数阻尼插值：alpha = 1 - Math.exp(-lambda * dt)
 */
export function expDamp(current: number, target: number, lambda: number, dt: number): number {
  const safeDt = Math.min(0.033, Math.max(0.001, dt));
  const alpha = 1 - Math.exp(-lambda * safeDt);
  return current + (target - current) * alpha;
}

export function shouldSkipMotion(): boolean {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return true;
  if (/jsdom/i.test(navigator.userAgent || '')) return true;
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return true;
  return false;
}

/**
 * v-spring-tilt 指令：
 * 为定稿 BK7 光学面板赋予克制的二阶欠阻尼视差微倾 + 冷光折射追光斑（--mx / --my）
 */
export const springTiltDirective: Directive<HTMLElement, { maxTilt?: number; lift?: number } | undefined> = {
  mounted(el, binding) {
    if (shouldSkipMotion() || window.innerWidth < 820) return;

    const maxTilt = binding.value?.maxTilt ?? 2.6;
    const lift = binding.value?.lift ?? 2.5;

    const sx = new DampedSpring(0, 210, 24.5);
    const sy = new DampedSpring(0, 210, 24.5);
    const sz = new DampedSpring(0, 220, 26.0);

    let rafId: number | null = null;
    let lastTime = performance.now();

    const loop = (now: number) => {
      const dt = (now - lastTime) / 1000;
      lastTime = now;

      const nx = sx.step(dt);
      const ny = sy.step(dt);
      const nz = sz.step(dt);

      el.style.transform = `perspective(1200px) rotateY(${(nx * maxTilt).toFixed(2)}deg) rotateX(${(-ny * maxTilt).toFixed(2)}deg) translate3d(${(nx * 2.0).toFixed(1)}px, ${(ny * 2.0 - nz * lift).toFixed(1)}px, 0)`;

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
 * 二阶欠阻尼弹簧磁吸按钮手感（帧率无关 dt 积分，松开后克制轻回弹）
 */
export const magneticDirective: Directive<HTMLElement, number | undefined> = {
  mounted(el, binding) {
    if (shouldSkipMotion() || window.innerWidth < 820) return;
    const strength = binding.value ?? 5;
    const spX = new DampedSpring(0, 230, 23.5);
    const spY = new DampedSpring(0, 230, 23.5);
    let rafId: number | null = null;
    let lastTime = performance.now();

    const tick = (now: number) => {
      const dt = (now - lastTime) / 1000;
      lastTime = now;
      const x = spX.step(dt);
      const y = spY.step(dt);
      el.style.transform = `translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, 0)`;
      if (!spX.isSettled() || !spY.isSettled()) {
        rafId = requestAnimationFrame(tick);
      } else {
        rafId = null;
        if (spX.target === 0 && spY.target === 0) {
          el.style.transform = '';
        }
      }
    };

    const ensureTick = () => {
      if (rafId === null) {
        lastTime = performance.now();
        rafId = requestAnimationFrame(tick);
      }
    };

    const onMove = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      spX.target = ((e.clientX - r.left) / Math.max(1, r.width) - 0.5) * strength;
      spY.target = ((e.clientY - r.top) / Math.max(1, r.height) - 0.5) * (strength * 0.65);
      ensureTick();
    };

    const onLeave = () => {
      spX.target = 0;
      spY.target = 0;
      ensureTick();
    };

    el.addEventListener('pointermove', onMove, { passive: true });
    el.addEventListener('pointerleave', onLeave, { passive: true });
    (el as any).__magCleanup = () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      el.removeEventListener('pointermove', onMove);
      el.removeEventListener('pointerleave', onLeave);
    };
  },
  unmounted(el) {
    (el as any).__magCleanup?.();
  },
};
