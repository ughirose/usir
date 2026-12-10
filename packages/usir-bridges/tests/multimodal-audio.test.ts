import { describe, it, expect } from 'vitest';
import {
  generateVoronoiGenesisArtifact,
  synthesizeMusicFromUsir24d,
  encodeCompositionToMidiBytes,
  createMidiDataUri,
  createWebAudioSynthSourceCode,
  playCompositionOnWebAudio,
  encodeVlq,
  computeMusicStats,
} from '../src/multimodalAudioVideo.js';

describe('Workstream 2: Voronoi Genesis Generator & Web Audio / MIDI Synthesizer', () => {
  // ============================================================================
  // 1. VLQ & Basic MIDI Encoding Primitives
  // ============================================================================
  it('correctly encodes Variable-Length Quantities (VLQ) for MIDI delta times', () => {
    expect(encodeVlq(0)).toEqual([0x00]);
    expect(encodeVlq(127)).toEqual([0x7f]);
    expect(encodeVlq(128)).toEqual([0x81, 0x00]);
    expect(encodeVlq(480)).toEqual([0x83, 0x60]);
    expect(encodeVlq(16383)).toEqual([0xff, 0x7f]);
    expect(encodeVlq(16384)).toEqual([0x81, 0x80, 0x00]);
  });

  // ============================================================================
  // 2. Voronoi Genesis Prose & Style Naming Generator
  // ============================================================================
  it('generates distinct Voronoi Genesis artifacts, prose, and naming across different 24D vectors', () => {
    // Vector A: Superfluid Void / Yugen dominant (high Sg-03 Pr, Sg-08 Lp, Sg-11 Ma)
    const zVoid = new Array(24).fill(0.05);
    zVoid[2] = 0.88; // Sg-03 Pr
    zVoid[7] = 0.82; // Sg-08 Lp
    zVoid[10] = 0.95; // Sg-11 Ma
    zVoid[12 + 7] = 0.45; // p_8

    // Vector B: Classical Crystalline / Contrast dominant (high Sg-02 Cr, Sg-06 Sy, Sg-10 At)
    const zCrystal = new Array(24).fill(0.05);
    zCrystal[1] = 0.92; // Sg-02 Cr
    zCrystal[5] = 0.85; // Sg-06 Sy
    zCrystal[9] = 0.89; // Sg-10 At

    // Vector C: Cathartic Rupture / Iki dominant (high Sg-01 Gr, Sg-07 Cs, Sg-12 Ru)
    const zRupture = new Array(24).fill(0.05);
    zRupture[0] = 0.78; // Sg-01 Gr
    zRupture[6] = 0.85; // Sg-07 Cs
    zRupture[11] = 0.96; // Sg-12 Ru
    zRupture[12 + 11] = 0.65; // p_12

    const artVoid = generateVoronoiGenesisArtifact(zVoid, 'ja', 1);
    const artCrystal = generateVoronoiGenesisArtifact(zCrystal, 'ja', 2);
    const artRupture = generateVoronoiGenesisArtifact(zRupture, 'ja', 3);

    // Style ID formatting
    expect(artVoid.styleId).toBe('GENESIS-01');
    expect(artCrystal.styleId).toBe('GENESIS-02');
    expect(artRupture.styleId).toBe('GENESIS-03');

    // Distinct Style Names
    expect(artVoid.styleNameJa).not.toEqual(artCrystal.styleNameJa);
    expect(artVoid.styleNameJa).not.toEqual(artRupture.styleNameJa);
    expect(artCrystal.styleNameJa).not.toEqual(artRupture.styleNameJa);

    expect(artVoid.styleNameEn).not.toEqual(artCrystal.styleNameEn);
    expect(artVoid.styleNameEn).not.toEqual(artRupture.styleNameEn);

    // Check inclusion of uncharted bracket markers
    expect(artVoid.styleNameJa).toMatch(/^【未踏様式 #01: .*[（\(].*[）\)】]$/);
    expect(artVoid.styleNameEn).toMatch(/^\[Uncharted Style #01: .*\]$/);

    // Check dominant elements
    expect(artVoid.dominantElements.length).toBe(3);
    const topVoidIds = artVoid.dominantElements.map((e) => e.id);
    expect(topVoidIds).toContain('Sg-11');
    expect(topVoidIds).toContain('Sg-03');

    const topCrystalIds = artCrystal.dominantElements.map((e) => e.id);
    expect(topCrystalIds).toContain('Sg-02');
    expect(topCrystalIds).toContain('Sg-10');

    const topRuptureIds = artRupture.dominantElements.map((e) => e.id);
    expect(topRuptureIds).toContain('Sg-12');

    // Check molecule profile
    expect(artVoid.moleculeProfile.yugen).toBeGreaterThan(0.0);
    expect(artVoid.moleculeProfile.dominantMolecule).toBeDefined();

    // Check generated prose distinctiveness & non-emptiness
    expect(artVoid.generatedProseJa.length).toBeGreaterThan(30);
    expect(artVoid.generatedProseEn.length).toBeGreaterThan(30);
    expect(artVoid.generatedProseJa).not.toEqual(artCrystal.generatedProseJa);
    expect(artVoid.generatedProseEn).not.toEqual(artCrystal.generatedProseEn);

    // Check Hamiltonian directive
    expect(artVoid.hamiltonianDirective.targetCvL).toBeGreaterThan(0.2);
    expect(artVoid.hamiltonianDirective.targetVoidPauseRatio).toBeGreaterThan(0.4);
    expect(artVoid.hamiltonianDirective.syntaxHopDistance).toBeGreaterThan(1.0);
    expect(artVoid.hamiltonianDirective.terminalAnchor).toBeDefined();
    expect(artVoid.hamiltonianDirective.instructionsJa).toContain('文長変動係数');
    expect(artVoid.hamiltonianDirective.instructionsEn).toContain('Sentence Length');
  });

  // ============================================================================
  // 3. Musical Statistics Across Acoustic Regimes
  // ============================================================================
  it('strictly realizes distinct musical statistics across the three acoustic regimes', () => {
    const dummyZ = new Array(24).fill(0.1);

    // 1. Regime V: AI Deadzone
    const compDeadzone = synthesizeMusicFromUsir24d(dummyZ, 'V_Deadzone', 16.0);
    expect(compDeadzone.mode).toBe('V_Deadzone');
    expect(compDeadzone.bpm).toBe(120);
    expect(compDeadzone.reverbWet).toBe(0.05);

    // Strict requirements: restRatio == 0, velocityStd == 0, ioiVariance == 0
    expect(compDeadzone.stats.restRatio).toBe(0.0);
    expect(compDeadzone.stats.velocityStd).toBe(0.0);
    expect(compDeadzone.stats.meanVelocity).toBe(64.0);
    expect(compDeadzone.stats.ioiVariance).toBe(0.0);
    expect(compDeadzone.stats.maxIntervalLeap).toBeLessThanOrEqual(5);

    // Every melody note must have flat velocity 64 and adjacent notes contiguous in time
    const deadNotes = compDeadzone.tracks[0]!.notes;
    expect(deadNotes.length).toBeGreaterThan(20);
    for (let i = 0; i < deadNotes.length; i++) {
      expect(deadNotes[i]!.velocity).toBe(64);
      if (i > 0) {
        // Contiguous in time: no gap between notes
        const diff = Math.abs(deadNotes[i]!.startTime - (deadNotes[i - 1]!.startTime + deadNotes[i - 1]!.duration));
        expect(diff).toBeLessThan(1e-4);
      }
    }

    // 2. Regime III: Superfluid Void
    const zVoid = new Array(24).fill(0.05);
    zVoid[2] = 0.85;
    zVoid[10] = 0.90;
    const compVoid = synthesizeMusicFromUsir24d(zVoid, 'III_Void', 20.0);
    expect(compVoid.mode).toBe('III_Void');
    expect(compVoid.bpm).toBeGreaterThanOrEqual(54);
    expect(compVoid.bpm).toBeLessThanOrEqual(68);
    expect(compVoid.reverbWet).toBeGreaterThanOrEqual(0.60);

    // Strict requirements: restRatio >= 0.40, pentatonic scale
    expect(compVoid.stats.restRatio).toBeGreaterThanOrEqual(0.40);
    expect(compVoid.stats.velocityStd).toBeGreaterThan(0.0); // Gentle expressive dynamics
    expect(compVoid.stats.meanVelocity).toBeLessThan(60); // Gentle pianissimo/mezzo-piano

    // Pitch classes must belong to Miyako-bushi / In-sen scale [0, 1, 5, 7, 10]
    const voidNotes = compVoid.tracks[0]!.notes;
    expect(voidNotes.length).toBeGreaterThan(5);
    const miyakoBushiPitchClasses = new Set([0, 1, 5, 7, 10]); // C, Db, F, G, Bb
    for (const note of voidNotes) {
      expect(miyakoBushiPitchClasses.has(note.pitch % 12)).toBe(true);
    }

    // 3. Regime II: Self-Organized Critical / Genesis
    const zCrit = new Array(24).fill(0.2);
    zCrit[7] = 0.92; // Sg-08 Lp
    zCrit[11] = 0.88; // Sg-12 Ru
    zCrit[8] = 0.85; // Sg-09 Dy
    zCrit[12 + 7] = 0.65;
    zCrit[12 + 11] = 0.75;
    const compCritical = synthesizeMusicFromUsir24d(zCrit, 'Genesis', 20.0);
    expect(compCritical.mode).toBe('Genesis');
    expect(compCritical.rubatoDepth).toBeGreaterThan(0.25);

    // Strict requirements: wide dramatic leaps >= 8 st, rubato ioiVariance > 0, sharp dynamic accents
    expect(compCritical.stats.maxIntervalLeap).toBeGreaterThanOrEqual(8);
    expect(compCritical.stats.ioiVariance).toBeGreaterThan(0.0);
    expect(compCritical.stats.velocityStd).toBeGreaterThanOrEqual(15.0);
  });

  // ============================================================================
  // 4. Standard MIDI File (.mid) Binary Encoding Verification
  // ============================================================================
  it('encodes valid Standard MIDI File (SMF Format 1) binary with MThd and MTrk chunks', () => {
    const dummyZ = new Array(24).fill(0.2);
    dummyZ[7] = 0.8;
    const comp = synthesizeMusicFromUsir24d(dummyZ, 'II_Critical', 16.0);

    const midiBytes = encodeCompositionToMidiBytes(comp);
    expect(midiBytes instanceof Uint8Array).toBe(true);
    expect(midiBytes.length).toBeGreaterThan(100);

    // 1. Verify Header Chunk: 'MThd'
    expect(midiBytes[0]).toBe(0x4d); // 'M'
    expect(midiBytes[1]).toBe(0x54); // 'T'
    expect(midiBytes[2]).toBe(0x68); // 'h'
    expect(midiBytes[3]).toBe(0x64); // 'd'

    // Header length must be 6
    const headerLen =
      ((midiBytes[4]! << 24) | (midiBytes[5]! << 16) | (midiBytes[6]! << 8) | midiBytes[7]!) >>> 0;
    expect(headerLen).toBe(6);

    // Format must be 1 (multitrack)
    const format = (midiBytes[8]! << 8) | midiBytes[9]!;
    expect(format).toBe(1);

    // Number of tracks: conductor track (1) + instrument tracks
    const nTracks = (midiBytes[10]! << 8) | midiBytes[11]!;
    expect(nTracks).toBe(comp.tracks.length + 1);

    // Division must be 480
    const division = (midiBytes[12]! << 8) | midiBytes[13]!;
    expect(division).toBe(480);

    // 2. Verify Conductor Track: 'MTrk' starts at offset 14
    expect(midiBytes[14]).toBe(0x4d); // 'M'
    expect(midiBytes[15]).toBe(0x54); // 'T'
    expect(midiBytes[16]).toBe(0x72); // 'r'
    expect(midiBytes[17]).toBe(0x6b); // 'k'

    // 3. Scan for required MIDI meta events and note events
    let hasTempoMeta = false;
    let hasNoteOn = false;
    let hasNoteOff = false;
    let hasEndOfTrack = false;

    for (let i = 0; i < midiBytes.length - 3; i++) {
      // Tempo Meta Event: FF 51 03
      if (midiBytes[i] === 0xff && midiBytes[i + 1] === 0x51 && midiBytes[i + 2] === 0x03) {
        hasTempoMeta = true;
      }
      // Note On: 0x90 .. 0x9F
      if ((midiBytes[i]! & 0xf0) === 0x90) {
        hasNoteOn = true;
      }
      // Note Off: 0x80 .. 0x8F
      if ((midiBytes[i]! & 0xf0) === 0x80) {
        hasNoteOff = true;
      }
      // End of Track: FF 2F 00
      if (midiBytes[i] === 0xff && midiBytes[i + 1] === 0x2f && midiBytes[i + 2] === 0x00) {
        hasEndOfTrack = true;
      }
    }

    expect(hasTempoMeta).toBe(true);
    expect(hasNoteOn).toBe(true);
    expect(hasNoteOff).toBe(true);
    expect(hasEndOfTrack).toBe(true);

    // 4. Test Data URI generation
    const dataUri = createMidiDataUri(comp);
    expect(dataUri.startsWith('data:audio/midi;base64,')).toBe(true);
    expect(dataUri.length).toBeGreaterThan(120);
  });

  // ============================================================================
  // 5. Web Audio Synth Player & Source Code Helper
  // ============================================================================
  it('generates valid Web Audio source code and schedules polyphonic notes on mock AudioContext', () => {
    // 1. Source code helper
    const synthCode = createWebAudioSynthSourceCode();
    expect(synthCode).toContain('export function playUsirComposition');
    expect(synthCode).toContain('createConvolver');
    expect(synthCode).toContain('createBiquadFilter');
    expect(synthCode).toContain('linearRampToValueAtTime');

    // 2. Playback on mock AudioContext
    const scheduledNodes: string[] = [];
    const mockCtx = {
      currentTime: 0.0,
      sampleRate: 44100,
      destination: {},
      createGain: () => ({
        gain: {
          value: 1.0,
          setValueAtTime: () => {},
          linearRampToValueAtTime: () => {},
        },
        connect: () => {},
        disconnect: () => {},
      }),
      createBiquadFilter: () => ({
        type: 'lowpass',
        frequency: { setValueAtTime: () => {} },
        connect: () => {},
        disconnect: () => {},
      }),
      createOscillator: () => ({
        type: 'sine',
        frequency: { setValueAtTime: () => {} },
        connect: () => {},
        disconnect: () => {},
        start: () => scheduledNodes.push('start'),
        stop: () => scheduledNodes.push('stop'),
      }),
      createConvolver: () => ({
        buffer: null,
        connect: () => {},
        disconnect: () => {},
      }),
      createBuffer: (_ch: number, len: number, _rate: number) => ({
        getChannelData: (_c: number) => new Float32Array(len),
      }),
    };

    const comp = synthesizeMusicFromUsir24d(new Array(24).fill(0.1), 'V_Deadzone', 4.0);
    const player = playCompositionOnWebAudio(mockCtx, comp);

    expect(typeof player.stop).toBe('function');
    expect(scheduledNodes.filter((n) => n === 'start').length).toBeGreaterThan(10);

    // Call stop and ensure it executes without throw
    expect(() => player.stop()).not.toThrow();
  });

  // ============================================================================
  // 6. Automatic Regime Inference from 24D Vectors
  // ============================================================================
  it('infers the appropriate acoustic regime when mode is omitted', () => {
    // Void-heavy vector
    const zVoid = new Array(24).fill(0.05);
    zVoid[2] = 0.9;
    zVoid[10] = 0.95;
    const compVoid = synthesizeMusicFromUsir24d(zVoid);
    expect(compVoid.mode).toBe('III_Void');

    // Flat uniform vector
    const zDead = new Array(24).fill(0.08);
    const compDead = synthesizeMusicFromUsir24d(zDead);
    expect(compDead.mode).toBe('V_Deadzone');

    // High leap / soliton vector
    const zGenesis = new Array(24).fill(0.1);
    zGenesis[7] = 0.9; // Sg-08 Lp
    const compGen = synthesizeMusicFromUsir24d(zGenesis);
    expect(compGen.mode).toBe('Genesis');
  });

  // ============================================================================
  // 7. Regression Tests: computeMusicStats, MIDI Encoding, and Voronoi Sanitization
  // ============================================================================
  it('sorts notes by startTime for IOI/leap stats, uses max end time, clamps negative durations, and avoids NaN on non-positive effective time', () => {
    // 1. Unsorted notes: should sort by startTime without mutating caller array
    const unsortedNotes = [
      { pitch: 60, startTime: 2.0, duration: 0.5, velocity: 80 },
      { pitch: 72, startTime: 0.0, duration: 0.5, velocity: 80 },
      { pitch: 64, startTime: 1.0, duration: 0.5, velocity: 80 },
    ];
    const statsUnsorted = computeMusicStats(unsortedNotes, 3.0);
    // Chronological order: (0.0, 72) -> (1.0, 64) -> (2.0, 60)
    expect(statsUnsorted.ioiVariance).toBe(0);
    expect(statsUnsorted.maxIntervalLeap).toBe(8);
    expect(statsUnsorted.restRatio).toBe(0.5);
    expect(statsUnsorted.notesCount).toBe(3);
    // Original input array remains unmutated
    expect(unsortedNotes[0]!.startTime).toBe(2.0);
    expect(unsortedNotes[1]!.startTime).toBe(0.0);

    // 2. Long sustained note overlapping a shorter later note: totalEffectiveTime uses currentEnd (8.0), not last interval end (4.0)
    const sustainedNotes = [
      { pitch: 60, startTime: 2.0, duration: 6.0, velocity: 80 }, // [2, 8]
      { pitch: 64, startTime: 3.0, duration: 1.0, velocity: 80 }, // [3, 4]
    ];
    const statsSustained = computeMusicStats(sustainedNotes, 4.0);
    expect(statsSustained.restRatio).toBe(0.25);

    // 3. Negative duration is clamped to 0 instead of reducing activeSoundTime
    const negativeDurationNotes = [
      { pitch: 60, startTime: 0.0, duration: 1.0, velocity: 70 },
      { pitch: 62, startTime: 2.0, duration: -1.5, velocity: 70 },
    ];
    const statsNegDur = computeMusicStats(negativeDurationNotes, 4.0);
    expect(statsNegDur.restRatio).toBe(0.75);

    // 4. Non-positive totalEffectiveTime avoids 0 / 0 NaN
    const zeroDurationNotes = [
      { pitch: 60, startTime: 0.0, duration: 0.0, velocity: 64 },
      { pitch: 64, startTime: 0.0, duration: -2.0, velocity: 64 },
    ];
    const statsZero = computeMusicStats(zeroDurationNotes, 0.0);
    const statsNegTotal = computeMusicStats(zeroDurationNotes, -5.0);
    expect(Number.isFinite(statsZero.restRatio)).toBe(true);
    expect(statsZero.restRatio).toBe(1.0);
    expect(Number.isFinite(statsNegTotal.restRatio)).toBe(true);
    expect(statsNegTotal.restRatio).toBe(1.0);
  });

  it('guards encodeVlq against non-finite/negative inputs and handles values >= 2^31 via unsigned shift', () => {
    expect(encodeVlq(Number.NaN)).toEqual([0x00]);
    expect(encodeVlq(Number.POSITIVE_INFINITY)).toEqual([0x00]);
    expect(encodeVlq(Number.NEGATIVE_INFINITY)).toEqual([0x00]);
    expect(encodeVlq(-42)).toEqual([0x00]);
    expect(encodeVlq(0x0fffffff)).toEqual([0xff, 0xff, 0xff, 0x7f]);
    expect(encodeVlq(0x80000000)).toEqual([0x88, 0x80, 0x80, 0x80, 0x00]);
    expect(encodeVlq(0xffffffff)).toEqual([0x8f, 0xff, 0xff, 0xff, 0x7f]);
  });

  it('encodes MIDI time signature dd exponent, falls back on invalid bpm, and rounds pitch/velocity', () => {
    const baseComp = synthesizeMusicFromUsir24d(new Array(24).fill(0.1), 'V_Deadzone', 2.0);

    const findTimeSignatureMeta = (bytes: Uint8Array): [number, number, number, number] | null => {
      for (let i = 0; i < bytes.length - 6; i++) {
        if (bytes[i] === 0xff && bytes[i + 1] === 0x58 && bytes[i + 2] === 0x04) {
          return [bytes[i + 3]!, bytes[i + 4]!, bytes[i + 5]!, bytes[i + 6]!];
        }
      }
      return null;
    };

    const findTempoUsPerQuarter = (bytes: Uint8Array): number | null => {
      for (let i = 0; i < bytes.length - 5; i++) {
        if (bytes[i] === 0xff && bytes[i + 1] === 0x51 && bytes[i + 2] === 0x03) {
          return (bytes[i + 3]! << 16) | (bytes[i + 4]! << 8) | bytes[i + 5]!;
        }
      }
      return null;
    };

    // 1. Valid power-of-2 time signature denominators
    expect(
      findTimeSignatureMeta(encodeCompositionToMidiBytes({ ...baseComp, timeSignature: [6, 8] }))
    ).toEqual([6, 3, 24, 8]);
    expect(
      findTimeSignatureMeta(encodeCompositionToMidiBytes({ ...baseComp, timeSignature: [7, 16] }))
    ).toEqual([7, 4, 24, 8]);
    expect(
      findTimeSignatureMeta(encodeCompositionToMidiBytes({ ...baseComp, timeSignature: [2, 2] }))
    ).toEqual([2, 1, 24, 8]);
    expect(
      findTimeSignatureMeta(encodeCompositionToMidiBytes({ ...baseComp, timeSignature: [3, 1] }))
    ).toEqual([3, 0, 24, 8]);

    // 2. Invalid denominators fall back to dd = 2 (/4)
    for (const badDenom of [0, -8, 3, 6, 4.5, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(
        findTimeSignatureMeta(
          encodeCompositionToMidiBytes({ ...baseComp, timeSignature: [5, badDenom] })
        )
      ).toEqual([5, 2, 24, 8]);
    }

    // 3. Non-positive / non-finite BPM falls back to 120 BPM (500,000 us/quarter)
    for (const badBpm of [0, -120, Number.NaN, Number.POSITIVE_INFINITY, Number.NEGATIVE_INFINITY]) {
      const bytes = encodeCompositionToMidiBytes({ ...baseComp, bpm: badBpm });
      expect(findTempoUsPerQuarter(bytes)).toBe(500_000);
    }

    // 4. Pitch and velocity are rounded and clamped into valid MIDI ranges
    const singleNoteComp = {
      ...baseComp,
      title: 'RoundTest',
      bpm: 0, // also exercises fallback ticksPerSecond = 8 * 120 = 960
      tracks: [
        {
          name: 'Lead',
          program: 0,
          channel: 0,
          instrumentType: 'sine' as const,
          notes: [
            { pitch: 60.6, startTime: 0.5, duration: 0.5, velocity: 80.7, channel: 0 },
            { pitch: 127.9, startTime: 1.5, duration: 0.25, velocity: 0.2, channel: 0 },
          ],
        },
      ],
    };
    const midi = encodeCompositionToMidiBytes(singleNoteComp);

    // Locate second MTrk chunk (instrument track)
    let mtrkCount = 0;
    let instStart = -1;
    let instEnd = -1;
    for (let i = 14; i < midi.length - 8; i++) {
      if (
        midi[i] === 0x4d &&
        midi[i + 1] === 0x54 &&
        midi[i + 2] === 0x72 &&
        midi[i + 3] === 0x6b
      ) {
        const len =
          ((midi[i + 4]! << 24) | (midi[i + 5]! << 16) | (midi[i + 6]! << 8) | midi[i + 7]!) >>> 0;
        mtrkCount++;
        if (mtrkCount === 2) {
          instStart = i + 8;
          instEnd = instStart + len;
          break;
        }
        i += 7 + len;
      }
    }
    expect(instStart).toBeGreaterThan(14);

    let cursor = instStart;
    const readVlq = (): number => {
      let val = 0;
      while (cursor < instEnd) {
        const b = midi[cursor++]!;
        val = (val << 7) | (b & 0x7f);
        if ((b & 0x80) === 0) break;
      }
      return val;
    };

    const noteOnEvents: Array<{ delta: number; pitch: number; velocity: number }> = [];
    const noteOffEvents: Array<{ delta: number; pitch: number }> = [];
    while (cursor < instEnd) {
      const delta = readVlq();
      const status = midi[cursor++]!;
      if (status === 0xff) {
        cursor++; // meta type
        const metaLen = readVlq();
        cursor += metaLen;
      } else if ((status & 0xf0) === 0xc0) {
        cursor += 1; // program byte
      } else if ((status & 0xf0) === 0x90) {
        const pitch = midi[cursor++]!;
        const velocity = midi[cursor++]!;
        noteOnEvents.push({ delta, pitch, velocity });
      } else if ((status & 0xf0) === 0x80) {
        const pitch = midi[cursor++]!;
        cursor += 1; // release velocity
        noteOffEvents.push({ delta, pitch });
      }
    }
    expect(cursor).toBe(instEnd);
    expect(noteOnEvents).toEqual([
      { delta: 480, pitch: 61, velocity: 81 },
      { delta: 480, pitch: 127, velocity: 1 },
    ]);
    expect(noteOffEvents).toEqual([
      { delta: 480, pitch: 61 },
      { delta: 240, pitch: 127 },
    ]);
  });

  it('normalizes non-finite z24 entries to 0.0 in generateVoronoiGenesisArtifact', () => {
    const zWithNonFinite = new Array(24).fill(0.2);
    zWithNonFinite[0] = Number.NaN;
    zWithNonFinite[2] = Number.POSITIVE_INFINITY;
    zWithNonFinite[7] = Number.NEGATIVE_INFINITY;
    zWithNonFinite[8] = Number.NaN;
    zWithNonFinite[10] = 0.85;
    zWithNonFinite[12 + 7] = Number.POSITIVE_INFINITY;
    zWithNonFinite[12 + 8] = Number.NaN;
    zWithNonFinite[12 + 11] = Number.NEGATIVE_INFINITY;

    const zNormalized = new Array(24).fill(0.2);
    zNormalized[0] = 0.0;
    zNormalized[2] = 0.0;
    zNormalized[7] = 0.0;
    zNormalized[8] = 0.0;
    zNormalized[10] = 0.85;
    zNormalized[12 + 7] = 0.0;
    zNormalized[12 + 8] = 0.0;
    zNormalized[12 + 11] = 0.0;

    const artNonFinite = generateVoronoiGenesisArtifact(zWithNonFinite, 'ja', 7);
    const artFloat64 = generateVoronoiGenesisArtifact(new Float64Array(zWithNonFinite), 'ja', 7);
    const artNormalized = generateVoronoiGenesisArtifact(zNormalized, 'ja', 7);

    expect(artNonFinite).toEqual(artNormalized);
    expect(artFloat64).toEqual(artNormalized);

    for (const elem of artNonFinite.dominantElements) {
      expect(Number.isFinite(elem.value)).toBe(true);
    }
    expect(Number.isFinite(artNonFinite.moleculeProfile.yugen)).toBe(true);
    expect(Number.isFinite(artNonFinite.moleculeProfile.wabi)).toBe(true);
    expect(Number.isFinite(artNonFinite.moleculeProfile.qiyun)).toBe(true);
    expect(Number.isFinite(artNonFinite.moleculeProfile.iki)).toBe(true);
    expect(Number.isFinite(artNonFinite.hamiltonianDirective.targetCvL)).toBe(true);
    expect(Number.isFinite(artNonFinite.hamiltonianDirective.targetVoidPauseRatio)).toBe(true);
    expect(Number.isFinite(artNonFinite.hamiltonianDirective.syntaxHopDistance)).toBe(true);
    expect(artNonFinite.hamiltonianDirective.instructionsJa).not.toContain('NaN');
    expect(artNonFinite.hamiltonianDirective.instructionsEn).not.toContain('NaN');
  });
});
