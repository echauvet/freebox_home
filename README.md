<p align="center">
  <a href="README.md"><img src="docs/images/lang-fr-on.svg" height="48" alt="Français (version affichée)"></a>
  &nbsp;
  <a href="README.en.md"><img src="docs/images/lang-en-off.svg" height="48" alt="Read in English"></a>
</p>

<h1 align="center">Freebox Home pour Home Assistant</h1>

<p align="center">
  Votre Freebox Server, les appareils de son réseau, l'alarme Freebox Home, ses
  détecteurs, caméras et volets, dans Home Assistant.
</p>

<p align="center">
  <a href="https://github.com/echauvet/freebox_home/releases"><img src="https://img.shields.io/github/v/release/echauvet/freebox_home?label=version" alt="Version"></a>
  <a href="https://www.home-assistant.io/"><img src="https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5?logo=home-assistant&logoColor=white" alt="Home Assistant 2026.9+"></a>
  <a href="https://hacs.xyz/"><img src="https://img.shields.io/badge/HACS-custom-orange" alt="Dépôt personnalisé HACS"></a>
  <a href="https://github.com/echauvet/freebox_home/actions/workflows/validate.yml"><img src="https://github.com/echauvet/freebox_home/actions/workflows/validate.yml/badge.svg" alt="Validation"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-Apache%202.0-lightgrey" alt="Licence Apache 2.0"></a>
</p>

<p align="center">
  <a href="https://github.com/echauvet/freebox_home/releases/tag/v3.4.1">
    <img src="https://img.shields.io/badge/version-3.4.1-2ea44f?style=for-the-badge"
         alt="Version 3.4.1">
  </a>
</p>

<p align="center">
  <img src="docs/images/highlights.fr.svg" width="760"
       alt="Présence des appareils poussée en temps réel ; alarme Freebox avec détecteurs et télécommandes ; volets io-homecontrol et RTS, flux des caméras ; le routeur : connexion, ports, disques, Wi-Fi et appels ; autoréparation : la box est redémarrée quand io-homecontrol bloque">
</p>

> [!TIP]
> **Nouveautés de la 3.4 :** l'API Freebox est désormais interne à
> l'intégration (dossier [`api/`](api)). Plus aucune dépendance à la
> bibliothèque officielle `freebox-api` : rien à installer en plus, et chaque requête
> envoyée à la box est typée et testée. Votre jeton d'application est
> conservé, rien à refaire. Installez la 3.4.1 : il manquait un fichier à la
> 3.4.0. [Pourquoi ce choix](#une-api-freebox-intégrée--fini-la-bibliothèque-officielle)
>
> **3.3.4**, pour les mainteneurs : le code est réorganisé (modules qui
> dialoguent avec la box dans `box/`, domotique dans son propre module), sans
> changement pour les utilisateurs. Voir
> [Contribuer](#contribuer-crédits-et-licence).
>
> **3.3.3 :** la box est davantage ménagée (67 % de requêtes
> en moins qu'en 2.0.0, connexion maintenue, requêtes espacées), et ses
> redémarrages sont gérés proprement : les entités deviennent indisponibles
> aussitôt et reviennent dès que la box répond.
>
> **3.3.2 :** l'icône et le logo Freebox Home dans Home Assistant, et
> l'échelle de qualité complète jusqu'au niveau platine, avec chaque ligne de
> code testée.
>
> **3.3.1 :** la Mini 4K et la One sont reconnues, un guide par modèle de box,
> et les mises à jour du firmware sont suivies sans redémarrage.
>
> **Depuis la 3.3.0 :** l'essentiel de l'API Freebox est disponible :
> réseaux Wi-Fi, filtres parentaux, redirections de ports, partages, écran, 4G,
> ligne xDSL/fibre, téléchargements, Freebox Players, réveil par le réseau et
> sonnerie des téléphones. Ces entités sont désactivées par défaut et ne coûtent
> aucune requête tant que vous ne les activez pas.

<p align="center">
  <a href="#box-compatibles">Box compatibles</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#entités">Entités</a> ·
  <a href="#options">Options</a> ·
  <a href="#mises-à-jour-des-données">Mises à jour</a> ·
  <a href="#endurance-de-la-box">Endurance</a> ·
  <a href="#dépannage">Dépannage</a>
</p>

## Box compatibles

<p align="center">
  <img src="docs/images/supported-boxes.fr.svg" width="760"
       alt="Freebox compatibles : Ultra (2024, fbxgw9) et Delta (2018, fbxgw7) avec Freebox Home ; Pop (2020, fbxgw8), Revolution (2010, fbxgw-r…/full), Mini 4K (2015, fbxgw-r…/mini) et One (2018, fbxgw-r…/one) sans. Tous les modèles : routeur, réseau, stockage, Wi-Fi, contrôle parental, redirections de ports, réveil par le réseau, partages, téléchargements. Delta : agrégation 4G et pilotage du Player ; Pop : pilotage du Player ; Revolution : luminosité de l'écran LCD, sans agrégation 4G">
  <br><sub>Photos de Wikimedia Commons, détourées : Pop par
  <a href="https://commons.wikimedia.org/wiki/File:Freebox_Pop_Server_V8.jpg">AmineDu60</a>,
  Revolution par <a href="https://commons.wikimedia.org/wiki/File:Freebox_v6_-1010617.jpg">Weweje</a> (CC BY-SA 3.0),
  Mini 4K par <a href="https://commons.wikimedia.org/wiki/File:Freebox_mini_4k.jpg">Weweje</a> ;
  CC BY-SA 4.0 sauf mention. Pas encore de photo libre de l'Ultra, de la Delta ni de la One.</sub>
</p>

**Votre box :** [Ultra](#freebox-ultra) · [Delta](#freebox-delta) · [Pop](#freebox-pop) · [Revolution](#freebox-revolution) · [Mini 4K](#freebox-mini-4k) · [One](#freebox-one)

| Votre box | Sortie | Comment la reconnaître | Wi-Fi du Server | Identifiant de modèle |
|---|:---:|---|---|---|
| [**Freebox Ultra**](#freebox-ultra) (et Ultra Essentiel) | 2024 | Livrée avec le Player Pop ou une Apple TV 4K | Wi-Fi 7 | `fbxgw9-r1/full` |
| [**Freebox Delta**](#freebox-delta) (et Delta S) | 2018 | Player conçu avec Devialet ; le Server porte la centrale d'alarme | Wi-Fi 5 (tribande) | `fbxgw7-r1/full` |
| [**Freebox Pop**](#freebox-pop) | 2020 | Player Android TV (Player Pop) | Wi-Fi 5, 6 (Server 2022) ou 7 (Server 2024) | `fbxgw8-r1/full` |
| [**Freebox Revolution**](#freebox-revolution) | 2010 | Server noir dessiné par Philippe Starck, horloge en façade | Wi-Fi 4 ; Wi-Fi 5 dès la r3 (2014) | `fbxgw-r…/full` |
| [**Freebox Mini 4K**](#freebox-mini-4k) | 2015 | Petit Server, Player Android TV | Wi-Fi 4 ; Wi-Fi 5 sur la r2 | `fbxgw-r…/mini` |
| [**Freebox One**](#freebox-one) | 2018 | Sortie avec la Delta ; Server identique à celui de la Mini 4K | Wi-Fi 4 (Wi-Fi 5 sur le Player) | `fbxgw-r…/one` |

Le modèle s'affiche dans **Freebox OS**, l'application Freebox et, une fois la
box ajoutée, sa page d'appareil dans Home Assistant. Les variantes partagent
l'identifiant de leur modèle. Wi-Fi d'après
[Wikipédia](https://fr.wikipedia.org/wiki/Freebox).

**Équipements Freebox Home** (Ultra et Delta) : alarme (F-MSEC07A), détecteurs
de mouvement (F-HAPIR01A), détecteurs d'ouverture (F-HADWS01A), télécommandes
(F-HAKFB01A), caméras (F-HACAM01A), volets et fenêtres io-homecontrol, volets
Somfy RTS, et sorties tout-ou-rien des autres équipements appairés.

**Fonctions par modèle.** ✅ disponible · ❌ absente · *auto* : dépend du
matériel ou de l'abonnement ; détectée au démarrage (une fonction absente reste
indisponible et n'est plus jamais demandée).

| Fonction | Ultra | Delta | Pop | Revolution | Mini 4K | One |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Routeur, appareils du réseau, Wi-Fi, ports LAN, appels, disques | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Freebox Home (alarme, détecteurs, volets, caméras) | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ |
| Réseaux Wi-Fi, WPS, planification · filtres parentaux · redirections, DMZ, UPnP · partages · téléchargements · réveil par le réseau | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Détails de la ligne : xDSL ou fibre, selon l'abonnement | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| Agrégation 4G | *auto* | ✅ | *auto* | ❌ | *auto* | *auto* |
| Luminosité de l'écran · bandeau LED | *auto* | *auto* | *auto* | *auto* (écran ✅) | *auto* | *auto* |
| Sonnerie DECT / téléphone analogique | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| Lecteur multimédia : Freebox Players seulement (pas l'Apple TV) | *auto* | ✅ | ✅ | *auto* | *auto* | *auto* |

## Installation

Nécessite Home Assistant 2026.9+, et rien d'autre : l'API Freebox est
intégrée au code (dossier [`api/`](api)), sans dépendance externe.

- **HACS** (recommandé) : ⋮ → **Dépôts personnalisés**, ajoutez
  `https://github.com/echauvet/freebox_home` en tant qu'**Intégration**,
  installez **Freebox Home**, redémarrez Home Assistant.
- **À la main** : copiez ce dépôt dans `config/custom_components/freebox_home/`
  (`git clone https://github.com/echauvet/freebox_home.git config/custom_components/freebox_home`),
  redémarrez Home Assistant.

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.fr.svg" width="760"
       alt="Trois étapes : 1. ajouter Freebox Home dans Paramètres, Appareils et services ; 2. accepter la demande sur l'écran du Freebox Server ou dans l'app Freebox Connect ; 3. donner les droits dans Freebox OS, Gestion des accès, Applications">
</p>

1. **Paramètres → Appareils et services → Ajouter une intégration → Freebox
   Home**, ou acceptez la Freebox découverte. En local : hôte
   `mafreebox.freebox.fr`, port `443`.
2. Validez, puis acceptez la demande sur l'écran de la Freebox (ou dans l'app
   Freebox Connect).
3. Dans Freebox OS, **Paramètres de la Freebox → Gestion des accès →
   Applications**, accordez :

   | Droit | Sert à |
   |---|---|
   | Domotique et alarme (`home`) | Équipements Freebox Home |
   | Caméras (`camera`) | Flux et instantanés des caméras |
   | Réglages de la Freebox (`settings`) | Wi-Fi, redémarrage ; en option réseaux Wi-Fi, redirections de ports, partages, écran, 4G |
   | Appels (`calls`) | Appels manqués, bouton « Marquer les appels comme lus » |
   | Contrôle parental (`parental`)\* | Interrupteurs des filtres parentaux |
   | Gestionnaire de téléchargements (`downloader`)\* | Capteurs de téléchargement, sélection du mode, action `add_download` |
   | Contrôle du Freebox Player (`player`)\* | Lecteurs multimédias Freebox Player |

   \* Seulement pour les entités optionnelles, désactivées par défaut. Sans ce
   droit, la commande échoue avec un message qui le nomme.

- **À distance** : utilisez `api_domain` et `https_port` affichés sur
  http://mafreebox.freebox.fr/api_version (par ex. `xxxxxxxx.fbxos.fr`, `44392`).
- Une box découverte remplit l'hôte et le port, et l'entrée suit son port s'il
  change (cela arrive après un redémarrage). Pour les changer : **⋮ →
  Reconfigurer** ; le jeton est conservé, la box n'affiche aucune nouvelle
  demande.
- Le nom affiché dans Freebox OS (nom d'hôte de Home Assistant) est purement
  descriptif : le changer n'invalide pas le jeton. Pas de configuration YAML.

### Votre box en détail

#### Freebox Ultra

- Freebox Home (alarme, détecteurs, volets, caméras) avec le droit **home** ;
  la box redémarre seule quand [io-homecontrol est bloqué](#redémarrage-quand-io-homecontrol-est-bloqué).
- Lecteur multimédia pour le Player Pop seulement (une Apple TV 4K n'est pas un
  Freebox Player).
- L'Ultra Essentiel se comporte de la même façon.

#### Freebox Delta

- Freebox Home, centrale d'alarme dans le Server ; la box redémarre seule quand
  [io-homecontrol est bloqué](#redémarrage-quand-io-homecontrol-est-bloqué).
- Interrupteur d'agrégation 4G et lecteur multimédia du Player Devialet (tous
  deux désactivés par défaut, voir [Entités](#entités)).
- La Delta S se comporte de la même façon.

#### Freebox Pop

- Pas de Freebox Home : entités routeur, réseau et stockage seulement, plus les
  [groupes facultatifs](#entités) du tableau ci-dessus.
- Lecteur multimédia pour le Player Pop (désactivé par défaut).

#### Freebox Revolution

- Pas de Freebox Home ni d'agrégation 4G.
- Luminosité de l'écran en façade (nombre, désactivé par défaut).

#### Freebox Mini 4K

- Pas de Freebox Home ; les autres fonctions sont détectées au démarrage.

#### Freebox One

- Pas de Freebox Home ; les autres fonctions sont détectées au démarrage.

## Entités

| Plateforme | Entités |
|---|---|
| Panneau d'alarme | Alarme Freebox : absent, présent, désarmé, déclenchement ; code facultatif |
| Capteur binaire | Mouvement, ouverture de porte ou de fenêtre, sabotage, lien des ports LAN, RAID dégradé, lien fibre* |
| Bouton | Redémarrer la Freebox, marquer les appels comme lus, faire sonner les combinés DECT / le téléphone analogique*, WPS par réseau Wi-Fi*, réveil par le réseau (Wake-on-LAN) par appareil* |
| Caméra | Caméras Freebox : flux HLS, instantanés |
| Volet | Volets io-homecontrol avec position, volets RTS (monter, descendre, stop) |
| Suivi d'appareil | Appareils connectés au réseau de la Freebox, et le routeur |
| Lecteur multimédia | Freebox Players* : état, volume, lecture/pause/stop, suivant/précédent, ouverture d'une URL |
| Nombre | Luminosité de l'écran et du bandeau LED* |
| Sélection | Mode de téléchargement* (normal, réduit, en pause, planifié) |
| Capteur | Températures, ventilateurs, connexion (état, débits, adresses IPv4 et IPv6, bande passante de la ligne), débit et trafic des ports LAN, appels manqués, espace libre des disques, niveaux de batterie, dernière action des télécommandes ; ligne xDSL (état, atténuation, marge de bruit, débit max) ou puissance optique de la fibre*, débits et téléchargements actifs*, appareils par réseau Wi-Fi* |
| Interrupteur | Wi-Fi, sorties tout-ou-rien des équipements domotiques ; par réseau Wi-Fi*, planification Wi-Fi*, filtres parentaux (accès Internet)*, redirections de ports*, DMZ*, UPnP*, partages Windows / Mac*, FTP*, UPnP AV*, AirMedia*, agrégation 4G*, bandeau LED* |

\* Désactivées par défaut : la box n'est interrogée sur ces données que si l'une
de ces entités est activée (voir [Endurance de la box](#endurance-de-la-box)).
L'action `freebox_home.add_download` ajoute un téléchargement depuis une URL ou
un lien magnet.

<p align="center">
  <img src="docs/images/entity-map.fr.svg" width="760"
       alt="Carte des entités : routeur, Freebox Home, réseau et stockage produisent des capteurs, l'alarme, les volets, les caméras, les suivis, les ports LAN, les disques et les RAID">
</p>

- Les entités domotiques demandent une Ultra ou une Delta et le droit **home**.
- Les entités portent le nom de leur appareil, plus le nom de l'entité quand ce
  n'est pas sa fonction principale : un volet s'appelle « Cuisine », le débit
  descendant « Freebox Server Débit descendant ».
- Un équipement renommé dans l'application Freebox l'est aussi dans Home
  Assistant, sauf si vous l'avez renommé dans Home Assistant.
- Les capteurs de trafic des ports LAN sont désactivés par défaut (une requête
  chacun, seulement s'il est activé).
- Les nouveaux équipements domotiques et partitions de disque apparaissent sans
  rechargement ; une mise à jour du firmware de la Freebox s'affiche sur la page
  de l'appareil au relevé suivant de l'état de la box.
- Températures, ventilateurs, débits et valeurs de ligne gardent des
  statistiques à long terme.

## Options

**Paramètres → Appareils et services → Freebox Home → Configurer** ;
l'enregistrement recharge l'intégration.

| Section | Option | Plage | Par défaut |
|---|---|---|---|
| — | Code d'alarme, demandé pour armer et désarmer s'il est renseigné | texte | aucun |
| Interrogation | Équipements domotiques (avec des détecteurs d'alarme) | 2–300 s | 10 s |
| Interrogation | Appareils connectés | 10–600 s | 30 s |
| Interrogation | État de la box : températures, ventilateurs, connexion, joignabilité | 15–600 s | 120 s |
| Interrogation | Ports LAN | 15–600 s | 120 s |
| Interrogation | Appels · Wi-Fi | 60–3600 s | 300 s |
| Interrogation | Disques | 300–86400 s | 1800 s |
| Interrogation | Réglages de la box* · Détails de la ligne* | 60–86400 s · 60–3600 s | 900 s · 300 s |
| Interrogation | Téléchargements* · Freebox Players* | 15–3600 s · 10–600 s | 60 s · 30 s |
| Suivi après une commande | Intervalle · Durée maximale | 1–5 s · 30–120 s | 3 s · 60 s |
| Redémarrage | Redémarrer si io-homecontrol est bloqué | oui / non | **oui** |
| Redémarrage | Redémarrer tous les N jours · à l'heure (locale) | 0–30 (0 désactive) · heure | 0 · 03:00 |

Un intervalle plus court réagit plus vite mais charge davantage la box. Sans
détecteur d'alarme, la domotique est interrogée au plus toutes les 60 s ; quand
la box pousse les changements, les rythmes plus lents (5 min domotique, 10 min
appareils connectés) s'appliquent s'ils sont plus longs que l'option.

> [!WARNING]
> Un redémarrage coupe internet, le téléphone et le lien avec l'alarme pendant
> quelques minutes. Le redémarrage planifié est désactivé par défaut ; celui
> lié à io-homecontrol est activé, car il n'agit que lorsque les volets sont
> déjà hors service.

## Mises à jour des données

<p align="center">
  <img src="docs/images/architecture.fr.svg" width="760"
       alt="Architecture : Home Assistant, Freebox Home, une session API sérialisée, interrogations REST, événements WebSocket, état du routeur, topics de changement et entités">
</p>

<p align="center">
  <img src="docs/images/update-flow.fr.svg" width="760"
       alt="La Freebox pousse la présence des appareils et les événements domotiques par un seul WebSocket ; le reste est demandé une requête à la fois : alarme et capteurs 10 s, état de l'alarme 60 s, état de la box et ports LAN 2 min, appels et Wi-Fi 5 min, liste des appareils 10 min, disques 30 min ; après une commande, toutes les 3 s pendant 60 s au plus">
</p>

- Une seule session API sérialisée ; les entités n'interrogent jamais la box,
  elles ne sont mises à jour que si leurs données changent ou si la box devient
  joignable ou injoignable.
- **Poussé** : la présence des appareils en temps réel, et les changements
  domotiques sur les box qui les poussent (vérifié à chaque connexion).
- **Demandé** une requête à la fois, aux rythmes ci-dessus. La liste complète
  des appareils est lue toutes les 30 s quand la présence n'est pas poussée ;
  l'état de l'alarme est aussi relu aussitôt qu'un de ses détecteurs change.
- **Après une commande** (volet, interrupteur, alarme), l'équipement est suivi
  toutes les 3 s jusqu'à ce qu'il atteigne sa cible ou ne change plus.

Les diagnostics montrent les intervalles en cours et les événements poussés par
la box.

## Endurance de la box

Sous un flux continu de requêtes, certaines Freebox se dégradent au bout d'un
ou deux jours ; le plus souvent, la **radio io-homecontrol** (volets Somfy io,
Velux…) ne fait plus rien bouger alors que la box répond toujours, jusqu'à un
redémarrage. L'intégration sollicite la box le moins possible, et la redémarre
quand la radio est bloquée.

<p align="center">
  <img src="docs/images/requests-per-hour.fr.svg" width="760"
       alt="Requêtes par heure : 1 654 en 2.0.0, 544 en 3.3.3 (67 % de moins) ; liste domotique 720 à 360, détail de l'alarme 720 à 60, état de la box 120 à 60, ports LAN 60 à 30, appareils, appels, Wi-Fi et disques 34">
</p>

- **Jamais de rafale** : une requête à la fois, espacées d'au moins 0,25 s
  (après un redémarrage, les premières lectures sont étalées), chaque donnée à
  son rythme.
- **Poussé plutôt que demandé** : la présence des appareils arrive par le
  WebSocket, la liste complète n'est lue que toutes les 10 min. Le WebSocket est
  connecté en quelques secondes ; un événement refusé par la box coûte une
  reconnexion immédiate, une seule fois : les refus sont mémorisés d'un
  redémarrage à l'autre, et redemandés seulement après une mise à jour du
  firmware.
- **Aucune requête inutile** : détail de l'alarme toutes les 60 s ; trafic des
  ports LAN seulement pour les capteurs activés ; les fonctions refusées par la
  box (RAID, ports LAN, appareils en mode bridge, événements domotiques) ne sont
  plus redemandées.
- **Une session, un WebSocket**, réutilisés jusqu'à expiration et fermés au
  déchargement.
  La connexion HTTPS reste ouverte 50 s entre deux requêtes (la box la garde
  60 s) : la box ne renégocie pas TLS à chaque requête.
- **Droit manquant** : tant que le droit *home* manque, il est vérifié une fois
  par minute, pas à chaque relevé.
- **Box qui redémarre** : la première requête sans réponse fait vérifier la box
  aussitôt ; tant qu'elle ne répond pas, ses entités sont indisponibles et seule
  cette vérification tourne, toutes les 30 s, jusqu'à son retour. Le WebSocket
  n'est compté connecté qu'une fois son inscription acceptée par la box.

Gardez les intervalles par défaut ou plus longs (réduire l'un d'eux est la
première chose à annuler si la box devient instable). La domotique à 5 s au lieu
de 10 s double à peu près la charge.

### Redémarrage quand io-homecontrol est bloqué

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.fr.svg" width="760"
       alt="Un volet qui n'est pas à sa cible reçoit l'ordre de bouger et il est suivi toutes les 3 s pendant 60 s au plus. S'il a bougé, échecs et alerte sont effacés. Sinon, au deuxième échec de suite en moins d'une heure, la box est redémarrée avec une alerte si l'option est active et la box allumée depuis 6 heures ou plus ; sinon une alerte conseille de la redémarrer.">
</p>

Deux mouvements de suite sans réaction en moins d'une heure : la box est
redémarrée et une alerte de réparation vous prévient (option désactivée,
l'alerte conseille seulement de redémarrer).

- Seuls les mouvements comptent : pas un volet déjà à sa cible, un arrêt ou un
  équipement non io-homecontrol.
- Jamais dans les 6 heures qui suivent le dernier démarrage : pas de boucle.
- L'alerte disparaît dès qu'un équipement réagit de nouveau.
- Cela remplace une automatisation de redémarrage nocturne ou **Redémarrer tous
  les N jours**. Un blocage n'est vu que lorsqu'un volet reçoit un ordre : des
  volets commandés chaque jour le révèlent en deux mouvements.

| Où | Quoi chercher |
|---|---|
| **Paramètres → Réparations** | *Freebox redémarrée : io-homecontrol était bloqué*, ou *Les appareils io-homecontrol de la Freebox ne répondent plus* si l'option est désactivée |
| Journal de Home Assistant (en anglais) | `io-homecontrol device … did not react to a command`, puis `io-homecontrol of Freebox … looks hung: rebooting the box` |
| Diagnostics | `io_homecontrol_hung`, `box_uptime` (secondes depuis le démarrage de la box), `poll_intervals`, `events` |

## Mise à jour depuis la 1.x

Les entrées 1.x ne sont plus converties : elles restent en *Erreur de
migration*, avec une alerte de réparation. Pour **garder identifiants d'entités
et historique**, installez d'abord la
[2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) et
redémarrez une fois (lisez les notes de la 2.0.0 du
[journal des modifications](CHANGELOG.md)) ; sinon **repartez de zéro** en
supprimant la Freebox puis en l'ajoutant de nouveau.

L'action `freebox_home.reboot` est obsolète (supprimée avec Home Assistant
2027.6) : utilisez `button.press` sur le bouton *Redémarrer* de la box.

<details>
<summary><b>Exemples</b> (les identifiants d'entités dépendent des noms de vos appareils)</summary>

```yaml
# Être prévenu quand une porte s'ouvre alarme armée
automation:
  - alias: "Porte ouverte alarme armée"
    triggers:
      - trigger: state
        entity_id: binary_sensor.porte_d_entree
        to: "on"
    conditions:
      - condition: state
        entity_id: alarm_control_panel.alarme
        state: [armed_away, armed_home]
    actions:
      - action: notify.notify
        data:
          message: "Porte d'entrée ouverte alors que l'alarme est armée"
  # Fermer les volets au coucher du soleil
  - alias: "Fermer les volets au coucher du soleil"
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: cover.close_cover
        target:
          entity_id: [cover.cuisine, cover.salon]
  # Être prévenu quand la connexion internet tombe
  - alias: "Internet coupé"
    triggers:
      - trigger: state
        entity_id: sensor.freebox_server_etat_de_la_connexion
        to: down
        for: "00:02:00"
    actions:
      - action: notify.notify
        data:
          message: "La Freebox a perdu sa connexion internet"

# Utiliser la dernière action d'une télécommande dans un modèle
template:
  - binary_sensor:
      - name: "Alarme armée depuis la télécommande"
        state: "{{ states('sensor.telecommande_derniere_action') in ['alarm_1_on', 'alarm_2_on'] }}"
```

```yaml
# Carte de tableau de bord avec l'alarme et les appels manqués
type: vertical-stack
cards:
  - type: alarm-panel
    entity: alarm_control_panel.alarme
    states: [arm_home, arm_away]
  - type: entities
    entities:
      - sensor.freebox_server_appels_manques
      - button.freebox_server_marquer_les_appels_comme_lus
      - switch.freebox_server_wi_fi
```

</details>

## Dépannage

| Symptôme | Que faire |
|---|---|
| **Nouvelle authentification demandée** | Jeton refusé (révoqué, ou box remplacée) : ouvrez la notification, validez, acceptez sur l'écran de la box. |
| **Connexion impossible** | Vérifiez l'hôte et le port ; `fbxos.fr` demande l'accès à distance activé dans Freebox OS. Home Assistant réessaie tout seul. |
| **Erreur de migration** après une mise à jour | Entrée 1.x : voir [Mise à jour depuis la 1.x](#mise-à-jour-depuis-la-1x). |
| **Équipements domotiques absents** | Accordez le droit *home* (une alerte de réparation le signale) : ils apparaissent en moins d'une minute, sans rechargement. |
| **Les volets io-homecontrol ne bougent plus** | La radio est bloquée : redémarrez, ou laissez l'intégration le faire ([voir plus haut](#redémarrage-quand-io-homecontrol-est-bloqué)). |
| **Réparation : action de redémarrage obsolète** | Remplacez `freebox_home.reboot` par `button.press` sur *Redémarrer*. |
| **Un appareil ne se met pas à jour** | Page de l'appareil → ⋮ → *Télécharger les diagnostics* (identifiants et adresses masqués). |
| **Un appareil a été retiré de la Freebox** | Ses entités deviennent indisponibles : supprimez-le depuis sa page (⋮ → *Supprimer*). |

**Journaux de débogage** : dans **Freebox Home → ⋮**, activez la journalisation
de débogage, reproduisez, puis désactivez-la pour télécharger le journal (ou
`custom_components.freebox_home: debug` sous `logger: logs:`). Pour signaler un
problème, indiquez le modèle et le firmware de la Freebox, les versions de Home
Assistant et de l'intégration, et les lignes de journal utiles.

## Limites connues

- L'alarme Freebox n'a pas de mode « nuit ».
- Une alarme armée ou désarmée hors de Home Assistant peut mettre jusqu'à 60 s à
  s'afficher, sauf si l'un de ses détecteurs change entre-temps.
- Les détecteurs de mouvement et d'ouverture sont interrogés toutes les 10 s
  s'ils ne sont pas poussés : un mouvement plus bref peut passer inaperçu (la box
  déclenche quand même l'alarme).
- Une radio io-homecontrol bloquée n'est détectée que lorsqu'un volet reçoit un
  ordre.
- Températures, ventilateurs et ports LAN dépendent du modèle.
- En mode bridge, seul le suivi du routeur reste.
- Les flux et instantanés des caméras demandent que Home Assistant soit sur le
  réseau de la Freebox, même s'il joint la box à distance.
- Couper le Wi-Fi coupe aussi Home Assistant s'il joint la box en Wi-Fi.

## Désinstallation

1. **Paramètres → Appareils et services → Freebox Home → ⋮ → Supprimer**
   (supprime aussi le jeton et la planification du redémarrage).
2. Révoquez Home Assistant dans Freebox OS, **Paramètres de la Freebox → Gestion
   des accès → Applications**.
3. Retirez le dépôt de HACS, ou supprimez `config/custom_components/freebox_home/`,
   puis redémarrez Home Assistant.

## Une API Freebox intégrée : fini la bibliothèque officielle

Depuis la 3.4.0, l'intégration n'utilise plus `freebox-api`, la bibliothèque
officielle de l'intégration Freebox de Home Assistant. Elle dialogue
directement avec la box, grâce à sa propre API, dans le dossier [`api/`](api).

```
Avant :  Home Assistant ─▶ freebox_home ─▶ freebox-api (bibliothèque officielle) ─▶ box
3.4.0 :  Home Assistant ─▶ freebox_home, avec son API interne (api/) ─────────────▶ box
```

### Pourquoi s'en séparer

| Problème avec la bibliothèque | Conséquence | Avec `api/` |
|---|---|---|
| Lecture du jeton et préparation du HTTPS faites dans la boucle de Home Assistant | Appels bloquants : il fallait réécrire sa connexion | Faites à part, sans bloquer |
| Une page d'erreur (box qui redémarre) renvoyée comme si c'était une réponse | Il fallait la détecter et la convertir | Traitée comme une absence de réponse |
| Nouveau jeton demandé dès que la version ou le nom de l'application change | Il fallait réécrire la lecture du jeton | Le jeton reste valable (la box ne le lie qu'à l'application) |
| Pas de WebSocket ni de vitesse des téléchargements | Il fallait accéder à ses parties internes | Prévus dans `api/` |
| Code d'erreur de la box seulement dans le texte du message | Il fallait le retrouver dans le message | Porté par l'erreur |
| Pas de typage, usage de réglages obsolètes d'aiohttp | Vérification de types désactivée pour elle, avertissements | Tout est typé, sans avertissement |
| Peu de tests, propositions de correction en attente de relecture | Chaque correction dépendait d'une nouvelle version publiée | Les corrections sortent avec l'intégration |
| Une seule version installée, partagée avec l'intégration Freebox de Home Assistant | Risque de conflit de versions | Rien à installer |

Comme l'intégration n'utilise qu'une soixantaine de requêtes, les écrire
directement coûte moins cher que de contourner la bibliothèque : environ
900 lignes commentaires compris, sans aucun contournement.

### Ce que cela change pour vous

- **Rien à refaire :** le jeton d'application, les entités et les options sont
  conservés.
- **Rien à installer :** l'intégration n'a plus aucune dépendance.
- **Plus fiable :** chaque requête (verbe, chemin, contenu) est testée contre
  une fausse box. Les tests ne demandent aucune Freebox et valent pour tous
  les modèles.
- **Journaux de débogage :** ils viennent de
  `custom_components.freebox_home.api`, au lieu de `freebox_api`.

Merci à `freebox-api`, dont le travail a servi de base. Les améliorations
utiles à tous lui ont été proposées
([hacf-fr/freebox-api#1108](https://github.com/hacf-fr/freebox-api/pull/1108)).

## Contribuer, crédits et licence

Signalements, traductions et code sont les bienvenus : voir
[CONTRIBUTING.md](CONTRIBUTING.md) (en anglais : architecture, deux suites de
tests, vérifications, ajout d'une langue). L'intégration suit l'[échelle de
qualité](quality_scale.yaml) de Home Assistant jusqu'au niveau platine, et
chaque ligne de code est testée.

Le code est rangé en quatre niveaux :

| Dossier | Contenu |
|---|---|
| racine | Installation, configuration, diagnostic et plateformes (capteurs, volets, alarme…), que Home Assistant exige à cet endroit |
| [`box/`](box) | Tout ce qui dialogue avec la box : session, routeur, domotique, WebSocket, fonctions optionnelles |
| [`api/`](api) | L'API Freebox OS, interne à l'intégration (plus de dépendance à `freebox-api`) : connexion, jeton, requêtes, WebSocket ; sans Home Assistant |
| [`logic/`](logic) | Décisions pures (intervalles, lecture des appareils, santé io-homecontrol…), testées sans Home Assistant |

Le README de chaque dossier liste ses fichiers, et le tableau
[Where to look](CONTRIBUTING.md#where-to-look) (en anglais) mène d'une tâche
(corriger une entité, changer un intervalle, suivre une requête en échec…) au
fichier à ouvrir.

Fondée sur l'intégration Freebox du cœur de Home Assistant, étendue à Freebox
Home. Mainteneurs : [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) et
[@echauvet](https://github.com/echauvet). Publiée sous
[licence Apache 2.0](LICENSE).

<sub>Freebox est une marque de Free SAS. Ce projet n'est ni affilié à Free ni
approuvé par Free ; les illustrations sont dessinées pour ce README.</sub>
