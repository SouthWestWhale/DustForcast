'use strict';
const $ = id => document.getElementById(id);
const icons = {
  cloud:'M7 18a5 5 0 0 1-1-10 7 7 0 0 1 13 2 4 4 0 0 1 0 8H7 M9 13l2 2 4-5',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
  prev:'M15 5l-7 7 7 7', next:'M9 5l7 7-7 7',play:'M7 4l12 8-12 8Z',pause:'M8 5v14m8-14v14',
  expand:'M4 10V4h6m4 0h6v6m0 4v6h-6M4 14v6h6',fit:'M12 2v4m0 12v4M2 12h4m12 0h4M5 12a7 7 0 1 0 14 0 7 7 0 1 0-14 0M11 12h2'
};
function icon(k) {
  return '<svg class="icon" aria-hidden="true" viewBox="0 0 24 24" fill="'+(k==='play'?'currentColor':'none')+'" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="'+icons[k]+'"/></svg>';
}
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML=icon(el.dataset.icon));
const D=window.observations;
if (D) start();
function start(){
 $('missing').hidden=true;
 // Preserve the original CSV on disk. Only this frozen build predates the UTC map-date fix.
 if(D.built==='2026-12-15T11:32:40+00:00'){
   document.querySelectorAll('a[download][href="hourly.csv"]').forEach(a=>{
     a.href='reports/2026-12-15/hourly_utc.csv';
   });
 }
 const text=(id,x)=>$(id).textContent=x;
 const ict=t=>t?new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Bangkok',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(t))+' ICT':'Unavailable';
 function add(parent,tag,value,cls){
   const el=document.createElement(tag);el.textContent=value;if(cls)el.className=cls;
   parent.append(el);return el;
 }
 function link(parent,name,path){
   const a=add(parent,'a',name);a.href=path;a.target='_blank';a.rel='noopener';return a;
 }
 const errors=Object.entries(D.errors);
 const stale=Date.now()-Date.parse(D.checked)>75*60000;
 if (errors.length || stale){
   $('alert').hidden=false;
   text('alert',(stale?'Collection overdue. ':'')+(errors.length?'Check '+errors.map(e=>e[0]).join(', ')+'. ':'')+'Showing last saved observations. ');
   const a=add($('alert'),'a','See details');a.href='#guide';
 }
 text('updated','Checked '+ict(D.checked));
 text('driveText',D.pending?D.pending+' pending':D.verified?'Drive synced':'Drive status');
 $('drive').classList.toggle('warn',!!D.pending);
 const storage=D.count+' observation files · '+D.pending+' pending. Last verified upload '+ict(D.verified)+'.';
 text('storage',storage);
 for(const [name,error] of errors) add($('storage'),'p',name+' — '+error);
 const dialog=$('detail'),content=$('content');
 function open(title){text('dialogTitle',title);content.replaceChildren();dialog.showModal()}
 $('close').onclick=()=>dialog.close();
 $('drive').onclick=()=>{
   open('Google Drive backup');
   add(content,'p',storage);
   add(content,'p','Large batches are stored in monthly ZIP files. Regular checks copy new observations individually. Verification reflects the last upload check.');
   if(D.folder) link(content,'Open observation backup ↗','https://drive.google.com/drive/folders/'+D.folder);
 };
 const names=['Phra Nakhon Park','Queen Sirikit Park','Lat Krabang Hospital','Nong Chok Park','Suan Luang Rama IX','Bodindecha School'];
 D.sites.forEach((s,i)=>$('site').add(new Option(names[i]+' · '+s,i)));
 function graph(){
   const col=Number($('site').value)+1, rows=D.hours.slice(-24);
   const val=rows.map(r=>r[col]),last=val.at(-1),prev=val.at(-2);
   text('pm',last==null?'—':last.toFixed(1));
   text('change',last==null||prev==null?'':(last>prev?'+':'')+(last-prev).toFixed(1)+' vs prior hour');
   text('pmTime',rows.length?ict(rows.at(-1)[0]+'+07:00'):'Unavailable');
   const svg=$('trend');
   const max=Math.max(5,...val)*1.1;
   let plot='<defs><linearGradient id="shade" x2="0" y2="1"><stop stop-color="#ec8b36" stop-opacity=".28"/><stop offset="1" stop-color="#ec8b36" stop-opacity="0"/></linearGradient></defs>';
   for(const y of [12,45,80])plot+='<path d="M0 '+y+'H330" stroke="#dbe4de" stroke-dasharray="4 4"/>';
   let points=[];
   val.forEach((v,i)=>{
     if(v==null)return;
     const x=4+i*322/Math.max(1,val.length-1), y=81-76*v/max;
     points.push([x,y]);
     if(val[i+1]==null){
       const path='M'+points.join(' L');
       plot+='<path fill="url(#shade)" d="'+path+'V86H'+points[0][0]+'Z"/><path d="'+path+'" stroke="#df7927" fill="none" stroke-width="2.4" stroke-linejoin="round"/><circle cx="'+x+'" cy="'+y+'" r="3.8" fill="#dc701c"/>';
       points=[];
     }
   });
   svg.innerHTML=plot;
   $('ticks').replaceChildren();
   if(rows.length)for(const i of [0,6,12,18,23])if(rows[i])add($('ticks'),'span',rows[i][0].slice(11,16));
   svg.onpointermove=e=>{
     if(!rows.length)return;
     const rect=svg.getBoundingClientRect(),f=Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width)),i=Math.round(f*(rows.length-1));
     text('hover',rows[i][0].slice(11)+' · '+(val[i]??'missing'));
     $('hover').style.left=Math.max(0,Math.min(rect.width-105,rect.width*f-40))+'px';$('hover').hidden=false;
   };
   svg.onpointerleave=()=>$('hover').hidden=true;
 }
 $('site').onchange=graph;graph();
 const [speed,bearing]=D.wind||[];
 const dir=x=>['N','NE','E','SE','S','SW','W','NW'][Math.round(x/45)%8];
 text('speed',speed==null?'—':speed.toFixed(2));
 text('direction',bearing==null?'Unavailable':'From '+dir(bearing)+' '+bearing+'° toward '+dir(bearing+180));
 $('needle').setAttribute('transform','rotate('+(bearing+180)+')');
 $('needle').style.display=bearing==null?'none':'';
 text('weatherTime','Open-Meteo · '+(D.windTime?ict(D.windTime+'+07:00'):'Unavailable'));
 function table(){
   $('results').replaceChildren();
   const q=$('search').value.toLowerCase();
   for(const s of D.stations){
     if(!(s.id+' '+s.name+' '+s.area).toLowerCase().includes(q))continue;
     const tr=add($('results'),'tr','');
     for(const v of [s.id+' · '+s.name,s.area,s.value??'—',s.t.replace('T',' ')])add(tr,'td',v);
   }
   if(!$('results').children.length)add(add($('results'),'tr',''),'td','No matching stations').colSpan=4;
 }
 $('search').oninput=table;table();
 for(const p of D.passList.slice(0,4)){
   const card=add($('passes'),'button','','card pass');
   const img=add(card,'img','');img.alt=p.name+' enhanced preview';img.src=p.assets['preview.jpg'];
   const body=add(card,'div',ict(p.time));
   add(body,'small',p.name+' · '+p.size.join(' × '));
   card.onclick=()=>{
     open(p.name+' · '+ict(p.time));
     add(content,'p',p.primary+' · '+p.size.join(' × ')+' px · '+(100*p.dark).toFixed(1)+'% dark pixels · '+p.telemetry+' telemetry records.');
     if(p.conflict)add(content,'p','Time discrepancy. Portal reception label '+p.portalTime+' differs by over one hour from the dataset clock. Confirm timing before pairing this pass.');
     const view=add(content,'img','');view.src=img.src;view.alt=img.alt;
     add(content,'p','Contrast-enhanced preview. Open the original corrected composites below for inspection. No geographic alignment is assumed.');
     for(const [name,path] of Object.entries(p.assets))link(content,name,path);
     link(content,'Metadata and checksums',p.record);
   };
 }
 if(!D.passList.length)text('passes','No receiver passes stored yet.');
 const canvas=$('surface'),ctx=canvas.getContext('2d');
 let layer='aod',daily=Object.keys(D.days),day=daily.length-1,frame=D.frames.length-1;
 let images=[],seq=0,timer=null,pan=[0,0],zoom=1,drag;
 const regions={bkk:[100.77,13.73,6.6,3.6],th:[101,13,12,17],north:[99,18.45,7,4]};
 const cities=[['KMITL',100.77,13.73],['Chiang Mai',98.99,18.79],['Phuket',98.4,7.88],['Khon Kaen',102.83,16.44],['Hua Hin',99.96,12.57],['Nakhon Ratchasima',102.1,14.98],['Rayong',101.28,12.68],['Phitsanulok',100.26,16.82],['Kanchanaburi',99.53,14.02],['Ayutthaya',100.57,14.35],['Ubon Ratchathani',104.86,15.23],['Surat Thani',99.33,9.14],['Bangkok',100.5,13.75],['Pattaya',100.88,12.93]];
 function draw(){
   const w=canvas.clientWidth,h=canvas.clientHeight;if(!w||!h)return;
   const dpr=window.devicePixelRatio||1;
   canvas.width=w*dpr;canvas.height=h*dpr;ctx.scale(dpr,dpr);
   const ir=layer==='b13', [lon,lat,xspan,yspan]=regions[$('region').value];
   const scale=Math.min(w/xspan,h/yspan)*zoom;
   const project=y=>ir?Math.asinh(Math.tan(y*Math.PI/180))*180/Math.PI:y;
   const px=x=>w/2+pan[0]+(x-lon)*scale,py=y=>h/2+pan[1]+(project(lat)-project(y))*scale;
   const x0=px(ir?90:93),y0=py(ir?21.94304553:22),side=(ir?22.5:18)*scale;
   ctx.save();ctx.beginPath();ctx.rect(x0,y0,side,side);ctx.clip();
   for(const [kind,im] of images){
     if(!im)continue;
     ctx.globalAlpha=kind==='aod'?.91:1;
     ctx.filter=kind==='color'&&layer==='aod'?'grayscale(0.8) brightness(0.65)':'none';
     ctx.drawImage(im,x0,y0,side,side);
     if(kind==='color'&&layer==='aod'){
       ctx.filter='none';ctx.fillStyle='#12364173';ctx.fillRect(0,0,w,h);
     }
   }
   ctx.filter='none';ctx.globalAlpha=1;
   ctx.beginPath();
   for(const ring of borders)ring.forEach(([x,y],i)=>i?ctx.lineTo(px(x),py(y)):ctx.moveTo(px(x),py(y)));
   ctx.lineWidth=1;ctx.strokeStyle='#ffffffc0';ctx.stroke();
   const used=[];
   ctx.font='600 12px Segoe UI, Arial';ctx.textBaseline='middle';
   for(const [name,x,y] of cities){
     const a=px(x),b=py(y),focus=name==='KMITL',len=ctx.measureText(name).width+23;
     if(a<4||a>w-5||b<4||b>h-4||used.some(([l,r,v])=>Math.abs(v-b)<24&&a<r&&a+len>l))continue;
     used.push([a-12,a+len,b]);
     ctx.beginPath();ctx.arc(a,b,focus?7:3,0,Math.PI*2);
     ctx.fillStyle=focus?'#46f8b4':'#fff';ctx.fill();ctx.strokeStyle='#16312c';ctx.lineWidth=focus?3:1;ctx.stroke();
     if(focus){ctx.beginPath();ctx.arc(a,b,14,0,Math.PI*2);ctx.lineWidth=2;ctx.strokeStyle='white';ctx.stroke()}
     ctx.lineWidth=3;ctx.lineJoin='round';ctx.strokeStyle='#152a2ac9';ctx.strokeText(name,a+(focus?20:8),b);
     ctx.fillStyle='white';ctx.fillText(name,a+(focus?20:8),b);
   }
   ctx.restore();
 }
 function center(){pan=[0,0];zoom=1;draw()}
 $('region').onchange=center;$('fit').onclick=center;
 function magnify(f){const z=Math.max(.7,Math.min(8,zoom*f));pan=pan.map(v=>v*z/zoom);zoom=z;draw()}
 $('plus').onclick=()=>magnify(1.4);$('minus').onclick=()=>magnify(1/1.4);
 canvas.onpointerdown=e=>{canvas.setPointerCapture(e.pointerId);drag=[e.clientX-pan[0],e.clientY-pan[1]]};
 canvas.onpointermove=e=>{if(drag){pan=[e.clientX-drag[0],e.clientY-drag[1]];draw()}};
 canvas.onlostpointercapture=()=>drag=null;
 new ResizeObserver(draw).observe(canvas);
 async function show(){
   const token=++seq,ir=layer==='b13',when=daily[day],rec=ir?D.frames[frame]:D.days[when];
   const path=ir?rec?.assets.png:rec?.[layer];
   document.querySelectorAll('[data-layer]').forEach(b=>{b.classList.toggle('active',b.dataset.layer===layer);b.setAttribute('aria-pressed',b.dataset.layer===layer)});
   $('seek').max=Math.max(0,(ir?D.frames.length:daily.length)-1);$('seek').value=ir?frame:day;
   $('date').hidden=ir;$('frameTime').hidden=!ir;
   $('date').min=daily[0]||'';$('date').max=daily.at(-1)||'';$('date').value=when||'';
   text('frameTime',ir?ict(rec?.time):'');
   text('caption',ir?'Himawari · Band 13':layer==='aod'?'MODIS · MAIAC AOD':'NOAA-20 · VIIRS');
   text('attribution',ir?'JMA · Band 13 mosaic · ICT':layer==='aod'?'NASA GIBS · MAIAC over VIIRS · UTC day':'NASA GIBS · VIIRS · UTC day');
   text('count',ir?D.frames.length+' frames':daily.filter(k=>D.days[k][layer]).length+' / '+daily.length+' days');
   $('legend').hidden=layer!=='aod'||!path;
   $('original').hidden=!path;if(path)$('original').href=path;
   const sources=ir?[['b13',path]]:[['color',rec?.color],['aod',layer==='aod'?path:null]];
   const loaded=await Promise.all(sources.filter(s=>s[1]).map(async ([k,url])=>{
     const im=new Image();im.src=url;
     try{await im.decode();return [k,im]}catch{return [k,null]}
   }));
   if(token!==seq)return;
   images=loaded;draw();
   $('unavailable').hidden=!!path&&loaded.every(s=>s[1]);
   text('unavailable',path?'Image unavailable on disk':layer==='aod'?'No aerosol pixels for this date':'No image for this time');
 }
 function stop(){clearInterval(timer);timer=null;$('play').innerHTML=icon('play');$('play').setAttribute('aria-label','Play timeline')}
 function select(index){
   if(layer==='b13')frame=index;else day=index;show();
 }
 function step(by){
   const ir=layer==='b13', n=ir?D.frames.length:daily.length;
   if(n)select(((ir?frame:day)+by+n)%n);
 }
 $('seek').oninput=e=>{stop();select(+e.target.value)};
 $('date').onchange=e=>{stop();const n=daily.indexOf(e.target.value);if(n>=0)select(n);else show()};
 $('prev').onclick=()=>{stop();step(-1)};$('next').onclick=()=>{stop();step(1)};
 $('play').onclick=()=>{
   if(timer){stop();return}
   $('play').innerHTML=icon('pause');$('play').setAttribute('aria-label','Pause timeline');step(1);timer=setInterval(()=>step(1),950);
 };
 document.querySelectorAll('[data-layer]').forEach(b=>b.onclick=()=>{stop();layer=b.dataset.layer;show()});
 function navigate(){
   stop();
   const page=['#stations','#guide'].includes(location.hash)?location.hash.slice(1):'monitor';
   for(const id of ['monitor','stations','guide'])$(id).hidden=id!==page;
   document.querySelectorAll('nav a').forEach(a=>a.classList.toggle('active',a.hash==='#'+page));
   window.scrollTo(0,0);draw();
 }
 window.onhashchange=navigate;navigate();show();
 setInterval(()=>{
   if(document.hidden||dialog.open||timer)return;
   const script=document.createElement('script');script.src='local/status.js?t='+Date.now();
   script.onload=()=>{script.remove();if(window.observations.built!==D.built)location.reload()};
   document.head.append(script);
 },90000);
}
