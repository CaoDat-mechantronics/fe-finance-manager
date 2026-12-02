import { cp, mkdir, rm, writeFile, readFile, readdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { createHash } from 'node:crypto';
const root = path.dirname(fileURLToPath(import.meta.url));
const raw = process.env.API_URL?.trim();
if (!raw) throw new Error('Set API_URL to the HTTPS Render backend origin in Cloudflare Pages.');
const url = new URL(raw);
if (url.protocol !== 'https:' || url.username || url.password || url.search || url.hash || url.pathname !== '/') throw new Error('API_URL must be an HTTPS origin, e.g. https://family-money-api.onrender.com');
const dist = path.join(root,'dist');
await rm(dist,{recursive:true,force:true});
await mkdir(dist,{recursive:true});
for (const file of ['index.html','assets','_headers','.nojekyll','manifest.webmanifest','sw.js','offline.html','version.json']) await cp(path.join(root,file),path.join(dist,file),{recursive:true});
await writeFile(path.join(dist,'assets/js/config.js'),`export const API_URL = ${JSON.stringify(url.origin)};\n`);
const headerFile=path.join(dist,'_headers');
await writeFile(headerFile,(await readFile(headerFile,'utf8')).replace('__API_ORIGIN__',url.origin));
// Hash the published assets including the configured API origin, so every release updates the SW.
const hash = createHash('sha256');
async function hashTree(dir) {
  for (const name of (await readdir(dir, {withFileTypes:true})).sort((a,b)=>a.name.localeCompare(b.name))) {
    const file = path.join(dir,name.name);
    if (name.isDirectory()) await hashTree(file);
    else { hash.update(path.relative(dist,file).split(path.sep).join('/')); hash.update(await readFile(file)); }
  }
}
await hashTree(dist);
const revision = hash.digest('hex').slice(0,20);
for (const rel of ['sw.js','assets/js/pwa.js','version.json']) {
  const file=path.join(dist,rel);
  await writeFile(file,(await readFile(file,'utf8')).replaceAll('__BUILD_REVISION__',revision));
}
console.log('PWA build revision:',revision);
console.log('Static frontend built in dist/ with API_URL:',url.origin);
