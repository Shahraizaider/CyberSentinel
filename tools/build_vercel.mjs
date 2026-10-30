import { execFileSync } from 'node:child_process';
import { cpSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const npm = process.platform === 'win32' ? 'npm.cmd' : 'npm';
const runPnpm = args => execFileSync(npm, ['exec', '--yes', '--package=pnpm@11.25.0', '--', 'pnpm', '--dir', 'frontend', ...args], { cwd: root, stdio: 'inherit' });
runPnpm(['install', '--frozen-lockfile', '--ignore-scripts']);
runPnpm(['build']);
// Vercel serves public files directly; keep the existing /static/... URLs.
mkdirSync(new URL('../public/static/', import.meta.url), { recursive: true });
cpSync(new URL('../static/', import.meta.url), new URL('../public/static/', import.meta.url), { recursive: true });
