import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
const base=process.env.STRATA_URL || 'http://127.0.0.1:8012';
const out=process.env.STRATA_CHECK_OUT || 'exports/release/browser-local.json';
const browser=await chromium.launch();
const results=[];
try {
 for(const width of [1440,390]) {
  const context=await browser.newContext({viewport:{width,height:width===390?844:1000}});
  const page=await context.newPage();
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto(base+'/desk?view=judge');
  await page.getByLabel('Headline or passage').fill('Infosys and TITAN Group Enter Strategic Collaboration to Drive AI-Led Digital Transformation');
  await page.getByRole('button',{name:'Review & rerun',exact:true}).click();
  await page.getByRole('button',{name:'Open matched source'}).waitFor();
  assert.match(await page.locator('#result').innerText(),/Verified/);
  await page.getByText('Bull, Bear and Risk interpretations',{exact:true}).click();
  for(const role of ['Bull','Bear','Risk','Judge']) assert.ok(await page.locator('#result').getByRole('heading',{name:role,exact:true}).isVisible());
  await page.getByRole('button',{name:'Open matched source'}).click();
  assert.match(await page.locator('#evidence-content').innerText(),/TITAN/);
  await page.getByRole('button',{name:'Close source'}).click();
  await page.getByLabel('Headline or passage').fill('Unconfirmed new rumor: all profits will triple tomorrow');
  await page.getByRole('button',{name:'Review & rerun',exact:true}).click();
  await page.waitForFunction(()=>document.querySelector('#result').textContent.includes('Unverified'));
  for(const [description,direction,magnitude,horizon] of [
   ['An unexpected export restriction reduces Infosys demand','down',12,7],
   ['A novel AI productivity breakthrough raises delivery capacity','up',9,20]]) {
    await page.getByLabel('New hypothetical scenario').fill(description);
    await page.getByLabel('Direction',{exact:true}).selectOption(direction);
    await page.getByLabel('Cumulative magnitude (%)').fill(String(magnitude));
    await page.getByLabel('Horizon (trading sessions)').fill(String(horizon));
    await page.getByRole('button',{name:'Run hypothetical shock'}).click();
    await page.waitForFunction(text=>document.querySelector('#shock-result').textContent.includes(text),description);
    assert.match(await page.locator('#shock-result').innerText(),/Paper decision · No change/);
   }
  const snapshot=await (await context.request.get(base+'/api/export')).json();
  for(const item of [{description:'Ambiguous shock',target:'INFY.NS',magnitude_pct:5,horizon_sessions:7},
   {description:'Invalid extreme',target:'INFY.NS',direction:'down',magnitude_pct:101,horizon_sessions:7}]) {
    assert.equal((await context.request.post(base+'/api/shock',{data:item})).status(),400);
   }
  await page.screenshot({path:out.replace('.json',`-${width}.png`),fullPage:true});
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow');
  await page.getByRole('link',{name:'Portfolio',exact:true}).click();
  const downloadPromise=page.waitForEvent('download');
  await page.getByRole('button',{name:'Download forecast + portfolio JSON'}).click();
  const download=await downloadPromise;const path=await download.path();const artifact=JSON.parse(await fs.readFile(path,'utf8'));
  assert.equal(artifact.baseline.snapshot_sha256,snapshot.snapshot_sha256);
  assert.equal(artifact.surprise_market_shock.direction,'up');
  assert.equal(artifact.surprise_market_shock.after_sha256,snapshot.snapshot_sha256);
  assert.equal(artifact.evidence_reviews.excluded.decision,'Unverified');
  assert.equal(artifact.evidence_reviews.accepted.decision,'Verified');
  assert.deepEqual(errors,[]);
  results.push({width,status:'pass',checks:['verified citation and four roles','unsupported claim rejected','opposing novel shocks','invalid and ambiguous API input','baseline preserved','export consistency across navigation','no overflow or page errors']});
  await context.close();
 }
} catch(error) {results.push({status:'fail',error:error.stack});process.exitCode=1;}
finally {await browser.close();await fs.writeFile(out,JSON.stringify({base,results},null,2));console.log(JSON.stringify(results,null,2));}
