// Accueil A+B (maquette validée le 7 décembre 2026, prototypes/clarte_2026-12-06/accueil_AB.html, point 2 ter
// de la feuille de route), construit avec les données de la version, écrites par pipeline/accueil.py dans
// presentation/accueil/ : catalogue.json (indicateurs, territoires, classes de couleur, choix de départ), dep/ et epci/
// (un fichier par indicateur et par niveau, chargé quand on le choisit), questions.json, croiser.json, les deux fonds.
// Chaque valeur, écart, position et repère est celui des fiches (affichage.Affichage), chaque classe de couleur celle
// des cartes du site (cartes.classe) ; aucun nombre ni aucune liste d'indicateurs n'est écrit ici.
// Le même script sert la carte de Territoires (presentation/territoires.js), qui le charge avant le sien : racine, le
// chemin vers la racine du site depuis la page.
const ACC=window.UC_ACCUEIL||{base:'presentation/accueil/',v:'',edition:''};
const SITE=ACC.racine||'';
const URL_=f=>ACC.base+f+(ACC.v?'?v='+encodeURIComponent(ACC.v):'');
function lire(u,forme){return fetch(u).then(r=>{if(!r.ok)throw new Error(u);return forme==='text'?r.text():r.json()})}
// une figure dont les données ne se chargent pas le dit, au lieu de rester vide
function absent(el){if(el)el.innerHTML='<p class="vide">Les données de cette figure n’ont pas pu être chargées. Rechargez la page, ou ouvrez <a href="'+SITE+'atlas.html">l’atlas</a>.</p>'}
let CAT,INSTR,Q,QS,QX,CR=null,CHOIX={},TUILES=[],SIX=[],LIGNES=[],NOMT={};
const IDX={},K={},CL_ECART={};let LEG_ECART=[];
// le gris d'encre des indicateurs de contexte, en cinq pas entre le fond et le texte : il suit le fond clair ou sombre
const ENCRE=()=>[1,2,3,4,5].map(j=>'var(--encre'+j+')');   // variables, pour que les deux fonds s'appliquent sans redessiner
// les valeurs d'un indicateur, par niveau, lues une fois puis gardées
const CHARGE={};
function charger(i){const ind=INSTR.inds[i];
  return CHARGE[i]=CHARGE[i]||lire(URL_(`dep/${ind.fichier}.json`)).then(d=>{Object.assign(ind,d);return ind})}
function chargerTous(ids){return Promise.all(ids.filter(id=>IDX[id]!=null).map(id=>charger(IDX[id])))}
/* outils communs de la maquette (commun.js) : couleurs du thème, infobulle, figures redessinées à la largeur */
const css=v=>getComputedStyle(document.querySelector('main')||document.body).getPropertyValue(v).trim();
const bulle=document.createElement('div');bulle.className='acc-bulle';bulle.setAttribute('role','tooltip');document.body.appendChild(bulle);
function montrer(ev,html){bulle.innerHTML=html;bulle.style.opacity=1;
  const x=Math.min(ev.pageX+14,window.scrollX+innerWidth-bulle.offsetWidth-10);bulle.style.left=x+'px';bulle.style.top=(ev.pageY+14)+'px'}
function cacher(){bulle.style.opacity=0}
const DESSINS=[];
// une figure à redessiner quand la largeur change ; celles des panneaux déjà remplacés (élément hors de la page)
// sont retirées d'abord, sinon la liste grandissait à chaque frappe dans la recherche (relecture du 8 décembre 2026)
function auSuivant(el,f){for(let i=DESSINS.length;i--;)if(!DESSINS[i].el.isConnected)DESSINS.splice(i,1);DESSINS.push({el,f})}
function dessinerTout(){for(let i=DESSINS.length;i--;)if(!DESSINS[i].el.isConnected)DESSINS.splice(i,1);DESSINS.forEach(d=>d.f())}
let attenteR;addEventListener('resize',()=>{clearTimeout(attenteR);attenteR=setTimeout(dessinerTout,120)});
const NBSP=' ';
const sa=s=>s.normalize('NFD').replace(/[̀-ͯ]/g,'').toLowerCase();
const propre=s=>' '+sa(s).replace(/[^a-z0-9]+/g,' ').trim()+' ';
const insec=s=>String(s).replace(/(\d) (\d)/g,'$1'+NBSP+'$2').replace(/ (%|€|km)/g,NBSP+'$1');
const maj=s=>s?s[0].toUpperCase()+s.slice(1):'';
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/"/g,'&quot;').replace(/</g,'&lt;').replace(/>/g,'&gt;');

function nb(x){if(x==null)return'non diffusé';const a=Math.abs(x);const dd=a>=100?0:a>=1?1:2;return x.toLocaleString('fr-FR',{minimumFractionDigits:dd,maximumFractionDigits:dd})}
function fmtG(t){return t.toLocaleString('fr-FR',{maximumFractionDigits:2})}
const SYMB={'%':'%','€':'€','km':'km'};
function sym(ind){return SYMB[ind.unite]?NBSP+SYMB[ind.unite]:''}               // collé au nombre
function uLigne(ind){return SYMB[ind.unite]?'':insec(ind.unite)}                  // sous le grand nombre
function u(ind){return SYMB[ind.unite]?sym(ind):NBSP+insec(ind.unite)}             // après un nombre, en ligne
function titre(ind){return ind.nom.replace(/, (km|%|€|hab\.\/km²)$/,'')}
function quintiles(v){const s=v.filter(x=>x!=null).sort((a,b)=>a-b);return [.2,.4,.6,.8].map(p=>s[Math.floor(p*(s.length-1))])}
function couleurs(ind){
  if(ind.type==='ecart')return ind.cl.map(c=>c==null?'url(#hachure)':'var('+CL_ECART[c]+')');
  const q=quintiles(ind.v),E=ENCRE();return ind.v.map(x=>x==null?'url(#hachure)':E[q.filter(b=>x>b).length]);
}
function pastille(ind,k){if(ind.type!=='ecart'||ind.cl[k]==null)return '';return `<i style="background:var(${CL_ECART[ind.cl[k]]})"></i>`}
function lecture(ind){return ind.type==='ecart'
  ?`Chaque département est comparé à l’ensemble des départements (${insec(ind.ref_txt)}${u(ind)}). Le gris marque un écart faible ou qui peut tenir au hasard.`
  :`Cinq groupes de départements de même taille, du plus bas au plus haut. Le gris d’encre décrit, il ne juge pas.`}
// la ligne des numéros d'aide du site (pipeline/aide.py, window.UC_AIDE), sous tout indicateur de la famille du suicide
const AIDE=()=>window.UC_AIDE&&window.UC_AIDE.html||'';
// la ligne des violences sous les victimes enregistrées et les lieux d'aide aux victimes (18 décembre 2026)
const AIDE_V=()=>window.UC_AIDE&&window.UC_AIDE.victimes&&window.UC_AIDE.victimes.html||'';
const SOURCE=ind=>`<p class="src">Source : ${ind.source}${[].concat(ind.annees||[]).length?', '+[].concat(ind.annees).join(', '):''}. ${ind.licence}.</p>${ind.limite?`<p class="lim"><span class="signal">!</span>${ind.limite}</p>`:''}`;

/* Ce qu'une page écrit pour un indicateur et un département : valeur, écart, position, repère (mots du site) */
// un petit effectif ne reste jamais seul : la phrase de la fiche en ligne (fiche_territoire.py, « Sous 5, aucun écart… »)
const PETIT=st=>/petit effectif/i.test(st)?`<p class="cle">Effectif inférieur à 5 : aucun écart n’est calculé ni coloré.</p>`:'';
function chiffre(ind,k,sansAide,lv='dep'){
  const st=ind.st[k];
  const gros=st?`<div class="gros statut">${maj(st)}</div>`+PETIT(st):`<div class="gros">${insec(ind.vt[k])}${ind.vt[k]?sym(ind):''}</div><p class="unite">${uLigne(ind)}</p>`;
  const e=ind.e[k]&&!st?`<p class="ecart">${pastille(ind,k)}${maj(insec(ind.e[k]))}</p>`:'';
  const pos=ind.pos[k]&&!st?`<p class="pos">${maj(insec(ind.pos[k]))}</p>`:'';
  const ct=ind.ct&&ind.ct[k]&&!st?`<p class="cle">${CAT.contraire[lv][ind.ct[k]]}</p>`:'';
  const note=ind.note&&ind.note[k]?`<p class="cle">${maj(ind.note[k])}.</p>`:'';
  return gros+e+pos+ct+note+`<p class="ref">${ind.ref_lib} : ${insec(ind.ref_txt)}${u(ind)}</p>`+(ind.aide&&!sansAide?AIDE():'')+(ind.aide_v&&!sansAide?AIDE_V():'');
}

/* infobulles, à la souris et au doigt */
function bulles(el){el.querySelectorAll('[data-tip]').forEach(n=>{
  n.addEventListener('mousemove',e=>montrer(e,n.dataset.tip));n.addEventListener('mouseleave',cacher);
  n.addEventListener('pointerdown',e=>{if(e.pointerType!=='mouse')montrer(e,n.dataset.tip)})})}
document.addEventListener('pointerdown',e=>{if(e.pointerType!=='mouse'&&!e.target.closest('[data-tip],path[data-code]'))cacher()});

/* carte des départements */
let CARTE_TXT=null;const ATTENTE=[];
function chargerCarte(){lire(URL_('carte_dep.svg'),'text').then(t=>{CARTE_TXT=t}).catch(()=>{CARTE_TXT=''}).then(()=>ATTENTE.splice(0).forEach(f=>f()))}
function quandCarte(f){CARTE_TXT!=null?f():ATTENTE.push(f)}
const HACHURE='<defs><pattern id="hachure" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="6" height="6" fill="var(--nodata)"/><line x1="0" y1="0" x2="0" y2="6" stroke="var(--faint)" stroke-width="1.4"/></pattern></defs>';
function carte(el,o){
  el._o=o;
  quandCarte(()=>{
    if(!CARTE_TXT){absent(el);return}
    if(!el._p){
      el.innerHTML=CARTE_TXT;const svg=el.querySelector('svg');svg.querySelector('title')?.remove();
      // le signal de Mayotte reste sur son médaillon (cartes.signaux, « Mayotte toujours »), le reste de la légende du rapport part
      const hv=svg.viewBox.baseVal&&svg.viewBox.baseVal.height||1e9,garde=n=>{const ti=n.closest('g')?.querySelector('title');return ti&&/^Mayotte/.test(ti.textContent)&&+(n.getAttribute('cy')||n.getAttribute('y'))<hv};
      svg.querySelectorAll('circle,rect').forEach(n=>{if(!(n.tagName==='circle'&&garde(n)))n.remove()});
      svg.insertAdjacentHTML('afterbegin',HACHURE);
      svg.querySelectorAll('text').forEach(n=>{if(n.textContent.trim()==='!'&&!garde(n))n.remove()});
      svg.querySelectorAll('path:not([data-code])').forEach(n=>{if((n.getAttribute('stroke')||'').includes('signal'))n.remove()});
      svg.setAttribute('role','img');
      el._p=[...svg.querySelectorAll('path[data-code]')];
      el._p.forEach(p=>{p.querySelector('title')?.remove();const k=K[p.dataset.code];p.dataset.k=k;
        const tip=()=>{const ind=el._o.ind;return `<b>${INSTR.noms[k]}</b><br>${ind.st[k]?maj(ind.st[k]):insec(ind.vt[k])+u(ind)}`};
        p.addEventListener('mousemove',e=>montrer(e,tip()));p.addEventListener('mouseleave',cacher);
        p.addEventListener('click',e=>{montrer(e,tip());el._o.clic&&el._o.clic(k)});
      });
      auSuivant(el,()=>carte(el,el._o));
    }
    const ind=el._o.ind,col=couleurs(ind);
    el.querySelector('svg').setAttribute('aria-label',`Carte des départements : ${ind.nom}`);
    el._p.forEach(p=>{p.style.fill=col[+p.dataset.k];p.classList.toggle('vu',+p.dataset.k===el._o.vu);if(+p.dataset.k===el._o.vu)p.parentNode.appendChild(p)});
  });
}
function legende(el,ind){
  const nd=(ind.v.some(x=>x==null)?'<span><i class="hach"></i>non diffusé</span>':'')+
    (ind.v.length===INSTR.codes.length&&CAT.signal_mayotte?`<span><i class="sigM" aria-hidden="true">!</i>${CAT.signal_mayotte}</span>`:'');   // carte des départements seulement
  if(ind.type==='ecart'){const vus=new Set(ind.cl.map(c=>CL_ECART[c]));
    el.innerHTML=LEG_ECART.filter(([c])=>vus.has(c)).map(([c,t])=>`<span><i style="background:var(${c})"></i>${t}</span>`).join('')+(ind.cl.includes(0)?`<span><i style="background:var(--d0)"></i>${ind.st[ind.cl.indexOf(0)]||CAT.classes[0][1]}</span>`:'')+nd;return}
  const q=quintiles(ind.v),s=ind.v.filter(x=>x!=null),b=[Math.min(...s),...q,Math.max(...s)];
  el.innerHTML=ENCRE().map((c,j)=>`<span><i style="background:${c}"></i>${nb(b[j])} à ${nb(b[j+1])}${sym(ind)}</span>`).join('')+nd;
}

/* échelle : logarithmique quand quelques territoires écrasent les autres, les zéros posés à part à gauche */
function graduations(lo,hi,n){const pas0=(hi-lo)/n||1,m=Math.pow(10,Math.floor(Math.log10(pas0))),f=pas0/m,pas=(f<1.5?1:f<3.5?2:f<7.5?5:10)*m;
  const t=[];for(let v=Math.ceil(lo/pas)*pas;v<=hi+1e-9;v+=pas)t.push(+v.toFixed(10));return t}
function echelle(vals,lo,hi,n,lin){
  const pos=vals.filter(v=>v>0).sort((a,b)=>a-b),zero=vals.some(v=>v<=0);
  const med=pos[Math.floor(pos.length/2)],log=!lin&&pos.length>10&&pos[pos.length-1]/med>2.5&&pos[0]>0;
  if(!log){const s=[...vals].sort((a,b)=>a-b),a0=s[0],b0=s[s.length-1],pad=(b0-a0)*.04||1,g=graduations(a0,b0,n);
    const a=Math.min(a0-pad,g[0]),b=Math.max(b0+pad,g[g.length-1]);return{log,g:g.filter(t=>t>=a&&t<=b),f:v=>lo+(v-a)/((b-a)||1)*(hi-lo)}}
  const z=zero?(hi>lo?22:-22):0,a=Math.log(pos[0])-.04,b=Math.log(pos[pos.length-1])+.04,g=[];
  for(let e=Math.floor(Math.log10(pos[0]));e<=Math.ceil(Math.log10(pos[pos.length-1]));e++)[1,2,5].forEach(m=>{const v=+(m*10**e).toPrecision(3);if(Math.log(v)>=a&&Math.log(v)<=b)g.push(v)});
  return{log,zero,g,f:v=>v<=0?lo:lo+z+(Math.log(v)-a)/((b-a)||1)*(hi-lo-z)};
}

/* essaim : un point par département, sans chevauchement */
function essaim(el,o){
  el._o=o;if(!el._r){el._r=1;auSuivant(el,()=>essaim(el,el._o))}
  const ind=o.ind,W=el.clientWidth;if(!W)return;
  const petit=!!o.petit,r=petit?2.3:W<480?3.6:4.4,pas=2*r+(petit?.6:1);
  const pts=ind.v.map((v,k)=>[v,k]).filter(a=>a[0]!=null).sort((a,b)=>a[0]-b[0]);
  const ech=echelle(pts.map(p=>p[0]),r+2,W-r-2,W<480?4:6,petit),x=ech.f;   // petits multiples : toujours linéaires, comparables
  const pl=[];
  pts.forEach(([v,k])=>{const cx=x(v);let cand=[0];
    pl.forEach(p=>{const dx=Math.abs(p.x-cx);if(dx<pas){const h=Math.sqrt(pas*pas-dx*dx);cand.push(p.y+h,p.y-h)}});
    cand.sort((a,b)=>Math.abs(a)-Math.abs(b));
    const y=cand.find(c=>pl.every(p=>(p.x-cx)**2+(p.y-c)**2>=pas*pas-.01));pl.push({x:cx,y,k,v})});
  const amp=Math.max(...pl.map(p=>Math.abs(p.y))),top=petit?4:24,cy=top+amp+r+2,H=cy+amp+r+(petit?4:28);
  const col=couleurs(ind);let s='';
  if(!petit)ech.g.forEach(t=>{s+=`<line x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${H-24}" class="grillef"/><text x="${x(t)}" y="${H-6}" text-anchor="middle" class="tick">${fmtG(t)}</text>`});
  if(ech.zero&&!petit)s+=`<text x="${x(0)}" y="${H-6}" text-anchor="middle" class="tick">0</text>`;
  const xr=x(ind.ref),ancre=xr<90?'start':xr>W-90?'end':'middle';
  s+=`<line x1="${xr}" x2="${xr}" y1="${petit?0:top-6}" y2="${petit?H:H-24}" stroke="${css('--ink')}" stroke-width="1.5"/>`;
  if(!petit)s+=`<text x="${xr}" y="${top-10}" text-anchor="${ancre}" font-size="12" fill="${css('--ink')}" stroke="${css('--bg')}" stroke-width="3" paint-order="stroke">${ind.ref_lib.toLowerCase()} ${insec(ind.ref_txt)}</text>`;
  const rond=(p,vu)=>`<circle cx="${p.x.toFixed(1)}" cy="${(cy+p.y).toFixed(1)}" r="${vu?r+3:r}" style="fill:${col[p.k]}" stroke="${vu?css('--ink'):css('--bg')}" stroke-width="${vu?2.2:1}" data-k="${p.k}" data-tip="${esc(`<b>${INSTR.noms[p.k]}</b><br>${ind.st[p.k]?maj(ind.st[p.k]):insec(ind.vt[p.k])+u(ind)}`)}"/>`;
  pl.forEach(p=>{if(p.k!==o.vu)s+=rond(p,false)});const vu=pl.find(p=>p.k===o.vu);if(vu)s+=rond(vu,true);
  el.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="Les ${pl.length} départements selon : ${ind.nom}">${s}</svg>${ech.log&&!petit?'<p class="axe-t">Échelle logarithmique : il y a autant d’espace de 1 à 2 que de 5 à 10.</p>':''}`;
  bulles(el);el.querySelectorAll('circle').forEach(c=>c.addEventListener('click',()=>o.clic&&o.clic(+c.dataset.k)));
}

/* bande : tous les départements en traits fins, le territoire en point (tableau des repères) */
function bande(ind,k,W=200){
  const s=ind.v.filter(x=>x!=null).sort((a,b)=>a-b),ech=echelle(s,6,W-6,3),x=ech.f;let h='';
  s.forEach(v=>h+=`<line x1="${x(v).toFixed(1)}" x2="${x(v).toFixed(1)}" y1="7" y2="21" stroke="${css('--nuage')}" stroke-width="1" opacity=".7"/>`);
  h+=`<line x1="${x(ind.ref)}" x2="${x(ind.ref)}" y1="2" y2="26" stroke="${css('--ink')}" stroke-width="1.5"/>`;
  const v=ind.v[k];if(v!=null)h+=`<circle cx="${x(v)}" cy="14" r="5.5" style="fill:${ind.type==='ecart'?couleurs(ind)[k]:'var(--point)'}" stroke="${css('--ink')}" stroke-width="2"/>`;
  return `<svg width="${W}" height="28" role="img" aria-label="Position parmi les départements">${h}</svg>`;
}
function reperes(k,ids){return `<table class="reperes"><tbody>${ids.filter(id=>IDX[id]!=null).map(id=>{const ind=INSTR.inds[IDX[id]],st=ind.st[k];
    return `<tr><td>${ind.court||titre(ind)}<small>${ind.ref_lib.toLowerCase()} : ${insec(ind.ref_txt)}${u(ind)}</small></td><td class="n"><b>${st?maj(st):insec(ind.vt[k])+sym(ind)}</b></td>
    <td>${!st&&ind.e[k]?`<span class="ecart petit">${pastille(ind,k)}${maj(insec(ind.e[k]))}</span>`:''}<small>${st?'':maj(insec(ind.pos[k]))}</small></td><td class="bande">${bande(ind,k)}</td></tr>`}).join('')}</tbody></table>`}

/* comparer : rapport à l'ensemble, échelle logarithmique, jusqu'à quatre territoires */
const FORMES=[
  (x,y)=>`<circle cx="${x}" cy="${y}" r="6" fill="${css('--ink')}" stroke="${css('--bg')}" stroke-width="1.5"/>`,
  (x,y)=>`<circle cx="${x}" cy="${y}" r="5.2" fill="${css('--bg')}" stroke="${css('--ink')}" stroke-width="2"/>`,
  (x,y)=>`<rect x="${x-5}" y="${y-5}" width="10" height="10" fill="${css('--muted')}" stroke="${css('--bg')}" stroke-width="1.5" transform="rotate(45 ${x} ${y})"/>`,
  (x,y)=>`<rect x="${x-4.8}" y="${y-4.8}" width="9.6" height="9.6" fill="${css('--bg')}" stroke="${css('--muted')}" stroke-width="2"/>`];
function forme(i){return `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">${FORMES[i](8,8)}</svg>`}
function comparer(el,o){
  el._o=o;if(!el._r){el._r=1;auSuivant(el,()=>comparer(el,el._o))}
  const W=el.clientWidth;if(!W)return;const etroit=W<520;
  const lab=etroit?0:Math.min(260,Math.round(W*.37)),lh=etroit?64:48,top=8,ml=lab+30,mr=etroit?30:84;
  const x=r=>ml+(Math.log2(r)+2)/4*(W-ml-mr);let sous=0;   // valeurs sous statut, sans marque comme sur la page Comparer
  // en colonne étroite, le nom complet du catalogue passe à la ligne plutôt que d'être raccourci ; sa ligne s'agrandit d'autant
  const nom=id=>NOMT[id]||INSTR.inds[IDX[id]].court,cv=document.createElement('canvas').getContext('2d'),lmax=W-mr-(ml-22);
  // la marge des noms s'élargit avec la figure (jusqu'à 260 px) pour qu'aucun nom ne dépasse deux lignes, comme les autres rangées
  // en colonne large aussi, un nom plus long que sa marge passe à la ligne : posé d'un bloc, il sortait du cadre sur
  // tablette (« Psychiatres qualifiés pour l’enfant et l’adolescent… », contrôle du 8 décembre 2026)
  cv.font=`${etroit?13:14}px ${getComputedStyle(el).fontFamily}`;const lm=etroit?lmax:lab-2;
  const noms=LIGNES.map(id=>{const out=[];let cur='';
    nom(id).split(' ').forEach(m=>{const t=cur?cur+' '+m:m;if(cur&&cv.measureText(t).width>lm){out.push(cur);cur=m}else cur=t});out.push(cur);return out});
  const haut=n=>lh+(etroit?n.length-1:Math.max(0,n.length-2))*16;
  const y0=[];let bas=top;noms.forEach(n=>{y0.push(bas);bas+=haut(n)});
  const H=bas+30;let s='';
  // en colonne étroite, le nom se pose au-dessus de sa rangée : bande et traits s'interrompent à sa hauteur, rangée par
  // rangée, pour qu'il se lise sur un fond net sans cacher la bande (un fond blanc sous le nom la « mangeait », 8 décembre 2026)
  const segs=etroit?noms.map((n,j)=>[y0[j]+21+(n.length-1)*16,j+1<noms.length?y0[j+1]:bas]):[[top,bas]];
  segs.forEach(([a,b])=>{s+=`<rect x="${x(.8)}" y="${a}" width="${x(1.25)-x(.8)}" height="${b-a}" fill="${css('--ink')}" fill-opacity=".07"/>`});   // bande de l’écart faible, couleur du texte à 7 % comme sur la page Comparer : visible sur les deux fonds
  [[.25,'4 fois moins'],[.5,'moitié'],[1,'ensemble'],[2,'double'],[4,'4 fois plus']].forEach(([r,t])=>{
    segs.forEach(([a,b])=>{s+=`<line x1="${x(r)}" x2="${x(r)}" y1="${a}" y2="${b}" stroke="${r===1?css('--ink'):css('--line')}" stroke-width="${r===1?1.5:1}"/>`});
    if(etroit&&(r===.25||r===4))return;
    // en colonne large, « 4 fois moins » et « 4 fois plus » se posent hors des graduations (dans la marge des noms et à droite) :
    // centrés vers l'intérieur, ils touchaient « moitié » et « double » une fois la marge des noms élargie
    s+=`<text x="${x(r)}" y="${H-8}" text-anchor="${r===4?(etroit?'end':'start'):r===.25?(etroit?'start':'end'):'middle'}" class="tick" ${r===1?`fill="${css('--ink')}"`:''}>${t}</text>`});
  LIGNES.forEach((id,j)=>{const ind=INSTR.inds[IDX[id]],cy=y0[j]+(etroit?36+(noms[j].length-1)*16:haut(noms[j])/2);
    s+=`<line x1="${ml-22}" x2="${W-mr+22}" y1="${cy}" y2="${cy}" stroke="${css('--line')}" stroke-width="1"/>`;
    s+=etroit?`<text class="nomL" x="${ml-22}" y="${y0[j]+15}" font-size="13" fill="${css('--ink')}">${noms[j].map((l,i)=>`<tspan x="${ml-22}" dy="${i?16:0}">${l}</tspan>`).join('')}</text>`:`<text x="${lab}" y="${cy+4-(noms[j].length-1)*8}" text-anchor="end" font-size="14" fill="${css('--ink')}">${noms[j].map((l,i)=>`<tspan x="${lab}" dy="${i?16:0}">${l}</tspan>`).join('')}</text>`;
    o.ks.forEach((k,t)=>{if(k==null)return;const v=ind.v[k];if(v==null)return;if(ind.st[k]&&v!==0){sous++;return}const r=v/ind.ref,yy=cy+(t-1.5)*(etroit?9:10);   // deux valeurs égales restent visibles
      const det=ind.st[k]?maj(ind.st[k]):`${insec(ind.vt[k])}${u(ind)}<br>${maj(insec(ind.e[k]||''))}`;
      let xx,plus='';
      if(r===0){xx=ml-14;plus=`<text x="${xx+9}" y="${yy+4}" text-anchor="start" font-size="11" fill="${css('--muted')}">aucun</text>`}   // à droite de la marque, loin du nom de la ligne
      else if(r<.25){xx=ml-14;plus=`<text x="${xx}" y="${yy-9}" text-anchor="middle" font-size="12" fill="${css('--muted')}">←</text>`}
      else if(r>4){xx=W-mr+14;plus=`<text x="${xx}" y="${yy-9}" text-anchor="middle" font-size="12" fill="${css('--muted')}">→</text>`}
      else xx=x(r);
      s+=`<g data-tip="${esc(`<b>${INSTR.noms[k]}</b><br>${ind.court} : ${det}`)}">${FORMES[t](xx.toFixed(1),yy)}${plus}</g>`});
  });
  el.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="Comparaison de départements à l’ensemble, sur ${LIGNES.length} professions">${s}</svg>`+(sous?'<p class="note">Une valeur sous statut (petit effectif, non diffusée) n’a pas de marque&#8239;: aucun écart n’est calculé.</p>':'');
  bulles(el);
}

/* croiser : nuage des intercommunalités, mesure publiée (Spearman, Benjamini-Hochberg, règle unique du lien) */
function rho(x){return x.toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2})}
function croiser(el,o){
  el._o=o;if(!el._r){el._r=1;auSuivant(el,()=>croiser(el,el._o))}
  const W=el.clientWidth;if(!W)return;
  const ix=CR.x[o.ix],iy=CR.y[o.iy],dc=INSTR.codes[o.vu];
  const pts=CR.noms.map((n,k)=>[ix.v[k],iy.v[k],k]).filter(p=>p[0]!=null&&p[1]!=null);
  const H=Math.min(340,Math.max(240,W*.66)),ml=44,mb=26,mt=10,mr=14;
  const ex=echelle(pts.map(p=>p[0]),ml,W-mr,W<480?4:5),ey=echelle(pts.map(p=>p[1]),H-mb,mt,5),x=ex.f,y=ey.f;
  let s='';
  ey.g.forEach(t=>s+=`<line x1="${ml}" x2="${W-mr}" y1="${y(t)}" y2="${y(t)}" class="grillef"/><text x="${ml-8}" y="${y(t)+4}" text-anchor="end" class="tick">${fmtG(t)}</text>`);
  if(ey.zero)s+=`<text x="${ml-8}" y="${y(0)+4}" text-anchor="end" class="tick">0</text>`;
  ex.g.forEach(t=>s+=`<line x1="${x(t)}" x2="${x(t)}" y1="${mt}" y2="${H-mb}" class="grillef"/><text x="${x(t)}" y="${H-mb+18}" text-anchor="middle" class="tick">${fmtG(t)}</text>`);
  s+=`<line x1="${ml}" x2="${W-mr}" y1="${H-mb}" y2="${H-mb}" class="axe"/>`;
  const tip=p=>esc(`<b>${CR.noms[p[2]]}</b><br>${titre(ix)} : ${nb(p[0])}<br>${iy.nom} : ${nb(p[1])}`);
  pts.forEach(p=>{if(CR.dep[p[2]]===dc)return;s+=`<circle data-k="${p[2]}" cx="${x(p[0]).toFixed(1)}" cy="${y(p[1]).toFixed(1)}" r="2.8" fill="${css('--point')}" fill-opacity=".35" data-tip="${tip(p)}"/>`});
  pts.forEach(p=>{if(CR.dep[p[2]]!==dc)return;s+=`<circle data-k="${p[2]}" cx="${x(p[0]).toFixed(1)}" cy="${y(p[1]).toFixed(1)}" r="4.6" fill="${css('--ink')}" stroke="${css('--bg')}" stroke-width="1.5" data-tip="${tip(p)}"/>`});
  // chaque point glisse de son ancienne place à la nouvelle quand on change un indicateur, comme sur la page Croiser
  const avant=new Map(),memeW=el._W===W;el._W=W;
  if(memeW)el.querySelectorAll('circle[data-k]').forEach(c=>avant.set(c.dataset.k,[+c.getAttribute('cx'),+c.getAttribute('cy')]));
  el.innerHTML=`<p class="axe-t">↑ ${iy.nom}${ey.log?', échelle logarithmique':''}</p><svg width="${W}" height="${H}" role="img" aria-label="${iy.nom} selon ${titre(ix)}, une intercommunalité par point">${s}</svg><p class="axe-t d">${titre(ix)}${ex.log?', échelle logarithmique':''} →</p>`;
  bulles(el);
  if(avant.size)glisser(el,avant);
}
function glisser(el,avant){
  const cs=[...el.querySelectorAll('circle[data-k]')].map(c=>{const a=avant.get(c.dataset.k),b=[+c.getAttribute('cx'),+c.getAttribute('cy')];
    if(!a)c.style.opacity=0;return [c,a||b,b,!a]});
  el.querySelectorAll('svg line,svg text').forEach(n=>{n.style.opacity=0;n.style.transition='opacity .5s ease .25s'});
  requestAnimationFrame(()=>el.querySelectorAll('svg line,svg text').forEach(n=>n.style.opacity=''));
  const t0=performance.now(),D=matchMedia('(prefers-reduced-motion: reduce)').matches?250:480,ease=t=>t<.5?4*t*t*t:1-Math.pow(-2*t+2,3)/2;
  const pas=t=>{const u=Math.min(1,(t-t0)/D),e=ease(u);
    cs.forEach(([c,a,b,neuf])=>{if(neuf){c.style.opacity=u;return}c.setAttribute('cx',(a[0]+(b[0]-a[0])*e).toFixed(1));c.setAttribute('cy',(a[1]+(b[1]-a[1])*e).toFixed(1))});
    if(u<1)requestAnimationFrame(pas);else cs.forEach(([c])=>c.style.opacity='')};
  requestAnimationFrame(pas);
}
function mesure(ix,iy){
  const l=CR.liens[iy+'|'+ix];if(!l)return 'Cette paire n’est pas mesurée par le site.';
  const [r,q,n,verdict,force]=l,nn=n.toLocaleString('fr-FR');
  return `Corrélation de rang entre les ${nn} intercommunalités : <b>ρ = ${rho(r)}</b>. `+
    (verdict==='sous le seuil'?'Pas de lien au-delà du seuil retenu.':`Lien ${verdict==='lien positif'?'positif':'négatif'}, d’intensité ${force}.`)+
    ' Une association entre territoires, pas une cause.';
}

/* listes déroulantes */
function remplirIndicateurs(sel,choix){
  const doms=[...new Set(INSTR.inds.map(d=>d.domaine))];
  sel.innerHTML=doms.map(d=>`<optgroup label="${CAT.domaines[d]||d}">`+INSTR.inds.map((x,i)=>[x,i]).filter(([x])=>x.domaine===d).map(([x,i])=>`<option value="${i}"${x.id===choix?' selected':''}>${x.nom}</option>`).join('')+'</optgroup>').join('');
}
function remplirDepartements(sel,code){
  sel.innerHTML=INSTR.codes.map((c,k)=>`<option value="${k}"${c===code?' selected':''}>${c} · ${INSTR.noms[k]}</option>`).join('');
}
function remplirCles(sel,obj,choix){sel.innerHTML=Object.entries(obj).map(([id,o])=>`<option value="${id}"${id===choix?' selected':''}>${o.nom}</option>`).join('')}

/* ------- la recherche répond par une figure ------- */
const VIDES=new Set('de des du la le les l d en a au aux pour et dans par sur un une ou'.split(' '));
const COURANTS=new Set('temps temp plein part personne nombre taux trajet acce acces'.split(' '));
const sing=w=>w.length>3?w.replace(/aux$/,'al').replace(/[sx]$/,''):w;
function correspond(w,m){return m===w||(w.length>=4&&m.length>=4&&(m.startsWith(w)||w.startsWith(m)))}
function analyser(q){
  let t=propre(q),k=null,best=0;
  INSTR.noms.forEach((n,j)=>{const m=propre(n);if(t.includes(m)&&m.length>best){best=m.length;k=j}});
  if(k!=null)t=t.replace(propre(INSTR.noms[k]),' ');
  else t.trim().split(' ').forEach(w=>{if(/^(\d{2,3}|2a|2b)$/.test(w)&&K[w.toUpperCase()]!=null){k=K[w.toUpperCase()];t=t.replace(' '+w+' ',' ')}});
  const toks=t.trim().split(' ').filter(w=>w&&!VIDES.has(w)).map(sing);
  if(!toks.length)return{k,i:null,proches:[],toks:null};
  const notes=INSTR.inds.map((d,i)=>{const mots=propre(d.nom).trim().split(' ').map(sing);
    const n=toks.filter(w=>mots.some(m=>correspond(w,m))).length;
    return [i,n,n*1000-(d.ecart?0:30)-(d.id.includes('esm_')?200:0)-d.nom.length]}).filter(a=>a[1]>0).sort((a,b)=>b[2]-a[2]);
  const sur=notes.filter(a=>a[1]===toks.length);
  // pistes : un début de mot d'au moins trois lettres (« psy »), jamais un mot courant seul (« temps »)
  const pistes=INSTR.inds.map((d,i)=>{const mots=propre(d.nom).trim().split(' ');
    const n=toks.filter(w=>w.length>=3&&!COURANTS.has(w)&&mots.some(m=>m.startsWith(w))).length;return [i,n,n*1000-(d.id.includes('esm_')?200:0)-d.nom.length]})
    .filter(a=>a[1]>0).sort((a,b)=>b[2]-a[2]);
  return{k,i:sur.length?sur[0][0]:null,proches:sur.length?[]:pistes.slice(0,4).map(a=>a[0]),toks};
}
/* ------- accès aux fiches et aux rapports d'une région ou d'un département (maquette validée le 15 décembre 2026) -------
   Les adresses viennent de catalogue.json (acces, pipeline/accueil.acces_territoires), jamais refaites ici. Une région
   répond par ses quatre pages et la liste de ses départements ; « rapport », « fiche » ou « dossier » suivis d'un lieu
   répondent comme le lieu seul ; « rapport » seul mène aux pages des rapports. */
const PREF_ACC=/^(rapports?|fiches?|dossiers?(\s+complets?)?)(\s+(regional|regionaux|regionale|departemental|departementaux|departementale|territorial|territoriaux|par territoire|par region|par departement)s?)?(\s+(de la|de l|du|de|des|d|pour|sur|en|dans|la|le|les|l))*\b/;
const net=s=>sa(s).replace(/[-'’]/g,' ').replace(/\s+/g,' ').trim();
function lireAcces(q){
  const A=CAT&&CAT.acces;if(!A)return null;
  const n=net(q),m=PREF_ACC.exec(n),reste=m?n.slice(m[0].length).trim():n,sans=s=>s.replace(/^(la|le|les|l) /,'');let t=null;
  if(reste){const r=A.regions.find(x=>{const b=net(x.nm);return b===reste||sans(b)===reste});
    // l'outre-mer : la région et son seul département ne font qu'un, le département répond, avec ses repères
    if(r)t=r.seul?{t:'dep',c:r.deps[0][0],nm:r.deps[0][1],r}:{t:'reg',c:r.c,nm:r.nm,r};
    else A.regions.some(x=>x.deps.some(d=>{const b=net(d[1]);if(b===reste||sans(b)===reste||d[0].toLowerCase()===reste){t={t:'dep',c:d[0],nm:d[1],r:x};return true}return false}))}
  return{pref:m?m[1]:null,reste,t};
}
// la fiche, le dossier complet et les deux rapports d'un territoire, dans cet ordre, ceux qui existent
function pagesTerr(t,c){const d=(CAT.acces.docs[t]||{})[c]||[];
  return [['La fiche',d[0]],['Le dossier complet',d[1]],['Rapport santé mentale',d[2]],['Rapport santé',d[3]]].filter(x=>x[1]).map(([l,h])=>[l,SITE+h])}
function rapportsDep(c){return pagesTerr('dep',c).filter(x=>/^Rapport/.test(x[0]))}
function repR(el,t){const r=t.r;el.hidden=false;
  el.innerHTML=`<div class="rep-tete"><h2>${esc(r.nm)}</h2><span class="note">Région, ${r.deps.length} départements · ${EDITION()}</span></div>`+
    suites(pagesTerr('reg',r.c).concat([['Comparer avec une autre région',`${SITE}comparer.html#t=reg:${r.c}`]]))+
    `<p class="deps-region"><span>Ses départements</span>${r.deps.map(([c,nm])=>`<a href="${SITE}${(CAT.acces.docs.dep[c]||[`territoire/dep/${c}.html`])[0]}">${c} · ${esc(nm)}</a>`).join('')}</p>`}
function repAcces(el){el.hidden=false;
  el.innerHTML=`<div class="rep-tete"><h2>Fiches et rapports</h2><span class="note">${EDITION()}</span></div>`+
    suites([['La fiche et les deux rapports de chaque région et de chaque département',SITE+'territoires/index.html#toutes'],['Rapports nationaux',SITE+'rapports.html']])+
    `<p class="deps-region"><span>Avec un lieu</span>« rapport Bretagne », « rapport 59 », « fiche Creuse »</p>`}
// « rapport » suivi d'un nom qui n'est pas celui d'un territoire : les régions et les départements qui commencent ainsi,
// cinq au plus, sinon la phrase de la maquette
function repDebut(el,reste){const A=CAT.acces,debut=nm=>{const b=net(nm);return b.indexOf(reste)===0||b.split(' ').some(w=>w.indexOf(reste)===0)};
  const T=[];A.regions.forEach(x=>{if(!x.seul&&debut(x.nm))T.push(['reg',x.c,x.nm])});
  A.regions.forEach(x=>x.deps.forEach(d=>{if(debut(d[1]))T.push(['dep',d[0],`${d[1]} (${d[0]})`])}));
  el.hidden=false;
  el.innerHTML=T.length?`<div class="rep-tete"><h2>Fiches et rapports</h2><span class="note">${EDITION()}</span></div>`+
    suites(T.slice(0,5).map(([t,c,nm])=>[nm,SITE+(A.docs[t][c]||[`territoire/${t}/${c}.html`])[0]]))
    :'<p class="vide">Aucune région ni aucun département ne porte ce nom.</p>'}
// jeton de la dernière question : une réponse de commune arrivée en retard (« Pari » après « Paris ») ne remplace
// jamais la réponse à une question plus récente (relecture du 29 décembre 2026)
let NREP=0;
function repondre(q,el){
  const jt=++NREP;
  const ac=lireAcces(q);
  if(ac&&ac.t&&ac.t.t==='reg')return repR(el,ac.t);
  if(ac&&ac.pref&&!ac.reste)return repAcces(el);
  if(ac&&ac.pref&&ac.t)return repondre(ac.t.c,el);   // « rapport Nord » répond comme « Nord », rapports compris
  if(ac&&ac.pref)return repDebut(el,ac.reste);         // un début de nom, ou aucun territoire de ce nom
  const a=analyser(q);el.hidden=false;
  if(a.i!=null&&a.k!=null)return repIT(el,a.i,a.k);
  if(a.i!=null)return repI(el,a.i);
  if(a.k!=null&&!a.toks)return repT(el,a.k);
  // une commune : l'offre autour d'elle (« Autour d'un lieu ») et les territoires qui la contiennent (maquette validée
  // le 29 décembre 2026) ; sinon, pas de réponse sûre
  return communesDe(q).then(cs=>{if(jt===NREP)cs.length?repCommune(el,cs,0):sansReponse(q,el,a)},
    ()=>{if(jt===NREP)sansReponse(q,el,a)});
}
let RECH=null;
const netC=s=>(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[-'’]/g,' ').replace(/\s+/g,' ').trim();
function communesDe(q){
  // un chargement raté se retente à la question suivante
  if(!RECH)RECH=fetch(SITE+'presentation/recherche.json').then(r=>{if(!r.ok)throw new Error(r.status);return r.json()})
    .catch(e=>{RECH=null;throw e});
  const n=netC(q);
  return RECH.then(d=>d.communes.filter(k=>netC(k[1])===n).sort((x,y)=>(y[3]||0)-(x[3]||0)).map(k=>({k,d})));
}
// « autour du Mans », « des Sables-d’Olonne », « d’Angers », comme le panneau Chercher (chercher.js, autour)
const autourDe=nm=>/^Le /.test(nm)?'du '+nm.slice(3):/^Les /.test(nm)?'des '+nm.slice(4):/^[AEIOUYÉÈÊÎÔÂH]/i.test(nm)?'d’'+nm:'de '+nm;
function repCommune(el,cs,j){
  const {k,d}=cs[j],[code,nm,,,ep]=k,dc=code.slice(0,code.startsWith('97')?3:2);
  const E=(d.territoires.epci.find(u=>u[0]===ep))||null,D=d.territoires.dep.find(u=>u[0]===dc)||null,
        R=D?d.territoires.reg.find(u=>u[1]===D[3]):null,A=CAT&&CAT.acces;
  const fiche=(t,c)=>SITE+((A&&(A.docs[t]||{})[c]||[])[0]||`territoire/${t}/${c}.html`);
  const seule=E&&/^C/.test(E[0]),z=r=>`${SITE}zone.html#lieu=${code}&rayon=${r}`;
  const dans=[E&&!seule?[E[1],'intercommunalité',fiche('epci',E[0])]:null,D?[D[1],'département',fiche('dep',D[0])]:null,
              R?[R[1],'région',fiche('reg',R[0])]:null].filter(Boolean);
  const autres=cs.length>1?`<p class="note">${cs.length} communes portent ce nom : ${cs.map((c,i)=>i===j?`<b>${esc(c.k[1])} (${c.k[0].slice(0,c.k[0].startsWith('97')?3:2)})</b>`:`<button type="button" class="lien" data-cj="${i}">${esc(c.k[1])} (${c.k[0].slice(0,c.k[0].startsWith('97')?3:2)})</button>`).join(', ')}.</p>`:'';
  el.hidden=false;
  el.innerHTML=`<div class="rep-tete"><h2>${esc(nm)}</h2>${E?`<a class="fleche" href="${fiche('epci',E[0])}">${seule?'Sa fiche':'La fiche de son intercommunalité'}</a>`:''}</div>
  <p class="note">Commune${E&&!seule?` de la ${esc(E[1])}`:seule?' sans intercommunalité':''}${D?`, ${esc(D[1])}`:''}${R?`, ${esc(R[1])}`:''}.</p>${autres}
  <div class="rep-grille i rep-commune">
    <div><p class="t">Autour de ce lieu</p>
      <p><a href="${z(10)}">L’offre de soins dans un rayon de 10 km autour ${esc(autourDe(nm))}</a></p>
      <p class="lire-court">Les professionnels et les structures de soins, les habitants de la zone et la distance à chaque type de structure. Rayon de 5 à 30 km à vol d’oiseau, ou un périmètre composé commune par commune.</p>
      <div class="suites">${[5,10,20,30].map(r=>`<a href="${z(r)}">${r} km</a>`).join('')}<a href="${SITE}zone.html#perimetre=${code}">Composer un périmètre</a></div></div>
    <div><p class="t">Les territoires qui la contiennent</p>${dans.map(([n_,t_,h])=>`<p><a href="${h}">${esc(n_)}</a> <span class="note">${t_}</span></p>`).join('')}</div>
  </div>`;
  el.querySelectorAll('[data-cj]').forEach(b=>b.addEventListener('click',()=>repCommune(el,cs,+b.dataset.cj)));
}
function sansReponse(q,el,a){
  const pistes=a.proches.map(i=>`<button data-qi="${i}">${INSTR.inds[i].nom}</button>`).join('');
  el.innerHTML=`<p class="vide">Pas de réponse sûre à « ${q.replace(/[<>]/g,'')} ».${pistes?' Les indicateurs les plus proches :':''}</p>${pistes?`<div class="puces">${pistes}</div>`:''}<p class="vide" style="font-size:14px">On peut chercher une profession, une structure, une mesure de la population, un département, ou les deux ensemble.</p>`;
  el.querySelectorAll('[data-qi]').forEach(b=>b.addEventListener('click',()=>a.k!=null?repIT(el,+b.dataset.qi,a.k):repI(el,+b.dataset.qi)));
}
// adresses relatives : l'accueil est à la racine du site
const pageInd=ind=>SITE+(ind.page||'indicateurs.html');
const pageFiche=k=>`${SITE}territoire/dep/${INSTR.codes[k]}.html`;
// « Les 101 départements » seulement quand l'indicateur est publié partout, sinon « 96 départements sur 101 »
function titreDeps(ind){const n=ind.v.filter(v=>v!=null).length,t=INSTR.codes.length;return n===t?`Les ${t} départements`:`${n} départements sur ${t}`}
function suites(liste){return `<div class="suites">${liste.map(([t,h])=>`<a class="fleche" href="${h}">${t}</a>`).join('')}</div>`}
const EDITION=()=>ACC.edition;
async function repIT(el,i,k){
  try{await charger(i)}catch(e){absent(el);return}
  const ind=INSTR.inds[i];
  el.innerHTML=`<div class="rep-tete"><h2>${INSTR.noms[k]} · ${titre(ind)}</h2><span class="note">Département · ${EDITION()}</span></div>
  <div class="rep-grille">
    <div>${chiffre(ind,k)}${suites([[`La fiche : ${INSTR.noms[k]}`,pageFiche(k)],['L’indicateur sur toute la France',pageInd(ind)],['Citer et réutiliser',SITE+'methode-citer.html']])}</div>
    <div><p class="t">${titreDeps(ind)}</p><div class="ess"></div><div class="leg"></div><p class="lire-court">${lecture(ind)}</p>${SOURCE(ind)}</div>
    <div class="mini carte"></div>
  </div>`;
  const clic=j=>repIT(el,i,j);
  essaim(el.querySelector('.ess'),{ind,vu:k,clic});legende(el.querySelector('.leg'),ind);carte(el.querySelector('.mini'),{ind,vu:k,clic});
}
async function repT(el,k){
  try{await chargerTous(SIX)}catch(e){absent(el);return}
  el.innerHTML=`<div class="rep-tete"><h2>${INSTR.noms[k]}, en ${SIX.length} repères</h2><span class="note">Département · ${EDITION()}</span></div>
  ${reperes(k,SIX)}${suites([[`La fiche : ${INSTR.noms[k]}`,pageFiche(k)],['Le dossier complet',`${SITE}territoire/dep/${INSTR.codes[k]}-complet.html`],...(CAT.acces?rapportsDep(INSTR.codes[k]):[]),['Comparer avec un autre département',SITE+'comparer.html']])}`;
}
async function repI(el,i){
  try{await charger(i)}catch(e){absent(el);return}
  const ind=INSTR.inds[i];
  el.innerHTML=`<div class="rep-tete"><h2>${titre(ind)}</h2><span class="note">${ind.domaine} · départements · ${EDITION()}</span></div>
  <div class="rep-grille i">
    <div><div class="carte grande"></div><div class="leg"></div></div>
    <div><p class="t">${ind.ref_lib}</p><div class="gros" style="font-size:48px">${insec(ind.ref_txt)}${sym(ind)}</div><p class="unite">${uLigne(ind)}</p>
      <p class="t">${titreDeps(ind)}</p><div class="ess"></div>
      <p class="lire-court">${ind.def||''} ${lecture(ind)}</p>${SOURCE(ind)}${ind.aide?AIDE():''}${ind.aide_v?AIDE_V():''}
      ${suites([['L’indicateur en détail',pageInd(ind)],['Télécharger les données',SITE+'methode-fichiers.html'],['Croiser avec un autre indicateur',SITE+'croiser.html']])}</div>
  </div>`;
  const clic=k=>repIT(el,i,k);
  carte(el.querySelector('.grande'),{ind,clic});essaim(el.querySelector('.ess'),{ind,clic});legende(el.querySelector('.leg'),ind);
}
// la ligne « Fiches et rapports par territoire » sous le champ : la liste est écrite dans la page, le choix écrit ses
// quatre liens à la place des deux liens de départ
function brancherAcces(){
  const sel=document.getElementById('selAcces'),li=document.getElementById('acces-liens');if(!sel||!li||!CAT.acces)return;
  const defaut=li.innerHTML;
  const liens=()=>{const [t,c]=sel.value.split(':'),L=sel.value?pagesTerr(t,c):[];
    li.innerHTML=L.length?L.map(([l,h])=>`<a class="fleche" href="${h}">${l}</a>`).join(''):defaut};
  sel.addEventListener('change',liens);if(sel.value)liens();   // un choix gardé par le navigateur au retour sur la page
}
function brancherRecherche(depart){
  const q=document.getElementById('q'),rep=document.getElementById('reponse');if(!q||!rep)return;
  let tempo;const lancer=()=>{const v=q.value.trim();if(!v){rep.hidden=true;rep.innerHTML='';return}repondre(v,rep)};
  q.addEventListener('input',()=>{clearTimeout(tempo);tempo=setTimeout(lancer,160)});
  q.addEventListener('focus',()=>q.select());
  document.querySelectorAll('[data-q]').forEach(b=>b.addEventListener('click',()=>{q.value=b.dataset.q;lancer()}));
  if(depart){q.value=depart;lancer()}
}

/* ------- la carte par intercommunalité : fond de l'atlas, valeurs et mots du site, un fichier par indicateur ------- */
const EP={svg:null,idx:null,val:{}};
async function epciPret(){
  if(!EP.svg)EP.svg=await lire(URL_('carte_epci.svg'),'text');
  if(!EP.k){const n=CAT.niveaux.epci;EP.idx={codes:n.codes,noms:n.noms,dep:n.parent};EP.k={};n.codes.forEach((c,k)=>EP.k[c]=k)}
}
async function valeursEpci(i){if(!EP.val[i])EP.val[i]=await lire(URL_(`epci/${INSTR.inds[i].fichier}.json`));return EP.val[i]}
async function carteEpci(el,o){
  await epciPret();const ind=INSTR.inds[o.i],E=Object.assign({unite:ind.unite},await valeursEpci(o.i));
  if(!el._p){
    el.innerHTML=EP.svg;const svg=el.querySelector('svg');svg.insertAdjacentHTML('afterbegin',HACHURE);
    el._p=[...svg.querySelectorAll('path[data-code]')];
    el._p.forEach(p=>{const k=EP.k[p.dataset.code];p.dataset.k=k;
      const tip=()=>{const e=el._E;return `<b>${EP.idx.noms[k]}</b><br>${e.st[k]?maj(e.st[k]):insec(e.vt[k])+u(e)}`};
      p.addEventListener('mousemove',e=>montrer(e,tip()));p.addEventListener('mouseleave',cacher);
      p.addEventListener('click',e=>{montrer(e,tip());el._o.clic&&el._o.clic(EP.idx.dep[k],p.dataset.code)});
    });
    auSuivant(el,()=>el._o&&carteEpci(el,el._o));
  }
  el._o=o;el._E=E;const col=couleurs(E),dc=INSTR.codes[o.vu];
  el.querySelector('svg').setAttribute('aria-label',`Carte des intercommunalités : ${ind.nom}`);
  el._p.forEach(p=>{const k=+p.dataset.k,vu=o.vuE!=null?p.dataset.code===o.vuE:(!o.seulE&&EP.idx.dep[k]===dc);p.style.fill=col[k];p.classList.toggle('vu',vu);if(vu)p.parentNode.appendChild(p)});
  return E;
}

/* ------- la carte par région (maquette validée le 15 décembre 2026) : fond des régions (réunion des départements du
   fond de l'atlas), valeurs, mots et classes de couleur du site au niveau des régions (pipeline/accueil.valeurs), un
   fichier par indicateur ; dessin, couleurs, légende et infobulle de la carte des départements ------- */
const RG={svg:null,k:null,val:{}};
async function regPret(){
  if(!RG.svg)RG.svg=await lire(URL_('carte_reg.svg'),'text');
  if(!RG.k){const n=CAT.niveaux.reg;RG.noms=n.noms;RG.k={};n.codes.forEach((c,k)=>RG.k[c]=k)}
}
async function valeursReg(i){if(!RG.val[i])RG.val[i]=await lire(URL_(`reg/${INSTR.inds[i].fichier}.json`));return RG.val[i]}
// un zéro jamais seul : « aucun inscrit », « aucune structure », comme la fiche de la région
const valR=(E,k)=>E.st[k]?maj(E.st[k]):E.z&&E.z[k]?maj(E.z[k]):insec(E.vt[k])+u(E);
async function carteReg(el,o){
  await regPret();const ind=INSTR.inds[o.i],E=Object.assign({unite:ind.unite},await valeursReg(o.i));
  if(!el._p){
    el.innerHTML=RG.svg;const svg=el.querySelector('svg');svg.insertAdjacentHTML('afterbegin',HACHURE);
    // le signal de Mayotte sur son médaillon, comme sur la carte des départements (cartes.signaux)
    const lab=[...svg.querySelectorAll('text')].find(t=>t.textContent.trim()==='976');
    if(lab&&CAT.signal_mayotte)lab.insertAdjacentHTML('afterend',`<text x="${+lab.getAttribute('x')+14}" y="${lab.getAttribute('y')}" font-size="9" font-weight="700" fill="var(--signal)">!</text>`);
    el._p=[...svg.querySelectorAll('path[data-code]')].filter(p=>RG.k[p.dataset.code]!=null);
    el._p.forEach(p=>{const k=RG.k[p.dataset.code];p.dataset.k=k;
      const tip=()=>`<b>${RG.noms[k]}</b><br>${valR(el._E,k)}`;
      p.addEventListener('mousemove',e=>montrer(e,tip()));p.addEventListener('mouseleave',cacher);
      p.addEventListener('click',e=>{montrer(e,tip());el._o.clic&&el._o.clic(p.dataset.code)});
    });
  }
  el._o=o;el._E=E;const col=couleurs(E);
  el.querySelector('svg').setAttribute('aria-label',`Carte des régions : ${ind.nom}`);
  el._p.forEach(p=>{const k=+p.dataset.k,vu=p.dataset.code===o.vuR;p.style.fill=col[k];p.classList.toggle('vu',vu);if(vu)p.parentNode.appendChild(p)});
  return E;
}


/* ------- le choix de l'indicateur de la carte : un champ de recherche sur la liste du site, la liste complète au clic ------- */
function brancherChampI(){
  const inp=document.getElementById('chI'),sel=document.getElementById('selI'),lst=document.getElementById('lstI'),nI=document.getElementById('nI');
  const bt=document.getElementById('btI'),pan=document.getElementById('panI'),val=document.getElementById('valI'),boite=bt&&bt.closest('.chI');
  if(!inp||!bt)return;
  const libelle=i=>{const o=sel.querySelector(`option[value="${i}"]`);return o?o.textContent:INSTR.inds[i].nom};
  const mots=s=>sa(s).replace(/[^a-z0-9]+/g,' ').trim().split(' ').filter(Boolean);
  const MOTS=INSTR.inds.map(d=>mots(d.nom+' '+(d.court||'')));
  let vus=[],actif=-1;
  const montrerValeur=()=>{val.textContent=libelle(+sel.value)};
  function filtrer(q){const tk=mots(q).filter(w=>!VIDES.has(w)).map(sing);
    return INSTR.inds.map((d,i)=>i).filter(i=>tk.every(w=>MOTS[i].some(m=>m.startsWith(w)||sing(m).startsWith(w))))}
  // la liste entière s'affiche à l'ouverture, l'indicateur en cours en vue ; la barre du haut la filtre à mesure
  function liste(q){
    vus=q?filtrer(q):INSTR.inds.map((d,i)=>i);
    const doms=[...new Set(vus.map(i=>INSTR.inds[i].domaine))];
    lst.innerHTML=vus.length?doms.map(d=>`<li role="presentation" class="grp">${CAT.domaines[d]||d}</li>`+vus.filter(i=>INSTR.inds[i].domaine===d).map(i=>`<li role="option" id="oI${i}" data-i="${i}" aria-selected="${i===+sel.value}">${libelle(i)}</li>`).join('')).join('')
      :`<li role="presentation" class="vide">Aucun indicateur ne contient ces mots. <a class="fleche" href="${SITE}indicateurs.html">Chercher dans le catalogue</a></li>`;
    vus=[...lst.querySelectorAll('[role=option]')].map(li=>+li.dataset.i);
    nI.textContent=q?`${vus.length} indicateur${vus.length>1?'s':''} trouvé${vus.length>1?'s':''}`:`${vus.length} indicateurs, par domaine`;
    actif=q?(vus.length?0:-1):vus.indexOf(+sel.value);marquer(!q);
  }
  function ouvrir(){if(!pan.hidden)return;pan.hidden=false;bt.setAttribute('aria-expanded','true');inp.value='';liste('');inp.focus()}
  function fermer(rendre){if(pan.hidden)return;pan.hidden=true;bt.setAttribute('aria-expanded','false');inp.removeAttribute('aria-activedescendant');if(rendre)bt.focus()}
  function marquer(centrer){lst.querySelectorAll('.actif').forEach(li=>li.classList.remove('actif'));
    if(actif<0){inp.removeAttribute('aria-activedescendant');return}
    const li=document.getElementById('oI'+vus[actif]);li.classList.add('actif');inp.setAttribute('aria-activedescendant',li.id);
    // la liste défile seule, jamais la page
    const h=lst.clientHeight,t=li.offsetTop-lst.offsetTop;
    if(centrer)lst.scrollTop=t-h/2+li.offsetHeight/2;else if(t<lst.scrollTop)lst.scrollTop=t;else if(t+li.offsetHeight>lst.scrollTop+h)lst.scrollTop=t+li.offsetHeight-h}
  function choisir(i){sel.value=i;sel.dispatchEvent(new Event('change'));fermer(true)}
  bt.addEventListener('click',()=>pan.hidden?ouvrir():fermer(true));
  bt.addEventListener('keydown',e=>{if(e.key==='ArrowDown'){e.preventDefault();ouvrir()}});
  inp.addEventListener('input',()=>liste(inp.value.trim()));
  inp.addEventListener('keydown',e=>{
    if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();if(!vus.length)return;
      actif=Math.max(0,Math.min(vus.length-1,actif+(e.key==='ArrowDown'?1:-1)));marquer()}
    else if(e.key==='Enter'){e.preventDefault();if(actif>=0)choisir(vus[actif])}
    else if(e.key==='Escape'){e.preventDefault();fermer(true)}
    else if(e.key==='Tab')fermer()});
  lst.addEventListener('click',e=>{const li=e.target.closest('[role=option]');if(li)choisir(+li.dataset.i)});
  document.addEventListener('pointerdown',e=>{if(!boite.contains(e.target))fermer()});
  sel.addEventListener('change',montrerValeur);montrerValeur();
}
/* ------- les quatre usages ------- */
function brancherUsages(){
  if(!document.getElementById('carteA'))return;
  const selI=document.getElementById('selI'),selT=document.getElementById('selT');
  remplirIndicateurs(selI,CHOIX.carte);remplirDepartements(selT,CHOIX.dep);
  const sx=document.getElementById('selX'),sy=document.getElementById('selY');
  // le nuage de « Croiser » se charge à part (croiser.json), la carte n'attend pas
  lire(URL_('croiser.json')).then(c=>{CR=c;remplirCles(sy,CR.y,CHOIX.croiser[0]);remplirCles(sx,CR.x,CHOIX.croiser[1]);majX()}).catch(()=>absent(document.getElementById('nuageX')));
  function majX(){if(!CR)return;croiser(document.getElementById('nuageX'),{ix:sx.value,iy:sy.value,vu:+selT.value});
    document.getElementById('repX').innerHTML=`<i class="pt"></i>En noir, les intercommunalités du département choisi : ${INSTR.noms[+selT.value]}`;
    document.getElementById('mesureX').innerHTML=mesure(sx.value,sy.value)}
  const selN=document.getElementById('selN'),cA=document.getElementById('carteA'),cE=document.getElementById('carteE'),noteN=document.getElementById('noteN');
  const cR=document.getElementById('carteR');
  let selE=null;   // l'intercommunalité cliquée sur la carte, oubliée quand on change de département
  let selR=null;   // la région cliquée sur la carte des régions, oubliée quand on change de niveau
  const majCarte=async()=>{const i=+selI.value,k=+selT.value;
    try{await Promise.all([charger(i),chargerTous(SIX)])}catch(e){absent(cA);return}
    if(+selI.value!==i)return;const ind=INSTR.inds[i],clic=j=>{selE=null;selT.value=j;majCarte();majX()};
    // par intercommunalité ou par région si l'indicateur y est publié ; sinon la carte des départements, et on le dit
    const epci=selN.value==='epci',reg=selN.value==='reg'&&!!cR,dispo=!(epci||reg)||ind.niveaux.includes(selN.value);
    if(reg&&dispo){
      carteReg(cR,{i,vuR:selR,clic:c=>{selR=c;majCarte()}}).then(E=>{
        if(+selI.value!==i||selN.value!=='reg')return;
        cA.hidden=true;cE.hidden=true;cR.hidden=false;noteN.hidden=true;
        const lg=document.getElementById('legA');legende(lg,E);
        // le signal de Mayotte dans la légende, comme sous la carte des départements
        if(CAT.signal_mayotte)lg.insertAdjacentHTML('beforeend',`<span><i class="sigM" aria-hidden="true">!</i>${CAT.signal_mayotte}</span>`);
        const rep=`${E.ref_lib.toLowerCase()}, ${insec(E.ref_txt)}${u(ind)}`;
        document.getElementById('lectA').innerHTML='<b>Comment lire.</b> '+(E.type==='ecart'
          ?`Chaque région est comparée au repère (${rep}). Le gris marque un écart faible ou qui peut tenir au hasard. `
          :`Cinq groupes de régions, du plus bas au plus haut. Le gris d’encre décrit, il ne juge pas. Repère : ${rep}. `)+
          (selR?'':'Un clic sur une région la cerne et donne le lien vers sa fiche et ses rapports.');
        const kR=selR!=null?RG.k[selR]:null,L=kR!=null&&CAT.acces?pagesTerr('reg',selR):[],lien=l=>(L.find(x=>x[0]===l)||[])[1];
        const liensR=[['La fiche de la région',lien('La fiche')],['Rapport santé mentale',lien('Rapport santé mentale')],['Rapport santé',lien('Rapport santé')]].filter(x=>x[1]);
        document.getElementById('choixE').innerHTML=kR==null?'':
          `<b>${RG.noms[kR]}</b> : ${E.st[kR]?E.st[kR]:E.z&&E.z[kR]?E.z[kR]:insec(E.vt[kR])+u(ind)+(E.e[kR]?', '+insec(E.e[kR]):'')}. `+
          `<span class="choix-liens">${liensR.map(([l,h])=>`<a href="${h}">${l}&nbsp;→</a>`).join(' ')}</span>`;}).catch(()=>absent(cR));
    }else if(epci&&dispo){
      carteEpci(cE,{i,vu:k,vuE:selE,seulE:true,clic:(c,code)=>{selE=code;selT.value=K[c];majCarte();majX()}}).then(E=>{
        if(+selI.value!==i||selN.value!=='epci')return;
        cA.hidden=true;cE.hidden=false;if(cR)cR.hidden=true;noteN.hidden=true;legende(document.getElementById('legA'),E);
        // le repère nommé par le site à ce niveau (ensemble des intercommunalités, ou intercommunalité médiane)
        const rep=`${E.ref_lib.toLowerCase()}, ${insec(E.ref_txt)}${u(ind)}`;
        document.getElementById('lectA').textContent=(E.type==='ecart'
          ?`Chaque intercommunalité est comparée au repère (${rep}). Le gris marque un écart faible ou qui peut tenir au hasard. `
          :`Cinq groupes d’intercommunalités de même taille, du plus bas au plus haut. Le gris d’encre décrit, il ne juge pas. Repère : ${rep}. `)+
          (selE?'':'Un clic sur une intercommunalité la cerne et donne le lien vers sa fiche.');
        const kE=selE!=null?EP.k[selE]:null;
        document.getElementById('choixE').innerHTML=kE==null?'':
          `<b>${EP.idx.noms[kE]}</b> : ${E.st[kE]?E.st[kE]+(PETIT(E.st[kE])?', aucun écart n’est calculé sous 5':''):insec(E.vt[kE])+u(ind)+(E.e[kE]?', '+insec(E.e[kE]):'')}. <a href="${SITE}territoire/epci/${selE}.html">La fiche de l’intercommunalité&nbsp;→</a>`;}).catch(()=>absent(cE));
    }else{
      cA.hidden=false;cE.hidden=true;if(cR)cR.hidden=true;noteN.hidden=dispo;
      noteN.textContent=reg?'Cet indicateur n’est pas publié par région.':'Cet indicateur est publié par département seulement.';
      document.getElementById('choixE').innerHTML='';
      carte(cA,{ind,vu:k,clic});legende(document.getElementById('legA'),ind);
      document.getElementById('lectA').innerHTML='<b>Comment lire.</b> '+lecture(ind);   // comme sous chaque figure des questions (règle 2)
    }
    document.getElementById('srcA').innerHTML=SOURCE(ind);
    document.getElementById('aideA').innerHTML=(ind.aide?AIDE():'')+(ind.aide_v?AIDE_V():'');   // la ligne d'aide sous la carte, une seule fois
    // chaque figure renvoie à sa page : celle de l'indicateur, celle du département
    const pA=document.getElementById('pageA');pA.href=pageInd(ind);pA.textContent=ind.page?`La page de l’indicateur : ${ind.court||titre(ind)}`:`Le catalogue des ${CAT.total} indicateurs`;
    const fA=document.getElementById('ficheA');fA.href=pageFiche(k);fA.textContent=`La fiche : ${INSTR.noms[k]}`;
    document.getElementById('situerNom').textContent=`${INSTR.noms[k]} · ${titre(ind)}`;
    document.getElementById('situerChiffre').innerHTML=chiffre(ind,k,true);
    essaim(document.getElementById('essA'),{ind,vu:k,clic});
    document.getElementById('autresA').innerHTML=reperes(k,SIX.filter(id=>id!==ind.id).slice(0,4));
  };
  selI.addEventListener('change',majCarte);selT.addEventListener('change',()=>{selE=null;majCarte();majX()});majCarte();brancherChampI();
  selN.addEventListener('change',async()=>{selR=null;if(selN.value==='epci')await epciPret();
    [...selI.options].forEach(op=>{op.textContent=op.textContent.replace(/ \(par département\)$/,'');
      if(selN.value==='epci'&&!INSTR.inds[+op.value].niveaux.includes('epci'))op.textContent+=' (par département)'});majCarte()});

  const sc=[...document.querySelectorAll('.selC')];const def=CHOIX.comparer_dep;
  sc.forEach((s,i)=>{remplirDepartements(s,def[i]);s.addEventListener('change',majComp)});
  async function majComp(){const ks=sc.map(s=>+s.value);
    try{await chargerTous(LIGNES)}catch(e){absent(document.getElementById('compC'));return}
    document.getElementById('formesC').innerHTML=ks.map((k,i)=>`<span>${forme(i)}${INSTR.noms[k]}</span>`).join('');
    comparer(document.getElementById('compC'),{ks})}
  majComp();
  sx.addEventListener('change',majX);sy.addEventListener('change',majX);majX();
}

/* le sommaire par domaine et par thème est écrit par le gabarit, depuis le catalogue (portail.sommaire) */

/* ------- les repères de l'édition, en petits multiples ------- */
const NNB=' ';   // espace fine insécable, avant ; ? !
// les bornes, sans laisser un 0 seul : les départements sans inscrit sont comptés, les petits effectifs écartés du minimum
const motZero=ind=>ind.id.startsWith('prof:')?'aucun inscrit':ind.id.startsWith('lieux_')?'aucune structure':'valeur nulle';
function bornesT(ind){
  const ks=ind.v.map((v,k)=>[v,k]).filter(a=>a[0]!=null).sort((a,b)=>a[0]-b[0]);
  const z=ks.filter(a=>a[0]===0).length,sur=ks.filter(a=>a[0]>0&&!ind.st[a[1]]),hi=ks[ks.length-1][1];
  const haut=`${insec(ind.vt[hi])}${sym(ind)}`;
  if(z)return `${maj(ind.st[ks[0][1]]||motZero(ind))} dans ${z} ${z>1?'départements':'département'}${NNB}; jusqu’à ${haut}`;
  const lo=(sur[0]||ks[0])[1];
  return `De ${insec(ind.vt[lo])}${sym(ind)} à ${haut} selon les départements${sur.length&&sur[0][1]!==ks[0][1]?', hors petits effectifs':''}`;
}
// une ligne de sources sous les tuiles (décision du 10 décembre 2026) : nom court de chaque source et, pour un taux que
// le site calcule, la population de l'INSEE, lus dans le catalogue (source_courte, population) ; licence sans version,
// le détail et les dates sur la page des sources
function sourcesTuiles(g){
  const inds=TUILES.filter(id=>IDX[id]!=null).map(id=>INSTR.inds[IDX[id]]),uniq=a=>[...new Set(a.filter(Boolean))];
  const src=uniq(inds.map(i=>i.source_courte)),pop=inds.some(i=>i.population),lic=uniq(inds.map(i=>(i.licence||'').replace(/ \d\.\d\b.*$/,'')));
  if(!src.length)return;
  let p=g.parentNode.querySelector('.sources-reperes');if(!p){p=document.createElement('p');p.className='note sources-reperes';g.after(p)}
  const r=document.documentElement.dataset.racine||'';
  p.innerHTML=`Sources${NNB}: ${src.join(', ')}${pop?', INSEE (population)':''}.${lic.length?' '+lic.join(', ')+'.':''} Détail et dates${NNB}: <a href="${r}donnees-sources.html">sources des données</a>.`;
}
async function brancherTuiles(){
  const g=document.getElementById('tuilesE');if(!g)return;
  try{await chargerTous(TUILES)}catch(e){absent(g);return}
  g.innerHTML=TUILES.filter(id=>IDX[id]!=null).map(id=>{const ind=INSTR.inds[IDX[id]];
    const fr=ind.fr_txt,ul=uLigne(ind),trait=`${ind.ref_lib.toLowerCase()}, ${insec(ind.ref_txt)}${sym(ind)}`;
    // le grand nombre : la France pour une profession (comme l'accueil en ligne), sinon le repère du site, nommé
    const sous=fr?`${ul}, France entière`:ind.ref_type==='mediane_habitants'?`${ind.ref_lib.toLowerCase()} : la moitié des habitants vit plus près`:`${ul?ul+', ':''}${ind.ref_lib.toLowerCase()}`;
    return `<button class="tuileE" data-i="${IDX[id]}" type="button"><span class="nomT">${NOMT[id]||(ind.court||titre(ind)).split(', pour ')[0]}</span>
      <span class="valT">${insec(fr||ind.ref_txt)}${sym(ind)}</span><span class="uT">${sous}</span>
      <span class="essT"></span><span class="bornesT">${fr?`Trait : ${trait}<br>`:''}${bornesT(ind)}</span></button>`}).join('');
  sourcesTuiles(g);
  g.querySelectorAll('.tuileE').forEach(b=>{const ind=INSTR.inds[+b.dataset.i];essaim(b.querySelector('.essT'),{ind,petit:true});
    b.addEventListener('click',e=>{if(e.target.closest('circle'))return;const s=document.getElementById('selI');if(!s)return;s.value=b.dataset.i;s.dispatchEvent(new Event('change'));document.getElementById('usages').scrollIntoView({behavior:'smooth'})})});
}

/* ------- trois questions, figures publiées entre intercommunalités ------- */
// libellé posé au-dessus de son trait, détouré du fond pour que la grille ne le barre pas
const LIBF=()=>`font-size="13" fill="${css('--ink')}" stroke="${css('--bg')}" stroke-width="4" paint-order="stroke"`;
const ORD=i=>i===0?'1er':`${i+1}e`;
function escalier(el,id){
  el._id=id;if(!el._r){el._r=1;auSuivant(el,()=>escalier(el,el._id))}
  const W=el.clientWidth;if(!W)return;const e=QS.escalier[id],H=W>520?280:220,mb=28,mt=14,ml=30,mr=62;
  const max=Math.max(...e.v,e.ref)*1.16,y=v=>mt+(1-v/max)*(H-mb-mt),bw=(W-ml-mr)/10;let s='';
  // les barres grandissent ou rapetissent depuis leur hauteur d'avant quand on change de profession, comme dans Explorer
  const avant=el._W===W&&el._g?el._g:null,g={h:[],ly:[],ry:y(e.ref)};el._W=W;
  graduations(0,max,4).forEach(t=>{s+=`<line x1="${ml}" x2="${W-mr}" y1="${y(t)}" y2="${y(t)}" class="grillef"/><text x="${ml-6}" y="${y(t)+4}" text-anchor="end" class="tick">${fmtG(t)}</text>`});
  // comme l'escalier d'Explorer : couleur d'écart seulement hors de 0,8 à 1,25 fois l'ensemble (décision du 30 octobre 2026)
  const coulEs=v=>css(v<.8*e.ref?'--d1':v>1.25*e.ref?'--r3':'--d3');
  e.v.forEach((v,i)=>{const x0=ml+i*bw+2,h=y(0)-y(v),b=QS.bornes[i];g.h[i]=h;
    s+=`<path data-i="${i}" d="M${x0},${y(0)} v${-(h-3)} q0,-3 3,-3 h${bw-10} q3,0 3,3 v${h-3}z" fill="${coulEs(v)}" data-tip="${esc(`${ORD(i)} dixième de la population<br>intercommunalités au niveau de vie médian de ${insec(b[0].toLocaleString('fr-FR'))} à ${insec(b[1].toLocaleString('fr-FR'))}${NBSP}€<br><b>${nb(v)}</b> ${insec(e.unite)}`)}"/>`;
    s+=`<text x="${x0+(bw-4)/2}" y="${H-mb+16}" text-anchor="middle" class="tick">${i+1}</text>`;
    let ly=y(v)-6;if(ly+3>y(e.ref)-1&&ly-11<y(e.ref)+1)ly=y(e.ref)-5;  // jamais sur le pointillé de l’ensemble
    g.ly[i]=ly;s+=`<text data-v="${i}" x="${x0+(bw-4)/2}" y="${ly}" text-anchor="middle" font-size="${bw<34?10:12}" fill="${css('--ink')}" stroke="${css('--bg')}" stroke-width="3" paint-order="stroke">${nb(v)}</text>`});
  s+=`<line x1="${ml}" x2="${W-mr}" y1="${y(0)}" y2="${y(0)}" class="axe"/>`;
  s+=`<g class="ens"><line x1="${ml}" x2="${W-mr}" y1="${y(e.ref)}" y2="${y(e.ref)}" stroke="${css('--ink')}" stroke-width="1.5" stroke-dasharray="4 3"/>`;
  // calé sur le bord droit du dessin : posé à W − mr + 6, « Ensemble » en sortait de 2 px (contrôle du 8 décembre 2026)
  s+=`<text x="${W-1}" y="${y(e.ref)-3}" text-anchor="end" font-size="12" fill="${css('--ink')}">Ensemble</text><text x="${W-1}" y="${y(e.ref)+12}" text-anchor="end" font-size="12" fill="${css('--ink')}">${insec(e.ref_txt)}</text></g>`;
  el.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="${e.nom}, par dixième de la population classé selon le niveau de vie">${s}</svg><p class="axe-t">Dixième de la population, du plus modeste au plus aisé</p>`;bulles(el);
  el._g=g;if(avant&&avant!==g)grandir(el,avant,g);
  const a=e.v[0],z=e.v[9],c=e.conc;
  const sg=x=>(x>0?'+':x<0?'−':'')+Math.abs(x).toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2});
  const bo=x=>(x<0?'−':'')+Math.abs(x).toLocaleString('fr-FR',{minimumFractionDigits:2,maximumFractionDigits:2});
  const qui=`les ${e.court.toLowerCase()}`;
  const sens=!c?'':c[1]>0?`${qui} sont plus présents dans les territoires aisés, une association entre territoires, pas une cause`:c[2]<0?`${qui} sont plus présents dans les territoires modestes, une association entre territoires, pas une cause`:`${qui} ne sont ni plus ni moins présents selon le niveau de vie`;
  const gr=document.getElementById('grandeQ1');if(gr)gr.textContent=QX.grande||'';
  document.getElementById('resQ1').innerHTML=insec(QX.phrase_revenu[id]).replace(/ ([;:?])/g,NNB+'$1')+` Ensemble des intercommunalités, ${insec(e.ref_txt)}.`;
  document.getElementById('uQ1').textContent=`${e.court}, ${e.unite}`;
  document.getElementById('lireQ1').innerHTML=c?`L’indice de concentration résume en un nombre la répartition des professionnels entre territoires modestes et aisés. Il vaut 0 si les professionnels suivent la population, il est positif s’ils sont plus présents dans les territoires aisés et négatif s’ils le sont dans les territoires modestes${NNB}; il va de −1 à +1. Ici ${bo(c[0])}, fourchette à 95${NBSP}% de ${bo(c[1])} à ${bo(c[2])}.`:'';
}
function grandir(el,a,g){
  const D=matchMedia('(prefers-reduced-motion: reduce)').matches?250:480,E='cubic-bezier(.33,0,.2,1)',o={duration:D,easing:E,fill:'backwards'};
  el.querySelectorAll('path[data-i]').forEach(p=>{const i=+p.dataset.i,k=g.h[i]?a.h[i]/g.h[i]:1;if(!isFinite(k)||k===1)return;
    p.style.transformBox='fill-box';p.style.transformOrigin='center bottom';p.animate([{transform:`scaleY(${k})`},{transform:'none'}],o)});
  el.querySelectorAll('text[data-v]').forEach(t=>{const i=+t.dataset.v,d=a.ly[i]-g.ly[i];if(d)t.animate([{transform:`translateY(${d}px)`},{transform:'none'}],o)});
  const r=el.querySelector('.ens'),d=a.ry-g.ry;if(r&&d)r.animate([{transform:`translateY(${d}px)`},{transform:'none'}],o);
}
/* ------- formats d'Explorer (gabarits/explorer.js), pour écrire chaque chiffre comme la page ------- */
// signe moins typographique, comme d3 dans Explorer (relecture du 8 décembre 2026)
const FRN=(v,d)=>(v<0?'−':'')+Math.abs(v).toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d});
const e0=v=>insec(FRN(Math.round(v),0)),e1=v=>FRN(v,1);
const pcE=v=>v<.001&&v>0?'moins de 0,1'+NBSP+'%':insec(FRN(v*100,1)+' %');
const fdE=v=>v==null?'':Math.abs(v)<.995?FRN(v,2):Math.abs(v)>=999.95?e0(v):e1(v);
const fpE=v=>(v>=0?'+':'−')+FRN(Math.abs(v),1)+NBSP+'%';
// comme coherent() d'Explorer : valeurs écrites différentes, et la variation qu'on y lit à un point près de la vraie
const coherentE=(x,y,a,b)=>{const n=s=>+s.replace(/[\s  ]/g,'').replace('−','-').replace(',','.'),u=n(x),w=n(y);return x!==y&&(!u||!a||Math.abs((w/u-b/a)*100)<=1)};
const deAE=(a,b)=>{let x=fdE(a),y=fdE(b);for(let d=(Math.abs(a)<.995||Math.abs(b)<.995?3:2);!coherentE(x,y,a,b)&&a!==b&&d<=4;d++){x=FRN(a,d);y=FRN(b,d)}return `de ${x} à ${y}`};
const courtE=s=>s.replace(/ \(.*\)/,'').replace(/,.*/,'');
const capE=s=>s.charAt(0).toUpperCase()+s.slice(1);
const habE=n=>n>=1e6?e1(n/1e6)+' million'+(n>=2e6?'s':'')+' d’habitants':e0(Math.round(n/1e3)*1e3)+' habitants';
function axeY(lo,hi,n){const t=graduations(lo,hi,n);if(t[0]>lo)t.unshift(+(t[0]-(t[1]-t[0])).toFixed(10));if(t.at(-1)<hi)t.push(+(t.at(-1)+(t[1]-t[0])).toFixed(10));return t}

/* ------- 2. une profession sans l'autre : explorer.js, paires(), mêmes classes, couleurs, dixièmes et phrases ------- */
let QP,QPI={};
const PCOUL={a:'var(--d1, #B4380A)',b:'var(--r3, #3A3392)',aucun:'var(--d0, #6B1F02)',deux:'var(--d3, #ACAEB2)'};
const QPE={A:null,B:null};
const minP=p=>courtE(QP.profs[p]).toLowerCase();
function classeP(k,A,B){const r=QP.epci[k];if(!r)return null;const ha=r[QPI[A]]>0,hb=r[QPI[B]]>0;return ha&&hb?'deux':ha?'a':hb?'b':'aucun'}
async function paires(){
  const A=QPE.A,B=QPE.B,el=document.getElementById('figQ2');try{await epciPret()}catch(e){absent(el);return}
  const lib={a:`${minP(A)} mais aucun ${minP(B)}`,b:`${minP(B)} mais aucun ${minP(A)}`,aucun:'ni l’un ni l’autre',deux:'les deux professions'};
  const tot={deux:[0,0],a:[0,0],b:[0,0],aucun:[0,0]};let P=0;
  QP.epci.forEach((r,k)=>{const c=classeP(k,A,B);tot[c][0]++;tot[c][1]+=r[0];P+=r[0]});
  const part=c=>tot[c][1]/P,nI=c=>`${e0(tot[c][0])} intercommunalité${tot[c][0]>1?'s':''}`;
  document.getElementById('resQ2').innerHTML=`${capE(pcE(part('a')))} des habitants vivent dans une intercommunalité qui compte au moins un ${minP(A)} mais aucun ${minP(B)} déclaré (${nI('a')}), `+
    (tot.b[0]?`et ${pcE(part('b'))} dans la situation inverse (${nI('b')}).`:`et aucune intercommunalité ne compte un ${minP(B)} sans ${minP(A)}.`);
  const psy=[A,B].some(p=>/psychiatr/.test(p));
  document.getElementById('limQ2').innerHTML=`<span class="signal">!</span>Le répertoire situe chaque professionnel à l’adresse de la structure où il déclare exercer.`+
    (psy?` Un psychiatre peut consulter dans un centre médico-psychologique (CMP) sans y être déclaré, une intercommunalité sans psychiatre déclaré peut donc accueillir des consultations de psychiatrie.`:'')+
    ` Sources, Annuaire santé, extractions en libre accès du RPPS (data.gouv), INSEE, population et niveau de vie (Filosofi).`;
  // carte
  document.getElementById('titQ2a').textContent=`Intercommunalités selon la présence d’au moins un ${minP(A)} et d’au moins un ${minP(B)} déclarés`;
  if(!el._p){el.innerHTML=EP.svg;el._p=[...el.querySelectorAll('path[data-code]')];
    el._p.forEach(p=>{const k=EP.k[p.dataset.code];p.dataset.k=k;
      const tip=()=>{const r=QP.epci[k];return `<b>${EP.idx.noms[k]}</b><br>Habitants${NBSP}: ${e0(r[0])}<br>${courtE(QP.profs[QPE.A])}, déclarés${NBSP}: ${e0(r[QPI[QPE.A]])}<br>${courtE(QP.profs[QPE.B])}, déclarés${NBSP}: ${e0(r[QPI[QPE.B]])}`};
      p.addEventListener('mousemove',e=>montrer(e,tip()));p.addEventListener('mouseleave',cacher);
      p.addEventListener('pointerdown',e=>{if(e.pointerType!=='mouse')montrer(e,tip())})})}
  el.querySelector('svg').setAttribute('aria-label',document.getElementById('titQ2a').textContent);
  el._p.forEach(p=>p.style.fill=PCOUL[classeP(+p.dataset.k,A,B)]);
  const rare=c=>part(c)<.01?' class="rare"':'';
  document.getElementById('legQ2').innerHTML=['a','b','aucun','deux'].filter(c=>tot[c][0]).map(c=>`<span${rare(c)}><i style="background:${PCOUL[c]}"></i>${lib[c]}, ${nI(c)}</span>`).join('');
  document.getElementById('tabQ2').innerHTML=`<table class="tabTy"><thead><tr><th>Dans l’intercommunalité</th><th>Intercommunalités</th><th>Habitants</th><th>Part des habitants</th></tr></thead><tbody>`+
    ['a','b','aucun','deux'].map(c=>`<tr><td><i style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;background:${PCOUL[c]}"></i>${capE(lib[c])}</td><td>${e0(tot[c][0])}</td><td>${e0(tot[c][1])}</td><td>${pcE(part(c))}</td></tr>`).join('')+'</tbody></table>';
  // barres par dixième des intercommunalités
  const ordre=['a','b','aucun'].filter(c=>tot[c][0]);
  // même ordre de départ qu'Explorer (Object.keys), qui départage les ex aequo du tri stable
  const ix=QP.ordre_js.filter(k=>QP.rv[k]!=null).sort((x,y)=>QP.rv[x]-QP.rv[y]);
  const dec=[...Array(10)].map((_,i)=>{const g=ix.filter((k,j)=>Math.floor(j*10/ix.length)===i),t={deux:0,a:0,b:0,aucun:0};let p=0;
    g.forEach(k=>{t[classeP(k,A,B)]+=QP.epci[k][0];p+=QP.epci[k][0]});return {i,n:g.length,p,parts:Object.fromEntries(Object.entries(t).map(([c,v])=>[c,v/p]))}});
  document.getElementById('titQ2b').textContent=`Part des habitants à qui il manque au moins l’une des deux professions dans leur intercommunalité, par dixième des intercommunalités selon ${QP.article}`;
  document.getElementById('legQ2b').innerHTML=ordre.map(c=>`<span${rare(c)}><i style="background:${PCOUL[c]}"></i>${lib[c]}, ${pcE(part(c))} des habitants</span>`).join('');
  QPE.dec=dec;QPE.ordre=ordre;QPE.lib=lib;barresQ2();
  const rares=ordre.filter(c=>part(c)<.01);
  document.getElementById('lireQ2').innerHTML=`<b>Comment lire.</b> Sur la carte, chaque intercommunalité reçoit une couleur selon que les deux professions y comptent au moins un professionnel déclaré dans le répertoire RPPS, ou non${NNB}; l’outre-mer est en médaillons. Une profession absente ne veut pas dire que les habitants n’y ont pas accès, le professionnel le plus proche peut exercer dans l’intercommunalité voisine. Les barres réunissent les intercommunalités par dixième, rangées selon ${QP.article}, 10${NBSP}% des intercommunalités chacune, et donnent la part de leurs habitants à qui il manque au moins l’une des deux professions. Le reste de chaque barre, jusqu’à 100${NBSP}%, correspond aux habitants qui ont les deux, ${pcE(part('deux'))} pour la France entière.`+
    (rares.length?` ${rares.length>1?'Les situations':'La situation'} ${rares.map(c=>`«${NBSP}${lib[c]}${NBSP}»`).join(' et ')} ${rares.length>1?'concernent':'concerne'} moins de 1${NBSP}% des habitants, trop peu pour se voir sur les barres${NNB}; ${rares.length>1?'elles restent':'elle reste'} dans la légende.`:'')+
    ` Les deux professions ne sont jamais additionnées.`;
}
function barresQ2(){
  const el=document.getElementById('figQ2b');if(!el._r){el._r=1;auSuivant(el,barresQ2)}
  const W=el.clientWidth;if(!W||!QPE.dec)return;const {dec,ordre,lib}=QPE,H=Math.round(Math.min(400,Math.max(260,W*.75))),m={t:22,r:6,b:26,l:44};
  const ymax=Math.max(.05,Math.max(...dec.map(d=>ordre.reduce((s,c)=>s+d.parts[c],0)))*1.12),tk=axeY(0,ymax,4),Y=tk.at(-1);
  const y=v=>m.t+(1-v/Y)*(H-m.t-m.b),bw=(W-m.l-m.r)/10,pad=bw*.22;let s='';
  tk.forEach(t=>{s+=`<line x1="${m.l}" x2="${W-m.r}" y1="${y(t)}" y2="${y(t)}" class="grillef"/><text x="${m.l-6}" y="${y(t)+4}" text-anchor="end" class="tick">${insec(FRN(t*100,0)+' %')}</text>`});
  dec.forEach(d=>{const x0=m.l+d.i*bw+pad/2,w=bw-pad;let y0=0,g='';
    ordre.forEach((c,j)=>{const v=d.parts[c];if(!v)return;const h=Math.max(0,y(y0)-y(y0+v)-(y0?2:0));g+=`<rect x="${x0}" width="${w}" y="${y(y0+v)}" height="${h}" rx="2" style="fill:${PCOUL[c]}"/>`;y0+=v});
    const tip=`<b>${ORD(d.i)} dixième, ${e0(d.n)} intercommunalités</b>`+ordre.map(c=>`<br><i style="display:inline-block;width:9px;height:9px;background:${PCOUL[c]};margin-right:5px"></i>${lib[c]}${NBSP}: ${pcE(d.parts[c])}`).join('');
    s+=`<g data-tip="${esc(tip)}"><rect x="${m.l+d.i*bw}" width="${bw}" y="${m.t}" height="${H-m.t-m.b}" fill="transparent"/>${g}</g>`;
    s+=`<text x="${x0+w/2}" y="${y(y0)-5}" text-anchor="middle" font-size="12" fill="${css('--ink')}">${insec(FRN(y0*100,0)+' %')}</text>`;
    s+=`<text x="${x0+w/2}" y="${H-m.b+17}" text-anchor="middle" class="tick">${d.i+1}</text>`});
  el.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="${esc(document.getElementById('titQ2b').textContent)}">${s}</svg><p class="axe-t">Dixièmes des intercommunalités, ${QP.sens}</p>`;bulles(el);
}

/* ------- 3. trajectoires : explorer.js, trajectoires(), cinq groupes de départements selon le niveau de vie médian ------- */
// palette du site, du corail des plus modestes à l'indigo des plus aisés par le gris du milieu (--k1 à --k5, style.css),
// chaque courbe nommée à son extrémité, en noms courts au téléphone (décision du 12 décembre 2026, sur captures,
// prototypes/gris_niveau_vie_2026-12-11/, qui remplace le gris d'encre du 10 décembre, illisible)
let QT;const K_R={1:'#6B1F02',2:'#B4380A',3:'#ACAEB2',4:'#5D5DBF',5:'#1F1A5A'};
const coulT=i=>`var(--k${i+1}, ${K_R[i+1]})`;
const nomCourtT=(i,etroit)=>(etroit?['modestes','2e','milieu','4e','aisés']:[QT.bas,'2e groupe','groupe du milieu','4e groupe',QT.haut])[i];
const nomG=i=>i===0?QT.bas:i===4?QT.haut:['','deuxième groupe','groupe du milieu','quatrième groupe'][i];
const nomGL=i=>i===0||i===4?'départements '+nomG(i):nomG(i);
const SOURCES_T={ADELI:'série tirée du répertoire ADELI, qui s’arrête en 2024 et compte les actifs occupés de moins de 62 ans, avec des effectifs plus élevés que le RPPS pour la même profession'};
const uniteT=p=>QT.profs[p].fac===1e5?'pour 100 000 habitants':'pour 10 000 habitants';
const QTP=['psychiatre','psychologue'];let QTM='base';
function seriesT(p){return [0,1,2,3,4].map(i=>{const pts=QT.annees.map((a,j)=>({a,d:QT.profs[p].series[i][j]})),b=pts.find(q=>q.d!=null);
  pts.forEach(q=>q.v=q.d==null||!b?null:(QTM==='base'?q.d/b.d*100:q.d));return {i,nom:nomG(i),couleur:coulT(i),fort:i===0||i===4,pts}})}
function panneauT(el,p){
  if(!el._r){el._r=1;auSuivant(el,()=>panneauT(el,el._p))}el._p=p;
  const W=el.clientWidth;if(!W)return;const S=seriesT(p),A=QT.annees,base=QTM==='base',etroit=W<460;
  const lab=sr=>{const q=[...sr.pts].reverse().find(q=>q.v!=null);return `${base?e1(q.v):fdE(q.v)}${q.a<A.at(-1)?` (${q.a})`:''}${NBSP+NBSP+nomCourtT(sr.i,etroit)}`};
  const H=etroit?240:280,m={t:10,r:Math.ceil(Math.max(...S.map(sr=>lab(sr).length))*6.9)+28,b:26,l:40};
  const tous=S.flatMap(s=>s.pts.map(q=>q.v)).filter(v=>v!=null),lo=Math.min(...tous),hi=Math.max(...tous),pad=(hi-lo)*.08||1;
  const tk=axeY(base?Math.min(lo-pad,98):0,base?Math.max(hi+pad,102):hi+pad,4),y0=tk[0],y1=tk.at(-1);
  const x=a=>m.l+(a-A[0])/(A.at(-1)-A[0])*(W-m.l-m.r),y=v=>m.t+(1-(v-y0)/(y1-y0))*(H-m.t-m.b);let s='';
  tk.forEach(t=>{s+=`<line x1="${m.l}" x2="${W-m.r}" y1="${y(t)}" y2="${y(t)}" class="grillef"/><text x="${m.l-6}" y="${y(t)+4}" text-anchor="end" class="tick">${base?e0(t):(y1<5?e1(t):e0(t))}</text>`});
  A.forEach((a,j)=>{if(etroit?j%5===0:j%2===0)s+=`<text x="${x(a)}" y="${H-8}" text-anchor="middle" class="tick">${a}</text>`});
  S.forEach(sr=>{const d=sr.pts.filter(q=>q.v!=null).map((q,j)=>`${j?'L':'M'}${x(q.a).toFixed(1)},${y(q.v).toFixed(1)}`).join('');
    s+=`<path d="${d}" fill="none" stroke="${sr.couleur}" stroke-width="${sr.fort?2.4:1.8}" stroke-linejoin="round"/>`});
  const fins=S.map(sr=>{const q=[...sr.pts].reverse().find(q=>q.v!=null);return {sr,y:y(q.v),v:q.v,a:q.a}}).sort((a,b)=>a.y-b.y);
  for(let j=1;j<fins.length;j++)if(fins[j].y-fins[j-1].y<17)fins[j].y=fins[j-1].y+17;
  const fx=Math.max(...fins.map(f=>x(f.a)));
  fins.forEach(f=>{s+=`<line x1="${fx+6}" x2="${fx+16}" y1="${f.y}" y2="${f.y}" stroke="${f.sr.couleur}" stroke-width="3"/><text x="${fx+20}" y="${f.y+4}" font-size="12" fill="${css('--ink')}"${f.sr.fort?' font-weight="600"':''}>${lab(f.sr)}</text>`});
  s+=`<line class="cur" x1="0" x2="0" y1="${m.t}" y2="${H-m.b}" stroke="${css('--muted')}" stroke-dasharray="2 3" style="display:none"/>`;
  s+=`<rect class="zone" x="${m.l}" y="0" width="${W-m.l-m.r}" height="${H}" fill="transparent"/>`;
  el.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="Évolution de la densité des ${courtE(QT.profs[p].libelle).toLowerCase()} par groupe de départements">${s}</svg>`;
  const svg=el.querySelector('svg'),cur=svg.querySelector('.cur');
  svg.querySelector('.zone').addEventListener('mousemove',ev=>{const r=svg.getBoundingClientRect(),mx=ev.clientX-r.left;
    let k=0;A.forEach((a,j)=>{if(Math.abs(x(a)-mx)<Math.abs(x(A[k])-mx))k=j});
    cur.style.display='';cur.setAttribute('x1',x(A[k]));cur.setAttribute('x2',x(A[k]));
    montrer(ev,`<b>${A[k]}</b>`+[...S].reverse().map(sr=>`<br><i style="display:inline-block;width:12px;height:2px;background:${sr.couleur};vertical-align:3px;margin-right:5px"></i>${nomGL(sr.i)}${NBSP}: ${sr.pts[k].v==null?'non connu':(base?e1(sr.pts[k].v):fdE(sr.pts[k].v))}`).join(''))});
  svg.querySelector('.zone').addEventListener('mouseleave',()=>{cur.style.display='none';cacher()});
}
function trajectoiresQ(){
  document.getElementById('legQ3').innerHTML=[0,1,2,3,4].map(i=>`<span><i style="background:${coulT(i)};height:3px;vertical-align:3px"></i>${nomGL(i)}</span>`).join('');
  const txt=QTP.map(p=>{const S=seriesT(p),b=S[0].pts.filter(q=>q.d!=null),h=S[4].pts.filter(q=>q.d!=null),n=courtE(QT.profs[p].libelle);
    return `${n}, de ${b[0].a} à ${b.at(-1).a}, la densité est passée ${deAE(b[0].d,b.at(-1).d)} ${uniteT(p)} dans les départements ${QT.bas} (${fpE((b.at(-1).d/b[0].d-1)*100)}), et ${deAE(h[0].d,h.at(-1).d)} dans les départements ${QT.haut} (${fpE((h.at(-1).d/h[0].d-1)*100)}). L’écart entre ces deux groupes est passé ${deAE(h[0].d-b[0].d,h.at(-1).d-b.at(-1).d)} ${uniteT(p)}.`});
  document.getElementById('resQ3').innerHTML=insec(txt[0])+'<br>'+insec(txt[1]);
  QTP.forEach((p,j)=>{const S=seriesT(p),deb=S[0].pts.find(q=>q.d!=null).a;
    document.getElementById(j?'titQ3b':'titQ3a').innerHTML=`${courtE(QT.profs[p].libelle)}<span class="u">${QTM==='base'?`base 100 en ${deb}`:uniteT(p)}</span>`;
    panneauT(document.getElementById(j?'figQ3b':'figQ3a'),p)});
  document.getElementById('lireQ3').innerHTML=`<p class="lire-court"><b>Comment lire.</b> Les départements sont rangés selon ${QT.article} de leurs habitants puis réunis en cinq groupes d’autant de départements${NNB}; chaque courbe suit la densité d’un groupe, ${QTM==='base'?'ramenée à 100 la première année pour comparer les évolutions':'pour 10 000 habitants'}.</p>`;
  const srcs=[...new Set(QTP.map(p=>QT.profs[p].source))].filter(s=>SOURCES_T[s]);
  document.getElementById('limQ3').innerHTML=`<span class="signal">!</span>`+srcs.map(s=>`${capE(QTP.filter(p=>QT.profs[p].source===s).map(p=>courtE(QT.profs[p].libelle).toLowerCase()).join(', '))}, ${SOURCES_T[s]}.`).join(' ')+
    ` La DREES compte chaque professionnel une fois, dans le département de son activité la plus récente, ce qui diffère des comptages par lieu d’exercice du reste du site. Mayotte est exclue. Sources, DREES, démographie des professionnels de santé, INSEE, estimations de population et Filosofi.`;
}

/* ------- 4. concentration : l'indice de Gini, et la part des habitants sans aucun inscrit dans leur intercommunalité ------- */
const NOMBRES=['','une','deux','trois','quatre','cinq','six','sept','huit','neuf','dix'];
function points(el,L,val,max,fmt,grad,tip,aria){
  const W=el.clientWidth;if(!W)return;const lh=40,H=L.length*lh+26,x=v=>6+v/max*(W-56);let s='';
  grad.forEach(([t,l])=>{s+=`<line x1="${x(t)}" x2="${x(t)}" y1="0" y2="${H-22}" class="grillef"/><text x="${x(t)}" y="${H-6}" text-anchor="${t===0?'start':'middle'}" class="tick">${l}</text>`});
  L.forEach((g,i)=>{const cy=i*lh+30,v=val(g);s+=`<text x="0" y="${cy-10}" ${LIBF()}>${g.court||g.lib}</text>`;
    s+=`<line x1="${x(0)}" x2="${x(v)}" y1="${cy}" y2="${cy}" stroke="${css('--line-fort')}"/><circle cx="${x(v)}" cy="${cy}" r="5.5" fill="${css('--point')}" stroke="${css('--bg')}" stroke-width="1.5" data-tip="${esc(tip(g))}"/>`;
    s+=`<text x="${x(v)+10}" y="${cy+4}" font-size="12" fill="${css('--muted')}">${fmt(v)}</text>`});
  el.innerHTML=`<svg width="${W}" height="${H}" role="img" aria-label="${aria}">${s}</svg>`;bulles(el);
}
function concentrationQ(){
  const a=document.getElementById('figQ4a'),b=document.getElementById('figQ4b');
  if(!a._r){a._r=1;auSuivant(a,concentrationQ)}
  const L=[...QS.gini].sort((x,y)=>y.gini-x.gini),tip=g=>`<b>${g.court}</b><br>indice de Gini ${rho(g.gini)}, répartition ${g.phrase}<br>${g.zero===0?'chaque intercommunalité en compte au moins un':`${pcE(g.zero)} des habitants vivent dans une intercommunalité sans aucun inscrit`}`;
  points(a,L,g=>g.gini,.8,rho,[0,.2,.4,.6,.8].map(t=>[t,fmtG(t)]),tip,'Indice de Gini de la répartition entre intercommunalités, par profession');
  const mz=Math.max(...L.map(g=>g.zero)),pas=mz>.3?.1:.05,mx=Math.ceil(mz/pas)*pas,gr=[];for(let t=0;t<=mx+1e-9;t+=pas)gr.push([t,insec(FRN(t*100,0)+' %')]);
  points(b,L,g=>g.zero,mx,v=>v===0?'aucun habitant':pcE(v),gr,tip,'Part des habitants dont l’intercommunalité ne compte aucun inscrit, par profession');
  const g0=L[0],g1=L.at(-1),z=[...L].sort((x,y)=>y.zero-x.zero)[0];
  document.getElementById('resQ4').innerHTML=`Parmi ces ${NOMBRES[L.length]||L.length} professions, les ${g0.court.toLowerCase()} sont les plus inégalement répartis entre intercommunalités (indice de Gini ${rho(g0.gini)}, répartition ${g0.phrase}), les ${g1.court.toLowerCase()} les moins (${rho(g1.gini)}, répartition ${g1.phrase}).`;
  document.getElementById('lireQ4').innerHTML=`<b>Comment lire.</b> L’indice de Gini vaudrait 0 si toutes les intercommunalités avaient la même densité${NNB}; il se rapproche de 1 quand les professionnels se regroupent en peu d’endroits. À droite, la part des habitants dont l’intercommunalité ne compte aucun inscrit de la profession, ${pcE(z.zero)} pour les ${z.court.toLowerCase()}. Une profession peu nombreuse laisse plus d’intercommunalités sans aucun inscrit, ce qui élève l’indice.${(nz=>nz.length?` Pour ${nz.length>1?nz.slice(0,-1).join(', ')+' et '+nz.at(-1):nz[0]}, chaque intercommunalité compte au moins un inscrit.`:'')(L.filter(g=>g.zero===0).map(g=>'les '+g.court.toLowerCase()))} Les professions ne s’additionnent pas.`;
}

const PROCHE={lieu_cmp_adultes:'du plus proche CMP (centre médico-psychologique) pour adultes',lieu_cmp_enfants:'du plus proche CMP (centre médico-psychologique) pour enfants et adolescents',
  lieu_cattp:'du plus proche CATTP (centre d’accueil thérapeutique à temps partiel)',lieu_hdj_psy_adultes:'de l’hôpital de jour en psychiatrie pour adultes le plus proche',
  lieu_hdj_psy_enfants:'de l’hôpital de jour en psychiatrie pour enfants et adolescents le plus proche',lieu_hc_psy_adultes:'du plus proche lieu d’hospitalisation complète en psychiatrie pour adultes',
  lieu_cmpp:'du plus proche CMPP (centre médico-psycho-pédagogique)',lieu_camsp:'du plus proche CAMSP (centre d’action médico-sociale précoce)',
  lieu_csapa:'du plus proche CSAPA (centre de soins, d’accompagnement et de prévention en addictologie)',lieu_urgences:'du plus proche service d’urgences'};
/* ------- 5. distances : distance médiane, et part des habitants à plus de 20 km ------- */
function distancesQ(){
  const a=document.getElementById('figQ5a'),b=document.getElementById('figQ5b');
  if(!a._r){a._r=1;auSuivant(a,distancesQ)}
  const L=[...QS.dist].sort((x,y)=>x.med-y.med),court=t=>t.lib.split(',')[0],tip=d=>`<b>${d.lib}</b><br>la moitié des habitants vit à moins de ${nb(d.med)}${NBSP}km<br>${pcE(d.p20)} à plus de 20${NBSP}km, ${pcE(d.p30)} à plus de 30${NBSP}km`;
  const max=Math.ceil(Math.max(...L.map(d=>d.med))/2)*2,gr=[];for(let t=0;t<=max;t+=2)gr.push([t,t+(t===max?NBSP+'km':'')]);
  points(a,L,d=>d.med,max,nb,gr,tip,'Distance médiane des habitants à la structure la plus proche, par type');
  const mp=Math.max(...L.map(d=>d.p20)),pas=mp>.3?.1:.05,mx=Math.ceil(mp/pas)*pas,g2=[];for(let t=0;t<=mx+1e-9;t+=pas)g2.push([t,insec(FRN(t*100,0)+' %')]);
  points(b,L,d=>d.p20,mx,pcE,g2,tip,'Part des habitants à plus de 20 km de la structure la plus proche, par type');
  const x=L[0],z=L.at(-1),zp=[...L].sort((p,q)=>q.p20-p.p20)[0];
  document.getElementById('resQ5').innerHTML=`La moitié des habitants vit à moins de ${nb(x.med)}${NBSP}km ${PROCHE[x.id]}${NNB}; à l’autre bout, la moitié vit à plus de ${nb(z.med)}${NBSP}km ${PROCHE[z.id]}.`;
  document.getElementById('lireQ5').innerHTML=`<b>Comment lire.</b> À gauche, la distance sous laquelle vit la moitié des habitants, jusqu’à la structure la plus proche de chaque type${NNB}; à droite, la part de ceux qui vivent à plus de 20${NBSP}km, ${pcE(zp.p20)} pour les ${court(zp)}${zp.lib.includes(', ')?' ('+zp.lib.split(', ')[1]+')':''}. Distances à vol d’oiseau, pour tous les habitants quel que soit leur âge, France entière${NNB}; ce ne sont pas des temps de trajet.`;
}

/* ------- 6. profils de territoires : explorer_typologie.js, mêmes groupes, noms, couleurs et indices ------- */
let QY;const PAL_T=['#B473A4','#2E672F','#998E3B','#3F8C93','#564D8F','#8C8270'];
const coulTy=c=>`var(--c${(c-1)%6+1}, ${PAL_T[(c-1)%6]})`;
function lumH(h){h=h.replace('#','');const c=[0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255).map(v=>v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4));return .2126*c[0]+.7152*c[1]+.0722*c[2]}
const contr=(a,b)=>{const x=lumH(a),y=lumH(b);return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)};
function caseTy(v){const pal=['--d1','--d2','--d3','--d4','--d6'].map(css),s=[50,80,125,200];let i=0;while(i<s.length&&v>=s[i])i++;
  const f=pal[i]||'#888888',t=contr(f,'#14161B')>=contr(f,'#F4F4F7')?'#14161B':'#F4F4F7';return `background:${f};color:${t}`}
// écart en tête du nom (« Territoires environ 7 fois moins dotés que toutes les intercommunalités réunies… »,
// pipeline/lecture.py, noms_classes), « plutôt » compris
const enTete=x=>x.nom.match(/^Territoires (?:plutôt )?(environ .+?) (moins|mieux) dotés que /);
async function typologieQ(){
  const el=document.getElementById('figQ6');try{await epciPret()}catch(e){absent(el);return}
  const nom=c=>QY.classes.find(x=>x.c===c).nom,moy=x=>{const v=QY.profs.map(p=>p[1][QY.classes.indexOf(x)]).filter(z=>z!=null);return v.reduce((s,z)=>s+Math.log(z),0)/v.length},CLS=[...QY.classes].sort((a,b)=>moy(a)-moy(b)),ecartC=x=>{const t=enTete(x);if(t)return capE(`${t[1]}${/%$/.test(t[1])?' de':''} ${t[2]==='mieux'?'plus':'moins'}`);const m=x.nom.match(/\((environ [^)]*?) que /);return m?capE(m[1]):`Groupe ${x.c}`};
  if(!el._p){el.innerHTML=EP.svg;el._p=[...el.querySelectorAll('path[data-code]')];
    el._p.forEach(p=>{const k=EP.k[p.dataset.code],c=QY.classe[k];p.dataset.k=k;p.style.fill=c?coulTy(c):'var(--nodata)';
      const tip=`<b>${EP.idx.noms[k]}</b><br>${c?`groupe «${NBSP}${nom(c)}${NBSP}»`:'hors des groupes'}`;
      p.addEventListener('mousemove',e=>montrer(e,tip));p.addEventListener('mouseleave',cacher);
      p.addEventListener('pointerdown',e=>{if(e.pointerType!=='mouse')montrer(e,tip)})});
    el.querySelector('svg').setAttribute('aria-label','Groupes d’intercommunalités selon le profil de leur offre de santé mentale')}
  document.getElementById('legQ6').innerHTML=CLS.map(x=>`<li><i style="background:${coulTy(x.c)}"></i><span>${enTete(x)?'':`<b>${ecartC(x)}.</b> `}${nom(x.c)}<small>${e0(x.territoires)} intercommunalités, ${habE(x.population)}</small></span></li>`).join('');
  document.getElementById('tabQ6').innerHTML=`<table class="tabTy"><thead><tr><th>Profession</th>${CLS.map(x=>`<th><i style="background:${coulTy(x.c)}"></i>${ecartC(x)}</th>`).join('')}</tr></thead><tbody>`+
    `<tr class="muet"><td>Intercommunalités</td>${CLS.map(x=>`<td>${e0(x.territoires)}</td>`).join('')}</tr>`+
    `<tr class="muet"><td>Habitants</td>${CLS.map(x=>`<td>${e1(x.population/1e6)}${NBSP}million${x.population>=2e6?'s':''}</td>`).join('')}</tr>`+
    QY.profs.map(([l,v])=>`<tr><td>${l}</td>${CLS.map(k=>v[QY.classes.indexOf(k)]).map(x=>x==null?'<td></td>':`<td style="${caseTy(x)}">${e0(x)}</td>`).join('')}</tr>`).join('')+`</tbody></table>`+
    `<p class="note">Indice 100 pour toutes les intercommunalités réunies${NNB}; sous 80 en corail, au-dessus de 125 en indigo, comme les écarts de la carte.</p>`;
  const gros=[...QY.classes].sort((a,b)=>b.population-a.population)[0];
  document.getElementById('resQ6').innerHTML=`On distingue ${NOMBRES[QY.classes.length]} groupes d’intercommunalités. Le plus peuplé, «${NBSP}${gros.nom}${NBSP}», réunit ${habE(gros.population)}.`+(QY.acp.silhouette<.25?' Les groupes sont peu séparés, ils découpent un continuum plutôt que des types bien distincts.':'');
  const a=QY.acp;
  document.getElementById('lireQ6').innerHTML=`<b>Comment lire.</b> Groupes construits à partir des densités de l’offre de santé mentale (${QY.profs.map(p=>p[0]).join(', ').toLowerCase()}). Analyse en composantes principales sur le logarithme des densités, centrées et réduites, puis k-moyennes sur les mêmes données${NNB}; ${a.classes} groupes, choisis par la silhouette moyenne (${rho(a.silhouette)}), qui réunissent ${Math.round(a.inertie_classes*100)}${NBSP}% des différences entre intercommunalités. Les groupes décrivent des territoires, ils ne disent rien d’une cause.`;
}

/* ------- les onglets ------- */
const DESSIN_Q={1:()=>escalier(document.getElementById('figQ1'),document.getElementById('selQ1').value),2:()=>{paires();barresQ2()},3:trajectoiresQ,4:concentrationQ,5:distancesQ,6:typologieQ};
function ouvrirQ(n,focus){
  document.querySelectorAll('.onglets [role=tab]').forEach(b=>{const oui=b.id==='qo'+n;b.setAttribute('aria-selected',oui);b.tabIndex=oui?0:-1;if(oui){const o=b.parentNode;o.scrollLeft=Math.max(0,b.offsetLeft-o.offsetLeft-24)}if(oui&&focus)b.focus()});
  document.querySelectorAll('.qpan').forEach(p=>{const oui=p.id==='qp'+n;p.hidden=!oui;if(oui){p.classList.remove('entre');void p.offsetWidth;p.classList.add('entre')}});DESSIN_Q[n]();
  placerCurseur();dessinerB(document.getElementById('qp'+n));
  const o=document.querySelector('.onglets');if(o&&o.classList.contains('joue')){o.querySelectorAll('.piste i').forEach(i=>{i.style.animation='none';void i.offsetWidth;i.style.animation=''})}
}
/* les onglets s'animent de trois façons à la fois (A, B et C de la maquette, validés ensemble) : le repère glisse d'un
   onglet à l'autre, la figure ouverte se dessine, chaque onglet porte une vignette tirée de sa figure */
function placerCurseur(){
  const o=document.querySelector('.onglets'),c=o&&o.querySelector('.curseur'),b=o&&o.querySelector('[aria-selected=true]');if(!c||!b)return;
  c.style.width=b.offsetWidth+'px';c.style.transform=`translateX(${b.offsetLeft}px)`;
}
// B : les marques de la figure entrent l'une après l'autre (barres qui montent, points qui paraissent, traits qui se tracent, carte qui se colore)
function dessinerB(pan){
  if(!pan)return;
  setTimeout(()=>{
    const calme=matchMedia('(prefers-reduced-motion: reduce)').matches,D=calme?250:600,E='cubic-bezier(.2,.7,.2,1)';
    pan.querySelectorAll('figure svg, .qfigs svg').forEach(svg=>{
      const ms=[...svg.querySelectorAll('rect,circle,path,polyline')].filter(m=>!m.closest('defs,pattern,clipPath,mask')&&!/grillef|axe|tick/.test(m.getAttribute('class')||''));
      const n=ms.length;if(!n)return;
      ms.forEach((m,i)=>{const d=calme?0:Math.round(i/n*500),bb=m.getBBox?m.getBBox():{width:0,height:0},t=m.tagName;
        m.style.transformBox='fill-box';
        if(t==='rect'&&bb.width>bb.height*1.6&&bb.width<svg.clientWidth*.95){m.style.transformOrigin='left center';m.animate([{transform:'scaleX(0)'},{transform:'scaleX(1)'}],{duration:D,delay:d,easing:E,fill:'backwards'})}
        else if(t==='rect'&&bb.height<svg.clientHeight*.95){m.style.transformOrigin='center bottom';m.animate([{transform:'scaleY(0)'},{transform:'scaleY(1)'}],{duration:D,delay:d,easing:E,fill:'backwards'})}
        else if(t==='circle'){m.style.transformOrigin='center';m.animate([{opacity:0,transform:'scale(.3)'},{opacity:1,transform:'scale(1)'}],{duration:D,delay:d,easing:E,fill:'backwards'})}
        else if((t==='polyline'||t==='path')&&getComputedStyle(m).fill==='none'&&m.getTotalLength){const L=m.getTotalLength();m.animate([{strokeDasharray:L,strokeDashoffset:L},{strokeDasharray:L,strokeDashoffset:0}],{duration:D*1.6,delay:d,easing:E,fill:'backwards'})}
        else m.animate([{opacity:0},{opacity:1}],{duration:D,delay:d,easing:'ease-out',fill:'backwards'})});
    });
  },60);
}
/* les six questions défilent seules, un tour, tant que l'on n'a rien touché ; pause sous la souris, au clavier et hors de l'écran */
function defilerQ(){
  const o=document.querySelector('.onglets'),sec=document.getElementById('questions'),bt=document.getElementById('defil');
  if(!o)return;   // le défilement n'est pas un mouvement : il reste, seul le glissé du panneau s'efface si le système demande moins d'animations
  const tabs=[...o.querySelectorAll('[role=tab]')];let vu=1,dedans=false,visible=false;
  const pause=()=>o.classList.toggle('pause',dedans||!visible);
  const arreter=()=>{o.classList.remove('joue','pause');bt.hidden=true;sec.removeEventListener('pointerdown',parUtilisateur,true);sec.removeEventListener('keydown',parUtilisateur,true);sec.removeEventListener('change',parUtilisateur,true)};
  function parUtilisateur(e){if(e.target!==bt)arreter()}
  o.classList.add('joue');bt.hidden=false;bt.addEventListener('click',arreter);
  sec.addEventListener('pointerdown',parUtilisateur,true);sec.addEventListener('keydown',parUtilisateur,true);sec.addEventListener('change',parUtilisateur,true);
  sec.addEventListener('mouseenter',()=>{dedans=true;pause()});sec.addEventListener('mouseleave',()=>{dedans=false;pause()});
  sec.addEventListener('focusin',e=>{if(e.target!==bt){dedans=true;pause()}});sec.addEventListener('focusout',()=>{dedans=false;pause()});
  new IntersectionObserver(es=>{visible=es[0].isIntersecting;pause()},{threshold:.35}).observe(sec);
  o.addEventListener('animationend',e=>{if(e.animationName!=='acc-remplir'||!o.classList.contains('joue')||!e.target.closest('[aria-selected=true]'))return;
    const i=tabs.findIndex(b=>b.getAttribute('aria-selected')==='true')+1;
    if(i>=tabs.length){ouvrirQ(numQ(tabs[0]));arreter();return}   // un tour complet, puis la première question reste ouverte
    vu++;ouvrirQ(numQ(tabs[i]))});
}
/* C : la vignette de chaque onglet, tirée des valeurs de la figure qu'il ouvre (questions.json, « vignettes ») */
function vignette(V){
  const v=V.v,f=(x,d=1)=>x.toFixed(d);let s='';
  if(V.forme==='barres'){const m=Math.max(...v)||1,bw=100/v.length;
    v.forEach((x,i)=>{const h=Math.max(1,x/m*30);s+=`<rect class="v${x===m?' fort':''}" x="${f(i*bw+1)}" y="${f(32-h)}" width="${f(bw-3)}" height="${f(h)}"/>`})}
  else if(V.forme==='lignes'){const tous=v.flat().filter(x=>x!=null),lo=Math.min(...tous),hi=Math.max(...tous),n=v[0].length;
    v.forEach((sr,g)=>{const p=sr.map((x,j)=>x==null?null:`${f(2+j/(n-1)*96)},${f(32-(x-lo)/((hi-lo)||1)*30)}`).filter(Boolean).join(' ');
      s+=`<polyline class="l${g===0||g===v.length-1?' fort':''}" points="${p}"/>`})}
  else if(V.forme==='points'){const m=Math.max(...v)||1,n=v.length;
    v.forEach((x,i)=>{s+=`<circle class="c${i===0?' fort':''}" cx="${f(4+i/(Math.max(1,n-1))*92)}" cy="${f(32-x/m*28)}" r="2.6"/>`})}
  else if(V.forme==='barres_h'){const m=Math.max(...v)||1,w=[...v].reverse(),h=30/w.length;
    w.forEach((x,i)=>{s+=`<rect class="h${i===0?' fort':''}" x="2" y="${f(2+i*h)}" width="${f(Math.max(1,x/m*94))}" height="${f(Math.max(1,h-1.5))}" rx="1"/>`})}
  else if(V.forme==='parts'){const tot=v.reduce((a,b)=>a+b,0)||1;let x=2;
    v.forEach((p,i)=>{const w=p/tot*(96-2*(v.length-1));s+=`<rect class="h${i===0?' fort':''}" x="${f(x)}" y="10" width="${f(w)}" height="14" rx="1"/>`;x+=w+2})}
  return `<svg viewBox="0 0 100 34" preserveAspectRatio="none">${s}</svg>`;
}
function vignettes(){(Q.vignettes||[]).forEach(V=>{const el=document.querySelector(`#qo${V.q} .vign`);if(el)el.innerHTML=vignette(V)})}
// chaque onglet ouvre la question de son numéro, pas celle de sa place : une question sans ses données n'a pas
// d'onglet (relecture du 8 décembre 2026)
const numQ=b=>+b.id.slice(2);
function brancherQuestions(){
  const q1=document.getElementById('figQ1');if(!q1)return;
  const sel=document.getElementById('selQ1');remplirCles(sel,QS.escalier,'prof:psychiatre');
  sel.addEventListener('change',()=>escalier(q1,sel.value));
  const sa_=document.getElementById('selQ2a'),sb_=document.getElementById('selQ2b');
  const opts=(s,v,autre)=>{s.innerHTML=QP.ordre.map(p=>`<option value="${p}"${p===v?' selected':''}${p===autre?' disabled':''}>${courtE(QP.profs[p])}</option>`).join('')};
  const majP=()=>{opts(sa_,QPE.A,QPE.B);opts(sb_,QPE.B,QPE.A);paires()};
  sa_.addEventListener('change',()=>{QPE.A=sa_.value;majP()});sb_.addEventListener('change',()=>{QPE.B=sb_.value;majP()});
  opts(sa_,QPE.A,QPE.B);opts(sb_,QPE.B,QPE.A);
  document.getElementById('selQ3').addEventListener('change',e=>{QTM=e.target.value;trajectoiresQ()});
  const tabs=[...document.querySelectorAll('.onglets [role=tab]')];
  tabs.forEach((b,i)=>{b.addEventListener('click',()=>ouvrirQ(numQ(b)));
    b.addEventListener('keydown',e=>{if(e.key==='Home'||e.key==='End'){e.preventDefault();ouvrirQ(numQ(e.key==='Home'?tabs[0]:tabs[tabs.length-1]),true);return}const d=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;if(d){e.preventDefault();ouvrirQ(numQ(tabs[(i+d+tabs.length)%tabs.length]),true)}})});
  document.querySelectorAll('.qpan').forEach(p=>p.tabIndex=0);
  addEventListener('resize',placerCurseur);vignettes();ouvrirQ(numQ(tabs[0]));defilerQ();
}

async function demarrer(){
  // l'accueil lit aussi ses six questions ; Territoires et Comparer, le catalogue seul
  const accueil=!!document.getElementById('usages');
  try{[CAT,Q]=await Promise.all([lire(URL_('catalogue.json')),accueil?lire(URL_('questions.json')):{}])}
  catch(e){document.querySelectorAll('[data-acc-figure]').forEach(absent);return}
  INSTR={inds:CAT.indicateurs,codes:CAT.niveaux.dep.codes,noms:CAT.niveaux.dep.noms};
  INSTR.inds.forEach((d,i)=>IDX[d.id]=i);INSTR.codes.forEach((c,k)=>K[c]=k);
  CAT.classes.forEach(([v],i)=>{CL_ECART[i]=(v.match(/--[a-z0-9]+/)||[''])[0]});
  LEG_ECART=CAT.classes.slice(1).map(([v,lib])=>[(v.match(/--[a-z0-9]+/)||[''])[0],lib]);
  CHOIX=CAT.choix;TUILES=CHOIX.tuiles;SIX=CHOIX.six;LIGNES=CHOIX.comparer;NOMT=CHOIX.noms||{};
  QS=QX=Q;QP=Q.paires;QT=Q.traj;QY=Q.typo;
  if(QP){QP.ordre.forEach((p,i)=>QPI[p]=i+1);QPE.A=QP.defaut[0];QPE.B=QP.defaut[1]}
  // une question sans ses données n'a pas d'onglet
  [[QP,2],[QT,3],[QY,6]].forEach(([d,n])=>{if(!d){const b=document.getElementById('qo'+n);if(b)b.remove()}});
  chargerCarte();
  if(accueil){brancherRecherche();brancherAcces();brancherUsages();brancherTuiles();brancherQuestions()}
  (window.UC_PAGES||[]).forEach(f=>f());   // la page qui charge ce script après lui (Territoires, Comparer)
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',demarrer);else demarrer();
