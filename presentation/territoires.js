// Territoires, une carte pour choisir (maquette validée le 7 décembre 2026, point 2 ter de la feuille de route).
// Chargé après presentation/accueil.js, dont il reprend les données (presentation/accueil/), les figures (carte, essaim,
// bande, repères) et les mots (chiffre, lecture, légende) : chaque valeur, écart, position et repère est celui des fiches.
// Le département de départ et l'indicateur de la carte sont ceux de l'accueil (accueil.CHOIX, dans catalogue.json).
function pageTerritoires(){
  const selI=document.getElementById('selI'),selN=document.getElementById('selN');if(!selI||!document.getElementById('carteT'))return;
  const cA=document.getElementById('carteT'),cE=document.getElementById('carteTE'),noteN=document.getElementById('noteN');
  const ex=document.getElementById('exempleT');
  let choix={niv:'dep',k:K[CHOIX.dep]};
  // au téléphone, le territoire choisi s'affiche sous la carte : on y descend après un clic
  const voir=()=>{if(innerWidth<900)setTimeout(()=>document.querySelector('.choisi').scrollIntoView({behavior:'smooth'}),60)};
  const choisir=c=>{choix=c;if(ex)ex.hidden=true;majCarte();voir()};
  remplirIndicateurs(selI,CHOIX.carte);

  // le territoire choisi, à côté de la carte
  async function montrerChoix(){
    const i=+selI.value,ind=INSTR.inds[i];
    const nomT=document.getElementById('nomT'),quoiT=document.getElementById('quoiT'),ch=document.getElementById('chiffreT');
    const ess=document.getElementById('essT'),aut=document.getElementById('autresT'),fi=document.getElementById('ficheT'),co=document.getElementById('compT');
    if(choix.niv==='dep'){
      const k=choix.k;nomT.textContent=INSTR.noms[k];quoiT.textContent=`Département ${INSTR.codes[k]} · ${titre(ind)}`;
      ch.innerHTML=chiffre(ind,k,true);
      const nd=ind.v.filter(v=>v!=null).length;   // les départements où l'indicateur est publié
      ess.innerHTML=`<p class="t">Parmi les ${e0(nd)} départements${nd<INSTR.codes.length?' où il est publié':''}</p><div id="essT2"></div>`;
      essaim(document.getElementById('essT2'),{ind,vu:k,clic:j=>choisir({niv:'dep',k:j})});
      aut.innerHTML='<p class="t">Ses autres repères</p>'+reperes(k,SIX.filter(id=>id!==ind.id).slice(0,4));
      fi.href=pageFiche(k);fi.textContent=`Ouvrir la fiche : ${INSTR.noms[k]}`;
      co.href=`${SITE}comparer.html#t=dep:${INSTR.codes[k]}`;co.hidden=false;
    }else{
      await epciPret();const E=await valeursEpci(i),k=EP.k[choix.c],kd=K[EP.idx.dep[k]];
      // l'indicateur à ce niveau ; un territoire sous statut (petit effectif, non diffusé) n'a pas de point sur la bande
      const P=Object.assign({},E,{nom:ind.nom,unite:ind.unite,aide:ind.aide,v:E.v.map((x,j)=>j===k&&E.st[j]?null:x)});
      nomT.textContent=EP.idx.noms[k];quoiT.textContent=`Intercommunalité · ${INSTR.noms[kd]} · ${titre(ind)}`;
      ch.innerHTML=chiffre(P,k,true,'epci');
      const ne=E.v.filter(v=>v!=null).length,W=Math.min(460,document.querySelector('.choisi').clientWidth);
      ess.innerHTML=`<p class="t">Parmi les ${e0(ne)} intercommunalités</p>`+
        (E.ref!=null?bande(P,k,W).replace('Position parmi les départements',`Position parmi les ${e0(ne)} intercommunalités`):'')+
        '<p class="axe-t">Chaque trait est une intercommunalité ; le trait noir, le repère ; le point, celle choisie.</p>';
      aut.innerHTML=`<p class="t">Son département, ${INSTR.noms[kd]}</p>`+reperes(kd,SIX.slice(0,4));
      fi.href=`${SITE}territoire/epci/${choix.c}.html`;fi.textContent=`Ouvrir la fiche : ${EP.idx.noms[k]}`;
      co.hidden=true;
    }
  }
  async function majCarte(){
    const i=+selI.value;
    try{await Promise.all([charger(i),chargerTous(SIX)])}catch(e){absent(cA);return}
    if(+selI.value!==i)return;
    const ind=INSTR.inds[i],kd=choix.niv==='dep'?choix.k:K[EP.idx.dep[EP.k[choix.c]]];
    // par intercommunalité si l'indicateur y est publié ; sinon la carte des départements, et on le dit
    const epci=selN.value==='epci',dispo=!epci||ind.niveaux.includes('epci');
    if(epci&&dispo){
      try{
        const E=await carteEpci(cE,{i,vu:kd,vuE:choix.niv==='epci'?choix.c:null,clic:(c,code)=>choisir({niv:'epci',c:code})});
        if(+selI.value!==i||selN.value!=='epci')return;
        cA.hidden=true;cE.hidden=false;noteN.hidden=true;legende(document.getElementById('legA'),E);
        const rep=`${E.ref_lib.toLowerCase()}, ${insec(E.ref_txt)}${u(ind)}`;
        document.getElementById('lectA').textContent=(E.type==='ecart'
          ?`Chaque intercommunalité est comparée au repère (${rep}). Le gris marque un écart faible ou qui peut tenir au hasard. `
          :`Cinq groupes d’intercommunalités de même taille, du plus bas au plus haut. Le gris d’encre décrit, il ne juge pas. Repère : ${rep}. `)+
          (choix.niv==='epci'?`Le trait noir cerne l’intercommunalité choisie, ${EP.idx.noms[EP.k[choix.c]]}.`
            :`Le trait noir cerne les intercommunalités du département choisi, ${INSTR.noms[kd]} ; un clic sur l’une d’elles la choisit.`);
      }catch(e){absent(cE);return}
    }else{
      if(choix.niv==='epci')choix={niv:'dep',k:kd};
      cA.hidden=false;cE.hidden=true;noteN.hidden=dispo;noteN.textContent='Cet indicateur est publié par département seulement.';
      carte(cA,{ind,vu:kd,clic:j=>choisir({niv:'dep',k:j})});legende(document.getElementById('legA'),ind);
      document.getElementById('lectA').textContent=lecture(ind);
    }
    document.getElementById('srcA').innerHTML=SOURCE(ind);
    document.getElementById('aideA').innerHTML=ind.aide?AIDE():'';   // la ligne d'aide sous la carte, une seule fois
    montrerChoix();
  }
  selI.addEventListener('change',majCarte);
  selN.addEventListener('change',async()=>{if(selN.value==='epci')await epciPret();
    [...selI.options].forEach(op=>{op.textContent=op.textContent.replace(/ \(par département\)$/,'');
      if(selN.value==='epci'&&!INSTR.inds[+op.value].niveaux.includes('epci'))op.textContent+=' (par département)'});majCarte()});
  majCarte();brancherChampI();
}
window.UC_PAGES=(window.UC_PAGES||[]).concat(pageTerritoires);
