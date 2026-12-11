// Dossier complet : les sept domaines sont servis à part, dans <code>-domaines.gz, pour le poids du site (point 7,
// plan B, 10 décembre 2026, pipeline/dossier_domaines.py). Ce script, appelé depuis la place réservée, lit le fichier,
// le décompresse, l'insère à la place réservée, puis rejoue dans leur ordre les scripts de la fin de page, laissés
// inertes par la coupe : tout le JavaScript de la page s'exécute une fois, sur le dossier entier, comme avant.
// Une fois prêt : <html data-domaines="pret"> et l'événement « uc:domaines » ; en cas d'échec, data-domaines="echec"
// et la place réservée dit ce qui manque, avec la fiche courte et « Télécharger les données ».
(function () {
  var place = document.getElementById("domaines"); if (!place || place.dataset.charge) return;
  place.dataset.charge = "1";
  var src = place.getAttribute("data-src"), code = src.split("-domaines")[0], racine = "../../";
  // la position du lecteur, rendue par la page elle-même au rechargement et au retour : le navigateur la rendrait sur
  // une page encore sans ses domaines, puis la suivrait jusqu'en bas quand ils s'insèrent au-dessus (relecture
  // indépendante du plan B)
  try { history.scrollRestoration = "manual"; } catch (e) {}
  // gardée dans la session (le navigateur ignore l'historique modifié pendant que la page se ferme)
  var cleY = "ucY:" + location.pathname;
  addEventListener("pagehide", function () { try { sessionStorage.setItem(cleY, String(scrollY)); } catch (e) {} });
  // la région d'état est posée vide, puis remplie, pour que les lecteurs d'écran l'annoncent
  var attente = document.createElement("p");
  attente.className = "note domaines-attente"; attente.setAttribute("role", "status");
  place.appendChild(attente); place.style.minHeight = "100vh"; place.setAttribute("aria-busy", "true");
  setTimeout(function () { if (!attente.textContent) attente.textContent = "Le détail des domaines se charge."; }, 50);
  // une impression lancée trop tôt (Ctrl + P) ne peut pas attendre : la page le dit, sans page blanche
  addEventListener("beforeprint", function () {
    if (document.documentElement.dataset.domaines || !attente.isConnected) return;
    place.style.minHeight = "";
    attente.textContent = "Le détail des domaines n’était pas encore chargé : relancez l’impression dans un instant."; });
  // le bouton PDF et l'adresse #imprimer attendent les domaines
  var imprimer = window.print, fini, pret = new Promise(function (r) { fini = r; });
  window.print = function () { pret.then(function () { imprimer.call(window); }); };
  var dom = document.readyState === "loading"
    ? new Promise(function (r) { document.addEventListener("DOMContentLoaded", r); }) : Promise.resolve();
  // au bout de 20 s, une connexion bloquée mène au message d'échec
  var arret = window.AbortController ? new AbortController() : null,
      delai = setTimeout(function () { if (arret) arret.abort(); }, 20000);
  function charger(cache) {
    var o = { cache: cache }; if (arret) o.signal = arret.signal;
    return fetch(src, o).then(function (r) { if (!r.ok) throw new Error(r.status); return r.arrayBuffer(); })
      .then(function (b) {
        var o = new Uint8Array(b);
        // un serveur qui décompresse lui-même rend le texte : seuls les deux octets de gzip appellent la décompression
        if (o[0] === 0x1f && o[1] === 0x8b) {
          if (!window.DecompressionStream) throw new Error("DecompressionStream");
          return new Response(new Blob([o]).stream().pipeThrough(new DecompressionStream("gzip"))).text();
        }
        return new TextDecoder("utf-8").decode(o);
      });
  }
  // l'empreinte du texte reçu est celle de l'adresse : après une publication, l'hébergeur peut servir quelques minutes
  // une page et un fichier de deux versions ; le fichier est alors relu sans le cache, puis, si c'est la page qui est
  // ancienne, la page est rechargée une fois sans le cache, pour que le haut et les domaines soient de la même version
  var attendue = (/[?&]v=([0-9a-f]+)/.exec(src) || [])[1], cle = "uc-domaines:" + location.pathname;
  function empreinte(t) {
    if (!attendue || !window.crypto || !crypto.subtle) return Promise.resolve(attendue);
    return crypto.subtle.digest("SHA-1", new TextEncoder().encode(t)).then(function (h) {
      return [].map.call(new Uint8Array(h), function (x) { return ("0" + x.toString(16)).slice(-2); }).join("").slice(0, 10); });
  }
  function verifier(t, suite) {
    return empreinte(t).then(function (e) {
      if (e === attendue) { try { sessionStorage.removeItem(cle); } catch (x) {} return t; }
      return suite();
    });
  }
  var texte = charger("default").then(function (t) {
    return verifier(t, function () {
      return charger("reload").then(function (t2) {
        return verifier(t2, function () {
          var deja = true; try { deja = !!sessionStorage.getItem(cle); sessionStorage.setItem(cle, "1"); } catch (x) {}
          if (deja) throw new Error("version");
          return fetch(location.href, { cache: "reload" }).then(function () { location.reload(); return new Promise(function () {}); });
        });
      });
    });
  });
  function echec() {
    place.style.minHeight = ""; place.removeAttribute("aria-busy");
    attente.className = "visuel-cache"; attente.textContent = "Le détail des domaines n’a pas pu se charger.";
    place.insertAdjacentHTML("beforeend", '<section class="bande encadre" id="domaines-echec"><h2 class="titre-bande">'
      + "Le détail des domaines</h2><p>Le détail des domaines, de la santé mentale aux distances, n’a pas pu se charger. "
      + "Les chiffres clés et la carte ci-dessus restent lisibles. L’essentiel se lit dans la "
      + '<a href="' + code + '.html">fiche courte</a>, et toutes les données se téléchargent depuis la page '
      + '<a href="' + racine + 'methode-fichiers.html">Télécharger les données</a>. Recharger la page peut suffire.</p></section>');
    return "echec";
  }
  // les scripts inertes, rejoués dans l'ordre où le navigateur les aurait lancés : d'abord ceux qui ne sont pas
  // différés, puis les différés ; un écouteur de DOMContentLoaded, ou de load déjà passé, est appelé à la fin
  function rejouer() {
    var tous = [].slice.call(document.querySelectorAll('script[type="text/x-uc-attente"]')),
        ordre = tous.filter(function (s) { return !s.hasAttribute("defer"); })
          .concat(tous.filter(function (s) { return s.hasAttribute("defer"); }));
    var dcl = [], charge = [];
    document.addEventListener = function (t, f) {
      if (t === "DOMContentLoaded") { dcl.push(f); return; }
      return EventTarget.prototype.addEventListener.apply(this, arguments);
    };
    window.addEventListener = function (t, f) {
      if (t === "DOMContentLoaded") { dcl.push(f); return; }
      if (t === "load" && document.readyState === "complete") { charge.push(f); return; }
      return EventTarget.prototype.addEventListener.apply(this, arguments);
    };
    return ordre.reduce(function (p, s) {
      return p.then(function () {
        return new Promise(function (ok) {
          var n = document.createElement("script");
          [].forEach.call(s.attributes, function (a) {
            if (a.name !== "type" && a.name !== "defer" && a.name !== "async") n.setAttribute(a.name, a.value); });
          n.async = false;
          if (s.src) { n.onload = n.onerror = function () { ok(); }; } else n.text = s.text;
          s.parentNode.replaceChild(n, s);
          if (!s.src) ok();
        });
      });
    }, Promise.resolve()).then(function () {
      delete document.addEventListener; delete window.addEventListener;
      dcl.forEach(function (f) { try { f.call(document, new Event("DOMContentLoaded")); } catch (e) { setTimeout(function () { throw e; }); } });
      charge.forEach(function (f) { try { f.call(window, new Event("load")); } catch (e) { setTimeout(function () { throw e; }); } });
    });
  }
  // l'échec attend lui aussi la fin de la lecture de la page, pour que tous les scripts inertes soient là
  Promise.all([texte.catch(function () { return null; }), dom]).then(function (v) {
    clearTimeout(delai);
    if (v[0] === null) return echec();
    var id = ""; try { id = location.hash.length > 1 ? decodeURIComponent(location.hash.slice(1)) : ""; } catch (e) {}
    var avant = id && document.getElementById(id);
    place.insertAdjacentHTML("beforebegin", v[0]); place.parentNode.removeChild(place);
    return id && !avant && document.getElementById(id) ? "ancre" : "pret";
  }).then(function (etat) {
    return rejouer().then(function () {
      document.documentElement.setAttribute("data-domaines", etat === "echec" ? "echec" : "pret");
      window.print = imprimer; fini();
      document.dispatchEvent(new Event("uc:domaines"));
      // un lien vers une ligne des domaines (« Sa ligne détaillée », #l-prof-…) : le navigateur n'a pas trouvé la
      // cible au chargement ; la navigation vers l'ancre est refaite, sans nouvelle entrée d'historique
      if (etat === "ancre") location.replace(location.href);
      else {
        var nav = performance.getEntriesByType ? performance.getEntriesByType("navigation")[0] : null, y = null;
        try { y = sessionStorage.getItem(cleY); } catch (e) {}
        if (nav && (nav.type === "reload" || nav.type === "back_forward") && y !== null && isFinite(+y)) scrollTo(0, +y);
      }
    });
  });
})();
