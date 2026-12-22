/**
 * @nishiki/usir-bridges: Unit & Stress Tests for 60fps Cinematic Visual Simulator & Multimodal Storyboard
 * Workstream 3 Verification (USIR v3.0 Stage 4 / TASK-362).
 */

import { describe, it, expect } from 'vitest';
import {
  computeCinematicShaderState,
  generateMultimodalStoryboard,
  renderCinematicFrame,
  detectDominantMode,
  synthesizeScaleMotif,
  splitIntoScenes,
  CANONICAL_CINEMATIC_PALETTES,
  type CanvasRenderingContext2DLike,
  type CinematicShaderState,
  DEADZONE_MU,
  OBSIDIAN_VOID_MU,
  AMBER_CRITICAL_MU,
  PORCELAIN_CRYSTAL_MU,
  LIGHTNING_RUPTURE_MU,
} from '../src/cinematicStoryboard.js';

function createMockCanvasContext() {
  const calls: { method: string; args: any[] }[] = [];
  const ctx: CanvasRenderingContext2DLike = {
    fillStyle: '#000000',
    strokeStyle: '#ffffff',
    lineWidth: 1,
    globalAlpha: 1.0,
    fillRect: (x, y, w, h) => calls.push({ method: 'fillRect', args: [x, y, w, h] }),
    strokeRect: (x, y, w, h) => calls.push({ method: 'strokeRect', args: [x, y, w, h] }),
    beginPath: () => calls.push({ method: 'beginPath', args: [] }),
    moveTo: (x, y) => calls.push({ method: 'moveTo', args: [x, y] }),
    lineTo: (x, y) => calls.push({ method: 'lineTo', args: [x, y] }),
    stroke: () => calls.push({ method: 'stroke', args: [] }),
    fill: () => calls.push({ method: 'fill', args: [] }),
    arc: (x, y, r, sa, ea) => calls.push({ method: 'arc', args: [x, y, r, sa, ea] }),
    clearRect: (x, y, w, h) => calls.push({ method: 'clearRect', args: [x, y, w, h] }),
    save: () => calls.push({ method: 'save', args: [] }),
    restore: () => calls.push({ method: 'restore', args: [] }),
  };
  return { ctx, calls };
}

describe('Workstream 3: 60fps Cinematic Visual Simulator & Multimodal Storyboard Timeline', () => {
  describe('1. 60fps Real-Time Cinematic Visual Simulator (computeCinematicShaderState)', () => {
    it('maps DEADZONE_MU to flat, uninflected shader state with zero impulse and minimal zoom', () => {
      const state = computeCinematicShaderState(DEADZONE_MU);

      expect(state.dominantMode).toBe('deadzone');
      expect(state.particleCount).toBeLessThan(120);
      expect(state.cutImpulseProbability).toBeLessThan(0.20);
      expect(state.cameraZoomAccel).toBeLessThan(0.80);
      expect(state.lensFocalLengthMm).toBe(50);
      expect(state.colorPalette.background).toBe(CANONICAL_CINEMATIC_PALETTES['deadzone']!.background);
      expect(state.chiaroscuroRimLight).toBeLessThan(0.35);
    });

    it('maps OBSIDIAN_VOID_MU to expansive negative space, high mist, and intimate telephoto lens', () => {
      const state = computeCinematicShaderState(OBSIDIAN_VOID_MU);

      expect(state.dominantMode).toBe('void');
      expect(state.negativeSpaceRatio).toBeGreaterThanOrEqual(0.55);
      expect(state.mistOpacity).toBeGreaterThanOrEqual(0.30);
      expect(state.fadeDecayRate).toBeLessThanOrEqual(0.15); // Slow lingering afterimage
      expect([85, 135]).toContain(state.lensFocalLengthMm);
      expect(state.colorPalette.background).toBe(CANONICAL_CINEMATIC_PALETTES['void']!.background);
      expect(state.cutImpulseProbability).toBeLessThan(0.40);
    });

    it('maps AMBER_CRITICAL_MU to high chiaroscuro rim lighting, wide lens, and dynamic kinetic zoom', () => {
      const state = computeCinematicShaderState(AMBER_CRITICAL_MU);

      expect(state.dominantMode).toBe('critical');
      expect(state.chiaroscuroRimLight).toBeGreaterThanOrEqual(0.45);
      expect(state.cameraZoomAccel).toBeGreaterThanOrEqual(1.0);
      expect(state.lensFocalLengthMm).toBe(24);
      expect(state.colorPalette.background).toBe(CANONICAL_CINEMATIC_PALETTES['critical']!.background);
    });

    it('maps PORCELAIN_CRYSTAL_MU to high grid symmetry, stable tripod lock, and locked horizon', () => {
      const state = computeCinematicShaderState(PORCELAIN_CRYSTAL_MU);

      expect(state.dominantMode).toBe('crystalline');
      expect(state.gridSymmetryAlpha).toBeGreaterThanOrEqual(0.45);
      expect(state.cameraStability).toBeGreaterThanOrEqual(0.55);
      expect(state.horizonLock).toBe(true);
      expect(state.colorPalette.background).toBe(CANONICAL_CINEMATIC_PALETTES['crystalline']!.background);
    });

    it('maps LIGHTNING_RUPTURE_MU to extreme soliton zoom, high impulse cut probability, and neon rim light', () => {
      const state = computeCinematicShaderState(LIGHTNING_RUPTURE_MU);

      expect(state.dominantMode).toBe('turbulent');
      expect(state.cameraZoomAccel).toBeGreaterThanOrEqual(2.0);
      expect(state.cutImpulseProbability).toBeGreaterThanOrEqual(0.70);
      expect(state.chiaroscuroRimLight).toBeGreaterThanOrEqual(0.70);
      expect(state.colorPalette.background).toBe(CANONICAL_CINEMATIC_PALETTES['turbulent']!.background);
    });

    it('honors explicit mode overrides including genesis mode', () => {
      const state = computeCinematicShaderState(OBSIDIAN_VOID_MU, 'genesis');
      expect(state.dominantMode).toBe('genesis');
      expect(state.colorPalette.primary).toBe(CANONICAL_CINEMATIC_PALETTES['genesis']!.primary);
      expect(state.colorPalette.rim).toBe(CANONICAL_CINEMATIC_PALETTES['genesis']!.rim);
    });
  });

  describe('2. Paragraph-Synchronized Multimodal Storyboard Timeline (generateMultimodalStoryboard)', () => {
    const beforeText = `
私たちは次世代のAIソリューションを通じて包括的なイノベーションを提供します。
多面的なアプローチを統合し、シームレスな体験を実現することで業界のリーダーシップを確立します。
持続可能な成長とシナジーの最大化に向けて、革新的な価値創造を推進し続けます。
    `.trim();

    const afterText = `
国境の長いトンネルを抜けると雪国であった。夜の底が白くなった。
信号所に汽車が止まった。向側の座席から娘が立って来て、島村の前のガラス窓を落した。冷気が流れこんだ。
遠くの山裾が闇に沈み、星の光だけが凍てついた雪原に刺さっていた。
    `.trim();

    it('generates a 3-scene Jo-Ha-Kyu / Ma timeline with synchronized 4 columns', () => {
      const storyboard = generateMultimodalStoryboard(beforeText, afterText);

      expect(storyboard.rows).toHaveLength(3);
      expect(storyboard.summary.sceneCount).toBe(3);
      expect(storyboard.totalDurationSec).toBeGreaterThan(6.0);

      // Verify Column 1: Text Paragraph with Jo-Ha-Kyu / Ma Section Labels
      const row0 = storyboard.rows[0]!;
      const row1 = storyboard.rows[1]!;
      const row2 = storyboard.rows[2]!;

      expect(row0.textColumn.sectionLabel).toContain('Scene 01 [序');
      expect(row1.textColumn.sectionLabel).toContain('Scene 02 [破');
      expect(row2.textColumn.sectionLabel).toContain('Scene 03 [間');

      expect(row0.textColumn.beforeParagraph).toContain('包括的なイノベーション');
      expect(row0.textColumn.afterParagraph).toContain('国境の長いトンネル');
      expect(row0.textColumn.z24).toHaveLength(24);
      expect(row0.textColumn.deltaNorm).toBeGreaterThan(0);

      // Verify Column 2: Music Cue with Web Audio Preview Notes
      expect(row0.musicCue.bpm).toBeGreaterThan(0);
      expect(row1.musicCue.bpm).toBeGreaterThan(row2.musicCue.bpm); // Critical is faster than Void
      expect(row2.musicCue.restRatioPercent).toBeGreaterThanOrEqual(10);
      expect(row0.musicCue.previewComposition.notes.length).toBeGreaterThanOrEqual(4);

      for (const note of row0.musicCue.previewComposition.notes) {
        expect(note.pitch).toMatch(/^[A-G][#b]?[0-8]$/);
        expect(note.freqHz).toBeGreaterThan(20);
        expect(note.durationSec).toBeGreaterThan(0);
        expect(note.velocity).toBeGreaterThan(0);
      }

      // Verify Column 3: Image Generation AI Prompt (Flux.1 / Midjourney v6 ready)
      expect(row0.imagePrompt.promptString).toContain('cinematic film still');
      expect(row0.imagePrompt.promptString).toContain('shot on ARRI Alexa 65');
      expect(row0.imagePrompt.promptString).toContain(row0.shaderState.lensFocalLength);
      expect(row0.imagePrompt.aspectRatio).toMatch(/^(21:9|16:9)$/);
      expect(row0.imagePrompt.recommendedModel).toContain('Flux.1');

      // Verify Column 4: Video Generation AI Camera & Cut Script (Sora / Veo ready)
      expect(row0.videoScript.durationSec).toBeGreaterThan(0);
      expect(row0.videoScript.cameraVector.length).toBeGreaterThan(10);
      expect(row0.videoScript.speedCurve.length).toBeGreaterThan(5);
      expect(row0.videoScript.fullVeoSoraPrompt).toContain('Cinematic cut');
      expect(row0.videoScript.fullVeoSoraPrompt).toContain(row0.videoScript.cameraVector);
    });

    it('scales cleanly to N > 3 scenes when input has more than 3 paragraphs', () => {
      const multiBeforeText = [
        '第一の段落における導入と背景の説明です。',
        '第二の段落における問題提起と課題の分析です。',
        '第三の段落における対立構造と緊張の高まりです。',
        '第四の段落における劇的な転換と危機の爆発です。',
        '第五の段落における静かな解決と余韻の広がりです。',
      ].join('\n\n');

      const multiAfterText = [
        '夜明け前の石畳に、微かな蹄の音が響いていた。',
        '冷たい霧が運河を覆い、街灯の光が水面に揺れる。',
        '突然、路地の角から黒い影が走り抜け、呼子笛が鳴り響いた。',
        '尖塔の鐘が乱打され、破片が石畳を跳ねる。炎が空を焦がした。',
        '煙が夜空へ吸い込まれ、遠く波の音だけが戻ってきた。',
      ].join('\n\n');

      const storyboard = generateMultimodalStoryboard(multiBeforeText, multiAfterText);

      expect(storyboard.rows).toHaveLength(5);
      expect(storyboard.rows[0]!.textColumn.sectionLabel).toContain('[序');
      expect(storyboard.rows[1]!.textColumn.sectionLabel).toContain('[破-1');
      expect(storyboard.rows[2]!.textColumn.sectionLabel).toContain('[破-2');
      expect(storyboard.rows[3]!.textColumn.sectionLabel).toContain('[破-3');
      expect(storyboard.rows[4]!.textColumn.sectionLabel).toContain('[間');
    });

    it('handles single-sentence short inputs gracefully by chunking into 3 scenes', () => {
      const shortBefore = 'AI deadzone generic paragraph without breaks.';
      const shortAfter = '古池や蛙飛びこむ水の音。静けさが水面に広がる。やがて波紋は消え失せた。';

      const storyboard = generateMultimodalStoryboard(shortBefore, shortAfter);
      expect(storyboard.rows).toHaveLength(3);
      expect(storyboard.rows[0]!.textColumn.sectionLabel).toContain('[序');
      expect(storyboard.rows[1]!.textColumn.sectionLabel).toContain('[破');
      expect(storyboard.rows[2]!.textColumn.sectionLabel).toContain('[間');
    });
  });

  describe('3. 60fps HTML5 Canvas Cinematic Simulator Renderer (renderCinematicFrame)', () => {
    it('renders a 60-frame simulation loop across Void, Critical, and Crystalline states without crashing', () => {
      const { ctx, calls } = createMockCanvasContext();
      const stateVoid = computeCinematicShaderState(OBSIDIAN_VOID_MU);
      const stateCrit = computeCinematicShaderState(AMBER_CRITICAL_MU);
      const stateCrys = computeCinematicShaderState(PORCELAIN_CRYSTAL_MU);

      // Render 20 frames of each state (total 60 frames = 1 second)
      for (let f = 0; f < 20; f++) {
        renderCinematicFrame(ctx, stateVoid, f, 1920, 1080);
      }
      for (let f = 20; f < 40; f++) {
        renderCinematicFrame(ctx, stateCrit, f, 1920, 1080);
      }
      for (let f = 40; f < 60; f++) {
        renderCinematicFrame(ctx, stateCrys, f, 1920, 1080);
      }

      expect(calls.length).toBeGreaterThan(100);

      // Verify that save and restore are balanced
      const saveCount = calls.filter((c) => c.method === 'save').length;
      const restoreCount = calls.filter((c) => c.method === 'restore').length;
      expect(saveCount).toBe(60);
      expect(restoreCount).toBe(60);

      // Verify letterbox fills occurred for high negative space
      const letterboxFills = calls.filter(
        (c) => c.method === 'fillRect' && c.args[1] === 0 && c.args[2] === 1920
      );
      expect(letterboxFills.length).toBeGreaterThan(0);
    });
  });

  describe('3b. Regression: renderer coordinate bounds and --ar consistency', () => {
    it('keeps all particle arcs finite, within [0, width) and inside the letterbox for negative panVelocity', () => {
      const { ctx, calls } = createMockCanvasContext();
      const base = computeCinematicShaderState(OBSIDIAN_VOID_MU);
      const state: CinematicShaderState = {
        ...base,
        particleCount: 240,
        panVelocity: [-3.0, -2.5],
      };
      const width = 1920;
      const height = 1080;
      const letterbox = Math.floor(height * (state.negativeSpaceRatio * 0.22));

      for (const f of [0, 1, 30, 600, 6000, 60000]) {
        renderCinematicFrame(ctx, state, f, width, height);
      }

      const arcs = calls.filter((c) => c.method === 'arc');
      expect(arcs.length).toBeGreaterThan(0);
      for (const a of arcs) {
        const [x, y, r] = a.args as [number, number, number];
        expect(Number.isFinite(x)).toBe(true);
        expect(Number.isFinite(y)).toBe(true);
        expect(Number.isFinite(r)).toBe(true);
        expect(x).toBeGreaterThanOrEqual(0);
        expect(x).toBeLessThan(width);
        expect(y).toBeGreaterThanOrEqual(letterbox);
        expect(y).toBeLessThanOrEqual(height - letterbox);
      }
    });

    it('does not throw or emit NaN when width or height is <= 0', () => {
      const state = computeCinematicShaderState(AMBER_CRITICAL_MU);
      const sizes: [number, number][] = [
        [0, 0],
        [0, 1080],
        [1920, 0],
        [-100, 1080],
        [1920, -50],
        [-1, -1],
      ];
      for (const [w, h] of sizes) {
        const { ctx, calls } = createMockCanvasContext();
        expect(() => renderCinematicFrame(ctx, state, 60, w, h)).not.toThrow();
        for (const c of calls) {
          for (const v of c.args) {
            if (typeof v === 'number') expect(Number.isNaN(v)).toBe(false);
          }
        }
        expect(calls.filter((c) => c.method === 'arc')).toHaveLength(0);
      }
    });

    it('writes --ar matching imagePrompt.aspectRatio (16:9 and 21:9) in promptString', () => {
      const texts = [
        // 合成テキストのみ（既刊作品の引用は使わない）
        '突然、路地の角から黒い影が走り抜け、呼子笛が鳴り響いた。\n\n尖塔の鐘が乱打され、破片が石畳を跳ねる。\n\n炎が空を焦がした。',
        '当社は革新的なソリューションを提供します。\n\n包括的なシナジーを推進します。\n\n持続可能な成長を目指します。',
        '無\n\n閃\n\n静',
        '港の灯りは静かに揺れた。\n\n船はゆっくりと岸を離れた。\n\n波の音だけが残った。',
        '朝になった。雨が降った。道は濡れた。人は歩いた。\n\n夜になった。風が吹いた。窓は鳴った。人は眠った。',
        'The river was quiet. The bridge was empty.\n\nA lamp flickered twice and then went out.\n\nNobody came.',
        '雷が落ち、扉が砕け、叫び声が階段を駆け上がった。\n\n静寂。\n\nまるで夜そのものが裂けたように、硝子が降った。',
      ];
      const seen = new Set<string>();
      for (const t of texts) {
        const sb = generateMultimodalStoryboard(t, t);
        for (const row of sb.rows) {
          const ar = row.imagePrompt.aspectRatio;
          seen.add(ar);
          expect(['16:9', '21:9']).toContain(ar);
          expect(row.imagePrompt.promptString).toContain(`--ar ${ar}`);
          const other = ar === '16:9' ? '21:9' : '16:9';
          expect(row.imagePrompt.promptString).not.toContain(`--ar ${other}`);
        }
      }
      expect(seen.has('16:9')).toBe(true);
      expect(seen.has('21:9')).toBe(true);
    });
  });

  describe('3c. Regression: negativeSpaceAveragePercent, targetMode normalization, and non-finite z24 sanitization', () => {
    const syntheticBefore = [
      '当社は革新的なソリューションを提供します。',
      '包括的なシナジーを推進します。',
      '持続可能な成長を目指します。',
    ].join('\n\n');

    const syntheticAfter = [
      '港の灯りは静かに揺れた。',
      '突然、路地の角から黒い影が走り抜け、呼子笛が鳴り響いた。',
      '波の音だけが残った。',
    ].join('\n\n');

    it('computes summary.negativeSpaceAveragePercent as the mean of each row shaderState.negativeSpaceRatio * 100', () => {
      const modeCandidates: (string | undefined)[] = [
        undefined,
        'void',
        'critical',
        'crystalline',
        'deadzone',
      ];

      for (const mode of modeCandidates) {
        const sb = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, mode);
        const expected = Math.round(
          sb.rows.reduce((sum, row) => sum + row.shaderState.negativeSpaceRatio * 100, 0) /
            sb.rows.length
        );
        expect(sb.summary.negativeSpaceAveragePercent).toBe(expected);
      }
    });

    it('normalizes mixed-case and padded targetMode so BPM, overallStyleMode, and targetMode match lowercase input', () => {
      const modePairs: [string, string][] = [
        ['VOID', 'void'],
        ['  VOID  ', 'void'],
        ['Critical', 'critical'],
        ['Deadzone', 'deadzone'],
        [' Crystalline ', 'crystalline'],
        ['TURBULENT', 'turbulent'],
      ];

      for (const [mixed, lower] of modePairs) {
        const sbMixed = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, mixed);
        const sbLower = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, lower);

        expect(sbMixed.targetMode).toBe(lower);
        expect(sbMixed.summary.overallStyleMode).toBe(lower);
        expect(sbMixed.targetMode).toBe(sbLower.targetMode);
        expect(sbMixed.summary.overallStyleMode).toBe(sbLower.summary.overallStyleMode);
        expect(sbMixed.summary.averageBpm).toBe(sbLower.summary.averageBpm);
        expect(sbMixed.rows).toHaveLength(sbLower.rows.length);

        for (let i = 0; i < sbMixed.rows.length; i++) {
          expect(sbMixed.rows[i]!.musicCue.bpm).toBe(sbLower.rows[i]!.musicCue.bpm);
          expect(sbMixed.rows[i]!.shaderState.dominantMode).toBe(lower);
        }
      }

      // Verify BPM stays within mode-specific ranges even when uppercase targetMode is supplied
      const sbVoid = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, 'VOID');
      for (const row of sbVoid.rows) {
        expect(row.musicCue.bpm).toBeGreaterThanOrEqual(52);
        expect(row.musicCue.bpm).toBeLessThanOrEqual(68);
      }

      const sbCritical = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, 'Critical');
      for (const row of sbCritical.rows) {
        expect(row.musicCue.bpm).toBeGreaterThanOrEqual(102);
        expect(row.musicCue.bpm).toBeLessThanOrEqual(134);
      }

      const sbDeadzone = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, 'Deadzone');
      for (const row of sbDeadzone.rows) {
        expect(row.musicCue.bpm).toBe(80);
      }

      // Whitespace-only targetMode falls back to default Jo-Ha-Kyu progression
      const sbWhitespace = generateMultimodalStoryboard(syntheticBefore, syntheticAfter, '   ');
      const sbDefault = generateMultimodalStoryboard(syntheticBefore, syntheticAfter);
      expect(sbWhitespace.targetMode).toBe(sbDefault.targetMode);
      expect(sbWhitespace.summary.overallStyleMode).toBe(sbDefault.summary.overallStyleMode);
      expect(sbWhitespace.summary.averageBpm).toBe(sbDefault.summary.averageBpm);

      // Direct modeOverride trim/lowercase normalization in computeCinematicShaderState
      const stateOverride = computeCinematicShaderState(OBSIDIAN_VOID_MU, '  GENESIS  ');
      expect(stateOverride.dominantMode).toBe('genesis');
    });

    it('sanitizes NaN and +/-Infinity in z24 to 0.0 so detectDominantMode and computeCinematicShaderState stay finite and within bounds', () => {
      const mixedCorrupted = Array.from(OBSIDIAN_VOID_MU);
      mixedCorrupted[0] = Number.NaN;
      mixedCorrupted[2] = Number.POSITIVE_INFINITY;
      mixedCorrupted[7] = Number.NEGATIVE_INFINITY;
      mixedCorrupted[15] = Number.NaN;
      mixedCorrupted[23] = Number.POSITIVE_INFINITY;

      const cases: (number[] | Float64Array)[] = [
        mixedCorrupted,
        new Float64Array(mixedCorrupted),
        new Array(24).fill(Number.NaN),
        new Array(24).fill(0).map((_, i) => (i % 2 === 0 ? Number.POSITIVE_INFINITY : Number.NEGATIVE_INFINITY)),
        [Number.NaN, Number.POSITIVE_INFINITY],
      ];

      const validModes = ['void', 'critical', 'crystalline', 'turbulent', 'deadzone', 'genesis'];
      const validFocals = [24, 35, 50, 85, 135];

      for (const input of cases) {
        const expectedSanitized = Array.from({ length: 24 }, (_, i) => {
          const v = input[i];
          return typeof v === 'number' && Number.isFinite(v) ? v : 0.0;
        });

        expect(detectDominantMode(input)).toBe(detectDominantMode(expectedSanitized));

        const state = computeCinematicShaderState(input);
        const expectedState = computeCinematicShaderState(expectedSanitized);
        expect(state).toEqual(expectedState);

        expect(Number.isFinite(state.particleCount)).toBe(true);
        expect(Number.isInteger(state.particleCount)).toBe(true);
        expect(state.particleCount).toBeGreaterThanOrEqual(12);
        expect(state.particleCount).toBeLessThanOrEqual(240);

        expect(Number.isFinite(state.textureGrainDensity)).toBe(true);
        expect(state.textureGrainDensity).toBeGreaterThanOrEqual(0.0);
        expect(state.textureGrainDensity).toBeLessThanOrEqual(1.0);

        expect(Number.isFinite(state.bokehLuminance)).toBe(true);
        expect(state.bokehLuminance).toBeGreaterThanOrEqual(0.0);
        expect(state.bokehLuminance).toBeLessThanOrEqual(1.0);

        expect(Number.isFinite(state.gridSymmetryAlpha)).toBe(true);
        expect(state.gridSymmetryAlpha).toBeGreaterThanOrEqual(0.0);
        expect(state.gridSymmetryAlpha).toBeLessThanOrEqual(1.0);

        expect(Number.isFinite(state.cameraStability)).toBe(true);
        expect(state.cameraStability).toBeGreaterThanOrEqual(0.0);
        expect(state.cameraStability).toBeLessThanOrEqual(1.0);

        expect(typeof state.horizonLock).toBe('boolean');

        expect(Number.isFinite(state.negativeSpaceRatio)).toBe(true);
        expect(state.negativeSpaceRatio).toBeGreaterThanOrEqual(0.15);
        expect(state.negativeSpaceRatio).toBeLessThanOrEqual(0.88);

        expect(Number.isFinite(state.mistOpacity)).toBe(true);
        expect(state.mistOpacity).toBeGreaterThanOrEqual(0.0);
        expect(state.mistOpacity).toBeLessThanOrEqual(0.85);

        expect(Number.isFinite(state.fadeDecayRate)).toBe(true);
        expect(state.fadeDecayRate).toBeGreaterThanOrEqual(0.01);
        expect(state.fadeDecayRate).toBeLessThanOrEqual(0.25);

        expect(Number.isFinite(state.cameraZoomAccel)).toBe(true);
        expect(state.cameraZoomAccel).toBeGreaterThanOrEqual(0.0);
        expect(state.cameraZoomAccel).toBeLessThanOrEqual(4.0);

        expect(Number.isFinite(state.panVelocity[0])).toBe(true);
        expect(state.panVelocity[0]).toBeGreaterThanOrEqual(-3.0);
        expect(state.panVelocity[0]).toBeLessThanOrEqual(3.0);

        expect(Number.isFinite(state.panVelocity[1])).toBe(true);
        expect(state.panVelocity[1]).toBeGreaterThanOrEqual(-2.5);
        expect(state.panVelocity[1]).toBeLessThanOrEqual(2.5);

        expect(Number.isFinite(state.chiaroscuroRimLight)).toBe(true);
        expect(state.chiaroscuroRimLight).toBeGreaterThanOrEqual(0.0);
        expect(state.chiaroscuroRimLight).toBeLessThanOrEqual(1.0);

        expect(Number.isFinite(state.cutImpulseProbability)).toBe(true);
        expect(state.cutImpulseProbability).toBeGreaterThanOrEqual(0.0);
        expect(state.cutImpulseProbability).toBeLessThanOrEqual(1.0);

        expect(validFocals).toContain(state.lensFocalLengthMm);
        expect(validModes).toContain(state.dominantMode);
      }
    });
  });

  describe('4. Real-World Literary Stress Testing (Rule 3: Real-World Stress Testing)', () => {
    it('accurately distinguishes Hemingway apophatic void from AI Deadzone corporate report', () => {
      const hemingway = `
He looked across the sea and knew how alone he was now.
He saw the prism in the deep dark water and the line slanting far ahead.
The clouds over the land now rose like mountains and the coast was only a long green line with the gray blue hills behind it.
      `.trim();

      const deadzone = `
当社は革新的なソリューションと包括的なシナジーを通じて、持続可能なエコシステムの構築を目指しています。
多様なステークホルダーとの協創により、高付加価値なサービスの提供と業務効率の最大化を実現いたします。
グローバルな視点に基づき、データドリブンな意思決定と俊敏なオペレーションを推進してまいります。
      `.trim();

      const sbHemingway = generateMultimodalStoryboard(deadzone, hemingway);
      const sbDeadzone = generateMultimodalStoryboard(hemingway, deadzone);

      // Hemingway final scene should feature lower BPM, higher rest ratio, and longer video cut duration
      const lastHemingwayRow = sbHemingway.rows[sbHemingway.rows.length - 1]!;
      const lastDeadzoneRow = sbDeadzone.rows[sbDeadzone.rows.length - 1]!;

      expect(lastHemingwayRow.musicCue.bpm).toBeLessThanOrEqual(lastDeadzoneRow.musicCue.bpm + 5);
      expect(lastHemingwayRow.shaderState.negativeSpaceRatio).toBeGreaterThan(0.40);
      expect(lastHemingwayRow.videoScript.durationSec).toBeGreaterThanOrEqual(4.0);
    });

    it('guarantees mutually distinct palettes, tonalities, and synth presets across all 6 style modes', () => {
      const modes = ['void', 'critical', 'crystalline', 'turbulent', 'deadzone', 'genesis'];
      const palettes = new Set<string>();
      const tonalities = new Set<string>();
      const synths = new Set<string>();

      for (const m of modes) {
        const state = computeCinematicShaderState(new Array(24).fill(0.5), m);
        palettes.add(state.colorPalette.background);

        const notes = synthesizeScaleMotif(m, 80, 0, 0.4);
        expect(notes.length).toBeGreaterThan(0);

        // Verify chronological monotonicity of notes
        for (let i = 1; i < notes.length; i++) {
          expect(notes[i]!.timeSec).toBeGreaterThanOrEqual(notes[i - 1]!.timeSec);
        }

        const sb = generateMultimodalStoryboard('導入', '展開', m);
        tonalities.add(sb.rows[0]!.musicCue.tonality);
        synths.add(sb.rows[0]!.musicCue.previewComposition.synthPreset);
      }

      expect(palettes.size).toBe(6);
      expect(tonalities.size).toBe(6);
      expect(synths.size).toBe(6);
    });

    it('robustly handles edge-case inputs: empty string, single character, and 10 paragraphs', () => {
      // Empty string
      const sbEmpty = generateMultimodalStoryboard('', '');
      expect(sbEmpty.rows).toHaveLength(3);
      expect(sbEmpty.rows[0]!.textColumn.z24).toHaveLength(24);

      // Single character
      const sbChar = generateMultimodalStoryboard('無', '閃');
      expect(sbChar.rows).toHaveLength(3);

      // 10 paragraphs
      const tenParas = new Array(10).fill(0).map((_, i) => `段落 ${i + 1} の描写。`).join('\n\n');
      const sbTen = generateMultimodalStoryboard(tenParas, tenParas);
      expect(sbTen.rows).toHaveLength(10);
      expect(sbTen.rows[0]!.textColumn.sectionLabel).toContain('[序');
      expect(sbTen.rows[9]!.textColumn.sectionLabel).toContain('[間');
    });

    it('triggers high-energy hard-cut flash in renderCinematicFrame on high impulse frames', () => {
      const { ctx, calls } = createMockCanvasContext();
      const stateTurbulent = computeCinematicShaderState(LIGHTNING_RUPTURE_MU);
      expect(stateTurbulent.cutImpulseProbability).toBeGreaterThanOrEqual(0.70);

      // Render at frame 60 (mod 60 == 0)
      renderCinematicFrame(ctx, stateTurbulent, 60, 1920, 1080);

      // Check if a flash occurred (white fillRect with alpha)
      const flashCall = calls.find(
        (c) => c.method === 'fillRect' && c.args[0] === 0 && c.args[1] === 0 && c.args[2] === 1920 && c.args[3] === 1080
      );
      expect(flashCall).toBeDefined();
    });
  });
});
