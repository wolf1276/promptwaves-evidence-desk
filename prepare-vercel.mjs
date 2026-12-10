import {mkdir, copyFile, readdir} from 'node:fs/promises';
await mkdir('public/landing-fonts', {recursive:true});
const staticAssets = [
  ['landing.html', 'index.html'],
  ['index.html', 'desk.html'],
  ...['landing.css', 'orbit-layout.css', 'desk.css', 'desk-api.js', 'desk-model.js', 'desk.js', 'strata-logo.png'].map(x => [x, x]),
];
for (const [from, to] of staticAssets) {
  await copyFile(from, 'public/' + to);
}
for (const name of await readdir('landing-fonts')) {
  await copyFile('landing-fonts/' + name, 'public/landing-fonts/' + name);
}
