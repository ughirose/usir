import { describe, it, expect } from 'vitest';
import { parseCliArgs, ALLOWED_TARGET_PHASES } from '../src/cliArgs.js';

describe('usir-audit CLI オプション解析（厳密）', () => {
  it('--target の誤綴り・大文字小文字違いはエラーで、許可値の一覧を含む', () => {
    const r = parseCliArgs(['文章', '--target', 'iii_void']);
    expect(r.ok).toBe(false);
    if (!r.ok) {
      for (const p of ALLOWED_TARGET_PHASES) expect(r.message).toContain(p);
    }
  });

  it('--target の値が無ければエラー', () => {
    expect(parseCliArgs(['文章', '--target']).ok).toBe(false);
    expect(parseCliArgs(['文章', '--target', '--json']).ok).toBe(false);
  });

  it('-o / --output の値が無ければエラー', () => {
    expect(parseCliArgs(['文章', '-o']).ok).toBe(false);
    expect(parseCliArgs(['文章', '--output']).ok).toBe(false);
  });

  it('未知のオプションはエラー', () => {
    const r = parseCliArgs(['文章', '--jsno']);
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.message).toContain('--jsno');
  });

  it('正しい指定は従来どおり解析される', () => {
    const r = parseCliArgs(['文章', '--target', 'II_Critical', '--json']);
    expect(r).toEqual({
      ok: true,
      isJson: true,
      targetPhase: 'II_Critical',
      outputFile: undefined,
      positionals: ['文章'],
    });
    const r2 = parseCliArgs(['文章', '-o', 'out.usir']);
    expect(r2.ok && r2.outputFile).toBe('out.usir');
    const r3 = parseCliArgs(['--output', 'a.usir', '-']);
    expect(r3.ok && r3.positionals).toEqual(['-']);
    const r4 = parseCliArgs(['文章']);
    expect(r4.ok && r4.targetPhase).toBe('III_Void');
  });

  it('許可される 5 値をすべて受け付ける', () => {
    for (const p of ['I_Crystalline', 'II_Critical', 'III_Void', 'IV_Turbulent', 'V_Deadzone']) {
      const r = parseCliArgs(['x', '--target', p]);
      expect(r.ok && r.targetPhase).toBe(p);
    }
  });
});
