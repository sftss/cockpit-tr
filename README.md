⚠️ Projet à but personnel
# Cockpit TR

Tableau de bord personnel et **local** pour suivre un portefeuille Trade Republic
(compte-titres et PEA) : positions, lignes soldées, frais, ordres par trimestre,
snapshots datés.

L'application tourne sur votre ordinateur et n'écoute que sur `127.0.0.1`. Elle
ne passe aucun ordre. Elle sort vers Internet pour trois choses :

- **récupérer des cours** : elle envoie des codes ISIN et des symboles, et le
  nom d'un titre quand vous lui demandez de le chercher par nom ; jamais de
  quantités ni de montants ;
- **Trade Republic**, seulement si vous enregistrez votre numéro et votre PIN :
  lecture des transactions, des positions et des documents, par pytr ;
- **l'assistant**, seulement si vous enregistrez une clé d'API : chaque question
  envoie à l'API d'Anthropic les données de portefeuille utiles à la réponse.

> Outil personnel, non affilié à Trade Republic. Ce n'est pas un conseil en
> investissement.

## État du projet

| Phase | Contenu | État |
| --- | --- | --- |
| V0 | Import de l'export CSV, base SQLite, calculs, tableau de bord, snapshots | fait |
| V0 (suite) | Cours par ISIN, graphiques par titre, mini-courbes, courbe de la valeur du portefeuille | fait |
| V1 | Règles du portefeuille, Halalitude datée, feuille de route, or physique | fait |
| V2 | Assistant (chat, journal de décisions), veille hebdomadaire (`veilles/`), fiche du jour (`fiches/`), revue trimestrielle | fait |
| Graphiques | Chandeliers, volume, moyennes mobiles et ordres sur la page d'un titre ; carte du portefeuille ; performance comparée ; répartition | fait |
| V3 | Tickets d'ordre : préparés et contrôlés ici, passés dans l'app Trade Republic | fait |

| Suivi | Synchronisation Trade Republic par pytr (lecture seule) : export officiel, positions, documents | en cours |

**Connexion à Trade Republic.** Elle passe par [pytr](https://github.com/pytr-org/pytr),
bibliothèque non officielle, et par elle seule. Les conditions de Trade
Republic n'autorisent pas l'accès par un programme qu'elle ne fournit pas :
l'utiliser est un choix assumé, à vos risques (session coupée, compte
suspendu). L'import CSV manuel reste disponible et suffit à tout le reste.

- **Lecture seule.** pytr sait passer des ordres ; l'application n'appelle
  jamais ces fonctions, et un test échoue si leur nom apparaît dans le code.
- **Identifiants.** Le numéro et le PIN sont rangés dans le gestionnaire
  d'identifiants de Windows ; la session dans le dossier de données
  (`trade-republic/session.txt`). Rien dans le dépôt, la base ou l'API.
- **Connexion.** Page « Données » → « Se connecter », puis confirmer dans
  l'application Trade Republic (ou saisir le code d'une application
  d'authentification).
- **Synchroniser** demande à Trade Republic son export officiel des
  transactions depuis une semaine avant la dernière connue (cinq ans au plus la
  première fois) et le charge comme un CSV importé à la main : mêmes
  identifiants, aucun doublon. Les positions de chaque compte-titres (CTO et
  PEA) et les espèces sont lues ensuite ; un écart avec les quantités calculées
  est listé compte par compte. Un compte que Trade Republic ne renvoie pas est
  signalé comme non comparé.
- **Documents** : avis d'opéré, relevés et documents fiscaux sont téléchargés
  dans `trade-republic/documents/` du dossier de données.

## Ce dépôt est public : aucune donnée personnelle ici

| Dans le dépôt | Uniquement sur votre ordinateur |
| --- | --- |
| Le code et ses tests (données inventées) | La base SQLite : transactions, positions, montants |
| | Les exports CSV et les classeurs |
| Les types de règles | Les valeurs des règles, les motifs d'écart, la feuille de route |
| | Les statuts de Halalitude, les lots d'or |
| La consigne générique de l'assistant | Les consignes personnelles, les discussions, le journal de décisions |
| Fiches et veilles sur une liste publique d'entreprises | Lesquelles de ces entreprises sont détenues ou ciblées |
| | La clé d'API (gestionnaire d'identifiants de Windows) |
| | Les identifiants et les clés d'API |

## Installation (Windows)

Deux outils sont nécessaires : [uv](https://docs.astral.sh/uv/) (il installe
Python tout seul) et [Node.js](https://nodejs.org/) 22 ou plus récent.

```powershell
winget install astral-sh.uv
winget install OpenJS.NodeJS.LTS
git clone https://github.com/sftss/cockpit-tr.git
cd cockpit-tr
```

## Utilisation

```powershell
# 1. Importer l'export de transactions (app Trade Republic, export CSV)
uv run cockpit import "C:\chemin\vers\transactions.csv"

# 2. Lancer le tableau de bord (construit l'interface, puis ouvre le navigateur)
.\scripts\start.ps1
```

L'import peut aussi se faire depuis la page « Données » du tableau de bord.
Réimporter un export plus récent n'ajoute que les nouvelles lignes.

Au lancement, le script fait un `git pull` pour récupérer les fiches, les
veilles et le code fusionné depuis la dernière fois. Hors ligne, il le dit et
lance l'application telle qu'elle est.

Sans le script :

```powershell
cd frontend; npm ci; npm run build; cd ..
uv run cockpit serve          # http://127.0.0.1:8765
uv run cockpit report         # le même résumé, dans le terminal
```

## Cours et graphiques

Les cours viennent de Yahoo Finance, recherchés par code ISIN. C'est une source
gratuite et **non officielle** : Yahoo ne publie pas cette interface, peut la
modifier, la ralentir ou la refuser. L'application reste donc modeste (une
requête à la fois, espacées, jamais plus d'une par minute et par titre) et
continue de fonctionner sans elle : un cours se saisit toujours à la main.

| Marché | Fraîcheur des cours gratuits |
| --- | --- |
| Nasdaq, NYSE, Copenhague | temps réel |
| Euronext Paris et Amsterdam, bourses allemandes, Hong Kong | différé de 15 minutes |
| Londres | différé de 20 minutes |

Source : [tableau des places de Yahoo Finance](https://help.yahoo.com/kb/SLN2310.html).
Les cours en devise sont convertis en euros au taux du moment (du jour, pour
l'historique).

```powershell
uv run cockpit cours                # cours des titres détenus, avec les erreurs éventuelles
uv run cockpit cours --historique   # historique quotidien de tous les titres déjà détenus
```

Ce qui en découle à l'écran :

- **Une page par titre** (clic sur son nom dans le portefeuille ou dans les
  lignes soldées), de la séance du jour à tout l'historique :
  - chandeliers ou courbe, volume en dessous ;
  - moyennes mobiles sur 50 et 200 jours (10 et 40 semaines sur 5 ans) ;
  - vos achats et vos ventes marqués sur le jour de l'ordre, et la liste de
    ces ordres ;
  - pour un titre coté dans une autre devise, le graphique en euros : chaque
    barre est convertie au taux de change de son jour. C'est une
    reconstitution, le titre n'étant pas coté en euros sur cette place ;
  - chiffres clés : fourchettes de la séance et des 52 semaines, volume,
    variation sur 1 mois, 6 mois, 1 an et depuis le 1er janvier.
- **La carte du portefeuille** : une tuile par titre, grande comme son poids,
  colorée selon sa variation (séance, 30 jours, depuis l'achat).
- **La répartition** par compte, type de titre, devise de cotation, pays du
  siège et secteur. Pays et secteur viennent de `fiches/univers.json` ; un
  fonds compte pour un seul bloc.
- **Une mini-courbe des 30 derniers jours** sur chaque ligne du portefeuille.
- **La courbe de la valeur du portefeuille** face au capital net engagé, sur
  l'accueil, une fois l'historique chargé.
- **La performance comparée** à un fonds du portefeuille ou à un indice (MSCI
  World, S&P 500, CAC 40). Les achats et les ventes sont neutralisés jour par
  jour : la courbe mesure l'évolution des titres détenus, pas l'argent ajouté.
  Hors frais d'ordre et dividendes reçus.

Ce que l'application n'a pas, faute de source ou par choix : carnet d'ordres,
flux des transactions du marché, outils de dessin, recherche de titres par
critères, produits à effet de levier, passage d'ordre.

La recherche par ISIN de Yahoo a des trous (trois titres sur 47 au premier
essai). Dans la page « Données », « Proposer » cherche alors par nom et affiche
les cotations trouvées avec leur cours : c'est vous qui choisissez, car Yahoo
n'indique pas l'ISIN et une recherche par nom peut renvoyer une autre classe
d'action. Si un titre n'est pas sur la bonne place, son symbole Yahoo se saisit
au même endroit (par exemple `AI.PA`).

## Budget

La page « Budget » liste les abonnements, factures et revenus qui reviennent à
intervalle régulier, à partir de l'export importé ; aucune connexion à Trade
Republic.

- **Détecter** relit les paiements par carte et les virements des 400 derniers
  jours. Un commerçant payé au moins trois fois, à intervalle régulier (semaine,
  quinzaine, mois, trimestre, année) et pour un montant stable, devient un
  récurrent « suggéré ». S'il est très régulier et de montant fixe, il est
  confirmé automatiquement, avec son indice de confiance. Méthode reprise de
  [Picsou Finance](https://github.com/Cloeille/picsou-finance), récrite ici.
- **Hausse de prix** : quand le dernier paiement s'écarte de plus de 5 % d'un
  montant stable, la ligne affiche l'ancien et le nouveau montant.
- **Ajouter** saisit un récurrent à la main (un salaire versé ailleurs, un
  loyer) ; il est confirmé d'office.
- **✓ / × / corbeille** : confirmer, ignorer (une détection ignorée ne revient
  jamais), supprimer (une détection supprimée peut revenir).
- Les totaux mensuels et les échéances à 30 jours ne comptent que les
  récurrents confirmés. Un récurrent dont deux échéances sont passées sans
  paiement est marqué « interrompu » et sort des totaux.
- Les virements entre vos propres comptes (CTO vers PEA) sont écartés. Un
  virement que vous vous faites depuis une autre banque, lui, peut être détecté
  comme un revenu : ignorez-le.

### Compte bancaire principal (CIC)

Le budget couvre aussi le compte courant et le Livret Jeune du CIC, à partir
des **extraits de compte mensuels en PDF** téléchargés depuis l'espace client
(le CIC ne propose pas d'export de fichier ; aucune connexion au site).

- Déposer les PDF dans le dossier `import-cic` du dossier de données, puis
  page « Données » → « Importer les extraits CIC ».
- Chaque relevé est contrôlé : solde de début + crédits − débits = solde de
  fin, au centime. Sinon il est refusé en entier et signalé. Un même PDF peut
  contenir le compte courant et le livret : ils sont lus séparément.
- Débit ou crédit se lit à la colonne du montant ; le commerçant d'un paiement
  CB vient de sa seconde ligne. Le CIC regroupe les petits paiements chez un même
  commerçant : la ligne groupée est importée telle quelle.
- Les recharges de Trade Republic par carte depuis le CIC, et les virements
  entre vos comptes, sont rapprochés (même montant, à trois jours près) et
  classés en mouvements internes.
- Les soldes du livret et du prêt imprimés en fin de relevé sont gardés pour la
  trésorerie.
- Les comptes CIC ne nourrissent que le budget : le portefeuille, les règles, les
  tickets d'ordre, la revue et le fiscal ne lisent que le CTO et le PEA.
- Sans code commerçant, la plupart des opérations CIC arrivent « à
  catégoriser » : quelques règles, ou les propositions de l'assistant, les
  rangent une fois pour toutes.

### Aperçu et Trésorerie

- **Aperçu** (ce mois-ci, 12 derniers mois, depuis janvier) : un diagramme de
  flux, revenus à gauche, dépenses et investissement à droite, chaque bande avec
  son nom et son montant. « Reste » : ce qui n'a pas été dépensé ; « Pris sur
  l'épargne » : ce qui a été dépensé en plus des revenus. Puis les dépenses par
  catégorie (montant et part) ; un clic ouvre la catégorie, ses transactions et
  ses 12 derniers mois.
- **Trésorerie** : revenus, dépenses, investi et solde net mois par mois (mêmes
  totaux que l'onglet Catégories), cumul depuis janvier ; soldes des comptes,
  chacun avec sa date et sa source (relevé CIC, estimation des espèces Trade
  Republic, dernière valorisation des titres, reste dû du prêt) ; patrimoine net
  à chaque relevé CIC.
- **Estimation de fin de mois** : solde du dernier relevé CIC, plus les
  échéances confirmées d'ici la fin du mois. Elle dit ce qu'elle ne compte pas
  (opérations depuis le relevé, dépenses ponctuelles).
- Les mouvements entre vos comptes ne comptent nulle part. Rien ne juge les
  dépenses : des chiffres, pas de verdict.

### Catégories et règles

Chaque mouvement d'argent a une catégorie, rangée dans une famille : dépenses,
revenus, investissement, mouvements internes (virements entre vos comptes,
apports ; comptés dans aucun total). La catégorie se décide à la lecture, dans
cet ordre :

1. votre choix pour cette transaction, jamais écrasé ;
2. vos règles (« contient », « commence par », « est exactement »), par
   priorité puis motif le plus long ;
3. la catégorie du récurrent confirmé auquel la transaction appartient ;
4. le code commerçant (MCC) d'un paiement par carte ;
5. le type d'opération (achat de titres : investissement ; dividende :
   revenus financiers…) ;
6. sinon, « À catégoriser ».

Changer la catégorie d'une transaction peut créer une règle (« toujours pour ce
commerçant ») : elle s'applique aussitôt au passé et à l'avenir, sauf aux
transactions choisies à la main. L'assistant peut proposer des catégories pour
« À catégoriser » quand vous le lui demandez ; chaque proposition attend votre ✓
ou votre ×.

### Enveloppes

Un montant par mois civil et par catégorie : un plafond pour une dépense, un
objectif pour l'investissement. Le consommé se calcule à partir des transactions
catégorisées (un remboursement le réduit, une vente de titres réduit
l'investi). Une enveloppe couvre les sous-catégories de sa catégorie ; une
catégorie et sa sous-catégorie n'en portent pas chacune une.

- Chaque mois repart de zéro : rien n'est reporté.
- Changer un montant vaut à partir du mois choisi ; les mois passés gardent le
  leur.
- À la création, le montant proposé est la moyenne des trois mois complets
  précédents.
- Rien n'est bloqué et rien n'alerte : un dépassement s'affiche comme un fait.
  Le trait sur la barre marque la part du mois écoulée.

## Fiscal

La page « Fiscal » aide à remplir la déclaration pour le compte-titres (le PEA
n'est pas traité). C'est une aide au remplissage, pas un conseil fiscal : les
relevés de Trade Republic font foi.

- **Relevés de Trade Republic.** L'IFU (IBAN FR) et le rapport fiscal (IBAN DE),
  téléchargés par la synchronisation, sont lus en local (pypdf) : chaque case
  (2DC, 2TR, 2AB, 2CK, 3VG, 3VH…) et son montant. Un relevé par compte : la
  page additionne les comptes d'une même année.
- **Calcul du Cockpit**, à partir des transactions : dividendes bruts (montant
  reçu + retenue), intérêts, crédit d'impôt étranger (retenue plafonnée à
  15 %), plus et moins-values au prix moyen pondéré. L'écart avec le relevé
  s'affiche case par case ; au-delà d'un euro, il est signalé.
- **Frais.** Le Cockpit ajoute les frais d'achat au prix de revient et retire
  les frais de vente du prix de cession (article 150-0 D du CGI). Les
  attestations de Trade Republic ne les déduisent pas : le résultat « sans
  frais » est affiché pour comparer.
- **Année en cours** : calcul seul, marqué « provisoire ».
- **3916** : une fiche par compte à l'étranger, numéro à recopier soi-même.
- **Export Excel** : cases, cessions (2074), 3916 et notes.

## Règles, Halalitude, feuille de route, or

- **Règles.** Le code connaît des types de règles (ordres manuels par
  trimestre, frais d'ordre, montant minimal d'un achat, pas de nouvelle ligne
  sous une certaine valeur de portefeuille, ventes, lignes soldées,
  rechargements par carte, poids maximal d'une ligne). Leurs valeurs se règlent
  dans la page « Règles », avec une date d'effet ; l'ancienne valeur reste dans
  l'historique. Une règle ne bloque rien : une transaction importée qui s'en
  écarte est listée, et un motif s'écrit à côté. Une transaction n'est comparée
  qu'aux règles en vigueur le jour où elle a été passée.
- **Halalitude.** L'application ne vérifie rien : elle garde le statut relevé à
  la main dans les screeners (halal, douteux ou haram), avec la date de ce
  relevé et une note pour dire lesquels ont été consultés. Au-delà de 90 jours,
  le statut passe « à revérifier ».
- **Feuille de route.** Des cibles, pas des ordres : titre, compte, montant
  prévu, condition d'entrée, thèse. Si une cible porte un cours d'entrée, la
  page le signale quand le cours l'atteint ; rien d'autre ne se passe.
- **Or physique.** Des lots saisis à la main (poids d'or fin, prix payé),
  valorisés au cours mondial de l'or converti en euros, hors prime. L'or est
  compté à part : ni dans les poids, ni dans les règles, ni dans la courbe.
- **Fichier de réglages.** Les valeurs des règles, la feuille de route et les
  consignes de l'assistant s'exportent et s'importent en JSON depuis la page
  « Données ». Ce fichier est personnel : le `.gitignore` l'écarte du dépôt.

## Assistant

Un chat intégré, qui lit les données locales par des outils : positions, lignes
soldées, frais, règles et écarts, Halalitude, feuille de route, transactions,
cours, fiches du jour, veille hebdomadaire, revues trimestrielles, tickets
d'ordre, journal de décisions.

- **Clé d'API.** Elle se crée dans la console Anthropic et se saisit une fois
  dans la page « Assistant ». Elle est rangée dans le gestionnaire
  d'identifiants de Windows ; aucune page ni aucun export ne la réaffiche.
  L'API est facturée à l'usage, séparément d'un abonnement Claude.
- **Ce que l'assistant ne voit pas.** L'or physique et les coordonnées
  bancaires (IBAN, références de paiement) ne lui sont jamais transmis. Il lit
  les paiements par carte et le budget : ils partent donc vers l'API quand il
  les consulte.
- **Ce qu'il peut écrire.** Une note dans le journal de décisions, une
  proposition de cible sur la feuille de route (statut « idée », sans montant ni
  cours d'entrée), quand vous le lui demandez, le brouillon d'un ticket
  d'ordre, et des propositions de catégorie pour les transactions du budget,
  que vous acceptez ou refusez. Les quatre sont marqués comme venant de lui. Rien d'autre : ni règle,
  ni statut, ni motif, et il ne rend aucun ticket « prêt ».
- **Recherche web.** Un interrupteur dans le chat, éteint par défaut ; les
  sources s'affichent sous la réponse.
- **Coût.** Les tokens et un coût estimé s'affichent sous chaque réponse et par
  mois, face à un budget qui sert de repère sans rien bloquer. Le plafond réel
  se règle dans la console Anthropic.
- **Consignes personnelles.** Vos consignes et documents de référence se
  saisissent dans les réglages de l'assistant, ou s'importent avec le fichier
  de réglages. Le dépôt ne contient qu'une consigne générique.
- **Journal de décisions.** Une page pour noter une décision et son motif ;
  l'assistant le lit.

## Veille hebdomadaire

Chaque samedi matin, une tâche planifiée de Claude relève les faits publics de
la semaine (résultats, annonces, prochains rendez-vous) pour les entreprises de
`fiches/univers.json`, avec un court contexte macro, et les dépose dans
`veilles/`. Chaque fait porte sa date et sa source. Format et règles :
[`veilles/README.md`](veilles/README.md).

La veille couvre toute la liste et ne sait rien du portefeuille. C'est la page
« Veille », sur votre ordinateur, qui met en avant vos lignes et les cibles de
votre feuille de route, puis replie le reste. Les fonds ne sont pas couverts.

Ce sont des faits relevés par une IA : une erreur reste possible, d'où le lien
vers la source à côté de chacun.

La veille se termine par une **lecture de la semaine**, pour le marché puis par
secteur : ce qui pousse à la hausse, ce qui pousse à la baisse, ce qui
trancherait, et une balance (hausse, baisse ou partagée) avec un niveau de
confiance faible ou moyen. C'est une interprétation, tenue à part des faits :
une opinion argumentée qui se trompera régulièrement, pas une prédiction ni un
conseil en investissement. Le script refuse une lecture qui n'argumente qu'un
côté, qui annonce une confiance forte ou qui donne une consigne d'achat ou de
vente.

Pour savoir ce que ces lectures valent, la page compare chaque balance du
marché à ce que le MSCI World a fait, en euros, la semaine suivante. Une
balance « partagée » n'est pas notée. À côté du score figure celui de la
prévision la plus paresseuse, « hausse chaque semaine », sur les mêmes
semaines ; aucun taux de réussite n'est annoncé avant dix lectures notées.

## Revue trimestrielle

La page « Revues » arrête les chiffres d'un trimestre et les garde tels qu'ils
étaient : comptes, performance du trimestre (achats et ventes neutralisés) face
à un fonds du portefeuille, activité face aux règles, écarts et leurs motifs,
frais, lignes ouvertes et soldées, portefeuille et Halalitude, feuille de
route, fiches du trimestre, puis les règles en vigueur pour le trimestre
suivant.

- **L'application calcule, sans IA.** Les mêmes transactions redonnent la même
  revue. « Actualiser les chiffres » la recalcule.
- **Le commentaire de l'assistant est à la demande.** Un bouton lui envoie la
  revue ; sa lecture est gardée avec elle, et la discussion se poursuit dans la
  page « Assistant ». C'est un appel à l'API, compté dans la consommation.
- **Les conclusions sont les vôtres** : un champ libre, conservé quand les
  chiffres sont actualisés.
- **Export en Markdown**, pour l'archiver ou la relire ailleurs. Ce fichier est
  personnel : il ne va pas dans le dépôt.

L'accueil rappelle la revue du dernier trimestre terminé tant qu'elle n'a pas
été faite. Une revue rend compte ; elle ne propose aucun ordre.

## Tickets d'ordre

Un ticket prépare un ordre et le contrôle avant qu'il soit passé. **Rien ne
part de l'ordinateur** : l'ordre se passe ensuite à la main, dans l'application
Trade Republic. La page « Tickets » sert à écrire ce qui est prévu, à voir ce
que les règles en disent, puis à comparer avec ce qui a été fait.

Un ticket se crée depuis la page « Tickets », depuis une cible de la feuille de
route (« Préparer le ticket ») ou depuis la page d'un titre. Il porte le titre,
le compte, le sens, la quantité (ou un montant, dont la quantité est déduite),
le type d'ordre, un cours indicatif daté et les frais prévus.

| État | Ce que ça veut dire |
| --- | --- |
| Brouillon | En préparation ; tout se modifie |
| Prêt | Contrôlé ; un encadré donne ce qu'il faut recopier dans Trade Republic |
| Exécuté | Rapproché de la transaction importée ; le prévu s'affiche à côté du fait |
| Abandonné | Laissé de côté ; il se reprend ou se supprime |

Les contrôles se recalculent à chaque affichage :

- **Halalitude, à l'achat : le seul contrôle qui arrête.** Sans statut
  « halal » relevé depuis 90 jours au plus, le ticket reste un brouillon.
  « Douteux » arrête comme « haram », et aucun motif ne le débloque. Un ticket
  prêt dont le statut expire redevient un brouillon. Une vente n'est jamais
  arrêtée.
- **Règles du portefeuille : un motif écrit, rien de bloqué.** Achat minimal,
  ordres et frais du trimestre, nouvelle ligne, poids maximal, ventes et lignes
  soldées sont mesurés par le même code que la page « Règles », en comptant les
  tickets déjà prêts. Une règle dépassée demande un motif ; il suit ensuite la
  transaction, sans être saisi deux fois.
- **Avertissements, sans rien demander.** Ticket hors feuille de route, espèces
  estimées insuffisantes, ISIN hors UE et EEE pour le PEA, type de titre non
  connu, ordre saisi sans frais.
- **Une vente ne dépasse pas ce qui est détenu** sur le compte, ventes déjà
  prêtes comprises.

Après l'ordre, importer le nouvel export. Le rapprochement se fait de lui-même
quand une seule transaction est sûrement l'ordre : même titre, même compte,
même sens, passée dans les trente jours après que le ticket a été rendu prêt,
avec des frais, pour une quantité proche (10 %), dans la limite de cours si le
ticket en avait une et, pour un achat, un jour où le statut était « halal » et
à jour. Dans tous les autres cas, l'application liste les transactions
possibles et demande laquelle. « Défaire » annule un rapprochement : la
transaction écartée n'est plus reprise d'elle-même, et le motif copié à côté
d'elle est retiré.

Limites à connaître : le cours indicatif n'est pas le cours d'exécution ;
l'éligibilité au PEA se lit dans Trade Republic, l'application ne la certifie
pas ; les frais sont à 1 € par défaut et se corrigent sur le ticket.
L'application ne propose aucun ticket d'elle-même, ne conseille aucune taille
et ne fixe aucun objectif de cours.

## Où sont mes données

Dans `%LOCALAPPDATA%\cockpit-tr\cockpit.db` (un seul fichier). Le sauvegarder
revient à le copier. La variable d'environnement `COCKPIT_DATA_DIR` change
l'emplacement.

## Comment les chiffres sont calculés

Tout est recalculé à partir des transactions importées
(`src/cockpit/portfolio.py`).

- **Ligne** : un titre dans un compte.
- **Prix de revient** : au coût moyen. Une vente libère le coût moyen des
  titres vendus ; un fractionnement ou une attribution gratuite change la
  quantité, pas le coût.
- **Ligne soldée** : sa quantité est revenue à zéro. Résultat brut = vendu −
  acheté ; résultat net = brut − frais d'ordre. Les taxes sur transactions sont
  affichées à part.
- **Ordre manuel** : un achat ou une vente qui a payé des frais. Les exécutions
  du plan d'épargne et les arrondis sont gratuits et ne sont pas comptés.
- **Capital net apporté** : versements (avant frais de rechargement) moins
  dépenses par carte, le compte servant aussi de compte courant.
- **Capital net engagé** d'un compte : payé en achats moins reçu en ventes.
  La performance compare la valeur à ce capital.
- **Espèces** : estimation à partir des transactions.
- **Valeur dans le temps** : quantité détenue chaque jour, multipliée par le
  dernier cours connu en euros. Les quantités d'avant un fractionnement sont
  retraitées, comme le sont les historiques de cours publiés. Une ligne sans
  cours connu est comptée à son prix de revient, et ce montant est indiqué.

Un type de transaction inconnu est conservé et signalé à l'import, mais ignoré
dans les calculs : l'outil ne devine pas.

```powershell
uv run pytest                 # tests (données inventées)
uv run ruff check .           # style
uv run cockpit serve --no-open
cd frontend; npm run dev      # interface avec rechargement à chaud
```

Structure : `src/cockpit` (import, calculs, API FastAPI), `src/cockpit/market`
(source de cours, derrière une interface remplaçable), `frontend` (React,
TypeScript, Vite, Tailwind, Lightweight Charts), `tests`.
