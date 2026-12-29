(function () {
"use strict";
const $ = id => document.getElementById(id);
const PAGE = 25;
const SCAN_NOTE = "Read from a scanned paper filing. Check the original before relying on it.";
let data, trades = [], filtered = [], page = 1;
const parties = {D:"D", R:"R", I:"I"};

function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text !== undefined && text !== null && text !== "") n.textContent = String(text);
  if (cls) n.className = cls;
  return n;
}
function add(parent, tag, text, cls) {
  const n = el(tag,text,cls); parent.appendChild(n); return n;
}
function link(parent, text, url, cls) {
  const a = add(parent,"a",text,cls);
  if (/^https:\/\//.test(url)) {
    a.href=url; a.target="_blank"; a.rel="noopener noreferrer";
  }
  return a;
}
function date(s) {
  if (!s) return "Not recorded";
  const d=new Date(s+"T12:00:00Z");
  if (isNaN(d)) return s;
  return d.toLocaleDateString("en-US",{year:"numeric",month:"short",day:"numeric",timeZone:"UTC"});
}
function dir(t) {
  t=t||"";
  if(t.startsWith("P")) return "buy";
  if(t.startsWith("S")) return "sell";
  if(t.startsWith("E")) return "exchange";
  return "unknown";
}
function amount(a) {
  if(!a) return "Not recorded";
  return a.replace(/Spouse\/DC/gi,"Spouse or dependent child:").replace(/\s+-\s+/," to ");
}
function type(t) {
  return ({"Sale (Partial)":"Partial sale","Sale (Full)":"Full sale","Purchase":"Purchase","Sale":"Sale","Exchange":"Exchange"})[t] || t || "Unclear entry";
}
function filingName(url) {
  return url.includes("efdsearch.senate.gov") ? "Senate filing" : "House filing";
}
function view(){return document.querySelector('input[name="view"]:checked').value;}
function setView(v){document.querySelector('input[name="view"][value="'+v+'"]').checked=v!==undefined;}
function choose(v){document.querySelectorAll('input[name="view"]').forEach(x=>x.checked=x.value===v);}

function memberSearch(m) {
  return [m.name,...m.aliases,m.state,m.state==="AZ"?"Arizona":"",m.chamber].join(" ");
}
function flagSearch(f) {
  return [f.event,f.agency,f.kind,f.ticker,f.asset,memberSearch(data.members[f.member]),
    ...f.others.map(o=>o.ticker+" "+o.asset)].join(" ");
}
function options(id, items) {
  const s=$(id);
  const old=s.value;
  while(s.options.length>1)s.remove(1);
  for(const [v,t] of items){const o=el("option",t);o.value=v;s.appendChild(o);}
  if(items.some(x=>String(x[0])===old))s.value=old;
}
function updateMembers() {
  const state=$("ct-state").value;
  options("ct-member",data.members.map((m,i)=>[String(i),m])
    .filter(([i,m])=>!state||m.state===state)
    .sort((a,b)=>a[1].name.localeCompare(b[1].name))
    .map(([i,m])=>[i,m.name+" ("+m.state+")"]));
}

function reviewLabel(parent,f) {
  const labels={pending:"Pending review",keep:"Reviewed: kept",weak:"Weak link"};
  add(parent,"span",labels[f.review],"ct-badge ct-"+f.review);
}

function renderFlag(parent,f,expanded) {
  const top=add(parent,"div",null,"ct-badges");
  reviewLabel(top,f);
  add(top,"span",f.company?"Company identified":"Industry match","ct-badge");
  add(parent,"p",f.question,"ct-question");
  const p=add(parent,"p",null,"ct-event");
  add(p,"strong",f.kind+" · "+date(f.eventDate));
  add(p,"br");
  add(p,"span",f.event);
  const d=add(parent,"details");
  if(expanded)d.open=true;
  add(d,"summary","Details and related trades");
  add(d,"p",f.match+(f.agency?" Agency or committee: "+f.agency+".":""),"ct-small");
  let price="Price comparison: not available.";
  if(f.price!=="" && f.price!==null && f.price!==undefined) {
    const n=parseFloat(f.price);
    price="Over the next 30 days, the stock's change was "+Math.abs(n).toFixed(1)+" percentage points "+(n<0?"below":"above")+" the S&P 500's change.";
    if(n===0)price="Over the next 30 days, the stock and the S&P 500 changed by about the same percentage.";
  }
  add(d,"p",price,"ct-small");
  if(f.committee)add(d,"p","Current committee records list this member on the committee that held this meeting.","ct-small");
  add(d,"p",f.checked?"This trade was checked against the original filing.":"This trade has not been checked by hand against the original filing.","ct-small");
  const sp=add(d,"p",null,"ct-small");
  link(sp,"View government record",f.eventUrl);
  if(f.others.length) {
    add(d,"p","Other flagged trades by the same member, on the same day, in the same direction:","ct-small");
    const ul=add(d,"ul",null,"ct-small");
    for(const o of f.others) {
      const li=add(ul,"li",(o.ticker?o.ticker+" — ":"")+o.asset+" · "+amount(o.amount)+" · "+o.owner+" ");
      add(li,"br");
      link(li,filingName(o.url),o.url);
      if(o.scanned)add(li,"div",SCAN_NOTE,"ct-caution");
    }
  }
  for(const n of f.notes)add(parent,"p",n,"ct-caution");
}

function cell(tr,label,cls) {
  const td=add(tr,"td",null,cls);
  td.setAttribute("data-label",label);
  return td;
}
function renderRow(r,isFlag) {
  const tr=el("tr");
  const m=data.members[r.member];
  const mc=cell(tr,"Member");
  add(mc,"strong",m.name);
  add(mc,"div",m.chamber+" · "+(m.party?parties[m.party]||m.party:"")+(m.party?"-":"")+m.state,"ct-small");
  add(mc,"div","Account: "+r.owner,"ct-small");

  const tc=cell(tr,"Trade");
  add(tc,"strong",type(r.type)+(r.ticker?" · "+r.ticker:""));
  const asset=add(tc,"div",r.asset||"Asset not recorded","ct-asset");
  if((r.asset||"").length>240) {
    asset.textContent=r.asset.slice(0,240)+"…";
    const d=add(tc,"details");add(d,"summary","Full asset description");add(d,"p",r.asset,"ct-small");
  }
  add(tc,"div",amount(r.amount));
  add(tc,"div",(r.type==="Unclear entry"?"Stored date: ":"Traded: ")+date(r.date),"ct-small");
  add(tc,"div","Filed: "+date(r.filed),"ct-small");
  if(r.scanned)add(tc,"div",SCAN_NOTE,"ct-caution");

  const cc=cell(tr,isFlag?"Government action":"Flag");
  if(isFlag)renderFlag(cc,r,false);
  else {
    if(r.note)add(cc,"p",r.note,"ct-caution");
    if(r.flag>=0) {
      const f=data.flags[r.flag];
      const same=f.date===r.date && f.ticker===r.ticker && f.url===r.url && f.amount===r.amount && f.type===r.type;
      if(!same)add(cc,"p","Grouped with another trade by this member on the same day. The question below describes the trade shown for that group.","ct-small");
      renderFlag(cc,f,false);
    } else add(cc,"span","No displayed flag","ct-small");
  }
  const sc=cell(tr,"Source");
  const a=link(sc,filingName(r.url),r.url,"ct-source");
  a.setAttribute("aria-label",filingName(r.url)+" for "+m.name+", "+(r.ticker||r.asset)+", "+date(r.date)+" (opens in a new tab)");
  return tr;
}

function apply(reset) {
  if(!data)return;
  if(reset)page=1;
  const isFlag=view()==="flags";
  const source=isFlag?data.flags:trades;
  const terms=$("ct-q").value.toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  const state=$("ct-state").value, member=$("ct-member").value, chamber=$("ct-chamber").value;
  const party=$("ct-party").value, typ=$("ct-type").value, owner=$("ct-owner").value;
  const year=$("ct-year").value,size=$("ct-size").value;
  const kind=$("ct-kind").value,match=$("ct-match").value,review=$("ct-review").value;
  const flagged=$("ct-flagged").value;

  filtered=source.filter(r=>{
    const m=data.members[r.member];
    if(state && m.state!==state)return false;
    if(state==="AZ" && !m.az)return false;
    if(member!=="" && String(r.member)!==member)return false;
    if(chamber&&m.chamber!==chamber)return false;
    if(party&&m.party!==party)return false;
    if(typ&&dir(r.type)!==typ)return false;
    if(owner&&r.owner!==owner)return false;
    if(year&&!r.date.startsWith(year))return false;
    const low=isFlag?parseAmount(r.amount):r.low;
    if(size==="large"&&!(low>=50001))return false;
    if(size==="small"&&!(low>0&&low<50001))return false;
    if(isFlag) {
      if(kind&&r.kind!==kind)return false;
      if(match&&((match==="company")!==r.company))return false;
      if(review&&r.review!==review)return false;
    } else {
      if(flagged==="yes"&&r.flag<0)return false;
      if(flagged==="no"&&r.flag>=0)return false;
    }
    return terms.every(t=>r.search.includes(t));
  });
  let sort=$("ct-sort").value;
  if(!isFlag&&sort==="rank"){sort="new";$("ct-sort").value="new";}
  filtered.sort((a,b)=>{
    if(sort==="rank")return ((a.review==="keep"?0:1)-(b.review==="keep"?0:1))||a.rank-b.rank;
    if(sort==="new")return b.date.localeCompare(a.date);
    if(sort==="old")return a.date.localeCompare(b.date);
    if(sort==="member")return data.members[a.member].name.localeCompare(data.members[b.member].name)||b.date.localeCompare(a.date);
    if(sort==="amount")return (isFlag?parseAmount(b.amount)-parseAmount(a.amount):b.low-a.low)||b.date.localeCompare(a.date);
    return 0;
  });

  document.querySelectorAll(".ct-flag-only").forEach(n=>n.hidden=!isFlag);
  $("ct-all-flag-label").hidden=isFlag;
  $("ct-sort").querySelector('option[value="rank"]').disabled=!isFlag;
  $("ct-az").setAttribute("aria-pressed",String(state==="AZ"));
  $("ct-az-panel").hidden=state!=="AZ";
  $("ct-context-h").textContent=isFlag?"Government action and question":"Timing flag";
  $("ct-explain").textContent=isFlag
    ?"Each flagged row groups purchases, or groups sales, by one member on one day. Search covers all trades within a group."
    :"Each row is one entry from a filing. An entry with no displayed flag is not a finding that the trade was reviewed.";
  const pages=Math.max(1,Math.ceil(filtered.length/PAGE));
  page=Math.min(page,pages);
  const start=(page-1)*PAGE;
  const body=$("ct-body");
  const frag=document.createDocumentFragment();
  filtered.slice(start,start+PAGE).forEach(r=>frag.appendChild(renderRow(r,isFlag)));
  if(!filtered.length) {
    const tr=el("tr");const td=add(tr,"td",null,"ct-empty");td.colSpan=4;
    add(td,"p","No records match these filters.");
    if(isFlag) {
      const b=add(td,"button","Search all reported trades with these filters");
      b.type="button";
      b.addEventListener("click",()=>{choose("all");apply(true);});
    }
    frag.appendChild(tr);
  }
  body.replaceChildren(frag);
  $("ct-count").textContent=filtered.length
    ? "Showing "+(start+1).toLocaleString()+"–"+Math.min(start+PAGE,filtered.length).toLocaleString()+" of "+filtered.length.toLocaleString()+(isFlag?" flagged groups":" reported entries")
    : "Showing 0 records";
  document.querySelectorAll(".ct-page").forEach(n=>n.textContent="Page "+page.toLocaleString()+" of "+pages.toLocaleString());
  document.querySelectorAll(".ct-prev").forEach(b=>b.disabled=page<=1);
  document.querySelectorAll(".ct-next").forEach(b=>b.disabled=page>=pages);
  save();
}
function parseAmount(a) {
  const m=String(a||"").match(/\$([\d,]+)/);
  return m?Number(m[1].replace(/,/g,"")):0;
}
const fields=["q","member","state","chamber","party","type","owner","year","size","kind","match","review","flagged","sort"];
function save() {
  const p=new URLSearchParams();
  p.set("view",view());
  for(const f of fields) {
    const v=$("ct-"+f).value;
    if(v)p.set(f,v);
  }
  if(page>1)p.set("page",String(page));
  history.replaceState(null,"",location.pathname+"?"+p.toString()+location.hash);
}
function loadURL() {
  const p=new URLSearchParams(location.search);
  choose(p.get("view")==="all"?"all":"flags");
  if(p.get("state"))$("ct-state").value=p.get("state");
  updateMembers();
  for(const f of fields) {
    if(!p.has(f))continue;
    const n=$("ct-"+f),v=p.get(f);
    if(n.tagName!=="SELECT"||[...n.options].some(o=>o.value===v))n.value=v;
  }
  page=Math.max(1,parseInt(p.get("page")||"1",10)||1);
  // An Arizona link on a page without Arizona flags opens the reported trades.
  if(p.get("state")==="AZ"&&!p.has("view")&&!data.flags.some(f=>data.members[f.member].az))choose("all");
}

fetch("/congressional-trades/data.json").then(r=>{
  if(!r.ok)throw new Error("Could not load data");
  return r.json();
}).then(d=>{
  data=d;
  trades=d.trades.map(a=>{
    const s=i=>d.strings[a[i]];
    return {member:a[0],owner:s(1),ticker:s(2),asset:s(3),type:s(4),date:s(5),filed:s(6),
      amount:s(7),url:s(8),flag:a[9],note:s(10),low:a[11],scanned:a[13]===1};
  });
  trades.forEach(t=>{
    const f=t.flag>=0?d.flags[t.flag]:null;
    t.search=[memberSearch(d.members[t.member]),t.owner,t.ticker,t.asset,t.type,t.date,
      f?f.event+" "+f.agency+" "+f.kind:""].join(" ").toLocaleLowerCase();
  });
  d.flags.forEach(f=>f.search=[flagSearch(f),f.owner,f.type,f.date].join(" ").toLocaleLowerCase());
  const states=[...new Set(d.members.map(m=>m.state))].sort();
  options("ct-state",states.map(s=>[s,s==="AZ"?"AZ — Arizona":s]));
  options("ct-kind",[...new Set(d.flags.map(f=>f.kind))].sort().map(k=>[k,k]));
  loadURL();

  let timer;
  $("ct-q").addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(()=>apply(true),120);});
  $("ct-form").addEventListener("change",e=>{
    if(e.target.id==="ct-q")return;
    if(e.target.id==="ct-state")updateMembers();
    apply(true);
  });
  $("ct-form").addEventListener("submit",e=>{e.preventDefault();apply(true);});
  $("ct-form").addEventListener("reset",()=>setTimeout(()=>{updateMembers();apply(true);},0));
  $("ct-az").addEventListener("click",()=>{
    if($("ct-state").value==="AZ")$("ct-state").value="";
    else {
      $("ct-state").value="AZ";
      if(view()==="flags"&&!data.flags.some(f=>data.members[f.member].az))choose("all");
    }
    updateMembers();apply(true);
  });
  document.querySelectorAll(".ct-prev").forEach(b=>b.addEventListener("click",()=>{if(page>1){page--;apply(false);$("ct-count").scrollIntoView({block:"start"});}}));
  document.querySelectorAll(".ct-next").forEach(b=>b.addEventListener("click",()=>{if(page*PAGE<filtered.length){page++;apply(false);$("ct-count").scrollIntoView({block:"start"});}}));
  apply(false);
}).catch(()=>{
  $("ct-count").textContent="The records could not be loaded. Please reload the page to try again.";
});
})();
