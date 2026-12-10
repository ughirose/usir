import { describe, expect, it } from 'vitest';
import {
  ALL_PHASES,
  applyEqualizer,
  CLOSED_LOOP_BENCHMARK_CORPUS,
} from '@nishiki/usir-core';
import {
  createPlotailorDrawerState,
  PlotailorEqualizerController,
} from '../src/index.js';

const SOUSEKI_TEXT =
  '吾輩は猫である。名前はまだ無い。どこで生れたかとんと見当がつかぬ。何でも薄暗いじめじめした所でニャーニャー泣いていた事だけは記憶している。吾輩はここで始めて人間というものを見た。しかもあとで聞くとそれは書生という人間中で一番獰悪な種族であったそうだ。この書生というのは時々我々を捕えて煮て食うという話である。しかしその当時は何という考もなかったから別段恐しいとも思わなかった。ただ彼の掌に載せられてスーと持ち上げられた時何だかフワフワした感じがあったばかりである。';

const DEADZONE_TEXT = CLOSED_LOOP_BENCHMARK_CORPUS[0]!.sourceText;

describe('PlotailorEqualizer', () => {
  describe('createPlotailorDrawerState slider normalization', () => {
    it('clips finite initialSliders strictly into [0.0, 2.0] and applies them to modulatedQ', () => {
      const state = createPlotailorDrawerState(SOUSEKI_TEXT, {
        initialSliders: {
          flux: -0.5,
          lattice: 0.0,
          void: 2.0,
          shock: 3.75,
        },
      });

      expect(state.sliders).toEqual({
        flux: 0.0,
        lattice: 0.0,
        void: 2.0,
        shock: 2.0,
      });

      const expectedQ = applyEqualizer(state.extraction.q, {
        alpha_flux: 0.0,
        alpha_lattice: 0.0,
        alpha_void: 2.0,
        alpha_shock: 2.0,
      });
      expect(state.modulatedQ).toHaveLength(12);
      expect(state.modulatedQ).toEqual(expectedQ);
      expect(state.modulatedQ.every((v) => Number.isFinite(v) && v >= 0.0 && v <= 1.0)).toBe(true);
      // Flux (0, 4, 8) and Lattice (1, 5, 9) are zeroed at gain 0.0
      expect(state.modulatedQ[0]).toBe(0.0);
      expect(state.modulatedQ[4]).toBe(0.0);
      expect(state.modulatedQ[8]).toBe(0.0);
      expect(state.modulatedQ[1]).toBe(0.0);
      expect(state.modulatedQ[5]).toBe(0.0);
      expect(state.modulatedQ[9]).toBe(0.0);

      // -0 is normalized to +0
      const negZeroState = createPlotailorDrawerState(SOUSEKI_TEXT, {
        initialSliders: { flux: -0 },
      });
      expect(Object.is(negZeroState.sliders.flux, 0)).toBe(true);
    });

    it('falls back to 1.0 for non-finite initialSliders (NaN, Infinity, -Infinity) without NaN in modulatedQ', () => {
      const state = createPlotailorDrawerState(SOUSEKI_TEXT, {
        initialSliders: {
          flux: Number.NaN,
          lattice: Number.POSITIVE_INFINITY,
          void: Number.NEGATIVE_INFINITY,
          shock: 1.5,
        },
      });

      expect(state.sliders).toEqual({
        flux: 1.0,
        lattice: 1.0,
        void: 1.0,
        shock: 1.5,
      });
      expect(state.modulatedQ).toHaveLength(12);
      expect(state.modulatedQ.every(Number.isFinite)).toBe(true);
      expect(state.modulatedQ).toEqual(
        applyEqualizer(state.extraction.q, {
          alpha_flux: 1.0,
          alpha_lattice: 1.0,
          alpha_void: 1.0,
          alpha_shock: 1.5,
        })
      );
    });

    it('falls back to 1.0 when initialSliders keys are explicitly undefined or omitted', () => {
      const state = createPlotailorDrawerState(SOUSEKI_TEXT, {
        initialSliders: {
          flux: undefined,
          lattice: 0.6,
          void: undefined,
        },
      });

      expect(state.sliders).toEqual({
        flux: 1.0,
        lattice: 0.6,
        void: 1.0,
        shock: 1.0,
      });
      expect(state.modulatedQ.every(Number.isFinite)).toBe(true);
      expect(state.modulatedQ).toEqual(
        applyEqualizer(state.extraction.q, {
          alpha_flux: 1.0,
          alpha_lattice: 0.6,
          alpha_void: 1.0,
          alpha_shock: 1.0,
        })
      );
    });
  });

  describe('PlotailorEqualizerController.setSliders normalization', () => {
    it('clips finite updates to [0.0, 2.0] including exact boundaries and -0', () => {
      const controller = new PlotailorEqualizerController(SOUSEKI_TEXT);

      const clipped = controller.setSliders({
        flux: -10.0,
        lattice: 0.0,
        void: 2.0,
        shock: 4.2,
      });
      expect(clipped.sliders).toEqual({
        flux: 0.0,
        lattice: 0.0,
        void: 2.0,
        shock: 2.0,
      });
      expect(clipped.modulatedQ).toEqual(
        applyEqualizer(clipped.extraction.q, {
          alpha_flux: 0.0,
          alpha_lattice: 0.0,
          alpha_void: 2.0,
          alpha_shock: 2.0,
        })
      );

      const boundary = controller.setSliders({
        flux: -0,
        lattice: 0.001,
        void: 1.999,
        shock: 0.0,
      });
      expect(Object.is(boundary.sliders.flux, 0)).toBe(true);
      expect(boundary.sliders).toEqual({
        flux: 0.0,
        lattice: 0.001,
        void: 1.999,
        shock: 0.0,
      });
    });

    it('preserves current slider values for non-finite updates (NaN, Infinity, -Infinity)', () => {
      const controller = new PlotailorEqualizerController(SOUSEKI_TEXT, {
        initialSliders: {
          flux: 0.4,
          lattice: 1.6,
          void: 0.8,
          shock: 1.2,
        },
      });

      const afterNonFinite = controller.setSliders({
        flux: Number.NaN,
        lattice: Number.POSITIVE_INFINITY,
        void: Number.NEGATIVE_INFINITY,
      });
      expect(afterNonFinite.sliders).toEqual({
        flux: 0.4,
        lattice: 1.6,
        void: 0.8,
        shock: 1.2,
      });
      expect(afterNonFinite.modulatedQ.every(Number.isFinite)).toBe(true);
      expect(afterNonFinite.modulatedQ).toEqual(
        applyEqualizer(afterNonFinite.extraction.q, {
          alpha_flux: 0.4,
          alpha_lattice: 1.6,
          alpha_void: 0.8,
          alpha_shock: 1.2,
        })
      );

      const afterMixed = controller.setSliders({
        flux: 1.9,
        lattice: Number.NaN,
        void: 2.5,
        shock: Number.NEGATIVE_INFINITY,
      });
      expect(afterMixed.sliders).toEqual({
        flux: 1.9,
        lattice: 1.6,
        void: 2.0,
        shock: 1.2,
      });
      expect(afterMixed.modulatedQ.every(Number.isFinite)).toBe(true);
      expect(afterMixed.modulatedQ).toEqual(
        applyEqualizer(afterMixed.extraction.q, {
          alpha_flux: 1.9,
          alpha_lattice: 1.6,
          alpha_void: 2.0,
          alpha_shock: 1.2,
        })
      );
    });

    it('preserves current slider values when updated with explicit undefined properties or empty object', () => {
      const controller = new PlotailorEqualizerController(SOUSEKI_TEXT);
      controller.setSliders({
        flux: 0.3,
        lattice: 1.7,
        void: 0.6,
        shock: 1.4,
      });

      const afterUndefined = controller.setSliders({
        flux: undefined,
        lattice: undefined,
        void: 1.1,
        shock: undefined,
      });
      expect(afterUndefined.sliders).toEqual({
        flux: 0.3,
        lattice: 1.7,
        void: 1.1,
        shock: 1.4,
      });
      expect(afterUndefined.modulatedQ.every(Number.isFinite)).toBe(true);
      expect(afterUndefined.modulatedQ).toEqual(
        applyEqualizer(afterUndefined.extraction.q, {
          alpha_flux: 0.3,
          alpha_lattice: 1.7,
          alpha_void: 1.1,
          alpha_shock: 1.4,
        })
      );

      const afterEmpty = controller.setSliders({});
      expect(afterEmpty.sliders).toEqual({
        flux: 0.3,
        lattice: 1.7,
        void: 1.1,
        shock: 1.4,
      });
    });
  });

  describe('PlotailorEqualizerController lifecycle', () => {
    it('preserves placement and sliders while resetting rewritePreview on setText', () => {
      const controller = new PlotailorEqualizerController(DEADZONE_TEXT, {
        placement: 'bottom-dock',
        initialSliders: {
          flux: 0.5,
          lattice: 1.5,
          void: 0.25,
          shock: 1.75,
        },
      });

      const preview = controller.generateRewriteProposal();
      expect(controller.getState().rewritePreview).toBe(preview);

      const nextState = controller.setText(SOUSEKI_TEXT);
      expect(nextState.text).toBe(SOUSEKI_TEXT);
      expect(nextState.constitution.placement).toBe('bottom-dock');
      expect(nextState.sliders).toEqual({
        flux: 0.5,
        lattice: 1.5,
        void: 0.25,
        shock: 1.75,
      });
      expect(nextState.rewritePreview).toBeNull();
      expect(nextState.modulatedQ).toEqual(
        applyEqualizer(nextState.extraction.q, {
          alpha_flux: 0.5,
          alpha_lattice: 1.5,
          alpha_void: 0.25,
          alpha_shock: 1.75,
        })
      );
    });

    it('returns current text unchanged when applyRewrite is called without a rewritePreview', () => {
      const controller = new PlotailorEqualizerController(SOUSEKI_TEXT, {
        placement: 'bottom-dock',
        initialSliders: { flux: 0.7 },
      });
      const beforeState = controller.getState();
      expect(beforeState.rewritePreview).toBeNull();

      const applied = controller.applyRewrite();
      expect(applied).toBe(SOUSEKI_TEXT);
      expect(controller.getState()).toBe(beforeState);
      expect(controller.getState().text).toBe(SOUSEKI_TEXT);
      expect(controller.getState().constitution.placement).toBe('bottom-dock');
      expect(controller.getState().sliders.flux).toBe(0.7);
    });

    it('selects III_Void by default for V_Deadzone and II_Critical otherwise in generateRewriteProposal', () => {
      const deadController = new PlotailorEqualizerController(DEADZONE_TEXT, {
        placement: 'bottom-dock',
        initialSliders: { void: 1.8 },
      });
      expect(deadController.getState().phaseIndicator.phase).toBe('V_Deadzone');

      const deadPreview = deadController.generateRewriteProposal();
      expect(deadPreview.targetPhase).toBe('III_Void');
      expect(deadPreview.directives.targetPhase).toBe('III_Void');
      expect(deadPreview.originalText).toBe(DEADZONE_TEXT);
      expect(deadController.getState().rewritePreview).toBe(deadPreview);

      const healthyController = new PlotailorEqualizerController(SOUSEKI_TEXT);
      expect(healthyController.getState().phaseIndicator.phase).not.toBe('V_Deadzone');

      const healthyPreview = healthyController.generateRewriteProposal();
      expect(healthyPreview.targetPhase).toBe('II_Critical');
      expect(healthyPreview.directives.targetPhase).toBe('II_Critical');
      expect(healthyPreview.originalText).toBe(SOUSEKI_TEXT);
      expect(healthyController.getState().rewritePreview).toBe(healthyPreview);

      // Explicit targetPhase overrides the default selection
      const explicitPreview = deadController.generateRewriteProposal('I_Crystalline');
      expect(explicitPreview.targetPhase).toBe('I_Crystalline');
      expect(explicitPreview.directives.targetPhase).toBe('I_Crystalline');

      // Applying the rewrite keeps placement and sliders while clearing rewritePreview
      const appliedText = deadController.applyRewrite();
      expect(appliedText).toBe(explicitPreview.rewrittenText);
      expect(deadController.getState().text).toBe(explicitPreview.rewrittenText);
      expect(deadController.getState().constitution.placement).toBe('bottom-dock');
      expect(deadController.getState().sliders.void).toBe(1.8);
      expect(deadController.getState().rewritePreview).toBeNull();
    });
  });

  describe('empty string input handling', () => {
    it('handles empty string input stably in createPlotailorDrawerState and PlotailorEqualizerController', () => {
      const state = createPlotailorDrawerState('');

      expect(state.text).toBe('');
      expect(state.constitution).toEqual({
        placement: 'right-detail-drawer',
        widthRatio: 0.25,
        allowPopupModal: false,
        autoInterruptTyping: false,
      });
      expect(state.extraction.q).toEqual(new Array(12).fill(0));
      expect(state.extraction.p).toEqual(new Array(12).fill(0));
      expect(state.extraction.len_cv).toBe(0);
      expect(state.extraction.cadence_alive).toBe(1.0);
      expect(ALL_PHASES).toContain(state.phaseIndicator.phase);
      expect(state.phaseIndicator.isDeadzone).toBe(true);
      expect(state.phaseIndicator.deadzoneWarningBadge).not.toBeNull();
      expect(state.phaseIndicator.deadzoneWarningBadge?.active).toBe(true);
      expect(state.phaseIndicator.deadzoneWarningBadge?.severity).toBe('error');
      expect(state.phaseIndicator.deadzoneWarningBadge?.color).toBe('#f59e0b');
      expect(state.spectrumBars.all12).toHaveLength(12);
      for (const bar of state.spectrumBars.all12) {
        expect(bar.value).toBe(0);
        expect(bar.momentum).toBe(0);
      }
      expect(state.sliders).toEqual({
        flux: 1.0,
        lattice: 1.0,
        void: 1.0,
        shock: 1.0,
      });
      expect(state.modulatedQ).toEqual(new Array(12).fill(0));
      expect(state.rewritePreview).toBeNull();

      // Default constructor uses empty string
      const controller = new PlotailorEqualizerController();
      expect(controller.getState().text).toBe('');
      expect(controller.applyRewrite()).toBe('');

      const afterSliders = controller.setSliders({
        flux: 2.5,
        lattice: -1.0,
        void: Number.NaN,
        shock: undefined,
      });
      expect(afterSliders.sliders).toEqual({
        flux: 2.0,
        lattice: 0.0,
        void: 1.0,
        shock: 1.0,
      });
      expect(afterSliders.modulatedQ).toEqual(new Array(12).fill(0));

      const expectedDefaultTarget =
        controller.getState().phaseIndicator.phase === 'V_Deadzone'
          ? 'III_Void'
          : 'II_Critical';
      const preview = controller.generateRewriteProposal();
      expect(preview.originalText).toBe('');
      expect(preview.targetPhase).toBe(expectedDefaultTarget);
      expect(preview.rewrittenText.length).toBeGreaterThan(0);
      expect(preview.beforeLenCv).toBe(0);
      expect(Number.isFinite(preview.afterLenCv)).toBe(true);
    });
  });
});
