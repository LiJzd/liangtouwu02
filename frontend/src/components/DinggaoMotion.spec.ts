import { mount } from '@vue/test-utils';
import { describe, expect, it } from 'vitest';
import DinggaoLiquidDock from './DinggaoLiquidDock.vue';
import DinggaoVernierRuler from './DinggaoVernierRuler.vue';
import DinggaoOpticalDial from './DinggaoOpticalDial.vue';

describe('Dinggao Motion UI Components', () => {
  it('DinggaoLiquidDock renders accessible buttons and emits navigate on click', async () => {
    const items = [
      { id: 'dashboard', label: '空间总览', path: '/dashboard' },
      { id: 'pig-bot', label: 'PigBOT', path: '/pig-bot', ai: true },
    ];
    const wrapper = mount(DinggaoLiquidDock, {
      props: { items, activePath: '/dashboard' },
    });

    const buttons = wrapper.findAll('button');
    expect(buttons).toHaveLength(2);
    expect(buttons[0].attributes('aria-current')).toBe('page');

    await buttons[1].trigger('click');
    expect(wrapper.emitted('navigate')?.[0]).toEqual(['/pig-bot']);
  });

  it('DinggaoVernierRuler exposes slider ARIA attributes and steps via keyboard', async () => {
    const wrapper = mount(DinggaoVernierRuler, {
      props: {
        modelValue: 65,
        min: 0,
        max: 100,
        step: 5,
        unit: '%',
        label: '输出功率',
      },
    });

    const slider = wrapper.find('[role="slider"]');
    expect(slider.exists()).toBe(true);
    expect(slider.attributes('aria-valuenow')).toBe('65');

    await slider.trigger('keydown', { key: 'ArrowRight' });
    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual([70]);

    await slider.trigger('keydown', { key: 'ArrowLeft' });
    expect(wrapper.emitted('update:modelValue')?.[1]).toEqual([65]);
  });

  it('DinggaoOpticalDial formats readout and renders subtitle without throwing in jsdom', () => {
    const wrapper = mount(DinggaoOpticalDial, {
      props: {
        value: 38.64,
        min: 36.5,
        max: 41.5,
        decimals: 1,
        unit: '°C',
        label: '耳根均温',
        sublabel: '正常区间 38.0–39.5 °C',
      },
    });

    expect(wrapper.find('canvas').attributes('aria-label')).toBe('耳根均温: 38.6 °C');
    expect(wrapper.text()).toContain('正常区间 38.0–39.5 °C');
  });
});
