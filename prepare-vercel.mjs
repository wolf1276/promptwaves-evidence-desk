import {mkdir, copyFile, readdir} from 'node:fs/promises';
await mkdir('public/landing-fonts', {recursive:true});
for (const [from,to] of [['landing.html','index.html'],['index.html','desk.html'], ...['landing.css','orbit-layout.css','desk.css','desk.js'].map(x=>[x,x])]) {
 await copyFile(from,'public/'+to);
}
for (const name of await readdir('landing-fonts')) await copyFile('landing-fonts/'+name,'public/landing-fonts/'+name);
