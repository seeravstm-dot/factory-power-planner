"use strict";
const $=id=>document.getElementById(id);
let state=null, result=null;
const el=(tag,value)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;return n};
const svg=(tag,attrs)=>{const n=document.createElementNS("http://www.w3.org/2000/svg",tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));return n};
const hour=t=>String((8+Math.floor(t/2))%24).padStart(2,"0")+":"+(t%2?"30":"00");
async function api(path,data){
  const res=await fetch(path,data===undefined?undefined:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)});
  const payload=await res.json();
  if(!res.ok)throw Error(payload.error||res.statusText);
  return payload;
}
function notice(s,cls=""){const n=$("status");n.textContent=s;n.className="notice "+cls;}
function chart(before,after,caps,now){
  const n=$("chart");n.replaceChildren();
  const max=Math.ceil(Math.max(10,...before,...(after||[]),...caps)/30)*30,h=caps.length;
  const x=t=>53+t/h*700,y=k=>186-k/max*154;
  for(let i=0;i<=4;i++){
    const k=Math.round(max*i/4);n.append(svg("line",{x1:x(0),y1:y(k),x2:x(h),y2:y(k),stroke:"#293b4a"}));
    const tag=svg("text",{x:38,y:y(k)+4,fill:"currentColor","text-anchor":"end","font-size":11});tag.textContent=k;n.append(tag)
  }
  if(now>0)n.append(svg("rect",{x:x(0),y:32,width:x(now)-x(0),height:154,fill:"#ffffff0c"}));
  for(let i=0;i<=h;i+=Math.max(1,Math.floor(h/6))){
    const tag=svg("text",{x:x(i),y:208,fill:"currentColor","font-size":11,"text-anchor":"middle"});tag.textContent=hour(i);n.append(tag)
  }
  for(const [arr,col,dash] of [[caps,"#ff9a81","6 5"],[before,"#8aa5dc",""],[after,"#71f6a8",""]]){
    if(!arr)continue;
    const d=arr.map((v,i)=>(i?"V":"M"+x(0)+",")+y(v)+"H"+x(i+1)).join(" ");
    n.append(svg("path",{d,fill:"none",stroke:col,"stroke-width":2.4,"stroke-dasharray":dash}));
  }
}
function render(){
  const p=state.problem,b=state.baseline,a=result?.starts||null;
  const caps=result?.caps||p.caps, report=result?.report;
  const stats=report||state.baseline_report;
  $("orders").textContent=stats.metrics.done_orders+" из "+p.jobs.length;
  $("peak").textContent=stats.metrics.peak_kw+" кВт";
  $("over").textContent=stats.load.filter((n,i)=>n>caps[i]).length+" слотов";
  $("rev").textContent="#"+state.version;
  const stale=result&&result.version!==state.version;
  $("apply").disabled=!result||result.what_if||!a||stale;
  chart(state.baseline_report.load,report?.load,caps,p.now);
  const panel=$("timeline");panel.replaceChildren();
  const ops=p.jobs.flatMap(j=>j.ops);
  for(const machine of [...new Set(ops.map(o=>o.machine))].sort()){
    const row=el("div");row.className="machine";
    row.append(el("strong",machine));const track=el("div");track.className="track";
    for(const op of ops.filter(o=>o.machine===machine)){
      const t=(a||b)[op.key];if(t===undefined||t>=caps.length)continue;
      const bar=el("div",op.key);
      bar.className="op "+(t<p.now?"fixed":a&&b[op.key]!==t?"changed":"");
      bar.title=op.key+" | "+hour(t)+"–"+hour(t+op.duration)+" | "+op.kw+" кВт";
      bar.style.left=t/caps.length*100+"%";
      bar.style.width=Math.min(op.duration,caps.length-t)/caps.length*100+"%";
      track.append(bar);
    }
    row.append(track);panel.append(row);
  }
  const details=$("details");details.replaceChildren();
  if(!result){details.append(el("p","Выберите ограничение и запустите расчёт. Исходный план не обязательно укладывается в допустимый лимит."));return}
  if(!a){details.append(el("p",result.diagnostics?.join("; ")||"Нового плана нет. Лимит и уже начатые операции не менялись."));return}
  const cards=el("div");cards.className="cards";
  for(const j of p.jobs){
    const card=el("div");card.append(el("strong",j.key+" · срок "+hour(j.due)));
    const text=j.ops.map(o=>{
      const t=a[o.key],before=b[o.key];
      if(t===undefined)return o.key+" не запланирована";
      if(t<p.now)return o.key+" уже стартовала";
      return o.key+" "+(before===undefined?"новый слот ":before===t?"без переноса ":"с "+hour(before)+" на ")+hour(t)
    }).join(" · ");
    card.append(el("span",text));
    const why=result.missed_reasons?.[j.key];
    if(why)card.append(el("p",why.type==="no_individual_window"?"Нет допустимого окна для: "+why.operations.join(", "):"Заказ не вошёл в найденный общий план с текущими ограничениями и приоритетами."));
    cards.append(card);
  }
  details.append(cards);
}
async function refresh(){
  try{state=await api("/api/state");result=null;render();notice("Исходный план загружен. Проверьте сценарий с новым лимитом.")}
  catch(e){notice("Не удалось загрузить состояние: "+e.message,"bad")}
}
async function calculate(hypothetical){
  $("plan").disabled=$("live").disabled=true;
  $("apply").disabled=true;
  notice("Считаю план и проверяю ограничения…");
  try{
    state=await api("/api/state");
    result=await api("/api/plan",hypothetical?{cap_kw:Number($("cap").value)}:{});
    if(result.version!==state.version){await refresh();throw Error("Данные изменились во время расчёта. Запустите его снова.");}
    render();
    if(result.report){
      let s=result.report.missed.length?"Без слота: "+result.report.missed.join(", ")+". ":"Все заказы запланированы. ";
      const mode=result.algorithm!=="cp_sat"?"Проверенный резервный план":result.status==="OPTIMAL"?"Оптимум доказан":"Допустимый план; оптимум не доказан";
      notice(s+mode+" · "+result.elapsed_ms+" мс"+(hypothetical?" · Сценарий не меняет состояние.":""),"good")
    }else notice(result.status==="INFEASIBLE"?"Нет допустимого плана при этих жёстких ограничениях.":"Расчёт не нашёл плана в отведённое время.","bad")
  }catch(e){notice(e.message,"bad")}
  finally{$("plan").disabled=$("live").disabled=false}
}
$("cap").addEventListener("input",()=>$("capLabel").textContent=$("cap").value+" кВт");
$("plan").onclick=()=>calculate(true);
$("live").onclick=()=>calculate(false);
$("reload").onclick=refresh;
$("apply").onclick=async()=>{
  if(!result||result.what_if)return;
  $("apply").disabled=true;
  try{
    const res=await api("/api/apply",{version:result.version,starts:result.starts});
    await refresh();notice("План принят только в симуляции · ревизия "+res.version,"good")
  }catch(e){notice("План не принят: "+e.message,"bad")}
};
refresh();
