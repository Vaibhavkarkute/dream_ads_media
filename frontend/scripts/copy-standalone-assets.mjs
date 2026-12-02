import { cpSync, existsSync, mkdirSync } from 'node:fs';
import { resolve } from 'node:path';

const root = process.cwd();
const standalone = resolve(root, '.next/standalone');

if (!existsSync(resolve(standalone, 'server.js'))) {
  throw new Error('Next.js standalone server was not generated. Check next.config output mode.');
}

for (const assetDirectory of ['public', '.next/static']) {
  const source = resolve(root, assetDirectory);
  const destination = resolve(standalone, assetDirectory);

  if (!existsSync(source)) continue;
  mkdirSync(destination, { recursive: true });
  cpSync(source, destination, { recursive: true, force: true });
}

console.log('Copied public and Next.js static assets into .next/standalone.');
