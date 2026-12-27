/**
 * usir-audit のオプション解析（厳密版）。
 * 未知のオプション、値の欠落、許可されない --target 値は ok:false で返す。
 */

export const ALLOWED_TARGET_PHASES = [
  'I_Crystalline',
  'II_Critical',
  'III_Void',
  'IV_Turbulent',
  'V_Deadzone',
] as const;

export type CliTargetPhase = (typeof ALLOWED_TARGET_PHASES)[number];

export interface ParsedCliArgs {
  ok: true;
  isJson: boolean;
  targetPhase: CliTargetPhase;
  outputFile: string | undefined;
  /** サブコマンドの後ろにある位置引数（'-' は標準入力を表す） */
  positionals: string[];
}

export interface CliArgsError {
  ok: false;
  message: string;
}

/** args は subcommand を除いた引数列 */
export function parseCliArgs(args: string[]): ParsedCliArgs | CliArgsError {
  let isJson = false;
  let targetPhase: CliTargetPhase = 'III_Void';
  let outputFile: string | undefined;
  const positionals: string[] = [];

  for (let i = 0; i < args.length; i++) {
    const a = args[i]!;
    if (a === '--json') {
      isJson = true;
    } else if (a === '--target') {
      const v = args[i + 1];
      if (v === undefined || v.startsWith('-')) {
        return {
          ok: false,
          message: `--target requires a value. Allowed: ${ALLOWED_TARGET_PHASES.join(', ')}`,
        };
      }
      if (!(ALLOWED_TARGET_PHASES as readonly string[]).includes(v)) {
        return {
          ok: false,
          message: `Invalid --target value: ${v}. Allowed: ${ALLOWED_TARGET_PHASES.join(', ')}`,
        };
      }
      targetPhase = v as CliTargetPhase;
      i++;
    } else if (a === '-o' || a === '--output') {
      const v = args[i + 1];
      if (v === undefined || v.startsWith('-')) {
        return { ok: false, message: `${a} requires an output path.` };
      }
      outputFile = v;
      i++;
    } else if (a !== '-' && a.startsWith('-')) {
      return { ok: false, message: `Unknown option: ${a}` };
    } else {
      positionals.push(a);
    }
  }

  return { ok: true, isJson, targetPhase, outputFile, positionals };
}
