const {PDFDocument,StandardFonts,rgb,degrees}=PDFLib;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const libs={},lib=(k,u)=>libs[k]||(libs[k]=new Promise((ok,no)=>{const e=document.createElement('script');e.src=u;e.onload=ok;e.onerror=()=>{delete libs[k];no(Error('Could not load a helper library. Check your internet connection.'))};document.head.append(e)}));
const needZip=()=>lib('zip','https://cdnjs.cloudflare.com/ajax/libs/jszip/3.10.1/jszip.min.js');
const openPdf=async f=>{await lib('pdfjs','https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js');pdfjsLib.GlobalWorkerOptions.workerSrc='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';try{return await pdfjsLib.getDocument({data:await f.arrayBuffer()}).promise}catch(e){throw Error(e.name==='PasswordException'?'This PDF is password-protected. Unlock it first, then try again.':'This file does not look like a valid PDF.')}};
const fit=(pg,s)=>{const b=pg.getViewport({scale:1});return Math.min(s,Math.sqrt(16e6/(b.width*b.height)))};
const safe=fn=>{try{return fn()}catch{throw Error('That text has characters the PDF fonts cannot draw. Use English letters, numbers and common symbols.')}};
const $=s=>document.querySelector(s);
const pet=(state,ms)=>{try{if(typeof CustomEvent==='function')dispatchEvent(new CustomEvent('kiln:pet',{detail:{state,ms}}))}catch{}};
const ab=f=>f.arrayBuffer(),load=async f=>{const b=await ab(f);try{return await PDFDocument.load(b)}catch(e){const enc=e instanceof PDFLib.EncryptedPDFError||/\/Encrypt\b/.test(new TextDecoder('latin1').decode(b));throw Error(enc?'This PDF is password-protected. Unlock it first, then try again.':'This file does not look like a valid PDF.')}};
const pdfOut=async(d,name)=>({name,blob:new Blob([await d.save()],{type:'application/pdf'})});
const stem=f=>f.name.replace(/\.[^.]+$/,'');
const pick=(s,n)=>{if(!s.trim())return[...Array(n).keys()];const o=[];s.split(',').forEach(p=>{const[a,b]=p.split('-').map(x=>+x.trim());if(a)for(let i=a;i<=(b||a);i++)if(i>0&&i<=n)o.push(i-1)});if(!o.length)throw Error(`No pages match "${s.trim()}". This PDF has ${n} page${n===1?'':'s'}. Use numbers like 1-3,5.`);return o};
const zip=async l=>{await needZip();const z=new JSZip();l.forEach(x=>z.file(x.name,x.blob));return{name:'kiln-files.zip',blob:await z.generateAsync({type:'blob'})}};
const jpeg=(c,q=.92)=>new Promise(r=>c.toBlob(r,'image/jpeg',q));
const PDF='.pdf,application/pdf',IMG='image/*';
const srv=(id,ext='pdf')=>async(fs,o)=>{if(!window.KILN_API)throw Error('The Python engine is not connected yet. Set KILN_API in config.js (see the README).');const fd=new FormData();if(fs[0])fd.append('file',fs[0]);if(fs[1])fd.append('file2',fs[1]);for(const k in o)fd.append(k,o[k]);const c=new AbortController(),k=setTimeout(()=>c.abort(),170000);let r;try{r=await fetch(`${KILN_API.replace(/\/+$/,'')}/convert/${id}?level=${encodeURIComponent(o.level||'ebook')}&lang=${encodeURIComponent(o.lang||'eng')}`,{method:'POST',body:fd,signal:c.signal})}catch{throw Error('Could not reach the Kiln engine. If it was idle it may be waking up. Wait 30 seconds and try again.')}finally{clearTimeout(k)}if(!r.ok){let m='The engine could not process this file.';try{m=(await r.json()).detail||m}catch{}throw Error(m)}return[{name:(fs[0]?stem(fs[0]):'page')+(id==='compare'?'-compared':id==='summary'?'-summary':'')+'.'+ext,blob:await r.blob()}]};
const COL={black:[0,0,0],blue:[.1,.15,.55],red:[.8,.1,.1]};
const posOpts=[{k:'page',l:'Page',t:'text',df:'last',h:'A page number, or "last".'},{k:'x',l:'Horizontal position (%)',t:'number',df:75},{k:'y',l:'Distance from top (%)',t:'number',df:90},{k:'size',l:'Size',t:'number',df:28},{k:'color',l:'Colour',t:'select',v:['black','blue','red'],lb:['Black','Blue','Red']}];
const stamp=(font,out)=>async(fs,o)=>{if(!o.text.trim())throw Error('Type some text first.');const d=await load(fs[0]),f=await d.embedFont(StandardFonts[font]),n=d.getPageCount(),i=(o.page==='last'?n:Math.min(Math.max(+o.page||1,1),n))-1,p=d.getPage(i),{width:W,height:H}=p.getSize(),sz=Math.min(300,Math.max(6,+o.size||16)),w=safe(()=>f.widthOfTextAtSize(o.text,sz));p.drawText(o.text,{x:Math.min(Math.max(W*(+o.x||0)/100-w/2,0),Math.max(W-w,0)),y:H*(1-(+o.y||0)/100),size:sz,font:f,color:rgb(...COL[o.color])});return[await pdfOut(d,stem(fs[0])+out)]};
const pages=(l='Pages',h='Blank means all pages. Example: 1-3,5')=>({k:'pages',l,h,t:'text'});

const T=[
{id:'merge',g:'organize',n:'Merge PDF',d:'Combine PDFs in the order you choose.',i:'files',ok:1,acc:PDF,multi:1,run:async fs=>{const o=await PDFDocument.create();for(const f of fs){const d=await load(f);(await o.copyPages(d,d.getPageIndices())).forEach(p=>o.addPage(p))}return[await pdfOut(o,'merged.pdf')]}},
{id:'split',g:'organize',n:'Split PDF',d:'Extract pages, or split every page into its own file.',i:'scissors',ok:1,acc:PDF,opts:[pages('Pages to extract','Blank splits every page into a separate file (ZIP).')],run:async(fs,o)=>{const d=await load(fs[0]),n=d.getPageCount(),s=stem(fs[0]);const mk=async(ix,nm)=>{const x=await PDFDocument.create();(await x.copyPages(d,ix)).forEach(p=>x.addPage(p));return pdfOut(x,nm)};if(o.pages.trim())return[await mk(pick(o.pages,n),s+'-extract.pdf')];const out=[];for(let i=0;i<n;i++)out.push(await mk([i],`${s}-p${i+1}.pdf`));return[await zip(out)]}},
{id:'delete',g:'organize',n:'Remove pages',d:'Delete the pages you do not need.',i:'trash',ok:1,acc:PDF,opts:[pages('Pages to remove','Example: 2,4-6')],run:async(fs,o)=>{if(!o.pages.trim())throw Error('Enter the pages to remove, for example 2,4-6.');const d=await load(fs[0]);[...new Set(pick(o.pages,d.getPageCount()))].sort((a,b)=>b-a).forEach(i=>d.removePage(i));return[await pdfOut(d,stem(fs[0])+'-trimmed.pdf')]}},
{id:'organize',g:'organize',n:'Organize PDF',d:'Reorder or duplicate pages.',i:'arrows-down-up',ok:1,acc:PDF,opts:[{k:'pages',l:'New page order',h:'Example: 3,1,2 puts page 3 first. Blank keeps the order.',t:'text'}],run:async(fs,o)=>{const d=await load(fs[0]),x=await PDFDocument.create();(await x.copyPages(d,pick(o.pages,d.getPageCount()))).forEach(p=>x.addPage(p));return[await pdfOut(x,stem(fs[0])+'-organized.pdf')]}},
{id:'rotate',g:'organize',n:'Rotate PDF',d:'Turn all pages, or just the ones you pick.',i:'arrow-clockwise',ok:1,acc:PDF,opts:[{k:'angle',l:'Rotate by',t:'select',v:['90','180','270']},pages('Pages')],run:async(fs,o)=>{const d=await load(fs[0]);pick(o.pages,d.getPageCount()).forEach(i=>{const p=d.getPage(i);p.setRotation(degrees((p.getRotation().angle+ +o.angle)%360))});return[await pdfOut(d,stem(fs[0])+'-rotated.pdf')]}},
{id:'crop',g:'organize',n:'Crop PDF',d:'Trim margins from every page, in points (72 = 1 inch).',i:'crop',ok:1,acc:PDF,opts:['top','right','bottom','left'].map(k=>({k,l:'Trim '+k,t:'number',df:0})),run:async(fs,o)=>{const d=await load(fs[0]);d.getPages().forEach(p=>{const{width:W,height:H}=p.getSize(),l=+o.left||0,b=+o.bottom||0,w=W-l-(+o.right||0),h=H-b-(+o.top||0);if(w<=0||h<=0)throw Error('Those margins remove the whole page.');p.setCropBox(l,b,w,h)});return[await pdfOut(d,stem(fs[0])+'-cropped.pdf')]}},
{id:'jpg2pdf',g:'to',n:'JPG to PDF',d:'Turn images into one PDF. Also takes PNG and WebP.',i:'image',ok:1,acc:IMG,multi:1,run:async fs=>{const d=await PDFDocument.create();for(const f of fs){const b=await createImageBitmap(f),c=document.createElement('canvas');c.width=b.width;c.height=b.height;const x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.drawImage(b,0,0);const im=await d.embedJpg(await(await jpeg(c)).arrayBuffer());d.addPage([im.width,im.height]).drawImage(im,{x:0,y:0,width:im.width,height:im.height})}return[await pdfOut(d,'images.pdf')]}},
{id:'word2pdf',g:'to',n:'Word to PDF',d:'DOC and DOCX to PDF.',i:'file-doc',ok:1,srv:1,acc:'.doc,.docx,.odt,.rtf',run:srv('word2pdf')},
{id:'ppt2pdf',g:'to',n:'PowerPoint to PDF',d:'PPT and PPTX slides to PDF.',i:'file-ppt',ok:1,srv:1,acc:'.ppt,.pptx,.odp',run:srv('ppt2pdf')},
{id:'xls2pdf',g:'to',n:'Excel to PDF',d:'Spreadsheets to readable PDFs.',i:'file-xls',ok:1,srv:1,acc:'.xls,.xlsx,.ods,.csv',run:srv('xls2pdf')},
{id:'html2pdf',g:'to',n:'HTML to PDF',d:'Paste a URL, get a PDF.',i:'file-html',ok:1,srv:1,nofile:1,opts:[{k:'url',l:'Web address',t:'url',df:'',h:'Starts with https://. Only public pages work.'}],run:srv('html2pdf')},
{id:'pdf2jpg',g:'from',n:'PDF to JPG',d:'Every page becomes an image.',i:'file-jpg',ok:1,acc:PDF,opts:[{k:'scale',l:'Quality',t:'select',v:['1','2','3'],lb:['Standard','High','Maximum']}],run:async(fs,o)=>{const pdf=await openPdf(fs[0]),out=[];for(let i=1;i<=pdf.numPages;i++){const pg=await pdf.getPage(i),v=pg.getViewport({scale:fit(pg,+o.scale)}),c=document.createElement('canvas');c.width=v.width;c.height=v.height;await pg.render({canvasContext:c.getContext('2d'),viewport:v}).promise;out.push({name:`${stem(fs[0])}-${i}.jpg`,blob:await jpeg(c)})}return out.length>1?[await zip(out)]:out}},
{id:'pdf2word',g:'from',n:'PDF to Word',d:'Editable DOCX from your PDF.',i:'file-doc',ok:1,srv:1,acc:PDF,note:'Works best on PDFs made from text. Scanned pages are not converted, so run OCR on them first.',run:srv('pdf2word','docx')},
{id:'pdf2ppt',g:'from',n:'PDF to PowerPoint',d:'Slides you can edit.',i:'file-ppt',ok:1,srv:1,acc:PDF,note:'One slide per page. Text becomes editable boxes over the original artwork.',run:srv('pdf2ppt','pptx')},
{id:'pdf2xls',g:'from',n:'PDF to Excel',d:'Pull tables into a spreadsheet.',i:'file-xls',ok:1,srv:1,acc:PDF,note:'Each table becomes a sheet. If no tables are found, the text is listed line by line.',run:srv('pdf2xls','xlsx')},
{id:'pdf2a',g:'from',n:'PDF to PDF/A',d:'Archive-ready PDFs.',i:'archive',ok:1,srv:1,acc:PDF,run:srv('pdf2a')},
{id:'watermark',g:'edit',n:'Watermark',d:'Stamp text diagonally across pages.',i:'text-aa',ok:1,acc:PDF,opts:[{k:'text',l:'Text',t:'text',df:'CONFIDENTIAL'},{k:'size',l:'Size',t:'number',df:64},{k:'op',l:'Opacity (0.1 to 1)',t:'number',df:0.25}],run:async(fs,o)=>{if(!o.text.trim())throw Error('Type the watermark text first.');const d=await load(fs[0]),f=await d.embedFont(StandardFonts.HelveticaBold),sz=Math.min(300,Math.max(8,+o.size||64)),op=Math.min(1,Math.max(.05,+o.op||.25)),w=safe(()=>f.widthOfTextAtSize(o.text,sz));d.getPages().forEach(p=>{const{width:W,height:H}=p.getSize();p.drawText(o.text,{x:W/2-w/2*.7071,y:H/2-w/2*.7071,size:sz,font:f,color:rgb(.5,.5,.5),opacity:op,rotate:degrees(45)})});return[await pdfOut(d,stem(fs[0])+'-watermarked.pdf')]}},
{id:'numbers',g:'edit',n:'Page numbers',d:'Add "1 / 12" style numbering.',i:'list-numbers',ok:1,acc:PDF,opts:[{k:'pos',l:'Position',t:'select',v:['center','left','right']}],run:async(fs,o)=>{const d=await load(fs[0]),f=await d.embedFont(StandardFonts.Helvetica),n=d.getPageCount();d.getPages().forEach((p,i)=>{const t=`${i+1} / ${n}`,w=f.widthOfTextAtSize(t,10),W=p.getWidth();p.drawText(t,{x:o.pos==='left'?36:o.pos==='right'?W-36-w:(W-w)/2,y:24,size:10,font:f,color:rgb(.2,.2,.2)})});return[await pdfOut(d,stem(fs[0])+'-numbered.pdf')]}},
{id:'sign',g:'edit',n:'Sign PDF',d:'Place a typed signature on any page.',i:'signature',ok:1,acc:PDF,opts:[{k:'text',l:'Your name',t:'text',df:''},...posOpts],run:stamp('TimesRomanItalic','-signed.pdf')},
{id:'editpdf',g:'edit',n:'Add text to PDF',d:'Write text anywhere on a page.',i:'pencil-simple-line',ok:1,acc:PDF,opts:[{k:'text',l:'Text',t:'text',df:''},...posOpts.map(o=>o.k==='size'?{...o,df:16}:o.k==='y'?{...o,df:10}:o.k==='page'?{...o,df:1}:o)],run:stamp('Helvetica','-edited.pdf')},
{id:'compress',g:'secure',n:'Compress PDF',d:'Shrink file size and keep text sharp.',i:'arrows-in',ok:1,srv:1,acc:PDF,opts:[{k:'level',l:'Compression',t:'select',v:['ebook','screen','printer'],lb:['Balanced','Smallest file','High quality']}],run:srv('compress')},
{id:'compresslite',g:'secure',n:'Compress (quick)',d:'Works offline. Turns pages into images, so text is not selectable.',i:'arrows-in-line-horizontal',ok:1,acc:PDF,opts:[{k:'lvl',l:'Strength',t:'select',v:['0.7,1.5','0.5,1.2','0.35,1'],lb:['Light','Medium','Strong']}],run:async(fs,o)=>{const[q,sc]=o.lvl.split(',').map(Number),pdf=await openPdf(fs[0]),d=await PDFDocument.create();for(let i=1;i<=pdf.numPages;i++){const pg=await pdf.getPage(i),b=pg.getViewport({scale:1}),v=pg.getViewport({scale:fit(pg,sc)}),c=document.createElement('canvas');c.width=v.width;c.height=v.height;await pg.render({canvasContext:c.getContext('2d'),viewport:v}).promise;const im=await d.embedJpg(await(await jpeg(c,q)).arrayBuffer());d.addPage([b.width,b.height]).drawImage(im,{x:0,y:0,width:b.width,height:b.height})}const r=await pdfOut(d,stem(fs[0])+'-small.pdf');if(r.blob.size>=fs[0].size)throw Error('This file is already small. Compressing it would make it larger.');return[r]}},
{id:'protect',g:'secure',n:'Protect PDF',d:'Lock with a password.',i:'lock',ok:1,srv:1,acc:PDF,opts:[{k:'password',l:'Password',t:'password',h:'Anyone opening the PDF will need it. A forgotten password cannot be recovered.'}],run:srv('protect')},
{id:'unlock',g:'secure',n:'Unlock PDF',d:'Remove password security.',i:'lock-open',ok:1,srv:1,acc:PDF,opts:[{k:'password',l:'Password (if it has one)',t:'password',h:'Leave blank if the PDF opens without one but limits copying or editing.'}],run:srv('unlock')},
{id:'redact',g:'secure',n:'Redact PDF',d:'Permanently remove sensitive text.',i:'eye-slash',ok:1,srv:1,acc:PDF,note:'The text is removed from the file, not just covered. Scanned pages need OCR first.',opts:[{k:'terms',l:'Words or numbers to remove',t:'text',df:'',h:'Separate with commas. Example: John Smith, 4455 1234'},{k:'auto',l:'Also find automatically',t:'select',v:['','email','phone','email+phone','aadhaar','pan','email+phone+aadhaar+pan'],lb:['Nothing','Email addresses','Phone numbers','Emails and phones','Aadhaar numbers','PAN numbers','All of these']}],run:srv('redact')},
{id:'repair',g:'secure',n:'Repair PDF',d:'Recover data from damaged files.',i:'wrench',ok:1,srv:1,acc:PDF,run:srv('repair')},
{id:'ocr',g:'smart',n:'OCR PDF',d:'Make scans searchable and selectable.',i:'scan',ok:1,srv:1,acc:PDF,note:'Can take a minute or two for long documents.',opts:[{k:'lang',l:'Language in the document',t:'select',v:['eng','hin','tam','eng+hin','eng+tam'],lb:['English','Hindi','Tamil','English and Hindi','English and Tamil']}],run:srv('ocr')},
{id:'compare',g:'smart',n:'Compare PDF',d:'Spot changes between two versions.',i:'git-diff',ok:1,srv:1,acc:PDF,multi:1,note:'Add the old PDF first, then the new one. New or changed words are highlighted in the new file.',run:async(fs,o)=>{if(fs.length!==2)throw Error('Add exactly two PDFs: the old one first, then the new one.');return srv('compare')(fs,o)}},
{id:'summary',g:'smart',n:'Summarizer',d:'Key points from long documents.',i:'sparkle',ok:1,srv:1,acc:PDF,note:'Picks the most important sentences from your document. Scanned pages need OCR first.',opts:[{k:'length',l:'Length',t:'select',v:['short','medium','long'],lb:['Short','Medium','Long']}],run:srv('summary','txt')},
{id:'translate',g:'smart',n:'Translate PDF',d:'Keep the layout, change the language.',i:'translate',ok:1,srv:1,acc:PDF,note:'Layout is kept as closely as possible. Scanned pages need OCR first.',opts:[{k:'to',l:'Translate into',t:'select',v:['en','hi','ta','bn','mr','gu','te','kn','ml','pa','ur','es','fr','de','it','pt','ru','ja','ko','zh','ar'],lb:['English','Hindi','Tamil','Bengali','Marathi','Gujarati','Telugu','Kannada','Malayalam','Punjabi','Urdu','Spanish','French','German','Italian','Portuguese','Russian','Japanese','Korean','Chinese','Arabic']}],run:srv('translate')}
];
const G={organize:['Organize','Reshape the pages you already have.'],to:['Convert to PDF','Bring images and documents into PDF.'],from:['Convert from PDF','Pull content out into other formats.'],edit:['Edit and mark up','Stamp, number and sign.'],secure:['Optimize and protect','Smaller, safer, repaired.'],smart:['Smart tools','Scans, comparisons and AI.']};
let filter='all',term='',pending=[];
const RM=matchMedia('(prefers-reduced-motion:reduce)').matches;
const fits=(t,f)=>t.ok&&t.acc&&t.acc.split(',').some(a=>a==='image/*'?f.type.startsWith('image/'):a[0]==='.'?f.name.toLowerCase().endsWith(a):f.type===a);
const io=new IntersectionObserver(es=>es.forEach(e=>{const t=e.target;clearTimeout(t._tm);if(e.isIntersecting){t.classList.add('in');t._tm=setTimeout(()=>t.style.setProperty('--d','0ms'),1000)}else{t.style.setProperty('--ty',(e.boundingClientRect.top<innerHeight/2?-46:46)+'px');t.style.setProperty('--d',(t.dataset.i||0)*55+'ms');t.classList.remove('in')}}),{rootMargin:'-8% 0px -8% 0px'});
function reveal(){io.disconnect();document.querySelectorAll('.tiles').forEach(g=>[...g.children].forEach((t,i)=>{if(RM){t.classList.add('in');return}t.dataset.i=i%8;t.style.setProperty('--d',(i%8)*55+'ms');io.observe(t)}));document.querySelectorAll('.grp>div:first-child').forEach(h=>{if(RM)h.classList.add('in');else io.observe(h)})}
function banner(){const b=$('#banner');if(!pending.length){b.innerHTML='';return}const n=T.filter(t=>pending.some(f=>fits(t,f))).length;b.innerHTML=`<div class="banner"><i class="ph ph-sparkle"></i><span><b>${n} tools</b> fit ${pending.length>1?pending.length+' files':esc(pending[0].name)}</span><button id="clr">Clear</button></div>`}
function setPending(fs){pending=fs;render();if(fs.length){pet('doubt',2200);$('#banner').scrollIntoView({behavior:RM?'auto':'smooth',block:'start'})}}
function render(){const c=$('#catalog');c.innerHTML='';for(const g in G){const l=T.filter(t=>t.g===g&&(filter==='all'||(filter==='ready'?!!t.ok:!t.ok))&&(t.n+t.d).toLowerCase().includes(term)&&(!pending.length||pending.some(f=>fits(t,f))));if(!l.length)continue;const s=document.createElement('section');s.className='grp';s.dataset.g=g;s.innerHTML=`<div><h2>${G[g][0]}</h2><p class="gd">${G[g][1]}</p></div><div class="tiles">${l.map(t=>`<button class="tile ${t.ok?'':'later'}" data-id="${t.id}"><span class="ic"><i class="ph ph-${t.i}"></i></span><i class="ph ph-arrow-up-right go"></i><strong>${t.n}</strong><span class="d">${t.d}</span><span class="tag ${t.ok?(t.srv?'e':'b'):'p'}">${t.ok?(t.srv?'Uses the Python engine':'Works in your browser'):'Planned'}</span></button>`).join('')}</div>`;c.append(s)}if(!c.children.length)c.innerHTML='<p class="msg" style="padding:40px 0">No tools match. Try a file type like "jpg" or "word".</p>';banner();reveal()}
$('#chips').innerHTML=[['all','All tools'],['ready','Ready now'],['soon','Planned']].map(([k,l])=>`<button class="chip" data-f="${k}" aria-pressed="${k==='all'}">${l}</button>`).join('')+'<label class="chip pick" tabindex="0"><i class="ph ph-upload-simple"></i> Drop or choose a file<input id="smart" type="file" multiple hidden></label>';
$('#chips').onclick=e=>{const b=e.target.closest('.chip');if(!b||!b.dataset.f)return;filter=b.dataset.f==='soon'?'notready':b.dataset.f;document.querySelectorAll('.chip').forEach(x=>x.setAttribute('aria-pressed',x===b));render()};
$('#q').oninput=e=>{term=e.target.value.toLowerCase();render()};
$('#q').placeholder=`Search ${T.length} tools: merge, jpg, word, ocr...`;
$('#catalog').addEventListener('pointermove',e=>{const t=e.target.closest('.tile');if(t){const r=t.getBoundingClientRect();t.style.setProperty('--mx',e.clientX-r.left+'px');t.style.setProperty('--my',e.clientY-r.top+'px');t.style.setProperty('--rx',((e.clientY-r.top)/r.height-.5)*-7+'deg');t.style.setProperty('--ry',((e.clientX-r.left)/r.width-.5)*7+'deg')}});
$('#catalog').onclick=e=>{const b=e.target.closest('.tile');if(!b)return;const t=T.find(x=>x.id===b.dataset.id),d=$('#dlg'),open=()=>{history.replaceState(null,'','#'+t.id);openTool(t)};if(RM||!document.startViewTransition)return open();b.style.viewTransitionName='tool';document.startViewTransition(()=>{b.style.viewTransitionName='';d.style.viewTransitionName='tool';open()}).finished.finally(()=>{d.style.viewTransitionName=''})};
render();
addEventListener('hashchange',route);route();
function route(){const t=T.find(x=>x.id===location.hash.slice(1));if(t)openTool(t);else if($('#dlg').open)$('#dlg').close()}
$('#dlg').onclose=()=>{if(location.hash)history.replaceState(null,'',location.pathname)};
$('#dlg').addEventListener('click',e=>{if(e.target.closest('.x'))closeTool()});
$('#side-close').onclick=()=>side.close();
function openTool(t){const d=$('#dlg');let files=[],urls=[];d.setAttribute('aria-labelledby','dt');d.addEventListener('close',()=>{urls.forEach(u=>URL.revokeObjectURL(u));pet('idle')},{once:true});
 const head=`<div class="dh"><div><h3 id="dt">${t.n}</h3><p>${t.d}</p></div><button class="x" aria-label="Close" ><i class="ph ph-x"></i></button></div>`;
 if(!t.ok){d.innerHTML=head+`<div class="db"><div class="srvbox"><b>Planned.</b><p class="msg">${t.n} needs engines the backend does not have yet, such as OCR or an AI model. It is on the roadmap.</p></div></div>`;d.showModal();return}
 const opts=(t.opts||[]).map(o=>o.t==='select'?`<label class="o">${o.l}<select data-k="${o.k}">${o.v.map((v,i)=>`<option value="${v}">${(o.lb||o.v.map(x=>x+(o.k==='angle'?'\u00b0':'')))[i]}</option>`).join('')}</select></label>`:`<label class="o">${o.l}<input data-k="${o.k}" type="${o.t}" value="${o.df??''}">${o.h?`<small>${o.h}</small>`:''}</label>`).join('');
 d.innerHTML=head+`<div class="db"><label class="drop" id="dz" tabindex="0" role="button"${t.nofile?' style="display:none"':''}><i class="ph ph-upload-simple"></i><b>${t.multi?'Drop '+(t.acc===PDF?'PDFs':t.acc===IMG?'images':'files')+' here':'Drop a '+(t.acc===PDF?'PDF':t.acc===IMG?'image':'file')+' here'}</b><small>or click, or press Enter, to choose</small><input id="fi" type="file" hidden accept="${t.acc}" ${t.multi?'multiple':''}></label><ul class="fl" id="fl"></ul>${opts}${t.srv&&!window.KILN_API?'<div class="srvbox"><b>The Python engine is not connected yet.</b><p class="msg">This tool needs it. Start it with backend/run-local.bat (Windows) or run-local.sh, then set KILN_API in config.js. The README has the steps.</p></div>':''}${t.note?`<p class="msg">${t.note}</p>`:''}${t.srv?`<p class="msg">${t.nofile?'This tool sends the address to the Kiln server, which loads the page for you.':'This tool uploads your file to the Kiln server. It is deleted right after conversion.'}</p>`:''}<button class="btn" id="go" ${t.nofile?'':'disabled'}>${t.nofile?t.n:t.multi?'Add files to start':'Add a file to start'}</button><div id="out" aria-live="polite"></div></div>`;
 const fl=$('#fl'),go=$('#go'),out=$('#out'),dz=$('#dz');
 const draw=()=>{fl.innerHTML=files.map((f,i)=>`<li><span>${esc(f.name)}</span><button data-i="${i}" aria-label="Remove ${esc(f.name)}"><i class="ph ph-x"></i></button></li>`).join('');go.disabled=!files.length&&!t.nofile;go.textContent=files.length||t.nofile?t.n:(t.multi?'Add files to start':'Add a file to start');out.innerHTML='';thumbs(t,files[0],d)};
 const add=l=>{files=t.multi?files.concat([...l]):[...l].slice(0,1);draw();if(l&&l.length)pet('doubt',2000)};
 $('#fi').onchange=e=>add(e.target.files);
 fl.onclick=e=>{const b=e.target.closest('button');if(b){files.splice(+b.dataset.i,1);draw()}};
 dz.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('#fi').click()}};
 dz.ondragover=e=>{e.preventDefault();dz.classList.add('on');pet('doubt',900)};dz.ondragleave=()=>dz.classList.remove('on');
 dz.ondrop=e=>{e.preventDefault();dz.classList.remove('on');add(e.dataTransfer.files)};
 if(pending.length){const m=pending.filter(f=>fits(t,f));if(m.length)add(m)}
 go.onclick=async()=>{urls.forEach(u=>URL.revokeObjectURL(u));urls=[];const o={};d.querySelectorAll('[data-k]').forEach(x=>o[x.dataset.k]=x.value);go.disabled=true;
  pet('think');
  out.innerHTML='<div class="proc"><div class="kiln" aria-hidden="true"><i class="kp fin"></i><i class="kp fout"></i><div class="kb"><div class="km"><div class="kd"></div></div></div></div><div><b>Firing your file</b><small>Into the kiln, out comes the result.</small></div></div>';
  try{const t0=performance.now(),r=await t.run(files,o),e=performance.now()-t0;await new Promise(z=>setTimeout(z,RM?0:Math.max(1,Math.ceil(e/2400))*2400-e));  // let the kiln finish its cycle so the file slides out as the result lands
  
   pet('flip');
   const kb=n=>n>1048576?(n/1048576).toFixed(2)+' MB':Math.max(1,Math.round(n/1024))+' KB',a=files.reduce((m,f)=>m+f.size,0),b=r.reduce((m,x)=>m+x.blob.size,0);
   out.innerHTML=`<div class="done"><svg class="tick" viewBox="0 0 52 52"><circle cx="26" cy="26" r="24"/><path d="M15 27l8 8 14-16"/></svg><div><b>${r.length>1?'Your files are ready':'Your file is ready'}</b><span>${kb(a)} to ${kb(b)}</span></div></div>`+(t.id.startsWith('compress')?`<div class="meter"><i style="--w:${Math.min(100,b/a*100)}%"></i></div><p class="msg">${Math.max(0,Math.round((1-b/a)*100))}% smaller</p>`:'')+r.map(x=>{const u=URL.createObjectURL(x.blob);urls.push(u);return`<a class="btn alt" style="display:block;margin-top:8px" download="${esc(x.name)}" href="${u}">Download ${esc(x.name)}</a>`}).join('');chain(t,r,out);if(t.id.startsWith('compress')){const c=document.createElement('div');c.className='cmp';out.append(c);compare(files[0],r[0].blob,c,kb(a)+' \u2192 '+kb(b))}}
  catch(e){pet('doubt',1600);out.innerHTML=`<p class="msg err">${esc(e.message||'Could not process that file. Check that it is a valid PDF without a password.')}</p>`}
  go.disabled=false};
 d.showModal()}

/* ---- motion layer ---- */
function closeTool(){const d=$('#dlg'),b=document.querySelector(`.tile[data-id="${location.hash.slice(1)}"]`);if(RM||!document.startViewTransition||!b)return d.close();d.style.viewTransitionName='tool';document.startViewTransition(()=>{d.style.viewTransitionName='';d.close();b.style.viewTransitionName='tool'}).finished.finally(()=>{b.style.viewTransitionName=''})}
$('#banner').onclick=e=>{if(e.target.id==='clr'){pending=[];render()}};
$('#chips').addEventListener('change',e=>{if(e.target.id==='smart')setPending([...e.target.files])});
let dc=0;const veil=$('#veil'),hasF=e=>e.dataTransfer&&[...e.dataTransfer.types].includes('Files');
addEventListener('dragenter',e=>{if(hasF(e)&&!$('#dlg').open){dc++;veil.classList.add('on');pet('doubt',1200)}});
addEventListener('dragleave',e=>{if(hasF(e)&&!$('#dlg').open){dc=Math.max(0,dc-1);if(!dc)veil.classList.remove('on')}});
addEventListener('dragover',e=>{if(hasF(e))e.preventDefault()});
addEventListener('drop',e=>{if(!hasF(e))return;e.preventDefault();dc=0;veil.classList.remove('on');if(!$('#dlg').open)setPending([...e.dataTransfer.files])});
if(!RM){let k=0;const up=()=>{k=0;const h=document.documentElement;h.style.setProperty('--p',(scrollY/Math.max(1,h.scrollHeight-innerHeight)).toFixed(4))};addEventListener('scroll',()=>{k||(k=requestAnimationFrame(up))},{passive:true});addEventListener('resize',up)}

/* ---- side menu ---- */
const side=$('#side');
const GI={organize:['squares-four','--peach'],to:['file-arrow-down','--lilac'],from:['file-arrow-up','--mint'],edit:['pencil-simple','--peach'],secure:['shield-check','--lilac'],smart:['sparkle','--mint']};
$('#sn').innerHTML=Object.keys(G).map(g=>`<button class="sbtn" data-go="${g}"><span class="chipc" style="--c:var(${GI[g][1]})"><i class="ph ph-${GI[g][0]}"></i></span>${G[g][0]}<small>${T.filter(t=>t.g===g).length}</small></button>`).join('');
$('#sstat').innerHTML=`<div><span class="dot ok"></span>${T.filter(t=>t.ok&&!t.srv).length} tools run in your browser</div><div><span class="dot" style="background:#6E4BFF"></span>${T.filter(t=>t.srv).length} use the Python engine</div><div><span class="dot"></span>${T.filter(t=>!t.ok).length} planned</div><div id="eng"></div>`;
async function checkEngine(){const e=$('#eng'),set=(c,m)=>e.innerHTML=`<span class="dot ${c}"></span><span>${m}</span>`;if(!window.KILN_API)return set('','Engine: not connected (set KILN_API in config.js)');set('','Engine: checking...');try{const c=new AbortController(),k=setTimeout(()=>c.abort(),5000),r=await fetch(`${KILN_API}/health`,{signal:c.signal,cache:'no-store'});clearTimeout(k);if(!r.ok)throw 0;set('ok','Engine: connected')}catch{set('bad','Engine: not reachable (it may be waking up, try again)')}}
function goTo(g){side.close();const q=()=>document.querySelector(`.grp[data-g=${g}]`);if(!q()){filter='all';term='';$('#q').value='';document.querySelectorAll('.chip[data-f]').forEach(x=>x.setAttribute('aria-pressed',x.dataset.f==='all'));render()}setTimeout(()=>q()?.scrollIntoView({behavior:RM?'auto':'smooth',block:'start'}),60)}
$('#menu').onclick=()=>{side.showModal();checkEngine()};
side.onclick=e=>{if(e.target===side){side.close();return}const b=e.target.closest('[data-go],[data-act]');if(!b)return;if(b.dataset.go)return goTo(b.dataset.go);if(b.dataset.act==='search'){side.close();scrollTo({top:0,behavior:RM?'auto':'smooth'});$('#q').focus({preventScroll:true})}else{$('#smart').click();side.close()}};
addEventListener('keydown',e=>{if(e.metaKey||e.ctrlKey||e.altKey||document.querySelector('dialog[open]')||/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;if(e.key==='/'){e.preventDefault();scrollTo({top:0});$('#q').focus()}else if(e.key==='m'||e.key==='M')$('#menu').click()});

$('#chips').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('pick')){e.preventDefault();$('#smart').click()}});
if('serviceWorker' in navigator&&location.protocol!=='file:')navigator.serviceWorker.register('sw.js').catch(()=>{});

/* ---- page thumbnails: they fill the existing "pages" box, so the tools' run() is unchanged ---- */
async function thumbs(t,file,d){
 d.querySelector('.th')?.remove();
 const inp=d.querySelector('[data-k=pages]');
 if(!['split','delete','organize','rotate'].includes(t.id)||!inp)return;
 inp.value='';inp.readOnly=false;if(!file)return;
 const box=document.createElement('div');box.className='th';box.textContent='Loading pages…';inp.parentNode.before(box);
 let pdf;try{pdf=await openPdf(file)}catch(e){box.textContent=e.message;return}
 // shortcut: 100-page cap, render lazily on scroll if bigger files matter
 if(pdf.numPages>100){box.textContent='Over 100 pages: type the page numbers below.';return}
 const cv=[];
 for(let i=1;i<=pdf.numPages;i++){const pg=await pdf.getPage(i),v=pg.getViewport({scale:160/Math.max(...pg.view.slice(2))}),c=document.createElement('canvas');c.width=v.width;c.height=v.height;await pg.render({canvasContext:c.getContext('2d'),viewport:v}).promise;if(!box.isConnected)return;cv.push(c)}
 const org=t.id==='organize',angle=d.querySelector('[data-k=angle]'),sel=new Set();
 let order=cv.map((_,i)=>i),drag;inp.readOnly=true;
 const move=(a,b)=>{if(b<0||b>=order.length)return;order.splice(b,0,...order.splice(a,1));draw()};
 const draw=()=>{inp.value=(org?order:[...sel].sort((a,b)=>a-b)).map(i=>i+1).join(',');box.textContent='';
  order.forEach((p,pos)=>{const f=document.createElement('figure'),c=document.createElement('canvas');c.width=cv[p].width;c.height=cv[p].height;c.getContext('2d').drawImage(cv[p],0,0);
   if(angle&&(!sel.size||sel.has(p)))c.style.transform=`rotate(${angle.value}deg)`;
   f.append(c,'Page '+(p+1));
   if(org){f.draggable=true;f.ondragstart=e=>{drag=pos;e.dataTransfer.setData('text','')};f.ondragover=e=>e.preventDefault();f.ondrop=e=>{e.preventDefault();move(drag,pos)};
    const bar=document.createElement('div');[['←','Move earlier',()=>move(pos,pos-1)],['⧉','Duplicate',()=>{order.splice(pos,0,p);draw()}],['→','Move later',()=>move(pos,pos+1)]].forEach(([x,l,fn])=>{const b=document.createElement('button');b.type='button';b.textContent=x;b.ariaLabel=l;b.onclick=fn;bar.append(b)});f.append(bar)}
   else{f.tabIndex=0;f.role='button';f.ariaPressed=sel.has(p);f.className=sel.has(p)?'sel':'';f.onclick=()=>{sel.has(p)?sel.delete(p):sel.add(p);draw();box.children[pos].focus()};f.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();f.click()}}}
   box.append(f)})};
 if(angle)angle.onchange=draw;
 draw()}

/* ---- use this result in another tool ---- */
function chain(t,r,out){
 if(r.length!==1||!r[0].name.endsWith('.pdf')||t.id==='protect')return;
 const row=document.createElement('div');row.className='chips';row.append('Use this result in:');
 ['compress','protect','numbers'].filter(id=>id!==t.id).forEach(id=>{const next=T.find(x=>x.id===id),b=document.createElement('button');b.type='button';b.className='chip';b.textContent=next.n;
  b.onclick=()=>{pending=[new File([r[0].blob],r[0].name,{type:'application/pdf'})];history.replaceState(null,'','#'+id);openTool(next);pending=[]};row.append(b)});
 out.append(row)}

/* ---- theme toggle with circular wipe ---- */
{const b=$('#theme'),root=document.documentElement,menu=$('#menu');
 const paint=()=>{const dark=root.dataset.theme==='dark';b.querySelector('i').className='ph ph-'+(dark?'moon':'sun');b.querySelector('span').textContent=dark?'Dark':'Light';b.ariaLabel=`Switch to ${dark?'light':'dark'} mode`;document.querySelector('meta[name=theme-color]').content=dark?'#0E0A09':'#FFC9A8'};
 const place=()=>b.style.right=root.clientWidth-menu.getBoundingClientRect().left+12+'px';
 new ResizeObserver(place).observe(menu);addEventListener('resize',place);
 b.onclick=()=>{const flip=()=>{root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';paint()};
  if(RM||!document.startViewTransition)return flip();
  const k=b.getBoundingClientRect(),x=k.left+k.width/2,y=k.top+k.height/2,end=Math.hypot(Math.max(x,innerWidth-x),Math.max(y,innerHeight-y));
  root.classList.add('wipe');const v=document.startViewTransition(flip);
  v.ready.then(()=>root.animate({clipPath:[`circle(0 at ${x}px ${y}px)`,`circle(${end}px at ${x}px ${y}px)`]},{duration:1100,easing:'ease-in-out',pseudoElement:'::view-transition-new(root)'}));
  v.finished.finally(()=>root.classList.remove('wipe'))};
 paint()}

/* ---- before / after slider for Compress: page 1 of each, a range input is the handle (keyboard works for free) ---- */
async function compare(orig,blob,box,cap){
 try{
  const [pa,pb]=await Promise.all([openPdf(orig),openPdf(blob)]);
  const draw=async p=>{const pg=await p.getPage(1),v=pg.getViewport({scale:fit(pg,1.5)}),c=document.createElement('canvas');c.width=v.width;c.height=v.height;await pg.render({canvasContext:c.getContext('2d'),viewport:v}).promise;return c};
  const [a,b]=await Promise.all([draw(pa),draw(pb)]);
  box.innerHTML='<div class="sl"><div class="cv"></div><input type="range" min="0" max="100" value="50" aria-label="Drag to compare the original and compressed page"><span class="kn"><i class="ph ph-caret-left-right"></i></span><em>Before</em><em>After</em></div><p class="msg"></p>';
  box.querySelector('.cv').append(b,a);a.className='top';
  box.lastChild.textContent=cap;
  const set=v=>box.style.setProperty('--x',v+'%');box.querySelector('input').oninput=e=>set(e.target.value);set(50);
 }catch{box.remove()}}  // shortcut: page 1 only, upgrade to a page picker if people ask
