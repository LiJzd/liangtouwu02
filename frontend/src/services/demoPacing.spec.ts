import { describe, expect, it } from 'vitest';
import {
  computePacedDelayMs,
  computeStreamDelay,
  isTestRuntime,
  randomBetween,
} from './demoPacing';

describe('demoPacing utilities', () => {
  it('detects vitest/jsdom test runtime and keeps computeStreamDelay at zero', () => {
    expect(isTestRuntime()).toBe(true);
    expect(computeStreamDelay('测试文本。\n')).toBe(0);
  });

  it('computes deterministic paced delays with punctuation and newline hierarchy', () => {
    const fixedHalf = () => 0.5;
    const plainDelay = computePacedDelayMs('普通', { stallChance: 0, rand: fixedHalf });
    const commaDelay = computePacedDelayMs('，', { stallChance: 0, rand: fixedHalf });
    const sentenceDelay = computePacedDelayMs('。', { stallChance: 0, rand: fixedHalf });
    const newlineDelay = computePacedDelayMs('\n', { stallChance: 0, rand: fixedHalf });

    expect(plainDelay).toBe(64);
    expect(commaDelay).toBeGreaterThan(plainDelay);
    expect(sentenceDelay).toBeGreaterThan(commaDelay);
    expect(newlineDelay).toBeGreaterThan(sentenceDelay);
  });

  it('adds stall delay when stallChance triggers', () => {
    const fixedZero = () => 0;
    const noStall = computePacedDelayMs('字', { stallChance: 0, rand: fixedZero });
    const withStall = computePacedDelayMs('字', { stallChance: 1, rand: fixedZero });

    expect(noStall).toBe(44);
    expect(withStall).toBe(44 + 240);
    expect(randomBetween(100, 200, () => 0.25)).toBe(125);
  });
});
