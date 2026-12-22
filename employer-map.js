(() => {
'use strict';
const el = x => document.getElementById(x);
const d = JSON.parse(el('map-data').textContent);
const states = el('map-state'), city = el('map-city'), broker = el('map-broker');
const type = el('map-type'), size = el('map-assets');
const map = el('map-figure');
const num = new Intl.NumberFormat('en-US');
const fmt = x => num.format(x);
const esc = x => String(x).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const stateName = s => d.names[s] || 'State not reported';
const types = ['No flag reported','Insurance only','Trust only','Trust + insurance','General assets only','General assets + insurance','Trust + general assets','Trust + general assets + insurance'];
const statesInData = [...new Set(d.cities.map(c=>c[0]).filter(Boolean))].sort((a,b)=>stateName(a).localeCompare(stateName(b)));
for (const s of statesInData) states.add(new Option(`${stateName(s)} (${s})`,s));
for (const m of [...new Set(d.groups.map(g=>g[1]))].sort((a,b)=>a-b)) type.add(new Option(types[m],String(m)));
const writeCityOptions = () => {
  const old = city.value;
  city.replaceChildren(new Option('All cities',''));
  const f = document.createDocumentFragment();
  const items = d.cities.map(([s,c],id) => [s,c,id]).filter(([s,c])=>c && (!states.value || s===states.value));
  items.sort((a,b)=>a[1].localeCompare(b[1])||a[0].localeCompare(b[0]));
  for (const [s,c,id] of items) f.append(new Option(states.value?c:`${c}, ${s}`,String(id)));
  city.append(f);
  city.value = items.some(row=>String(row[2])===old) ? old : '';
};
function nearestBounds(rings, locations) {
  let xMin=Infinity,yMin=Infinity,xMax=-Infinity,yMax=-Infinity;
  const visit=([x,y])=>{xMin=Math.min(xMin,x);yMin=Math.min(yMin,y);xMax=Math.max(xMax,x);yMax=Math.max(yMax,y)};
  for (const r of rings) for (const p of r) visit(p);
  for (const p of locations) visit(p);
  return Number.isFinite(xMin) ? [xMin,yMin,xMax,yMax] : null;
}
function fit([left,bottom,right,top],[x,y,w,h]) {
  const aspect = Math.cos((bottom+top)/2*Math.PI/180);
  const scale = Math.min(w/Math.max(0.1,(right-left)*aspect), h/Math.max(0.1,top-bottom));
  return (lon,lat)=>[x+w/2+(lon-(right+left)/2)*aspect*scale,y+h/2- (lat-(bottom+top)/2)*scale];
}
function outline(s, project, hot) {
  const lines=(d.outlines[s]||[]).map(r=>r.map(([x,y],i)=>`${i?'L':'M'}${project(x,y).map(v=>v.toFixed(1)).join(',')}`).join('')+'Z').join('');
  return lines?`<path class="land${hot?' hit':''}" d="${lines}"/>`:'';
}
const regional = new Map([['AK',[14,352,160,114]],['HI',[184,380,108,86]],['PR',[690,401,130,65]]]);
function bubble(project, lon, lat, amount, max, key, label) {
  const [x,y]=project(lon,lat);
  return `<circle class="bubble" data-location="${esc(key)}" cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${(3+17*Math.sqrt(amount/max)).toFixed(1)}"><title>${esc(label)}: ${fmt(amount)} filings</title></circle>`;
}
function renderMap(s, ranked) {
  let art='', pins=0;
  const located = ranked.filter(([,v])=>v.n>0&&v.lon!==null);
  const largest = Math.max(1,...located.map(([,v])=>v.n));
  if (s) {
    const rings=d.outlines[s]||[];
    const bounds=nearestBounds(rings,located.map(([,v])=>[v.lon,v.lat]));
    if (bounds) {
      const p=fit(bounds,[29,23,822,423]);
      art+=outline(s,p,false);
      for (const [key,v] of located.toReversed()) {
        art+=bubble(p,v.lon,v.lat,v.n,largest,key,v.label);pins++;
      }
    }
  } else {
    const p=fit([-125,24.4,-66.8,49.2],[18,10,844,390]);
    const marks=[];
    for (const [key,v] of ranked.toReversed()) {
      if (v.lon===null || !d.outlines[key]) continue;
      if (!regional.has(key)) {
        marks.push(bubble(p,v.lon,v.lat,v.n,largest,key,v.label)); pins++;
      }
    }
    for (const key of Object.keys(d.outlines)) if (!regional.has(key)) art+=outline(key,p,ranked.some(([s])=>s===key));
    art+=marks.join('');
    for (const [key,[x,y,w,h]] of regional) {
      const bounds=nearestBounds(d.outlines[key],[]);
      const inset=fit(bounds,[x+9,y+13,w-18,h-20]);
      art+=`<rect class="inset" x="${x}" y="${y}" width="${w}" height="${h}" rx="6"/><text x="${x+7}" y="${y+16}">${key}</text>`;
      art+=outline(key,inset,false);
      const item=ranked.find(([s])=>s===key);
      if (item&&item[1].lon!==null) {const v=item[1];art+=bubble(inset,v.lon,v.lat,v.n,largest,key,v.label);pins++;}
    }
  }
  map.innerHTML=art;
  return pins;
}
function render() {
  const q = broker.value.trim().toUpperCase();
  const suggestions = [];
  const accepted = new Set();
  if (q) for (const [i,b] of d.brokers.entries()) if (b.includes(q)) {
    accepted.add(i);
    if (suggestions.length<15) suggestions.push(b);
  }
  el('map-broker-list').replaceChildren(...suggestions.map(x=>new Option(x)));
  const byCity=states.value!=='' || city.value!=='';
  const levels=new Map();
  let filings=0,mapped=0,withAssets=0;
  for (const [cid, mask, band, count, ...bs] of d.groups) {
    const [s,c,lon,lat] = d.cities[cid];
    if ((states.value&&s!==states.value)||(city.value&&cid!==Number(city.value))||(size.value!==''&&band!==Number(size.value))) continue;
    const t=type.value;
    if (t==='flagged' ? !(mask&6) : t==='trust' ? !(mask&2) : t==='general' ? !(mask&4) : t!=='all' && Number(t)!==mask) continue;
    if (q && !bs.some(b=>accepted.has(b))) continue;
    filings+=count;
    if (band) withAssets+=count;
    const mappable=lon!==null && (byCity || !!d.outlines[s]);
    if (mappable) mapped+=count;
    const key=byCity?String(cid):s;
    if (!levels.has(key)) levels.set(key,{n:0,asset:0,located:0,x:0,y:0,lon:null,lat:null,label:byCity?(c?`${c}, ${s}`:'City not reported'):stateName(s)});
    const v=levels.get(key);
    v.n+=count;
    if (band) v.asset+=count;
    if (mappable) { v.located+=count;v.x+=lon*count;v.y+=lat*count; }
  }
  for (const v of levels.values()) if (v.located) {v.lon=v.x/v.located;v.lat=v.y/v.located;}
  const ranked=[...levels.entries()].sort((a,b)=>b[1].n-a[1].n||a[1].label.localeCompare(b[1].label));
  const mapState=states.value || (city.value===''?'':d.cities[Number(city.value)][0]);
  const pins=renderMap(mapState,ranked);
  el('map-status').textContent=`${fmt(filings)} ${filings===1?'filing':'filings'} · ${fmt(withAssets)} with reported plan assets · ${fmt(filings-mapped)} not on map`;
  el('map-note').textContent=filings===0?'No filings match. Try a broader filter.':pins===0?'No locations to plot for this selection. Results are still listed below.':(byCity?'Dots group filings by sponsor mailing city. Positions are approximate, not employer sites.':'Dots group filings by sponsor mailing state. Choose a state to see cities. Insets are not to national scale.');
  const list=el('map-list');
  if (!ranked.length) {list.innerHTML='';return;}
  const visible=ranked.slice(0,20);
  list.innerHTML=`<div class="tablewrap"><table><caption>${ranked.length>20?'Top 20 of '+fmt(ranked.length):fmt(ranked.length)} ${byCity?'city groups':'state groups'}</caption><thead><tr><th scope="col">${byCity?'Sponsor city':'Sponsor state'}</th><th scope="col" class="num">Filings</th><th scope="col" class="num">With assets reported</th></tr></thead><tbody>${visible.map(([key,v])=>`<tr><td>${key && !v.label.endsWith('not reported')?`<button type="button" class="map-link" data-location="${esc(key)}">${esc(v.label)}</button>`:esc(v.label)}</td><td class="num">${fmt(v.n)}</td><td class="num">${fmt(v.asset)}</td></tr>`).join('')}</tbody></table></div>`;
}
function pick(event) {
  const chosen=event.target.closest('[data-location]');
  if (!chosen) return;
  const k=chosen.dataset.location;
  if (!/^\d+$/.test(k)) {states.value=k;city.value='';writeCityOptions();states.focus();}
  else {const [s,c]=d.cities[Number(k)];if (!c) return;states.value=s;writeCityOptions();city.value=k;city.focus();}
  render();
}
let deferred;
broker.addEventListener('input',()=>{clearTimeout(deferred);deferred=setTimeout(render,120)});
for (const control of [states,city,type,size]) control.addEventListener('change',()=>{if (control===states) {city.value='';writeCityOptions();} render()});
for (const target of [map,el('map-list')]) target.addEventListener('click',pick);
el('map-reset').addEventListener('click',()=>{states.value='';city.value='';broker.value='';type.value='flagged';size.value='';writeCityOptions();render();});
el('map-coverage').textContent=`Across the full release: ${fmt(d.coverage.filings)} filings, ${fmt(d.coverage.located)} with an approximate city location, and ${fmt(d.coverage.assets)} with a usable reported asset amount. Geocodes use representative Census ZIP Code Tabulation Area points.`;
let initialized=false;
function route() {
  const target=location.hash.slice(1);
  const show=target==='employer-map';
  const wasMap=!el('employer-map').hidden;
  el('employer-map').hidden=!show;
  el('dashboard').hidden=show;
  el('data-guide').hidden=show;
  for(const link of document.querySelectorAll('nav a')) {
    const selected=link.hash===(show?'#employer-map':target==='data-guide'||/^s\d+$/.test(target)?'#data-guide':'#dashboard');
    if(selected) link.setAttribute('aria-current','location'); else link.removeAttribute('aria-current');
  }
  if(show && !initialized) {writeCityOptions();render();initialized=true;}
  if (show) requestAnimationFrame(()=>window.scrollTo(0,0));
  else if (wasMap) requestAnimationFrame(()=>target && target!=='dashboard' ? el(target)?.scrollIntoView() : window.scrollTo(0,0));
}
window.addEventListener('hashchange',route);
if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded',route,{once:true});
else route();
})();
