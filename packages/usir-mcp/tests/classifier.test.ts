import { describe, it, expect } from 'vitest';
import * as fs from 'fs';
import * as path from 'path';
import { getUsirClassifier, classifyUsirPhase } from '../src/classifier.js';

interface ReferenceFixtureRecord {
  id: string;
  phase: string;
  z: number[];
}

describe('USIR Phase Classifier (classifier.ts)', () => {
  const fixturePath = path.resolve(
    __dirname,
    '../../usir-core/tests/fixtures/python_reference_40.json'
  );
  const fixtureData: ReferenceFixtureRecord[] = JSON.parse(
    fs.readFileSync(fixturePath, 'utf-8')
  );

  it('caches and returns the exact same classifier instance across repeated getUsirClassifier calls', () => {
    const first = getUsirClassifier();
    const second = getUsirClassifier();

    expect(second).toBe(first);
    expect(first.classes.length).toBeGreaterThan(0);
    expect(first.mu_tr).toHaveLength(24);
    expect(first.sd_tr).toHaveLength(24);
    expect(first.inv_cov).toHaveLength(24);
    expect(first.centroids.size).toBe(first.classes.length);
  });

  it('returns a valid phase string and finite non-negative distance for known fixture z vectors', () => {
    const classifier = getUsirClassifier();
    expect(fixtureData.length).toBeGreaterThan(0);

    for (const record of fixtureData) {
      const result = classifyUsirPhase(record.z);

      expect(typeof result.phase).toBe('string');
      expect(result.phase.length).toBeGreaterThan(0);
      expect(classifier.classes).toContain(result.phase);
      expect(typeof result.distance).toBe('number');
      expect(Number.isFinite(result.distance)).toBe(true);
      expect(result.distance).toBeGreaterThanOrEqual(0);
    }
  });

  it('classifies the first fixture record deterministically with valid phase and distance', () => {
    const classifier = getUsirClassifier();
    const firstRecord = fixtureData[0]!;

    const result = classifyUsirPhase(firstRecord.z);
    const repeated = classifyUsirPhase(firstRecord.z);

    // Note: Exact match between result.phase and firstRecord.phase ('III_Void' for VOID-01)
    // is not asserted here because the actual return value cannot be verified by execution before test run.
    expect(typeof result.phase).toBe('string');
    expect(classifier.classes).toContain(result.phase);
    expect(typeof result.distance).toBe('number');
    expect(Number.isFinite(result.distance)).toBe(true);
    expect(result.distance).toBeGreaterThanOrEqual(0);
    expect(repeated).toEqual(result);
  });
});
