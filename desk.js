"use strict";
const el=id=>document.getElementById(id);
const pc=x=>new Intl.NumberFormat("en",{style:"percent",maximumFractionDigits:2}).format(x);
const set=(id,value)=>{el(id).textContent=value;};
const para=(text)=>{const p=document.createElement("p");p.textContent=text;return p;};
async function api(path,options){
 const response=await fetch(path,options); const data=await response.json();
 if(!response.ok) throw new Error(data.error||"Request failed");return data;
}
async function init(){
 const d=await api("/api/export");
 set("prob",pc(d.forecast.probability));set("target",d.symbol+" · "+d.forecast.target);
 const live=d.data_mode==="provider_daily_close";
 set("data-mode",live?"HISTORICAL MARKET SNAPSHOT":"OFFLINE TEST FIXTURE");
 if(live){
  const ev=d.evaluation, m=ev.test[ev.selected_model];
  el("fixture").hidden=true;
  el("rbi").hidden=ev.as_of_date<="2026-12-04";
  set("shock-prompt","Paste a claim, or load a cited filing below. Unverified text cannot change the frozen forecast.");
  set("model",ev.provider+" · "+ev.as_of_date+" · Held out: "+pc(m.accuracy)+" accuracy / "+m.brier.toFixed(3)+" Brier");
 } else set("model",d.forecast.model+" · cutoff session "+d.forecast.as_of_day);
 set("weight",pc(d.portfolio.company_weight));set("cash",pc(d.portfolio.cash_weight)+" in paper cash");
 set("risk",d.portfolio.risk_rule);set("mode",d.debate.mode);
 for(const a of d.debate.arguments){
  const detail=document.createElement("details"), summary=document.createElement("summary");
  summary.textContent=a.role+" — "+a.claim; const s=d.evidence[a.evidence_id];
  detail.append(summary,para(a.evidence_id+" · "+s.published+" · "+s.excerpt));
  for(const [label,url] of [[s.locator||"Stock closes",s.url],["Benchmark closes",s.benchmark_url]]){
   if(url){const link=document.createElement("a");link.href=url;link.textContent=label;link.target="_blank";link.rel="noopener noreferrer";const line=document.createElement("p");line.append(link);detail.append(line);}
  }
  if(s.kind==="issuer_filing"){
   const button=document.createElement("button");button.type="button";button.textContent="Review cited claim";
   button.addEventListener("click",()=>{el("src").value=a.evidence_id;el("text").value=s.excerpt;run().catch(err);el("result").scrollIntoView({block:"nearest"});});
   detail.append(button);
  }
  el("debate").append(detail);
 }
 set("judge","Judge: "+d.debate.judge);set("disclaimer",d.disclaimer);
}
async function run(){
 const d=await api("/api/review",{method:"POST",headers:{"Content-Type":"application/json"},
 body:JSON.stringify({text:el("text").value,source_id:el("src").value})});
 const strong=document.createElement("strong");strong.textContent=d.decision;
 el("result").replaceChildren(strong,para(d.reason),para("Forecast "+pc(d.forecast.probability)+" · paper weight "+pc(d.portfolio.company_weight)+" · frozen snapshot unchanged"));
 if(d.source){
  const p=para(d.source.published+" · "+d.source.locator+" ");
  if(d.source.url){const a=document.createElement("a");a.href=d.source.url;a.textContent="Open source";a.rel="noopener noreferrer";a.target="_blank";p.append(a);}
  el("result").append(p);
 }
 if(d.macro_replay){
  const r=d.macro_replay;
  el("result").append(para(r.source.text),para("Illustrative stress, not a predicted effect of the rate decision."));
  for(const s of r.scenarios){
   el("result").append(para("If the stock moves "+pc(s.assumed_stock_return)+": paper portfolio "+
    pc(s.current_paper_return)+" · with hypothetical 10% exposure "+pc(s.example_10pct_exposure_return)));
  }
 }
 if(d.scenario) el("result").append(para(d.scenario.excerpt),para(d.scenario.assumption+" Estimated portfolio effect under that assumption: "+pc(d.scenario.paper_portfolio_return)+"."));
}
const err=e=>set("result",e.message);
el("shock").addEventListener("submit",e=>{e.preventDefault();run().catch(err);});
el("fixture").addEventListener("click",async()=>{try{const f=await api("/api/fixture");el("text").value=f.text;el("src").value=f.source_id;await run();}catch(e){err(e);}});
el("rbi").addEventListener("click",async()=>{try{const f=await api("/api/rbi-replay");el("text").value=f.text;el("src").value=f.source_id;await run();}catch(e){err(e);}});
init().catch(e=>{
 set("data-mode","SNAPSHOT UNAVAILABLE");
 el("load-error").hidden=false;
 set("load-error",e.message);
 document.querySelectorAll('main > section, main > article, main > footer, .desk-nav a[download]').forEach(node=>{node.hidden=true;});
});
