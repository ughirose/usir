import { describe, it, expect } from 'vitest';
import * as fs from 'fs';
import * as path from 'path';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { InMemoryTransport } from '@modelcontextprotocol/sdk/inMemory.js';
import { CLOSED_LOOP_BENCHMARK_CORPUS } from '@nishiki/usir-core';
import {
  inspectStyle24d,
  diagnosePhase,
  steerRewrite,
  compileFeedbackPrompt,
  distillGenome,
  handleToolCall,
  getToolDefinitions,
  createUsirMcpServer,
  normalizeEqualizerGains,
  parseDistillGenomeInput,
} from '../src/index.js';

describe('USIR MCP Server & Tool Engine Suite', () => {
  const fixturePath = path.resolve(
    __dirname,
    '../../usir-core/tests/fixtures/python_reference_40.json'
  );
  const fixtureData: any[] = JSON.parse(fs.readFileSync(fixturePath, 'utf-8'));
  const dead01 = fixtureData.find((r) => r.id === 'DEAD-01')!;
  const void01 = fixtureData.find((r) => r.id === 'VOID-01')!;
  const void03 = fixtureData.find((r) => r.id === 'VOID-03')!;

  it('exposes exactly 5 tool definitions with strict JSON schemas', () => {
    const tools = getToolDefinitions();
    expect(tools.length).toBe(5);
    const names = tools.map((t) => t.name);
    expect(names).toContain('inspect_style_24d');
    expect(names).toContain('diagnose_phase');
    expect(names).toContain('steer_rewrite');
    expect(names).toContain('analyze_trajectory');
    expect(names).toContain('distill_genome');
  });

  it('initializes the McpServer instance cleanly', () => {
    const server = createUsirMcpServer();
    expect(server).toBeDefined();
  });

  describe('Tool 1: inspect_style_24d', () => {
    it('returns complete 24D symplectic state, order params, Hamiltonian, and Tier S digest', () => {
      const res = inspectStyle24d({ text: void03.text });

      expect(res.q.length).toBe(12);
      expect(res.p.length).toBe(12);
      expect(res.z.length).toBe(24);

      expect(res.order_params.phi_void).toBeGreaterThan(0.5);
      expect(res.groups.III_Void).toBeGreaterThan(0.5);

      expect(res.hamiltonian.totalHamiltonian).toBeGreaterThan(0.0);
      expect(res.hamiltonian.symplecticGradient.dq_dt.length).toBe(12);
      expect(res.hamiltonian.symplecticGradient.dp_dt.length).toBe(12);

      // Clean room 128B validation
      expect(res.clean_room.tierSByteLength).toBe(128);
      expect(res.clean_room.auditPassed).toBe(true);
      expect(res.clean_room.leaked7Grams.length).toBe(0);
      expect(res.clean_room.tierSHex.length).toBe(256); // 128 bytes in hex = 256 chars
    });

    it('works via handleToolCall dispatcher', () => {
      const res = handleToolCall('inspect_style_24d', { text: void01.text });
      expect(res.z.length).toBe(24);
    });
  });

  describe('Tool 2: diagnose_phase & Deadzone Detection', () => {
    it('classifies authentic Soseki passage as III_Void', () => {
      const res = diagnosePhase({ text: void03.text });
      expect(res.predictedPhase).toBe('III_Void');
      expect(res.isDeadzone).toBe(false);
      expect(res.prescription).toContain('Phase III (Superfluid Void [間])');
    });

    it('detects AI Deadzone (DEAD-01) with flatlined CV_L', () => {
      const res = diagnosePhase({ text: dead01.text });
      expect(res.predictedPhase).toBe('V_Deadzone');
      expect(res.isDeadzone).toBe(true);
      expect(res.deadzone_diagnostics.len_cv).toBeLessThan(0.28);
      expect(res.prescription).toContain('CRITICAL: Text is sedimented in Phase V');
    });
  });

  describe('Tool 3: steer_rewrite & Gate 4 E2E Phase Transition', () => {
    it('successfully rescues DEAD-01 into Phase III (Void) passing Gate 4 exit criteria', () => {
      const res = steerRewrite({
        text: dead01.text,
        targetPhase: 'III_Void',
      });

      // Initial state
      expect(res.originalPhase).toBe('V_Deadzone');
      expect(res.beforeMetrics.len_cv).toBeLessThan(0.28);
      expect(res.beforeMetrics.phi_void).toBeLessThan(0.15);

      // Gate 4 Exit Criteria:
      // 1. Len CV recovers from 0.13 to >= 0.40
      expect(res.afterMetrics.len_cv).toBeGreaterThanOrEqual(0.40);

      // 2. Void condensation phi_void transitions to >= 0.55
      expect(res.afterMetrics.phi_void).toBeGreaterThanOrEqual(0.55);

      // 3. Abstract filler bloat drops to <= 0.01
      expect(res.afterMetrics.abstract_b_mean).toBeLessThanOrEqual(0.01);

      // 4. Thermodynamic phase transitions to III_Void
      expect(res.rewrittenPhase).toBe('III_Void');

      // 5. Gate 4 assertion flag
      expect(res.gate4Passed).toBe(true);

      // Verify directives were populated
      expect(res.directives.mandatoryOperators).toContain('静か');
      expect(res.directives.purgeSluggishEndings).toContain('のだった');
    });

    it('applies custom equalizer gains cleanly', () => {
      const res = steerRewrite({
        text: dead01.text,
        targetPhase: 'II_Critical',
        gains: { shock: 1.5, flux: 1.2 },
      });
      expect(res.modulatedQ).toBeDefined();
      expect(res.modulatedQ.length).toBe(12);
      expect(res.modulatedQ.every((v) => Number.isFinite(v))).toBe(true);
    });

    it('applies partial gains without NaN and modulates only targeted groups', () => {
      const base = steerRewrite({
        text: dead01.text,
        targetPhase: 'II_Critical',
      });
      const partial = steerRewrite({
        text: dead01.text,
        targetPhase: 'II_Critical',
        gains: { flux: 0.5 },
      });

      expect(partial.modulatedQ).toHaveLength(12);
      expect(partial.modulatedQ.every((v) => Number.isFinite(v))).toBe(true);
      expect(partial.modulatedQ).not.toEqual(base.modulatedQ);

      for (const idx of [0, 4, 8]) {
        expect(partial.modulatedQ[idx]).toBeCloseTo(base.modulatedQ[idx]! * 0.5, 10);
      }
      for (const idx of [1, 2, 3, 5, 6, 7, 9, 10, 11]) {
        expect(partial.modulatedQ[idx]).toBeCloseTo(base.modulatedQ[idx]!, 10);
      }

      const voidBase = steerRewrite({
        text: dead01.text,
        targetPhase: 'III_Void',
      });
      const withUndefined = steerRewrite({
        text: dead01.text,
        targetPhase: 'III_Void',
        gains: {
          alpha_flux: 0.5,
          alpha_lattice: undefined,
          alpha_void: undefined,
          alpha_shock: undefined,
        },
      });

      expect(withUndefined.modulatedQ).toHaveLength(12);
      expect(withUndefined.modulatedQ.every((v) => Number.isFinite(v))).toBe(true);
      expect(withUndefined.modulatedQ).not.toEqual(voidBase.modulatedQ);
      for (const idx of [0, 4, 8]) {
        expect(withUndefined.modulatedQ[idx]).toBeCloseTo(voidBase.modulatedQ[idx]! * 0.5, 10);
      }
      for (const idx of [1, 2, 3, 5, 6, 7, 9, 10, 11]) {
        expect(withUndefined.modulatedQ[idx]).toBeCloseTo(voidBase.modulatedQ[idx]!, 10);
      }
    });

    it('executes steer_rewrite partial gains and distill_genome JSON array via createUsirMcpServer without NaN', async () => {
      const server = createUsirMcpServer();
      const client = new Client({ name: 'usir-mcp-test-client', version: '1.0.0' });
      const [clientTransport, serverTransport] = InMemoryTransport.createLinkedPair();

      await server.connect(serverTransport);
      await client.connect(clientTransport);

      try {
        const base = steerRewrite({
          text: dead01.text,
          targetPhase: 'II_Critical',
        });
        const expected = steerRewrite({
          text: dead01.text,
          targetPhase: 'II_Critical',
          gains: { alpha_flux: 0.5 },
        });

        const steerRes = await client.callTool({
          name: 'steer_rewrite',
          arguments: {
            text: dead01.text,
            targetPhase: 'II_Critical',
            gains: { flux: 0.5 },
          },
        });
        expect(steerRes.isError).not.toBe(true);
        const steerContent = steerRes.content as Array<{ type: string; text?: string }>;
        const parsedSteer = JSON.parse(steerContent[0]!.text!);

        expect(parsedSteer.modulatedQ).toHaveLength(12);
        expect(
          parsedSteer.modulatedQ.every(
            (v: unknown) => typeof v === 'number' && Number.isFinite(v)
          )
        ).toBe(true);
        expect(parsedSteer.modulatedQ).toEqual(expected.modulatedQ);
        expect(parsedSteer.modulatedQ).not.toEqual(base.modulatedQ);

        const jsonChunks = JSON.stringify([void01.text, void03.text]);
        const genomeRes = await client.callTool({
          name: 'distill_genome',
          arguments: {
            text: jsonChunks,
            genomeName: 'mcp-json-parity',
          },
        });
        expect(genomeRes.isError).not.toBe(true);
        const genomeContent = genomeRes.content as Array<{ type: string; text?: string }>;
        const parsedGenome = JSON.parse(genomeContent[0]!.text!);
        const dispatchedGenome = handleToolCall('distill_genome', {
          text: jsonChunks,
          genomeName: 'mcp-json-parity',
        });

        expect(parsedGenome.byteLength).toBe(4096);
        expect(parsedGenome.audit.passed).toBe(true);
        expect(parsedGenome.tierMHex).toBe(dispatchedGenome.tierMHex);
        expect(parsedGenome.centroid24d).toEqual(dispatchedGenome.centroid24d);
      } finally {
        await client.close();
        await server.close();
      }
    });
  });

  describe('Shared Normalization Helpers', () => {
    it('normalizes tool-schema and alpha_* gains while omitting undefined entries', () => {
      expect(normalizeEqualizerGains(undefined)).toBeUndefined();
      expect(normalizeEqualizerGains({})).toBeUndefined();

      const partial = normalizeEqualizerGains({ flux: 1.2, void: undefined });
      expect(partial).toEqual({ alpha_flux: 1.2 });
      expect('alpha_void' in partial!).toBe(false);
      expect('alpha_lattice' in partial!).toBe(false);
      expect('alpha_shock' in partial!).toBe(false);

      expect(normalizeEqualizerGains({ alpha_flux: 0, flux: 2.0 })).toEqual({
        alpha_flux: 0,
      });
    });

    it('parses string arrays, JSON string arrays, and paragraph text consistently', () => {
      expect(parseDistillGenomeInput(['a', 'b'])).toEqual(['a', 'b']);
      expect(parseDistillGenomeInput(JSON.stringify(['a', 'b']))).toEqual(['a', 'b']);
      expect(parseDistillGenomeInput('para1\n\npara2')).toEqual(['para1', 'para2']);
      expect(parseDistillGenomeInput('[1, 2]')).toEqual(['[1, 2]']);
    });
  });

  describe('Programmatic Dispatcher: handleToolCall', () => {
    it('dispatches diagnose_phase cleanly', () => {
      const res = handleToolCall('diagnose_phase', { text: dead01.text });
      expect(res.predictedPhase).toBe('V_Deadzone');
      expect(res.isDeadzone).toBe(true);
    });

    it('dispatches steer_rewrite translating { flux, lattice, void, shock } gains', () => {
      const base = handleToolCall('steer_rewrite', {
        text: dead01.text,
        targetPhase: 'II_Critical',
      });
      const modulated = handleToolCall('steer_rewrite', {
        text: dead01.text,
        targetPhase: 'II_Critical',
        gains: { flux: 0.5, shock: 0.5 },
      });
      const direct = steerRewrite({
        text: dead01.text,
        targetPhase: 'II_Critical',
        gains: { alpha_flux: 0.5, alpha_shock: 0.5 },
      });

      expect(modulated.modulatedQ).toHaveLength(12);
      expect(modulated.modulatedQ.every((v: number) => Number.isFinite(v))).toBe(true);
      expect(modulated.modulatedQ).toEqual(direct.modulatedQ);
      expect(modulated.modulatedQ).not.toEqual(base.modulatedQ);

      for (const idx of [0, 4, 8, 3, 7, 11]) {
        expect(modulated.modulatedQ[idx]).toBeCloseTo(base.modulatedQ[idx] * 0.5, 10);
      }
      for (const idx of [1, 5, 9, 2, 6, 10]) {
        expect(modulated.modulatedQ[idx]).toBeCloseTo(base.modulatedQ[idx], 10);
      }
    });

    it('dispatches analyze_trajectory with windowSize and stride', () => {
      const hybridDoc = [void01.text, void03.text, dead01.text].join('\n\n');
      const res = handleToolCall('analyze_trajectory', {
        text: hybridDoc,
        windowSize: 2,
        stride: 1,
      });

      expect(res.windowCount).toBeGreaterThan(0);
      expect(res.viterbiPath).toHaveLength(res.windowCount);
      expect(res.modeWeights).toHaveLength(3);
      expect(res.sinkholeAnalysis).toBeDefined();
      expect(typeof res.sinkholeAnalysis.hasSinkholes).toBe('boolean');
    });

    it('dispatches distill_genome with JSON array string matching array and paragraph inputs', () => {
      const chunks = [void01.text, void03.text];
      const fromJson = handleToolCall('distill_genome', {
        text: JSON.stringify(chunks),
        genomeName: 'soseki-parity',
      });
      const fromArray = handleToolCall('distill_genome', {
        textOrChunks: chunks,
        genomeName: 'soseki-parity',
      });
      const fromParagraphs = handleToolCall('distill_genome', {
        text: chunks.join('\n\n'),
        genomeName: 'soseki-parity',
      });
      const direct = distillGenome({
        textOrChunks: chunks,
        genomeName: 'soseki-parity',
      });

      expect(fromJson.byteLength).toBe(4096);
      expect(fromJson.audit.passed).toBe(true);
      expect(fromJson.centroid24d).toHaveLength(24);
      expect(fromJson.tierMHex).toBe(direct.tierMHex);
      expect(fromJson.tierMHex).toBe(fromArray.tierMHex);
      expect(fromJson.tierMHex).toBe(fromParagraphs.tierMHex);
      expect(fromJson.centroid24d).toEqual(direct.centroid24d);
    });

    it('throws descriptive errors for invalid tool arguments', () => {
      expect(() => handleToolCall('inspect_style_24d', {})).toThrow(
        'inspect_style_24d requires a "text" string property.'
      );
      expect(() => handleToolCall('inspect_style_24d', { text: 123 })).toThrow(
        'inspect_style_24d requires a "text" string property.'
      );
      expect(() => handleToolCall('diagnose_phase', {})).toThrow(
        'diagnose_phase requires a "text" string property.'
      );
      expect(() => handleToolCall('steer_rewrite', { text: null })).toThrow(
        'steer_rewrite requires a "text" string property.'
      );
      expect(() => handleToolCall('analyze_trajectory', { text: ['a'] })).toThrow(
        'analyze_trajectory requires a "text" string property.'
      );
      expect(() => handleToolCall('distill_genome', {})).toThrow(
        'distill_genome requires "textOrChunks" or "text".'
      );
      expect(() => handleToolCall('distill_genome', { text: '   ' })).toThrow(
        'distill_genome requires "textOrChunks" or "text".'
      );
      expect(() => handleToolCall('distill_genome', { text: 123 })).toThrow(
        'distill_genome requires "textOrChunks" or "text".'
      );
      expect(() => handleToolCall('distill_genome', { textOrChunks: [] })).toThrow(
        'distill_genome requires "textOrChunks" or "text".'
      );
      expect(() => handleToolCall('distill_genome', { textOrChunks: [123] })).toThrow(
        'distill_genome requires "textOrChunks" or "text".'
      );
    });

    it('throws for unknown tool names', () => {
      expect(() => handleToolCall('unknown_tool', { text: void01.text })).toThrow(
        'Unknown tool name: unknown_tool'
      );
    });
  });

  describe('compileFeedbackPrompt', () => {
    it('uses default targetPhase and iteration and reports deficits for Deadzone attempt', () => {
      const res = compileFeedbackPrompt({
        originalText: dead01.text,
        previousAttempt: dead01.text,
      });

      expect(res.targetPhase).toBe('III_Void');
      expect(res.iteration).toBe(1);
      expect(res.prompt).toContain('# USIR Iterative Hamiltonian Feedback (Iteration 1)');
      expect(res.prompt).toContain('DEFICITS DETECTED (ACTION REQUIRED)');
      expect(res.prompt).toContain('Target: III_Void');
      expect(res.prompt).toContain('PHASE MISMATCH');
      expect(res.prompt).toContain('RHYTHM MONOTONY');
      expect(res.prompt).toContain(dead01.text);
    });

    it('respects explicit targetPhase and iteration parameters', () => {
      const res = compileFeedbackPrompt({
        originalText: dead01.text,
        previousAttempt: void03.text,
        targetPhase: 'II_Critical',
        iteration: 3,
      });

      expect(res.targetPhase).toBe('II_Critical');
      expect(res.iteration).toBe(3);
      expect(res.prompt).toContain('# USIR Iterative Hamiltonian Feedback (Iteration 3)');
      expect(res.prompt).toContain('Target: II_Critical');
      expect(res.prompt).toContain('## Previous Attempt');
      expect(res.prompt).toContain(void03.text);
      expect(res.prompt).toContain('## Original Source Text');
      expect(res.prompt).toContain(dead01.text);
    });

    it('reports CONVERGED (PASS) when previousAttempt satisfies target phase criteria', () => {
      const dead01RecordCrit = CLOSED_LOOP_BENCHMARK_CORPUS.find(
        (r) => r.id === 'DEAD-01' && r.targetPhase === 'II_Critical'
      )!;
      const res = compileFeedbackPrompt({
        originalText: dead01RecordCrit.sourceText,
        previousAttempt: dead01RecordCrit.rewrittenText,
        targetPhase: 'II_Critical',
        iteration: 2,
      });

      expect(res.targetPhase).toBe('II_Critical');
      expect(res.iteration).toBe(2);
      expect(res.prompt).toContain('# USIR Iterative Hamiltonian Feedback (Iteration 2)');
      expect(res.prompt).toContain('CONVERGED (PASS)');
      expect(res.prompt).toContain('All physical constraints met.');
    });
  });

  describe('CLI usir-audit Execution', () => {
    it('executes diagnose command via child_process returning JSON', async () => {
      const { execSync } = await import('child_process');
      const cliPath = path.resolve(__dirname, '../dist/cli.js');
      const cmd = `node "${cliPath}" diagnose "${void03.text.slice(0, 100)}" --json`;
      const stdout = execSync(cmd, { encoding: 'utf-8' });
      const parsed = JSON.parse(stdout);
      expect(parsed.predictedPhase).toBeDefined();
      expect(parsed.deadzone_diagnostics).toBeDefined();
    });
  });
});
