import { describe, it, expect, beforeAll } from 'vitest';
import * as path from 'path';
import { createRequire } from 'module';
import { spawn, spawnSync } from 'child_process';

const pkgDir = path.resolve(__dirname, '..');
const cliPath = path.resolve(pkgDir, 'dist/cli.js');

// dist は無視ファイルで、src の変更後に古いままのことがある。
// 現在の src を検証するため、テスト前に usir-mcp を再ビルドする。
beforeAll(() => {
  const tscBin = createRequire(path.join(pkgDir, 'package.json')).resolve('typescript/bin/tsc');
  const build = spawnSync(process.execPath, [tscBin, '-p', pkgDir], {
    cwd: pkgDir,
    encoding: 'utf-8',
  });
  expect(build.status, build.stdout + build.stderr).toBe(0);
}, 120000);

describe('usir-audit サブコマンド検証の順序', () => {
  it('未知のサブコマンドは、標準入力を閉じなくても待たずに終了コード 1 で終わる', async () => {
    const result = await new Promise<{ code: number | null; stderr: string; timedOut: boolean }>(
      (resolve) => {
        // stdin は pipe のまま閉じない。標準入力を読もうとすると終了しない。
        const child = spawn('node', [cliPath, 'foo'], { stdio: ['pipe', 'pipe', 'pipe'] });
        let stderr = '';
        let timedOut = false;
        child.stderr.on('data', (d) => {
          stderr += d.toString();
        });
        const timer = setTimeout(() => {
          timedOut = true;
          child.kill();
        }, 8000);
        child.on('close', (code) => {
          clearTimeout(timer);
          resolve({ code, stderr, timedOut });
        });
      }
    );
    expect(result.timedOut).toBe(false);
    expect(result.code).toBe(1);
    expect(result.stderr).toContain('Unknown subcommand: foo');
  }, 15000);

  it('有効なサブコマンド inspect の出力と終了コードは変わらない', () => {
    const r = spawnSync('node', [cliPath, 'inspect', 'これはテストの文章です。', '--json'], {
      encoding: 'utf-8',
    });
    expect(r.status).toBe(0);
    const json = JSON.parse(r.stdout);
    expect(json.z.length).toBe(24);
  });
});
