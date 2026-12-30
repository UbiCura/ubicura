<#
.SYNOPSIS
Envoie le site en ligne (GitHub Pages), après comparaison avec la version précédente et sauvegarde.

.DESCRIPTION
1. Compare la nouvelle version des résultats à la dernière publiée (outils\comparer_versions.py). Si un problème
   bloquant apparaît, rien n'est envoyé. Si des écarts sont à regarder, rien n'est envoyé non plus tant que l'auteur ne
   relance pas avec -Valider après avoir lu le compte rendu (donnees\journaux\comparaison_...md).
2. Garde une copie du site envoyé dans donnees\sauvegardes\ (les huit dernières).
3. Prépare et vérifie le code public (outils\preparer_code_public.py --suivi, dépôt permanent donnees\code_public),
   puis l'envoie dans la branche « main » du dépôt GitHub, avant le site, pour que GitHub la montre en premier. Un
   commit n'y est ajouté que si le code a changé.
4. Copie dans un dossier temporaire les seules pages publiques (sans les prototypes ni les maquettes), puis les envoie
   dans la branche « site » du dépôt GitHub. Cette branche est remplacée à chaque envoi, son historique n'est pas gardé.

.PARAMETER Adresse
Première fois seulement, adresse du dépôt GitHub (https://github.com/pseudo/nom.git).
.PARAMETER Courriel
Première fois seulement, adresse anonyme GitHub (nombre+pseudo@users.noreply.github.com).
.PARAMETER Domaine
Facultatif, nom de domaine du site (par exemple ubicura.fr).
.PARAMETER Valider
Publie malgré des écarts « à regarder », après lecture du compte rendu. Jamais en cas de problème bloquant.
.PARAMETER Restaurer
Chemin d'une sauvegarde (donnees\sauvegardes\site_....zip) à remettre en ligne.
.PARAMETER Essai
Fait tout sauf l'envoi, pour vérifier.
#>
param([string]$Adresse, [string]$Courriel, [string]$Domaine, [switch]$Valider, [string]$Restaurer, [switch]$Essai)

# « Continue », car Windows PowerShell 5.1 traite tout message d'erreur de git ou de Python comme une erreur bloquante
$ErrorActionPreference = "Continue"
$racine = Split-Path -Parent $PSScriptRoot
# fichiers temporaires hors du disque du système, dans le dossier voisin du projet (le disque C: s'était rempli pendant
# l'envoi, 14 novembre 2026) ; les programmes lancés ensuite en héritent
$tmpProjet = Join-Path (Split-Path -Parent $racine) "offre_soins_tmp"
New-Item -ItemType Directory -Force -Path $tmpProjet | Out-Null
$env:TEMP = $tmpProjet
$env:TMP = $tmpProjet
Set-Location $racine
$python = Join-Path $racine ".venv\Scripts\python.exe"
$config = Join-Path $racine "donnees\publication.json"
$sauvegardes = Join-Path $racine "donnees\sauvegardes"
$journaux = Join-Path $racine "donnees\journaux"
New-Item -ItemType Directory -Force -Path $sauvegardes, $journaux | Out-Null
$log = Join-Path $journaux ("publication_" + (Get-Date -Format "yyyy-MM-dd_HHmm") + ".log")
$env:PYTHONUTF8 = "1"; $env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

function Ecrire([string]$texte) {
    $ligne = (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "  " + $texte
    Write-Host $ligne
    Add-Content -Path $log -Value $ligne -Encoding UTF8
}
function Prevenir([string]$texte) {
    # fenêtre d'avertissement, pour que l'auteur voie qu'une décision l'attend
    try { Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show($texte, "Ubi Cura, publication") | Out-Null } catch {}
}

# réglages, gardés d'une fois sur l'autre
$c = @{}
if (Test-Path $config) { (Get-Content $config -Raw -Encoding UTF8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { $c[$_.Name] = $_.Value } }
if ($Adresse) { $c["adresse"] = $Adresse }
if ($Courriel) { $c["courriel"] = $Courriel }
if ($Domaine) { $c["domaine"] = $Domaine }
if (-not $c["adresse"] -or -not $c["courriel"]) {
    Ecrire "Adresse du dépôt ou adresse anonyme manquante, rien n'est envoyé (tutoriel 06, mise en ligne)."
    exit 1
}
if ($c["courriel"] -notmatch "@users\.noreply\.github\.com$") {
    Ecrire "L'adresse $($c["courriel"]) n'est pas l'adresse anonyme de GitHub, rien n'est envoyé."
    exit 1
}
$c | ConvertTo-Json | Set-Content -Path $config -Encoding UTF8

$version = (Get-ChildItem (Join-Path $racine "resultats") -Directory | Where-Object { $_.Name -match "^20" -and (Test-Path (Join-Path $_.FullName "site_data.json")) } | Sort-Object Name | Select-Object -Last 1).Name
$temp = Join-Path $env:TEMP "offre_soins_publication"
if (Test-Path $temp) { Remove-Item -Recurse -Force $temp }
New-Item -ItemType Directory -Force -Path $temp | Out-Null

if ($Restaurer) {
    Ecrire "Restauration de la sauvegarde $Restaurer."
    Expand-Archive -Path $Restaurer -DestinationPath $temp -Force
    $libelle = "restauration de " + [IO.Path]::GetFileNameWithoutExtension($Restaurer)
} else {
    # le site cite-t-il une version que Zenodo a publiée ? Zenodo d'abord, le site ensuite (6 novembre 2026)
    $sortieZ = & $python outils\zenodo.py pret-site 2>&1 | ForEach-Object { "$_" }
    $codeZ = $LASTEXITCODE
    foreach ($l in $sortieZ) { if ($l.Trim()) { Add-Content -Path $log -Value $l -Encoding UTF8 } }
    if ($codeZ -ne 0) {
        Ecrire "Rien n'est envoyé. $($sortieZ -join ' ')"
        Prevenir "Rien n'a été mis en ligne.`n`n$($sortieZ -join ' ')"
        exit 1
    }
    Ecrire "Comparaison de la version $version avec la dernière publiée."
    $sortie = & $python outils\comparer_versions.py 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    foreach ($l in $sortie) { if ($l.Trim()) { Add-Content -Path $log -Value $l -Encoding UTF8 } }
    $compte = "$($sortie | Where-Object { $_ -match '^Compte rendu' } | Select-Object -Last 1)"
    # une comparaison qui plante (code autre que 0, 10 ou 20) bloque : le 17 novembre 2026, une erreur Python de
    # comparer_versions.py (code 1) laissait la publication continuer sans comparaison
    if ($code -ne 0 -and $code -ne 10 -and $code -ne 20) {
        Ecrire "La comparaison avec la version publiée a échoué (code $code), rien n'est envoyé. Voir $log"
        Prevenir "La comparaison avec la version publiée a échoué. Rien n'a été mis en ligne.`n`nVoir $log"
        exit 1
    }
    if ($code -eq 20) {
        Ecrire "Problème bloquant relevé, rien n'est envoyé. $compte"
        Prevenir "La nouvelle version présente un problème bloquant. Rien n'a été mis en ligne.`n`n$compte"
        exit 1
    }
    # écarts déjà lus et validés pour cette même version (republication d'une correction de pages) : ils ne
    # bloquent plus ; un écart nouveau ou changé bloque toujours (demande du 14 novembre 2026)
    $ecartsValides = Join-Path $racine "donnees\ecarts_valides.json"
    $empreinte = ""
    $cheminCompte = ($compte -replace '^Compte rendu,?\s*', '').Trim()
    if ($code -eq 10 -and $cheminCompte -and (Test-Path $cheminCompte)) {
        $texteCompte = Get-Content $cheminCompte -Raw -Encoding UTF8
        $m = [regex]::Match($texteCompte, '(?s)## À regarder(.*?)(## |$)')
        if ($m.Success) {
            $sha = [System.Security.Cryptography.SHA256]::Create()
            $empreinte = $version + ":" + [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($m.Groups[1].Value.Trim()))).Replace("-", "")
        }
    }
    $dejaValides = @()
    # ConvertFrom-Json de PowerShell 5.1 rend la liste comme un seul objet : ForEach-Object la déplie, sinon
    # -contains ne retrouve jamais une empreinte déjà validée (republication du 14 novembre 2026)
    if (Test-Path $ecartsValides) { $dejaValides = @(Get-Content $ecartsValides -Raw -Encoding UTF8 | ConvertFrom-Json | ForEach-Object { $_ }) }
    if ($code -eq 10 -and $Valider -and $empreinte -and ($dejaValides -notcontains $empreinte)) {
        $dejaValides = @($dejaValides) + $empreinte
        ConvertTo-Json -InputObject @($dejaValides) | Set-Content -Path $ecartsValides -Encoding UTF8
    }
    if ($code -eq 10 -and -not $Valider -and $empreinte -and ($dejaValides -contains $empreinte)) {
        Ecrire "Mêmes écarts que ceux déjà validés pour la version $version, la publication continue. $compte"
        $code = 0
    }
    if ($code -eq 10 -and -not $Valider) {
        Ecrire "Des écarts sont à regarder, rien n'est envoyé. Après lecture, relancer avec -Valider. $compte"
        Prevenir "Des écarts sont à regarder avant de publier. Rien n'a été mis en ligne.`n`nLire le compte rendu, puis relancer la publication avec -Valider (tutoriel 06).`n`n$compte"
        exit 1
    }
    # contrôle complet du site construit, bloquant, -Valider ne le contourne pas (méthode de travail, 6 novembre
    # 2026) : décisions et chiffres sur toutes les pages, puis mise en page page type par page type
    foreach ($ctrl in @(@("outils\controle_decisions.py", "Contrôle des décisions"), @("outils\controle_mise_en_page.py", "Contrôle de mise en page"))) {
        Ecrire "$($ctrl[1])."
        $sortieCtrl = & $python $ctrl[0] 2>&1 | ForEach-Object { "$_" }
        $codeCtrl = $LASTEXITCODE
        foreach ($l in $sortieCtrl) { if ($l.Trim()) { Add-Content -Path $log -Value $l -Encoding UTF8 } }
        if ($codeCtrl -ne 0) {
            Ecrire "$($ctrl[1]) : des défauts restent, rien n'est envoyé. Voir $log"
            Prevenir "$($ctrl[1]) : des défauts restent sur le site construit. Rien n'a été mis en ligne.`n`nLe détail est dans $log"
            exit 1
        }
    }
    if (-not $c["premiere_version"]) {
        # première mise en ligne, le site ne garde que les rapports à partir de cette version
        $c["premiere_version"] = $version
        $c | ConvertTo-Json | Set-Content -Path $config -Encoding UTF8
        Ecrire "Première mise en ligne, le site est refait avec les seuls rapports à partir de la version $version."
        & $python -m pipeline.site 2>&1 | Out-Null
    }
    Ecrire "Copie des pages publiques."
    # les pages de travail, dont le nom commence par « _ » (planche de style, contrôles), ne partent jamais en ligne
    robocopy (Join-Path $racine "site") $temp /E /XD prototype prototype2 prototype3 prototype4 maquettes _* /XF _*.html /NFL /NDL /NJH /NJS /NP | Out-Null
    # aucune page de l'offre professionnelle ne part avant que l'offre soit finalisée (décision du 28 octobre 2026)
    $offre = & $python (Join-Path $racine "outils\verifier_site_public.py") $temp
    if ($LASTEXITCODE -ne 0) { Ecrire "Page de l'offre dans le site, rien n'est envoyé. $offre"; Prevenir "Une page de l'offre professionnelle est dans le site. Rien n'a été mis en ligne.`n`n$offre"; exit 1 }
    $zip = Join-Path $sauvegardes ("site_" + $version + "_" + (Get-Date -Format "yyyyMMdd_HHmm") + ".zip")
    Compress-Archive -Path (Join-Path $temp "*") -DestinationPath $zip -Force
    Ecrire "Sauvegarde, $zip"
    Get-ChildItem $sauvegardes -Filter "site_*.zip" | Sort-Object LastWriteTime -Descending | Select-Object -Skip 8 | Remove-Item -Force
    $libelle = "version $version"
}

# code public, envoyé avant le site sur la branche main, celle que GitHub montre en arrivant sur le dépôt. Lors de la
# toute première publication, un problème sur le code arrête tout. Ensuite, le site part quand même et une fenêtre
# prévient.
if (-not $Restaurer) {
    Ecrire "Préparation et vérification du code public."
    $sortieCode = & $python outils\preparer_code_public.py --suivi 2>&1 | ForEach-Object { "$_" }
    $codeCode = $LASTEXITCODE
    foreach ($l in $sortieCode) { if ($l.Trim()) { Add-Content -Path $log -Value $l -Encoding UTF8 } }
    $depotCode = Join-Path $racine "donnees\code_public"
    if ($codeCode -ne 0) {
        Ecrire "Le code public présente un problème bloquant, il n'est pas envoyé. Voir $log"
        if (-not $c["version"]) { Prevenir "Le code public présente un problème bloquant. Rien n'a été mis en ligne.`n`nVoir $log"; exit 1 }
        Prevenir "Le code public présente un problème bloquant et n'est pas envoyé. Le site est tout de même publié.`n`nVoir $log"
    } elseif ($Essai) {
        Ecrire "Essai, code public prêt dans $depotCode, rien n'est envoyé."
    } else {
        Ecrire "Envoi du code vers $($c["adresse"]), branche main."
        git -C $depotCode push --quiet $c["adresse"] main:main
        if ($LASTEXITCODE -ne 0) {
            Ecrire "L'envoi du code a échoué (connexion, identifiants, ou branche main modifiée directement sur GitHub)."
            if (-not $c["version"]) { Prevenir "L'envoi du code a échoué. Rien n'a été mis en ligne.`n`nVoir $log"; exit 1 }
            Prevenir "L'envoi du code a échoué. Le site est tout de même publié.`n`nVoir $log"
        }
    }
}

New-Item -ItemType File -Force -Path (Join-Path $temp ".nojekyll") | Out-Null
if ($c["domaine"]) { Set-Content -Path (Join-Path $temp "CNAME") -Value $c["domaine"] -Encoding ASCII -NoNewline }

Push-Location $temp
try {
    git init --quiet --initial-branch=site 2>$null
    if ($LASTEXITCODE -ne 0) { git init --quiet; git checkout --quiet -b site }
    git config core.autocrlf false
    git add --all
    git -c user.name="Lucas Pithon" -c user.email="$($c["courriel"])" commit --quiet -m "Site, $libelle"
    if ($Essai) { Ecrire "Essai, tout est prêt dans $temp, rien n'est envoyé."; exit 0 }
    Ecrire "Envoi vers $($c["adresse"]), branche site."
    git push --force --quiet $c["adresse"] site:site
    if ($LASTEXITCODE -ne 0) { Ecrire "L'envoi a échoué (connexion, identifiants ou adresse du dépôt)."; Prevenir "L'envoi du site a échoué. Voir $log"; exit 1 }
} finally { Pop-Location }

$c["version"] = $version; $c["date"] = (Get-Date -Format s)
if ($Restaurer) { $c["version"] = $libelle }
else {
    # versions mises en ligne, seules gardées par le site avec la dernière (pipeline/site.py)
    $vp = @(); if ($c["versions_publiees"]) { $vp = @($c["versions_publiees"]) }
    $c["versions_publiees"] = @(($vp + $version) | Sort-Object -Unique)
}
$c | ConvertTo-Json | Set-Content -Path $config -Encoding UTF8
Ecrire "Site envoyé, $libelle. GitHub Pages le déploie en une ou deux minutes."
# le site en ligne est relu jusqu'à ce que des pages témoins (accueil, feuille de style, journal, page de la version et
# quelques pages au hasard) soient identiques aux fichiers envoyés, au plus dix minutes. La seule page de la version
# ne prouvait rien quand on republie la même édition (14 novembre 2026) ; un déploiement de GitHub Pages peut aussi
# échouer sans autre signe qu'un courriel (6 novembre 2026)
if (-not $Restaurer -and $c["domaine"]) {
    Start-Sleep -Seconds 30
    $sortieV = & $python outils\verifier_en_ligne.py $temp "https://$($c["domaine"])" $version --attendre 600 2>&1 | ForEach-Object { "$_" }
    $codeV = $LASTEXITCODE
    foreach ($l in $sortieV) { if ($l.Trim()) { Add-Content -Path $log -Value $l -Encoding UTF8 } }
    if ($codeV -eq 0) {
        Ecrire "Site en ligne et vérifié : $($c["domaine"]) sert les pages envoyées, version $version. Recharger avec Ctrl + F5."
        # la version n'attend plus sa publication : la tâche planifiée reprend (donnees\version_en_attente.json, 18 décembre 2026)
        Remove-Item -Path (Join-Path $racine "donnees\version_en_attente.json") -ErrorAction SilentlyContinue
    }
    else {
        Ecrire "Le site envoyé n'est pas encore servi en entier par $($c["domaine"]) après dix minutes. $($sortieV -join ' ') Voir l'onglet Actions du dépôt GitHub."
        Prevenir "Le site a été envoyé, mais $($c["domaine"]) ne sert pas encore toutes les pages envoyées après dix minutes.`n`n$($sortieV -join ' ')`n`nRegarder l'onglet Actions du dépôt GitHub (déploiement de GitHub Pages)."
        exit 1
    }
}
exit 0
