"""Dashboard look: CSS, browser JS and icons. (Moved out of auralis.py unchanged.)"""

CSS_BASE = """
:root{--bg:#090b10;--bg2:#0f121a;--card:#131722;--card2:#181d2a;--line:#232a3b;--txt:#e9edf5;--dim:#8d97ab;
--teal:#2dd4bf;--teal2:#14b8a6;--gold:#ffd400;--gold2:#f5a700;--blue:#5865f2;--red:#ed4245;--green:#2ecc71}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--txt);font:16px/1.6 -apple-system,"Segoe UI",Roboto,Inter,system-ui,sans-serif}
a{color:inherit;text-decoration:none}img{max-width:100%}
.container{max-width:1160px;margin:0 auto;padding:0 24px}
.nav{position:sticky;top:0;z-index:50;backdrop-filter:blur(14px);background:rgba(9,11,16,.8);border-bottom:1px solid var(--line)}
.nav .container{display:flex;align-items:center;gap:28px;height:64px}
.logo{display:flex;align-items:center;gap:10px;font-weight:800;font-size:19px}.logo img{width:34px;height:34px;border-radius:10px}
.links{display:flex;gap:6px;flex:1}.links a{padding:8px 14px;border-radius:10px;color:var(--dim);font-weight:600;font-size:15px}
.links a:hover,.links a.on{color:var(--txt);background:var(--card)}
.btn{display:inline-flex;align-items:center;gap:8px;padding:11px 20px;border-radius:12px;font-weight:700;border:1px solid transparent;cursor:pointer;font-size:15px;transition:.15s;font-family:inherit}
.btn-primary{background:linear-gradient(135deg,var(--teal),var(--teal2));color:#04201c}.btn-primary:hover{filter:brightness(1.1);transform:translateY(-1px)}
.btn-ghost{background:var(--card);border-color:var(--line);color:var(--txt)}.btn-ghost:hover{background:var(--card2)}
.btn-red{background:rgba(237,66,69,.14);color:#ff7b7d;border-color:rgba(237,66,69,.4)}
.btn-sm{padding:7px 13px;font-size:13.5px;border-radius:10px}
.user{display:flex;align-items:center;gap:10px;padding:5px 12px 5px 5px;border-radius:99px;background:var(--card);border:1px solid var(--line);font-weight:600;font-size:14px}
.user img{width:28px;height:28px;border-radius:50%}
.hero{position:relative;text-align:center;padding:96px 0 70px;overflow:hidden}
.hero:before{content:"";position:absolute;inset:-200px 0 auto;height:640px;background:radial-gradient(60% 60% at 50% 0%,rgba(45,212,191,.22),transparent 70%),radial-gradient(40% 50% at 85% 10%,rgba(255,212,0,.10),transparent 70%);pointer-events:none}
.pill{display:inline-flex;gap:8px;align-items:center;padding:7px 16px;border-radius:99px;background:var(--card);border:1px solid var(--line);font-size:14px;color:var(--dim);margin-bottom:26px}
.pill b{color:var(--gold)}
h1{font-size:clamp(36px,6vw,64px);line-height:1.08;margin:0 0 18px;font-weight:900;letter-spacing:-1.5px;position:relative}
h1 em{font-style:normal;background:linear-gradient(135deg,var(--teal),#7dd3fc);-webkit-background-clip:text;background-clip:text;color:transparent}
.sub{max-width:660px;margin:0 auto 32px;color:var(--dim);font-size:18px;position:relative}
.cta{display:flex;gap:12px;justify-content:center;flex-wrap:wrap;position:relative}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;max-width:860px;margin:56px auto 0;position:relative}
.stat{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:20px}
.stat b{display:block;font-size:30px;font-weight:900}.stat span{color:var(--dim);font-size:14px}
section{padding:72px 0}
.h2{font-size:clamp(26px,4vw,40px);font-weight:900;letter-spacing:-.8px;margin:0 0 10px;text-align:center}
.lead{color:var(--dim);text-align:center;max-width:620px;margin:0 auto 48px;font-size:17px}
.feature{display:grid;grid-template-columns:1fr 1fr;gap:56px;align-items:center;margin:0 0 84px}
.feature.rev>:first-child{order:2}
.feature h3{font-size:28px;margin:0 0 12px;font-weight:800}
.feature p{color:var(--dim);margin:0 0 18px}
.feature ul{list-style:none;padding:0;margin:0}.feature li{padding:6px 0 6px 28px;position:relative;color:#c9d1e0}
.feature li:before{content:"✓";position:absolute;left:0;color:var(--teal);font-weight:900}
.tag{display:inline-block;font-size:12px;font-weight:800;letter-spacing:1px;color:var(--teal);text-transform:uppercase;margin-bottom:10px}
.mock{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:22px;box-shadow:0 30px 80px rgba(0,0,0,.45)}
.dc{background:#2b2d31;border-radius:8px;border-left:4px solid var(--teal);padding:14px 16px;color:#dbdee1;font-size:14.5px;position:relative;overflow:hidden}
.dc.gold{border-left-color:var(--gold)}
.dc h4{margin:0 0 6px;color:#fff;font-size:16px}.dc small{color:#949ba4}
.dc .cover{position:absolute;right:14px;top:14px;width:72px;height:72px;border-radius:10px;background:linear-gradient(135deg,#ff7a59,#8e2de2);display:grid;place-items:center}
.dc .cover img{width:36px}
.bar{height:6px;background:#3f4147;border-radius:9px;margin:10px 0 4px;overflow:hidden}.bar i{display:block;height:100%;width:34%;background:var(--teal);border-radius:9px}
.cbtns{display:flex;gap:6px;margin-top:12px;flex-wrap:wrap}.cbtns span{width:42px;height:34px;border-radius:8px;background:#4e5058;display:grid;place-items:center}.cbtns span img{width:20px}
.chips{display:flex;flex-wrap:wrap;gap:8px}.chip{padding:8px 14px;border-radius:99px;background:var(--card2);border:1px solid var(--line);font-size:14px;font-weight:600}
.chip.on{background:rgba(45,212,191,.15);border-color:var(--teal);color:var(--teal)}
.row{display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:12px;background:var(--card2);margin-bottom:8px;font-size:14.5px}
.row img{width:30px;height:30px;border-radius:8px}.row small{color:var(--dim);margin-left:auto}
.twocol{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.pcard{background:linear-gradient(160deg,#1a1700,#12141c 55%);border:1px solid rgba(255,212,0,.35);border-radius:24px;padding:44px;text-align:center}
.pcard h2{margin:0 0 10px;font-size:34px;font-weight:900}.pcard p{color:#c8c2a0;max-width:560px;margin:0 auto 24px}
.plans{display:grid;grid-template-columns:1fr 1fr;gap:20px;max-width:860px;margin:0 auto}
.plan{background:var(--card);border:1px solid var(--line);border-radius:22px;padding:32px}
.plan.pro{border-color:rgba(255,212,0,.5);background:linear-gradient(160deg,#1b1800,var(--card) 60%)}
.plan h3{margin:0 0 4px;font-size:22px}.plan .price{font-size:34px;font-weight:900;margin:10px 0 18px}
.plan ul{list-style:none;margin:0 0 24px;padding:0}.plan li{padding:7px 0 7px 26px;position:relative;color:#c9d1e0;font-size:15px}
.plan li:before{content:"✓";position:absolute;left:0;color:var(--teal);font-weight:900}.plan.pro li:before{color:var(--gold)}
.plan li.no{color:#667089}.plan li.no:before{content:"–";color:#667089}
.cmdgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:12px}
.cmd{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;display:flex;gap:12px;align-items:flex-start}
.cmd img{width:34px;height:34px;border-radius:9px;flex:none}.cmd b{display:block}.cmd code{font-size:12.5px;color:var(--teal)}.cmd p{margin:2px 0 0;color:var(--dim);font-size:14px}
.search{width:100%;max-width:520px;display:block;margin:0 auto 20px;padding:14px 18px;border-radius:14px;background:var(--card);border:1px solid var(--line);color:var(--txt);font-size:16px;outline:none}
.search:focus{border-color:var(--teal)}
.cats{display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-bottom:30px}
.cats button{background:var(--card);border:1px solid var(--line);color:var(--dim);padding:8px 16px;border-radius:99px;cursor:pointer;font-weight:700;font-family:inherit}
.cats button.on{background:rgba(45,212,191,.15);color:var(--teal);border-color:var(--teal)}
.legal{max-width:780px;margin:0 auto;padding:60px 24px}.legal h1{font-size:40px;text-align:left}.legal h2{margin-top:32px}.legal p,.legal li{color:#c0c8d8}
footer{border-top:1px solid var(--line);margin-top:30px;padding:48px 0 30px;background:var(--bg2)}
.fgrid{display:grid;grid-template-columns:2fr 1fr 1fr;gap:30px}.fgrid h4{margin:0 0 12px;color:var(--dim);font-size:13px;letter-spacing:1px;text-transform:uppercase}
.fgrid a{display:block;color:#c0c8d8;padding:4px 0}.fgrid a:hover{color:var(--teal)}.copy{color:var(--dim);font-size:14px;margin-top:30px;text-align:center}
.box{max-width:480px;margin:90px auto;background:var(--card);border:1px solid var(--line);border-radius:22px;padding:40px;text-align:center}
.box h1{font-size:30px}.box p{color:var(--dim)}
/* dashboard */
.dash{display:grid;grid-template-columns:268px 1fr;min-height:100vh}
.side{background:#06070b;border-right:1px solid var(--line);padding:22px 16px;position:sticky;top:0;height:100vh;overflow:auto}
.side .logo{padding:6px 10px 22px}.side h6{margin:22px 10px 8px;color:#6b7590;font-size:12px;letter-spacing:1.4px}
.side a{display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:12px;color:#b8c0d2;font-weight:600;font-size:15px}
.side a:hover,.side a.on{background:var(--card);color:#fff}.side a.on{box-shadow:inset 3px 0 0 var(--teal)}
.side a .crown{margin-left:auto;color:var(--gold)}.side svg{width:20px;height:20px;flex:none}
.dmain{padding:0 36px 60px;min-width:0}
.dtop{display:flex;align-items:center;gap:16px;height:72px;border-bottom:1px solid var(--line);margin:0 -36px 28px;padding:0 36px}
.dtop h2{margin:0;font-size:20px;flex:1}
.gh{display:inline-flex;align-items:center;gap:12px;padding:10px 20px 10px 10px;border:1px solid var(--line);border-radius:14px;background:var(--card);font-weight:700;margin-bottom:26px}
.gh img,.gh .ph{width:44px;height:44px;border-radius:12px;background:var(--card2);display:grid;place-items:center;font-weight:900}
.dh{font-size:26px;font-weight:900;margin:8px 0 18px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:18px;margin-bottom:34px}
.sc{background:#0c0e14;border:1px solid #2b3347;border-radius:18px;padding:26px;display:flex;justify-content:space-between;align-items:flex-end;min-height:190px}
.sc h3{margin:0 0 30px;font-size:24px;font-weight:700}.sc div b{display:block;font-size:20px;font-weight:600}.sc div span{color:var(--dim)}
.gauge{width:150px;height:84px;flex:none}
.cfg{background:#0c0e14;border:1px solid #2b3347;border-radius:18px;padding:28px;margin-bottom:20px;position:relative}
.cfg h3{margin:0 0 4px;font-size:22px;font-weight:700}.cfg>p{margin:0 0 18px;color:var(--dim)}
.fl{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
input[type=text],input[type=number],select,textarea{background:#14171f;border:1px solid #2b3347;color:var(--txt);padding:13px 16px;border-radius:12px;font-size:15px;font-family:inherit;outline:none;min-width:200px}
input:focus,select:focus,textarea:focus{border-color:var(--teal)}textarea{width:100%;min-height:130px;resize:vertical}
input[type=range]{accent-color:var(--teal);width:260px}
.switch{position:relative;width:52px;height:30px;display:inline-block}.switch input{opacity:0;width:0;height:0}
.switch i{position:absolute;inset:0;background:#2b3347;border-radius:99px;transition:.2s;cursor:pointer}
.switch i:before{content:"";position:absolute;width:22px;height:22px;left:4px;top:4px;background:#fff;border-radius:50%;transition:.2s}
.switch input:checked+i{background:var(--teal)}.switch input:checked+i:before{transform:translateX(22px)}
.locked{opacity:.5;pointer-events:none}
.np{display:flex;gap:18px;align-items:center;background:#0c0e14;border:1px solid #2b3347;border-radius:18px;padding:20px;margin-bottom:18px}
.np img.cv{width:96px;height:96px;border-radius:14px;object-fit:cover;background:var(--card2)}
.np h3{margin:0 0 4px;font-size:20px}.np p{margin:0;color:var(--dim)}
.ctrls{display:flex;gap:8px;margin-top:14px;flex-wrap:wrap}
.q{background:#0c0e14;border:1px solid #2b3347;border-radius:18px;padding:12px}
.q .row{background:transparent;margin:0}.q .row+.row{border-top:1px solid #1d2332;border-radius:0}
.badge{display:inline-block;padding:3px 10px;border-radius:99px;font-size:12px;font-weight:800}
.b-ok{background:rgba(46,204,113,.14);color:#4ee08a}.b-no{background:rgba(141,151,171,.14);color:var(--dim)}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:12px 10px;border-bottom:1px solid var(--line);font-size:14.5px}th{color:var(--dim);font-size:12.5px;letter-spacing:.8px;text-transform:uppercase}
.sg{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:16px}
.sv{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:22px;text-align:center}
.sv img,.sv .ph{width:72px;height:72px;border-radius:20px;margin:0 auto 12px;background:var(--card2);display:grid;place-items:center;font-size:26px;font-weight:900}
.sv b{display:block;margin-bottom:12px}
#toast{position:fixed;right:20px;bottom:20px;display:flex;flex-direction:column;gap:10px;z-index:99}
#toast div{padding:13px 18px;border-radius:12px;background:#1b2130;border:1px solid var(--line);font-weight:600;box-shadow:0 10px 30px rgba(0,0,0,.4)}
#toast .ok{border-color:var(--green)}#toast .er{border-color:var(--red)}
@media(max-width:860px){.feature,.plans,.fgrid,.twocol{grid-template-columns:1fr}.feature.rev>:first-child{order:0}.stats{grid-template-columns:1fr 1fr}
.links{display:none}.dash{grid-template-columns:1fr}.side{position:static;height:auto}.dmain{padding:0 18px 40px}.dtop{margin:0 -18px 20px;padding:0 18px}}
"""

JS_SITE = """
document.querySelectorAll('[data-count]').forEach(function(el){var t=+el.dataset.count,s=el.dataset.suffix||'',n=0,st=Math.max(1,Math.ceil(t/40));
var i=setInterval(function(){n=Math.min(t,n+st);el.textContent=n.toLocaleString()+s;if(n>=t)clearInterval(i)},25)});
var q=document.getElementById('cmdq'),cats=document.querySelectorAll('.cats button'),cur='all';
function filt(){var v=(q?q.value:'').toLowerCase();document.querySelectorAll('.cmd').forEach(function(c){
var ok=(cur==='all'||c.dataset.cat===cur)&&(c.dataset.s.indexOf(v)>-1);c.style.display=ok?'':'none'})}
if(q){q.addEventListener('input',filt)}
cats.forEach(function(b){b.addEventListener('click',function(){cats.forEach(function(x){x.classList.remove('on')});b.classList.add('on');cur=b.dataset.cat;filt()})});
"""

SVG = {
    "home": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/></svg>',
    "cog": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2-1.2L14 3h-4l-.6 2.6a7 7 0 0 0-2 1.2l-2.3-.9-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.3-.9c.6.5 1.3.9 2 1.2L10 21h4l.6-2.6c.7-.3 1.4-.7 2-1.2l2.3.9 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z"/></svg>',
    "music": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
    "chart": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/></svg>',
    "crown": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 18l-1-11 5 4 5-8 5 8 5-4-1 11z"/></svg>',
    "brush": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 3l3 3-9 9-4 1 1-4z"/><path d="M5 17c-2 0-3 1-3 4 3 0 4-1 4-3"/></svg>',
    "shield": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/></svg>',
}

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%%TITLE%%</title><meta name="description" content="%%DESC%%"><meta name="theme-color" content="#2dd4bf">
<meta property="og:title" content="%%TITLE%%"><meta property="og:description" content="%%DESC%%"><meta property="og:image" content="/icons/cat_music.png">
<link rel="icon" href="/icons/cat_music.png"><style>%%CSS%%</style>%%HEAD%%</head><body>%%BODY%%<div id="toast"></div></body></html>"""

EXTRA_CSS = """
.searchbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.searchbar input[type=text]{flex:1;min-width:220px}
.mixes{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}
.mixes .chip{cursor:pointer;font-family:inherit;color:var(--txt)}
.mixes .chip:hover{border-color:var(--teal);color:var(--teal)}
.mixes h6{width:100%;margin:6px 0 0;color:#6b7590;font-size:12px;letter-spacing:1.4px}
.bar.big{height:10px;cursor:pointer;margin:14px 0 6px}
.tm{display:flex;justify-content:space-between;gap:10px;color:var(--dim);font-size:13px}
.ctrls .btn.on{border-color:var(--teal);color:var(--teal)}
.sl{display:flex;align-items:center;gap:14px;flex-wrap:wrap;margin-bottom:14px}.sl h3{margin:0;min-width:86px;font-size:18px}.sl b{min-width:54px}
.q .row small{margin-left:auto}.q .row .acts{display:flex;gap:6px;margin-left:10px}
.btn.mini{padding:4px 10px;font-size:12.5px;border-radius:8px}
.pl{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:12px 14px;border-radius:12px;background:var(--card2);margin-bottom:8px}
.pl b{flex:1;min-width:120px}.pl small{color:var(--dim)}
.sv.off{opacity:.85}
.perk li{padding:4px 0}
.acct{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
"""

SVG["lib"] = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M16 6l4-1 2 14-4 1z"/></svg>'

SVG["user"] = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-7 8-7s8 3 8 7"/></svg>'

JS_DASH = """
var CSRF=document.querySelector('meta[name=csrf]').content;
function toast(m,ok){var d=document.createElement('div');d.className=ok?'ok':'er';d.textContent=m;document.getElementById('toast').appendChild(d);setTimeout(function(){d.remove()},3800)}
async function api(url,body){try{var r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':CSRF},body:JSON.stringify(body)});
var j=await r.json();toast(j.message||(j.ok?'Done!':'Error'),j.ok);if(j.locked){setTimeout(function(){location.href='/dashboard'},1200)}return j}catch(e){toast('Network error',false);return {ok:false}}}
function val(id){var e=document.getElementById(id);if(!e)return undefined;return e.type==='checkbox'?e.checked:e.value}
function save(gid,keys,btn){var b={};keys.forEach(function(k){b[k]=val('f_'+k)});if(btn)btn.disabled=true;
api('/api/guild/'+gid+'/config',b).then(function(){if(btn)btn.disabled=false})}
function esc(s){var d=document.createElement('div');d.textContent=s==null?'':s;return d.innerHTML}
function fmt(s){s=Math.floor(s||0);var m=Math.floor(s/60),x=s%60;return m+':'+(x<10?'0':'')+x}
var PL={pos:0,dur:0,play:false,t:Date.now(),sig:'',qsig:''};
function tick(){var b=document.getElementById('pbar'),t=document.getElementById('ptime');if(!b||!PL.dur)return;
var p=PL.pos+(PL.play?(Date.now()-PL.t)/1000:0);p=Math.min(p,PL.dur);b.style.width=(p/PL.dur*100)+'%';if(t)t.textContent=fmt(p)+' / '+fmt(PL.dur)}
setInterval(tick,500);
async function ctl(gid,a,v){var j=await api('/api/guild/'+gid+'/player',{action:a,value:v===undefined?null:v});setTimeout(function(){poll(gid)},400);return j}
function vcval(){var e=document.getElementById('q_vc');return e?e.value:''}
async function playq(gid,q,next){var j=await api('/api/guild/'+gid+'/play',{query:q,vc:vcval(),next:!!next});
if(j.ok){var i=document.getElementById('q_in');if(i)i.value='';setTimeout(function(){poll(gid)},1200)}}
function playBox(gid,next){var q=(val('q_in')||'').trim();if(!q){toast('Type a song name or link',false);return}playq(gid,q,next)}
async function lib(gid,kind,name,shuffle){var j=await api('/api/guild/'+gid+'/library',{kind:kind,name:name||'',shuffle:!!shuffle,vc:vcval()});
if(j.ok)setTimeout(function(){poll(gid)},1200)}
function seekClick(ev,gid){if(!PL.dur)return;var r=ev.currentTarget.getBoundingClientRect();var f=(ev.clientX-r.left)/r.width;ctl(gid,'seek',Math.floor(Math.max(0,Math.min(1,f))*PL.dur))}
function setOn(id,on,label){var b=document.getElementById(id);if(!b)return;b.classList.toggle('on',!!on);b.textContent=label}
async function poll(gid){try{var r=await fetch('/api/guild/'+gid+'/state');if(r.status===403){location.href='/dashboard';return}
var s=await r.json();if(!s.ok)return;var st=s.state,c=st.current,el=document.getElementById('np');if(!el)return;
var sig=JSON.stringify([st.connected,c&&c.title,c&&c.thumb,st.paused,st.vc]);
if(sig!==PL.sig){PL.sig=sig;var h;
if(!st.connected){h='<div><h3>The bot is not in a voice channel</h3><p>Pick a voice channel above and play a song.</p></div>'}
else if(!c){h='<div><h3>Nothing is playing</h3><p>VC: '+esc(st.vc)+'</p></div>'}
else{h=(c.thumb?'<img class="cv" src="'+esc(c.thumb)+'">':'')+'<div style="flex:1;min-width:0"><h3>'+(c.url?'<a href="'+esc(c.url)+'" target="_blank" rel="noopener">'+esc(c.title)+'</a>':esc(c.title))+'</h3><p>'+esc(c.uploader)+(c.requester?' • '+esc(c.requester):'')+'</p>'
+'<div class="bar big" onclick="seekClick(event,'+gid+')"><i id="pbar"></i></div><div class="tm"><span id="ptime"></span><span>'+(st.paused?'⏸ Paused':'▶ Playing')+' • '+esc(st.vc)+'</span></div></div>'}
el.innerHTML=h}
PL.pos=c?c.position:0;PL.dur=(c&&c.duration)?c.duration:0;PL.play=!!st.playing;PL.t=Date.now();tick();
setOn('b_loop',st.loop!=='off','🔁 Loop: '+st.loop);setOn('b_auto',st.autoplay,'♾ Autoplay: '+(st.autoplay?'ON':'OFF'));
var v=document.getElementById('vol');if(v&&document.activeElement!==v){v.value=st.volume;document.getElementById('vlab').textContent=st.volume+'%'}
var sp=document.getElementById('spd');if(sp&&document.activeElement!==sp){sp.value=st.speed;document.getElementById('slab').textContent=st.speed+'x'}
var f=document.getElementById('f_filter');if(f&&document.activeElement!==f)f.value=st.filter;
var q=document.getElementById('queue');if(q){var qs=JSON.stringify(st.queue);if(qs!==PL.qsig){PL.qsig=qs;
q.innerHTML=st.queue.length?st.queue.map(function(t,i){return '<div class="row"><b>'+(i+1)+'</b> '+esc(t.title)+'<small>'+(t.duration?fmt(t.duration):'LIVE')+'</small><span class="acts"><button class="btn btn-ghost mini" title="Jump here" onclick="ctl('+gid+',\\'skipto\\','+(i+1)+')">▶</button><button class="btn btn-red mini" title="Remove" onclick="ctl('+gid+',\\'remove\\','+(i+1)+')">✖</button></span></div>'}).join('')+(st.queue_len>st.queue.length?'<div class="row">… +'+(st.queue_len-st.queue.length)+' more</div>':''):'<div class="row">The queue is empty.</div>'}}
}catch(e){}}
"""

CSS = CSS_BASE + EXTRA_CSS
