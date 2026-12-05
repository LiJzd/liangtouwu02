import type { Directive } from 'vue';

interface RevealCleanupState {
  observer: IntersectionObserver;
  initTimer: ReturnType<typeof setTimeout> | null;
  revealTimer: ReturnType<typeof setTimeout> | null;
}

const REVEAL_KEY = Symbol('revealCleanup');

export const revealDirective: Directive = {
  mounted(el, binding) {
    el.classList.add(
      'opacity-0',
      'transition-all',
      'duration-[1500ms]',
      'ease-[cubic-bezier(0.16,1,0.3,1)]',
    );

    if (binding.arg === 'slide-left') {
      el.classList.add('translate-x-48');
    } else if (binding.arg === 'slide-right') {
      el.classList.add('-translate-x-48');
    } else if (binding.arg === 'scale-up') {
      el.classList.add('scale-[0.85]');
    } else if (binding.arg === 'zoom-out') {
      el.classList.add('scale-[1.10]', 'blur-xl');
    } else if (binding.arg === 'blur-in') {
      el.classList.add('blur-2xl', 'translate-y-24', 'scale-95');
    } else if (binding.arg === 'fade') {
      // 纯淡入
    } else {
      el.classList.add('translate-y-32');
    }

    const delay = binding.value?.delay || 0;
    const state: RevealCleanupState = {
      observer: null as unknown as IntersectionObserver,
      initTimer: null,
      revealTimer: null,
    };

    if (typeof IntersectionObserver === 'undefined') {
      el.classList.remove('opacity-0');
      el.classList.add('opacity-100');
      return;
    }

    state.observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            state.revealTimer = setTimeout(() => {
              el.classList.remove(
                'opacity-0',
                'translate-y-32',
                'translate-x-48',
                '-translate-x-48',
                'scale-[0.85]',
                'scale-[1.10]',
                'blur-xl',
                'blur-2xl',
                'translate-y-24',
                'scale-95',
              );
              el.classList.add(
                'opacity-100',
                'translate-y-0',
                'translate-x-0',
                'scale-100',
                'blur-none',
              );
            }, delay);
            state.observer.unobserve(el);
          }
        });
      },
      { threshold: 0.1, rootMargin: '0px 0px -50px 0px' },
    );

    state.initTimer = setTimeout(() => {
      state.observer.observe(el);
    }, 50);

    (el as any)[REVEAL_KEY] = state;
  },

  unmounted(el) {
    const state = (el as any)[REVEAL_KEY] as RevealCleanupState | undefined;
    if (!state) return;
    if (state.initTimer) clearTimeout(state.initTimer);
    if (state.revealTimer) clearTimeout(state.revealTimer);
    state.observer?.disconnect();
    delete (el as any)[REVEAL_KEY];
  },
};
