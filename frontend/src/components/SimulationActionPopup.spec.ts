import { mount } from '@vue/test-utils'
import { describe, it, expect, vi } from 'vitest'
import SimulationActionPopup from './SimulationActionPopup.vue'
import { SIMULATION_ACTION_EVENT } from '../services/alertVoice'

describe('SimulationActionPopup.vue', () => {
  it('renders the simulation action after the global event is dispatched', async () => {
    const wrapper = mount(SimulationActionPopup)

    window.dispatchEvent(new CustomEvent(SIMULATION_ACTION_EVENT, {
      detail: {
        action: '调节风机',
        icon: 'fan',
        target: 'PIG-123'
      }
    }))

    await wrapper.vm.$nextTick()

    expect(wrapper.text()).toContain('调节风机')
    expect(wrapper.text()).toContain('PIG-123')
  })

  it('hides the action after the timeout', async () => {
    vi.useFakeTimers()
    const wrapper = mount(SimulationActionPopup)

    window.dispatchEvent(new CustomEvent(SIMULATION_ACTION_EVENT, {
      detail: {
        action: '调节风机',
        icon: 'fan',
        target: 'PIG-123'
      }
    }))

    await wrapper.vm.$nextTick()
    expect(wrapper.text()).toContain('调节风机')

    vi.advanceTimersByTime(6000)
    await wrapper.vm.$nextTick()

    expect(wrapper.text()).toBe('')
    vi.useRealTimers()
  })
})
