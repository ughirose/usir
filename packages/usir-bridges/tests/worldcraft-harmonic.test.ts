import { describe, expect, it, vi } from 'vitest';
import {
  ALL_PHASES,
  CANONICAL_PARTICLES,
  extractUsir24d,
  mixStyleParticles,
  type Usir24dResult,
} from '@nishiki/usir-core';
import {
  WorldCraftHarmonicBridge,
  type JoHaKyuStage,
  type SceneDescriptor,
  type SceneHarmonicPoint,
} from '../src/worldcraftHarmonic.js';
import { determinePhaseFromState } from '../src/plotailorEqualizer.js';

const JO_TEXT =
  '静かな朝だった。庭に白い霜が降りていた。誰もいない縁側で、湯呑みの湯気だけがゆっくりと立っていた。ただそれだけの時間があった。';

const HA_TEXT =
  'だが、裏山が崩れた。突如として大地が激しい地鳴りを立てて震動し、黒い土煙が天を衝く。息を呑む暇すらなかった。瓦礫が一斉に崩落してきた。';

const KYU_TEXT =
  '飛び退く！紙一重で梁をかわし、叫び声をあげながら広場へ疾走した。崩壊の轟音が背後を覆い尽くした。';

const AI_DEADZONE_TEXT =
  '人工知能の発展に伴い、多様なシステムにおいて効率的な処理が実現されている状況であると言える。自然言語処理技術の向上により、様々な分野において高度な自動化が進められている傾向が見受けられる。今後の展望としても、継続的な最適化が行われることが期待されると考えられるのである。このような動向を踏まえ、適切な対応策を講じることが重要であると思われる。';

function makeExtraction(overrides: {
  kappa_kin?: number;
  phi_void?: number;
  IV_Shock?: number;
  psi_order?: number;
}): Usir24dResult {
  return {
    q: new Array(12).fill(0),
    p: new Array(12).fill(0),
    z_24d: new Array(24).fill(0),
    groups: {
      I_Flux: 0,
      II_Lattice: 0,
      III_Void: 0,
      IV_Shock: overrides.IV_Shock ?? 0,
    },
    order_params: {
      psi_order: overrides.psi_order ?? 0,
      phi_void: overrides.phi_void ?? 0,
      kappa_kin: overrides.kappa_kin ?? 0,
    },
    len_cv: 0,
    abst_bloat: 0,
    concrete_dens: 0,
    abstract_b_mean: 0,
    sluggish_mean: 0,
    cadence_alive: 1.0,
  };
}

function makeHarmonicPoint(
  sceneId: string,
  stage: JoHaKyuStage,
  empiricalTension: number,
  isDeadzoneSlump = false
): SceneHarmonicPoint {
  return {
    sceneId,
    stage,
    empiricalTension,
    targetTension: stage === 'jo' ? 0.25 : stage === 'ha' ? 0.6 : 0.85,
    phase: isDeadzoneSlump ? 'V_Deadzone' : 'II_Critical',
    lenCv: isDeadzoneSlump ? 0.1 : 0.5,
    cadenceAlive: isDeadzoneSlump ? 0.2 : 0.9,
    kappaKin: isDeadzoneSlump ? 0.1 : 0.6,
    phiVoid: 0.3,
    shockMomentum: 0.4,
    isDeadzoneSlump,
  };
}

describe('WorldCraftHarmonicBridge', () => {
  const bridge = new WorldCraftHarmonicBridge();

  describe('calculateEmpiricalTension', () => {
    it('computes weighted tension from kappa_kin, IV_Shock, and inverse phi_void', () => {
      const extraction = makeExtraction({
        kappa_kin: 0.6,
        IV_Shock: 0.4,
        phi_void: 0.2,
      });
      // 0.40 * (0.6 / 1.2) + 0.35 * 0.4 + 0.25 * (1 - 0.2) = 0.20 + 0.14 + 0.20 = 0.54
      expect(bridge.calculateEmpiricalTension(extraction)).toBeCloseTo(0.54, 10);
    });

    it('saturates kappa_kin contribution at 1.2', () => {
      const half = bridge.calculateEmpiricalTension(
        makeExtraction({ kappa_kin: 0.6, IV_Shock: 0, phi_void: 1.0 })
      );
      const atCap = bridge.calculateEmpiricalTension(
        makeExtraction({ kappa_kin: 1.2, IV_Shock: 0, phi_void: 1.0 })
      );
      const aboveCap = bridge.calculateEmpiricalTension(
        makeExtraction({ kappa_kin: 3.6, IV_Shock: 0, phi_void: 1.0 })
      );

      expect(half).toBeCloseTo(0.2, 10);
      expect(atCap).toBeCloseTo(0.4, 10);
      expect(aboveCap).toBeCloseTo(0.4, 10);
    });

    it('clamps output to [0.0, 1.0] at and beyond boundaries', () => {
      expect(
        bridge.calculateEmpiricalTension(
          makeExtraction({ kappa_kin: 0, IV_Shock: 0, phi_void: 1.0 })
        )
      ).toBe(0);

      expect(
        bridge.calculateEmpiricalTension(
          makeExtraction({ kappa_kin: 1.2, IV_Shock: 1.0, phi_void: 0.0 })
        )
      ).toBe(1);

      expect(
        bridge.calculateEmpiricalTension(
          makeExtraction({ kappa_kin: -1.2, IV_Shock: -0.5, phi_void: 2.0 })
        )
      ).toBe(0);

      expect(
        bridge.calculateEmpiricalTension(
          makeExtraction({ kappa_kin: 2.4, IV_Shock: 1.5, phi_void: -0.5 })
        )
      ).toBe(1);
    });

    it('returns non-zero baseline tension for empty-text extraction due to phi_void=0 and kappa_kin=0.04', () => {
      // Note: extractUsir24d('') sets phi_void = 0.0 and kappa_kin = 0.04,
      // so empirical tension evaluates to 0.40 * (0.04 / 1.2) + 0.25 * (1 - 0) ~= 0.2633.
      const emptyExt = extractUsir24d('');
      const expected = 0.4 * (0.04 / 1.2) + 0.25;
      expect(bridge.calculateEmpiricalTension(emptyExt)).toBeCloseTo(expected, 10);
    });
  });

  describe('mapTensionToParticle', () => {
    it('defaults stage to ha and matches PoE mixStyleParticles output', () => {
      const def = bridge.mapTensionToParticle(0.5);
      const explicit = bridge.mapTensionToParticle(0.5, 'ha');

      expect(def).toEqual(explicit);
      expect(def.name).toBe('PoE_Harmonic_HA_T0.50');
      expect(def.sourceParticles).toEqual([
        'AMBER_CRITICAL',
        'LIGHTNING_RUPTURE',
        'OBSIDIAN_VOID',
      ]);
      expect(def.weights).toHaveLength(3);
      expect(def.weights[0]).toBeCloseTo(0.65 / 1.1, 10);
      expect(def.weights[1]).toBeCloseTo(0.35 / 1.1, 10);
      expect(def.weights[2]).toBeCloseTo(0.1 / 1.1, 10);
      expect(def.weights.reduce((acc, w) => acc + w, 0)).toBeCloseTo(1.0, 10);

      expect(def.mu_mix).toHaveLength(24);
      expect(def.precision_mix).toHaveLength(24);
      for (const row of def.precision_mix) {
        expect(row).toHaveLength(24);
      }

      const directMix = mixStyleParticles(
        [
          CANONICAL_PARTICLES['AMBER_CRITICAL']!,
          CANONICAL_PARTICLES['LIGHTNING_RUPTURE']!,
          CANONICAL_PARTICLES['OBSIDIAN_VOID']!,
        ],
        def.weights
      );
      expect(def.mu_mix).toEqual(directMix.mu_mix);
      expect(def.precision_mix).toEqual(directMix.precision_mix);
    });

    it('computes normalized weights for jo stage at boundaries 0.0 and 1.0', () => {
      const joLow = bridge.mapTensionToParticle(0.0, 'jo');
      expect(joLow.name).toBe('PoE_Harmonic_JO_T0.00');
      expect(joLow.sourceParticles).toEqual([
        'PORCELAIN_CRYSTAL',
        'OBSIDIAN_VOID',
        'AMBER_CRITICAL',
      ]);
      expect(joLow.weights[0]).toBeCloseTo(0.7 / 1.1, 10);
      expect(joLow.weights[1]).toBeCloseTo(0.4 / 1.1, 10);
      expect(joLow.weights[2]).toBeCloseTo(0.0, 10);

      const joHigh = bridge.mapTensionToParticle(1.0, 'jo');
      expect(joHigh.name).toBe('PoE_Harmonic_JO_T1.00');
      expect(joHigh.weights[0]).toBeCloseTo(0.3 / 0.9, 10);
      expect(joHigh.weights[1]).toBeCloseTo(0.2 / 0.9, 10);
      expect(joHigh.weights[2]).toBeCloseTo(0.4 / 0.9, 10);
      expect(joHigh.weights[2]!).toBeGreaterThan(joLow.weights[2]!);
      expect(joHigh.weights[0]!).toBeLessThan(joLow.weights[0]!);
    });

    it('computes normalized weights for ha stage at boundaries 0.0 and 1.0', () => {
      const haLow = bridge.mapTensionToParticle(0.0, 'ha');
      expect(haLow.name).toBe('PoE_Harmonic_HA_T0.00');
      expect(haLow.weights[0]).toBeCloseTo(0.8, 10);
      expect(haLow.weights[1]).toBeCloseTo(0.0, 10);
      expect(haLow.weights[2]).toBeCloseTo(0.2, 10);

      const haHigh = bridge.mapTensionToParticle(1.0, 'ha');
      expect(haHigh.name).toBe('PoE_Harmonic_HA_T1.00');
      expect(haHigh.weights[0]).toBeCloseTo(0.5 / 1.2, 10);
      expect(haHigh.weights[1]).toBeCloseTo(0.7 / 1.2, 10);
      expect(haHigh.weights[2]).toBeCloseTo(0.0, 10);
    });

    it('switches kyu particle blend at the 0.7 tension threshold', () => {
      const kyuZero = bridge.mapTensionToParticle(0.0, 'kyu');
      const kyuBelow = bridge.mapTensionToParticle(0.69, 'kyu');
      expect(kyuBelow.name).toBe('PoE_Harmonic_KYU_T0.69');
      expect(kyuBelow.sourceParticles).toEqual([
        'OBSIDIAN_VOID',
        'AMBER_CRITICAL',
        'LIGHTNING_RUPTURE',
      ]);
      expect(kyuBelow.weights[0]).toBeCloseTo(0.6, 10);
      expect(kyuBelow.weights[1]).toBeCloseTo(0.3, 10);
      expect(kyuBelow.weights[2]).toBeCloseTo(0.1, 10);
      expect(kyuZero.mu_mix).toEqual(kyuBelow.mu_mix);
      expect(kyuZero.weights).toEqual(kyuBelow.weights);

      const kyuAtThreshold = bridge.mapTensionToParticle(0.7, 'kyu');
      expect(kyuAtThreshold.name).toBe('PoE_Harmonic_KYU_T0.70');
      expect(kyuAtThreshold.sourceParticles).toEqual([
        'LIGHTNING_RUPTURE',
        'AMBER_CRITICAL',
      ]);
      expect(kyuAtThreshold.weights[0]).toBeCloseTo(0.7, 10);
      expect(kyuAtThreshold.weights[1]).toBeCloseTo(0.3, 10);

      const kyuMax = bridge.mapTensionToParticle(1.0, 'kyu');
      expect(kyuMax.name).toBe('PoE_Harmonic_KYU_T1.00');
      expect(kyuMax.weights[0]).toBeCloseTo(1.0, 10);
      expect(kyuMax.weights[1]).toBeCloseTo(0.0, 10);

      const lightning = CANONICAL_PARTICLES['LIGHTNING_RUPTURE']!;
      for (let i = 0; i < 24; i++) {
        expect(kyuMax.mu_mix[i]).toBeCloseTo(lightning.mu[i]!, 10);
        expect(kyuMax.precision_mix[i]![i]).toBeCloseTo(
          lightning.precision[i]![i]!,
          10
        );
      }
    });

    it('clamps out-of-range tension values to [0.0, 1.0]', () => {
      expect(bridge.mapTensionToParticle(-0.5, 'jo')).toEqual(
        bridge.mapTensionToParticle(0.0, 'jo')
      );
      expect(bridge.mapTensionToParticle(1.5, 'jo')).toEqual(
        bridge.mapTensionToParticle(1.0, 'jo')
      );
      expect(bridge.mapTensionToParticle(-10, 'ha')).toEqual(
        bridge.mapTensionToParticle(0.0, 'ha')
      );
      expect(bridge.mapTensionToParticle(2.5, 'kyu')).toEqual(
        bridge.mapTensionToParticle(1.0, 'kyu')
      );
    });
  });

  describe('analyzeScene', () => {
    it('assigns default stage and stage-specific default targetTension values', () => {
      const defaultHa = bridge.analyzeScene('s-def', HA_TEXT);
      expect(defaultHa.sceneId).toBe('s-def');
      expect(defaultHa.stage).toBe('ha');
      expect(defaultHa.targetTension).toBe(0.6);

      const jo = bridge.analyzeScene('s-jo', JO_TEXT, 'jo');
      expect(jo.stage).toBe('jo');
      expect(jo.targetTension).toBe(0.25);

      const kyu = bridge.analyzeScene('s-kyu', KYU_TEXT, 'kyu');
      expect(kyu.stage).toBe('kyu');
      expect(kyu.targetTension).toBe(0.85);
    });

    it('respects explicit targetTension including 0.0', () => {
      const zeroTarget = bridge.analyzeScene('s-zero', KYU_TEXT, 'kyu', 0);
      expect(zeroTarget.targetTension).toBe(0);

      const customTarget = bridge.analyzeScene('s-custom', JO_TEXT, 'jo', 0.42);
      expect(customTarget.targetTension).toBe(0.42);
    });

    it('populates all metrics consistently with extractUsir24d and determinePhaseFromState', () => {
      const extraction = extractUsir24d(KYU_TEXT);
      const point = bridge.analyzeScene('s-metrics', KYU_TEXT, 'kyu');

      expect(point.empiricalTension).toBeCloseTo(
        bridge.calculateEmpiricalTension(extraction),
        10
      );
      expect(point.empiricalTension).toBeGreaterThanOrEqual(0);
      expect(point.empiricalTension).toBeLessThanOrEqual(1);
      expect(point.phase).toBe(determinePhaseFromState(extraction));
      expect(ALL_PHASES).toContain(point.phase);
      expect(point.lenCv).toBe(extraction.len_cv);
      expect(point.cadenceAlive).toBe(extraction.cadence_alive);
      expect(point.kappaKin).toBe(extraction.order_params.kappa_kin);
      expect(point.phiVoid).toBe(extraction.order_params.phi_void);
      expect(point.shockMomentum).toBe(extraction.groups.IV_Shock);
      expect(point.isDeadzoneSlump).toBe(false);
    });

    it('flags AI deadzone text as deadzone slump', () => {
      const point = bridge.analyzeScene('s-dead', AI_DEADZONE_TEXT, 'ha');
      expect(point.isDeadzoneSlump).toBe(true);
      expect(point.empiricalTension).toBeGreaterThanOrEqual(0);
      expect(point.empiricalTension).toBeLessThanOrEqual(1);
    });

    it('handles empty and whitespace-only text and flags deadzone slump', () => {
      // Empty / whitespace text yields len_cv = 0.0 and kappa_kin = 0.04,
      // satisfying (len_cv < 0.28 && kappa_kin < 0.35), so isDeadzoneSlump is true.
      const emptyPoint = bridge.analyzeScene('empty', '', 'jo');
      const wsPoint = bridge.analyzeScene('ws', '   \n\t  ', 'jo');
      const emptyExt = extractUsir24d('');

      expect(emptyPoint.sceneId).toBe('empty');
      expect(emptyPoint.stage).toBe('jo');
      expect(emptyPoint.targetTension).toBe(0.25);
      expect(emptyPoint.empiricalTension).toBeCloseTo(
        0.4 * (0.04 / 1.2) + 0.25,
        10
      );
      expect(emptyPoint.phase).toBe(determinePhaseFromState(emptyExt));
      expect(ALL_PHASES).toContain(emptyPoint.phase);
      expect(emptyPoint.lenCv).toBe(0);
      expect(emptyPoint.cadenceAlive).toBe(1);
      expect(emptyPoint.kappaKin).toBe(0.04);
      expect(emptyPoint.phiVoid).toBe(0);
      expect(emptyPoint.shockMomentum).toBe(0);
      expect(emptyPoint.isDeadzoneSlump).toBe(true);

      expect(wsPoint.empiricalTension).toBe(emptyPoint.empiricalTension);
      expect(wsPoint.phase).toBe(emptyPoint.phase);
      expect(wsPoint.lenCv).toBe(0);
      expect(wsPoint.cadenceAlive).toBe(1);
      expect(wsPoint.kappaKin).toBe(0.04);
      expect(wsPoint.phiVoid).toBe(0);
      expect(wsPoint.shockMomentum).toBe(0);
      expect(wsPoint.isDeadzoneSlump).toBe(true);
    });

    it('handles single-character text stably without NaN', () => {
      const point = bridge.analyzeScene('single-char', 'あ');
      expect(Number.isFinite(point.empiricalTension)).toBe(true);
      expect(point.empiricalTension).toBeGreaterThanOrEqual(0);
      expect(point.empiricalTension).toBeLessThanOrEqual(1);
      expect(point.lenCv).toBe(0);
      expect(ALL_PHASES).toContain(point.phase);
    });
  });

  describe('evaluateSequence', () => {
    it('returns empty consistent result with recommendation for empty sequence', () => {
      const result = bridge.evaluateSequence([]);
      expect(result).toEqual({
        trajectory: [],
        isConsistent: true,
        deadzoneDetected: false,
        maxTension: 0,
        minTension: 0,
        dynamicRange: 0,
        recommendations: ['Sequence is empty.'],
      });
    });

    it('handles single-scene sequence with default jo stage and narrow dynamic range', () => {
      // For length === 1, i === 0 takes precedence over i === scenes.length - 1, so default stage is 'jo'.
      const healthySingle = bridge.evaluateSequence([
        { id: 'only-one', text: JO_TEXT },
      ]);
      expect(healthySingle.trajectory).toHaveLength(1);
      expect(healthySingle.trajectory[0]!.stage).toBe('jo');
      expect(healthySingle.trajectory[0]!.targetTension).toBe(0.25);
      expect(healthySingle.maxTension).toBe(healthySingle.minTension);
      expect(healthySingle.dynamicRange).toBe(0);
      expect(healthySingle.deadzoneDetected).toBe(false);
      expect(healthySingle.isConsistent).toBe(false);
      expect(healthySingle.recommendations).toEqual([
        'Dramatic dynamic range is too narrow (0.00 < 0.15). Expand the contrast between Jo exposition stillness and Ha/Kyu climactic rupture.',
      ]);

      const emptySingle = bridge.evaluateSequence([
        { id: 'empty-one', text: '' },
      ]);
      expect(emptySingle.deadzoneDetected).toBe(true);
      expect(emptySingle.isConsistent).toBe(false);
      expect(emptySingle.dynamicRange).toBe(0);
      expect(emptySingle.recommendations).toHaveLength(2);
      expect(emptySingle.recommendations[0]).toContain(
        'Scene "empty-one" (JO) exhibits AI Deadzone Slump (CV_L = 0.00, Cadence = 1.00).'
      );
      expect(emptySingle.recommendations[1]).toContain(
        'Dramatic dynamic range is too narrow (0.00 < 0.15).'
      );
    });

    it('assigns default jo/ha/kyu stages across 2, 3, and 4 scenes when stage is omitted', () => {
      const two = bridge.evaluateSequence([
        { id: 'a', text: JO_TEXT },
        { id: 'b', text: KYU_TEXT },
      ]);
      expect(two.trajectory.map((p) => p.stage)).toEqual(['jo', 'kyu']);

      const three = bridge.evaluateSequence([
        { id: 'a', text: JO_TEXT },
        { id: 'b', text: HA_TEXT },
        { id: 'c', text: KYU_TEXT },
      ]);
      expect(three.trajectory.map((p) => p.stage)).toEqual(['jo', 'ha', 'kyu']);

      const four = bridge.evaluateSequence([
        { id: 'a', text: JO_TEXT },
        { id: 'b', text: HA_TEXT },
        { id: 'c', text: HA_TEXT, targetTension: 0.72 },
        { id: 'd', text: KYU_TEXT },
      ]);
      expect(four.trajectory.map((p) => p.stage)).toEqual([
        'jo',
        'ha',
        'ha',
        'kyu',
      ]);
      expect(four.trajectory[2]!.targetTension).toBe(0.72);
    });

    it('evaluates healthy Jo-Ha-Kyu progression as consistent with no recommendations', () => {
      const scenes: SceneDescriptor[] = [
        { id: 'scene-01', text: JO_TEXT },
        { id: 'scene-02', text: HA_TEXT },
        { id: 'scene-03', text: KYU_TEXT },
      ];
      const result = bridge.evaluateSequence(scenes);

      expect(result.trajectory).toHaveLength(3);
      expect(result.deadzoneDetected).toBe(false);
      expect(result.dynamicRange).toBeGreaterThanOrEqual(0.15);
      expect(result.isConsistent).toBe(true);
      expect(result.recommendations).toEqual([]);

      const tensions = result.trajectory.map((p) => p.empiricalTension);
      expect(result.maxTension).toBe(Math.max(...tensions));
      expect(result.minTension).toBe(Math.min(...tensions));
      expect(result.dynamicRange).toBeCloseTo(
        result.maxTension - result.minTension,
        10
      );
    });

    it('flags narrow dynamic range without triggering inverted progression when tensions are equal', () => {
      const result = bridge.evaluateSequence([
        { id: 'flat-jo', text: JO_TEXT, stage: 'jo' },
        { id: 'flat-kyu', text: JO_TEXT, stage: 'kyu' },
      ]);

      expect(result.deadzoneDetected).toBe(false);
      expect(result.dynamicRange).toBe(0);
      expect(result.isConsistent).toBe(false);
      expect(result.recommendations).toHaveLength(1);
      expect(result.recommendations[0]).toContain(
        'Dramatic dynamic range is too narrow (0.00 < 0.15).'
      );
    });

    it('detects inverted progression comparing average Jo tension against Ha/Kyu peak', () => {
      const inverted = bridge.evaluateSequence([
        { id: 'inv-jo', text: KYU_TEXT, stage: 'jo' },
        { id: 'inv-kyu', text: JO_TEXT, stage: 'kyu' },
      ]);

      const avgJo = inverted.trajectory[0]!.empiricalTension;
      const maxHaKyu = inverted.trajectory[1]!.empiricalTension;
      expect(avgJo).toBeGreaterThan(maxHaKyu);
      expect(inverted.deadzoneDetected).toBe(false);
      expect(inverted.isConsistent).toBe(false);
      expect(inverted.recommendations).toContain(
        `Inverted progression detected: Jo tension (${avgJo.toFixed(2)}) exceeds Ha/Kyu peak (${maxHaKyu.toFixed(2)}).`
      );

      // Multi-Jo averaging: (KYU + JO) / 2 > JO -> inverted
      const multiJoInverted = bridge.evaluateSequence([
        { id: 'jo-1', text: KYU_TEXT, stage: 'jo' },
        { id: 'jo-2', text: JO_TEXT, stage: 'jo' },
        { id: 'kyu-1', text: JO_TEXT, stage: 'kyu' },
      ]);
      expect(multiJoInverted.isConsistent).toBe(false);
      expect(
        multiJoInverted.recommendations.some((r) =>
          r.startsWith('Inverted progression detected:')
        )
      ).toBe(true);

      // Multi-Jo averaging: (KYU + JO) / 2 < KYU -> not inverted
      const multiJoValid = bridge.evaluateSequence([
        { id: 'jo-1', text: KYU_TEXT, stage: 'jo' },
        { id: 'jo-2', text: JO_TEXT, stage: 'jo' },
        { id: 'kyu-1', text: KYU_TEXT, stage: 'kyu' },
      ]);
      expect(
        multiJoValid.recommendations.some((r) =>
          r.startsWith('Inverted progression detected:')
        )
      ).toBe(false);
    });

    it('skips inverted progression check when either Jo or Ha/Kyu stage is absent', () => {
      const allJo = bridge.evaluateSequence([
        { id: 'jo-a', text: KYU_TEXT, stage: 'jo' },
        { id: 'jo-b', text: JO_TEXT, stage: 'jo' },
      ]);
      expect(
        allJo.recommendations.some((r) =>
          r.startsWith('Inverted progression detected:')
        )
      ).toBe(false);

      const noJo = bridge.evaluateSequence([
        { id: 'ha-a', text: KYU_TEXT, stage: 'ha' },
        { id: 'kyu-b', text: JO_TEXT, stage: 'kyu' },
      ]);
      expect(
        noJo.recommendations.some((r) =>
          r.startsWith('Inverted progression detected:')
        )
      ).toBe(false);
    });

    it('records deadzone slump recommendation with scene metadata', () => {
      const result = bridge.evaluateSequence([
        { id: 's-jo', text: JO_TEXT, stage: 'jo' },
        { id: 's-dead', text: AI_DEADZONE_TEXT, stage: 'ha' },
        { id: 's-kyu', text: KYU_TEXT, stage: 'kyu' },
      ]);

      const deadPoint = result.trajectory[1]!;
      expect(deadPoint.isDeadzoneSlump).toBe(true);
      expect(result.deadzoneDetected).toBe(true);
      expect(result.isConsistent).toBe(false);
      expect(result.recommendations).toContain(
        `Scene "s-dead" (HA) exhibits AI Deadzone Slump (CV_L = ${deadPoint.lenCv.toFixed(2)}, Cadence = ${deadPoint.cadenceAlive.toFixed(2)}). Inject LIGHTNING_RUPTURE catalyst to break rhythmic monotony.`
      );
    });

    it('enforces exact dynamicRange=0.15 and avgJo>maxHaKyu boundary conditions', () => {
      const localBridge = new WorldCraftHarmonicBridge();
      const spy = vi.spyOn(localBridge, 'analyzeScene');

      // Exact dynamicRange === 0.15 -> consistent
      spy
        .mockReturnValueOnce(makeHarmonicPoint('s1', 'jo', 0.0, false))
        .mockReturnValueOnce(makeHarmonicPoint('s2', 'kyu', 0.15, false));
      const atBoundary = localBridge.evaluateSequence([
        { id: 's1', text: 'a', stage: 'jo' },
        { id: 's2', text: 'b', stage: 'kyu' },
      ]);
      expect(atBoundary.dynamicRange).toBe(0.15);
      expect(atBoundary.isConsistent).toBe(true);
      expect(atBoundary.recommendations).toEqual([]);

      // Just below dynamicRange < 0.15 -> inconsistent
      spy
        .mockReturnValueOnce(makeHarmonicPoint('s1', 'jo', 0.0, false))
        .mockReturnValueOnce(makeHarmonicPoint('s2', 'kyu', 0.1499, false));
      const belowBoundary = localBridge.evaluateSequence([
        { id: 's1', text: 'a', stage: 'jo' },
        { id: 's2', text: 'b', stage: 'kyu' },
      ]);
      expect(belowBoundary.isConsistent).toBe(false);
      expect(
        belowBoundary.recommendations.some((r) =>
          r.startsWith('Dramatic dynamic range is too narrow')
        )
      ).toBe(true);

      // avgJo === maxHaKyu with dynamicRange >= 0.15 -> consistent (strict >)
      spy
        .mockReturnValueOnce(makeHarmonicPoint('s1', 'jo', 0.5, false))
        .mockReturnValueOnce(makeHarmonicPoint('s2', 'ha', 0.3, false))
        .mockReturnValueOnce(makeHarmonicPoint('s3', 'kyu', 0.5, false));
      const equalPeak = localBridge.evaluateSequence([
        { id: 's1', text: 'a', stage: 'jo' },
        { id: 's2', text: 'b', stage: 'ha' },
        { id: 's3', text: 'c', stage: 'kyu' },
      ]);
      expect(equalPeak.isConsistent).toBe(true);
      expect(equalPeak.recommendations).toEqual([]);

      // avgJo > maxHaKyu with dynamicRange >= 0.15 -> inconsistent
      spy
        .mockReturnValueOnce(makeHarmonicPoint('s1', 'jo', 0.51, false))
        .mockReturnValueOnce(makeHarmonicPoint('s2', 'ha', 0.3, false))
        .mockReturnValueOnce(makeHarmonicPoint('s3', 'kyu', 0.5, false));
      const abovePeak = localBridge.evaluateSequence([
        { id: 's1', text: 'a', stage: 'jo' },
        { id: 's2', text: 'b', stage: 'ha' },
        { id: 's3', text: 'c', stage: 'kyu' },
      ]);
      expect(abovePeak.isConsistent).toBe(false);
      expect(abovePeak.recommendations).toEqual([
        'Inverted progression detected: Jo tension (0.51) exceeds Ha/Kyu peak (0.50).',
      ]);

      spy.mockRestore();
    });
  });
});

describe('WorldCraftHarmonicBridge non-finite input validation', () => {
  const bridge = new WorldCraftHarmonicBridge();
  const nonFinite = [NaN, Infinity, -Infinity];

  it.each(nonFinite)('mapTensionToParticle throws RangeError for tension=%s', (value) => {
    for (const stage of ['jo', 'ha', 'kyu'] as const) {
      expect(() => bridge.mapTensionToParticle(value, stage)).toThrow(RangeError);
    }
  });

  it.each(nonFinite)('analyzeScene throws RangeError for targetTension=%s', (value) => {
    expect(() => bridge.analyzeScene('s', JO_TEXT, 'jo', value)).toThrow(RangeError);
  });

  it('evaluateSequence propagates RangeError for non-finite targetTension', () => {
    expect(() =>
      bridge.evaluateSequence([{ id: 's', text: JO_TEXT, stage: 'jo', targetTension: NaN }])
    ).toThrow(RangeError);
  });

  it('still clamps finite out-of-range values and accepts undefined targetTension', () => {
    const mapped = bridge.mapTensionToParticle(5, 'ha');
    expect(mapped.name).toBe('PoE_Harmonic_HA_T1.00');
    expect(mapped.weights.every((w) => Number.isFinite(w))).toBe(true);
    expect(bridge.analyzeScene('s', JO_TEXT, 'jo').targetTension).toBe(0.25);
    expect(bridge.analyzeScene('s', JO_TEXT, 'jo', 0.4).targetTension).toBe(0.4);
  });
});
