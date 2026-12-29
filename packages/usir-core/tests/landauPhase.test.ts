import { describe, it, expect } from 'vitest';
import {
  invertMatrixGaussJordan,
  fitPhaseClassifier,
  predictPhase,
  classifyPhase,
} from '../src/dynamics/landauPhase.js';

describe('landauPhase boundary & validation guards', () => {
  describe('invertMatrixGaussJordan', () => {
    it('throws on empty matrix', () => {
      expect(() => invertMatrixGaussJordan([])).toThrow(/empty/i);
    });

    it('throws on non-square matrix', () => {
      expect(() => invertMatrixGaussJordan([[1, 2]])).toThrow(/square/i);
      expect(() => invertMatrixGaussJordan([[1, 2], [3]])).toThrow(/square/i);
    });

    it('throws on non-finite matrix entries', () => {
      expect(() =>
        invertMatrixGaussJordan([
          [1, NaN],
          [0, 1],
        ])
      ).toThrow(/non-finite/i);
      expect(() =>
        invertMatrixGaussJordan([
          [Infinity, 0],
          [0, 1],
        ])
      ).toThrow(/non-finite/i);
    });

    it('handles 1x1 zero matrix without Infinity', () => {
      const inv = invertMatrixGaussJordan([[0]]);
      expect(inv).toHaveLength(1);
      expect(Number.isFinite(inv[0]![0])).toBe(true);
    });

    it('handles degenerate matrix with A[r][r] === -1e-4 without division by zero', () => {
      const inv = invertMatrixGaussJordan([
        [-1e-4, 0],
        [0, 0],
      ]);
      expect(inv).toHaveLength(2);
      for (const row of inv) {
        for (const val of row) {
          expect(Number.isFinite(val)).toBe(true);
        }
      }
      expect(inv[0]![0]).toBeCloseTo(-5000, 6);
      expect(inv[1]![1]).toBeCloseTo(10000, 6);
    });

    it('inverts normal regular matrices accurately', () => {
      expect(invertMatrixGaussJordan([[4]])).toEqual([[0.25]]);
      const inv = invertMatrixGaussJordan([
        [2, 0],
        [0, 4],
      ]);
      expect(inv[0]![0]).toBeCloseTo(0.5, 10);
      expect(inv[0]![1]).toBeCloseTo(0, 10);
      expect(inv[1]![0]).toBeCloseTo(0, 10);
      expect(inv[1]![1]).toBeCloseTo(0.25, 10);
    });
  });

  describe('fitPhaseClassifier', () => {
    it('throws explicit Error on empty data', () => {
      expect(() => fitPhaseClassifier([])).toThrow(/empty/i);
    });

    it('throws on empty feature vector', () => {
      expect(() =>
        fitPhaseClassifier([{ phase: 'I_Crystalline', features: [] }])
      ).toThrow(/empty/i);
    });

    it('throws on feature dimension mismatch across samples', () => {
      expect(() =>
        fitPhaseClassifier([
          { phase: 'I_Crystalline', features: [1, 2] },
          { phase: 'II_Critical', features: [1, 2, 3] },
        ])
      ).toThrow(/mismatch/i);
    });

    it('throws on non-finite feature values', () => {
      expect(() =>
        fitPhaseClassifier([
          { phase: 'I_Crystalline', features: [1, NaN] },
          { phase: 'II_Critical', features: [2, 3] },
        ])
      ).toThrow(/non-finite/i);
      expect(() =>
        fitPhaseClassifier([
          { phase: 'I_Crystalline', features: [1, Infinity] },
          { phase: 'II_Critical', features: [2, 3] },
        ])
      ).toThrow(/non-finite/i);
    });
  });

  describe('predictPhase', () => {
    const classifier = fitPhaseClassifier([
      { phase: 'I_Crystalline', features: [0, 0] },
      { phase: 'I_Crystalline', features: [0.1, -0.1] },
      { phase: 'III_Void', features: [10, 10] },
      { phase: 'III_Void', features: [10.1, 9.9] },
    ]);

    it('throws on input vector dimension mismatch', () => {
      expect(() => predictPhase([], classifier)).toThrow(/length/i);
      expect(() => predictPhase([0], classifier)).toThrow(/length/i);
      expect(() => predictPhase([0, 0, 0], classifier)).toThrow(/length/i);
    });

    it('throws on non-finite input vector entries instead of silently returning classes[0]', () => {
      expect(() => predictPhase([NaN, 0], classifier)).toThrow(/non-finite/i);
      expect(() => predictPhase([0, Infinity], classifier)).toThrow(/non-finite/i);
      expect(() => predictPhase([-Infinity, 0], classifier)).toThrow(/non-finite/i);
    });

    it('throws when classifier has no classes', () => {
      expect(() =>
        predictPhase([0, 0], {
          classes: [],
          mu_tr: [0, 0],
          sd_tr: [1, 1],
          inv_cov: [
            [1, 0],
            [0, 1],
          ],
          centroids: new Map(),
        })
      ).toThrow(/class/i);
    });

    it('predicts nearest class with finite non-negative distance on valid input', () => {
      const res1 = predictPhase([0, 0], classifier);
      expect(res1.phase).toBe('I_Crystalline');
      expect(Number.isFinite(res1.distance)).toBe(true);
      expect(res1.distance).toBeGreaterThanOrEqual(0);

      const res2 = predictPhase([10, 10], classifier);
      expect(res2.phase).toBe('III_Void');
      expect(Number.isFinite(res2.distance)).toBe(true);
      expect(res2.distance).toBeGreaterThanOrEqual(0);
    });
  });

  describe('classifyPhase', () => {
    it('classifies a valid 24d vector and rejects invalid length or NaN', () => {
      const valid = classifyPhase(new Array(24).fill(0.5));
      expect(typeof valid.phase).toBe('string');
      expect(Number.isFinite(valid.distance)).toBe(true);
      expect(valid.distance).toBeGreaterThanOrEqual(0);

      expect(() => classifyPhase(new Array(23).fill(0.5))).toThrow(/length/i);
      const withNaN = new Array(24).fill(0.5);
      withNaN[0] = NaN;
      expect(() => classifyPhase(withNaN)).toThrow(/non-finite/i);
    });
  });
});
