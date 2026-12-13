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

<p align="center"><a href="README.md">English</a> · <b>Français</b></p>

<p align="center">
  <a href="https://github.com/echauvet/freebox_home/releases/tag/v3.3.0">
    <img src="https://img.shields.io/badge/version-3.3.0-2ea44f?style=for-the-badge"
         alt="Version 3.3.0">
  </a>
</p>

<p align="center">
  <img src="docs/images/highlights.fr.svg" width="760"
       alt="Présence des appareils poussée en temps réel ; alarme Freebox avec détecteurs et télécommandes ; volets io-homecontrol et RTS, flux des caméras ; le routeur : connexion, ports, disques, Wi-Fi et appels ; autoréparation : la box est redémarrée quand io-homecontrol bloque">
</p>

<table>
<tr>
<td><b>⚡ Temps réel</b><br>La box pousse les appareils qui arrivent ou quittent le réseau.</td>
<td><b>🛡️ Douce avec la box</b><br>Une requête à la fois, environ 600 requêtes/heure avec une alarme.</td>
</tr>
<tr>
<td><b>🔧 Autoréparation</b><br>Redémarre la box lorsque io-homecontrol ne répond plus.</td>
<td><b>🌍 Bilingue</b><br>Français et anglais, selon la langue de Home Assistant.</td>
</tr>
</table>

> [!TIP]
> **Nouveautés de la 3.3.0 :** l'essentiel de l'API Freebox est disponible :
> réseaux Wi-Fi, filtres parentaux, redirections de ports, partages, écran, 4G,
> ligne xDSL/fibre, téléchargements, Freebox Players, réveil par le réseau et
> sonnerie des téléphones. Ces entités sont désactivées par défaut et ne coûtent
> aucune requête tant que vous ne les activez pas.

<p align="center">
  <a href="#box-compatibles">Box compatibles</a> ·
  <a href="#installation">Installation</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#entités">Entités</a> ·
  <a href="#options">Options</a> ·
  <a href="#mises-à-jour-des-données">Mises à jour</a> ·
  <a href="#endurance-de-la-box">Endurance</a> ·
  <a href="#exemples">Exemples</a> ·
  <a href="#dépannage">Dépannage</a>
</p>

## Architecture

<p align="center">
  <img src="docs/images/architecture.fr.svg" width="760"
       alt="Architecture : Home Assistant, Freebox Home, une session API sérialisée, interrogations REST, événements WebSocket, état du routeur, topics de changement et entités">
</p>

L'intégration conserve une seule session API sérialisée, publie uniquement les
données modifiées et évite aux entités d'interroger directement la box.

## Box compatibles

<p align="center">
  <img src="docs/images/supported-boxes.fr.svg" width="760"
       alt="Freebox compatibles : Ultra (2024, fbxgw9) et Delta (2018, fbxgw7) avec routeur, réseau, stockage et Freebox Home ; Pop (2020, fbxgw8) et Revolution (2010, fbxgw-r) avec routeur, réseau et stockage seulement">
</p>

| Votre box | Sortie | Comment la reconnaître | Identifiant de modèle | Routeur, réseau, stockage | Freebox Home |
|---|:---:|---|---|:---:|:---:|
| **Freebox Ultra** | 2024 | Wi-Fi 7, livrée avec le Player Pop ou une Apple TV 4K | `fbxgw9-r1/full` | ✅ | ✅ |
| **Freebox Delta** | 2018 | Player conçu avec Devialet ; le Server porte la centrale d'alarme | `fbxgw7-r1/full` | ✅ | ✅ |
| **Freebox Pop** | 2020 | Player Android TV (Player Pop) | `fbxgw8-r1/full` | ✅ | — |
| **Freebox Revolution** | 2010 | Server noir dessiné par Philippe Starck, horloge en façade | commence par `fbxgw-r` | ✅ | — |

Vous ne savez pas laquelle vous avez ? Son nom s'affiche dans **Freebox OS** et
dans l'application Freebox ; une fois la box ajoutée, la page de l'appareil dans
Home Assistant l'indique aussi, avec l'identifiant de modèle ci-dessus.

**Équipements Freebox Home** (Ultra et Delta) : alarme (F-MSEC07A), détecteurs
de mouvement (F-HAPIR01A), détecteurs d'ouverture (F-HADWS01A), télécommandes
(F-HAKFB01A), caméras (F-HACAM01A), volets et fenêtres io-homecontrol, volets
Somfy RTS, et sorties tout-ou-rien des autres équipements appairés.

## Installation

Nécessite Home Assistant 2026.9 ou plus récent ; la bibliothèque `freebox-api`
(1.3.1 ou plus) s'installe automatiquement.

**Avec HACS** (recommandé) : menu ⋮ → **Dépôts personnalisés**, ajoutez
`https://github.com/echauvet/freebox_home` en tant qu'**Intégration**, installez
**Freebox Home**, puis redémarrez Home Assistant.

<details>
<summary><b>À la main</b></summary>

Copiez ce dépôt dans `config/custom_components/freebox_home/`, puis redémarrez
Home Assistant :

```bash
git clone https://github.com/echauvet/freebox_home.git config/custom_components/freebox_home
```

</details>

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.fr.svg" width="760"
       alt="Trois étapes : 1. ajouter Freebox Home dans Paramètres, Appareils et services ; 2. accepter la demande sur l'écran du Freebox Server ou dans l'app Freebox Connect ; 3. donner les droits dans Freebox OS, Gestion des accès, Applications">
</p>

1. **Paramètres → Appareils et services → Ajouter une intégration → Freebox
   Home**, ou acceptez la Freebox découverte. Sur le réseau local, l'hôte est
   `mafreebox.freebox.fr` et le port `443`.
2. Validez, puis acceptez la demande sur l'écran de la Freebox
   (ou dans l'app Freebox Connect).
3. Dans Freebox OS, **Paramètres de la Freebox → Gestion des accès →
   Applications**, donnez à Home Assistant les droits utiles :

   | Droit | Sert à |
   |---|---|
   | Domotique et alarme (`home`) | Équipements Freebox Home |
   | Caméras (`camera`) | Flux et instantanés des caméras |
   | Réglages de la Freebox (`settings`) | Interrupteur Wi-Fi, bouton de redémarrage |
   | Appels (`calls`) | Appels manqués, bouton « Marquer les appels comme lus » |

<details>
<summary><b>Accès à distance, nom dans Freebox OS, changer d'hôte</b></summary>

- **À distance**, utilisez le domaine d'accès distant et le port HTTPS de la
  box, affichés sur http://mafreebox.freebox.fr/api_version (`api_domain` et
  `https_port`), par exemple `xxxxxxxx.fbxos.fr` et `44392`.
- Le **nom** de Home Assistant dans Freebox OS est par défaut le nom d'hôte de la
  machine Home Assistant. Il est purement descriptif : le changer n'invalide pas
  le jeton.
- Une box découverte sur le réseau remplit elle-même l'hôte et le port, et
  l'entrée suit son port s'il change (cela arrive après un redémarrage).
- Pour changer d'hôte ou de port : **Freebox Home → ⋮ → Reconfigurer**. Le jeton
  d'application est conservé, la box n'affiche donc aucune nouvelle demande.
- La configuration en YAML n'est pas prise en charge.

</details>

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

<details>
<summary><b>Noms, renommage et entités désactivées</b></summary>

- Les entités domotiques n'existent que sur les box qui en ont (Ultra, Delta),
  une fois le droit **home** accordé.
- Les entités portent le nom de leur appareil, suivi du nom de l'entité quand ce
  n'est pas sa fonction principale : un volet s'appelle simplement « Cuisine »,
  le débit descendant « Freebox Server Débit descendant ».
- Un équipement renommé dans l'application Freebox l'est aussi dans Home
  Assistant, sauf si vous l'avez nommé vous-même dans Home Assistant.
- Les capteurs de trafic des ports LAN sont désactivés par défaut : chacun coûte
  une requête à la box, faite seulement quand il est activé.
- Les nouveaux équipements domotiques et partitions de disque apparaissent sans
  rechargement.

</details>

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

> [!NOTE]
> Un intervalle plus court réagit plus vite mais charge davantage la box. Sans
> détecteur d'alarme, les équipements domotiques sont interrogés au plus toutes
> les 60 s, et les rythmes plus lents utilisés quand la box pousse les
> changements (5 min pour la domotique, 10 min pour les appareils connectés)
> s'appliquent s'ils sont plus longs que l'option.

> [!WARNING]
> Un redémarrage coupe internet, le téléphone et le lien avec l'alarme pendant
> quelques minutes. Le redémarrage planifié est désactivé par défaut ; celui en
> cas de blocage d'io-homecontrol est activé, car il n'agit que lorsque les
> volets sont déjà hors service.

## Mises à jour des données

<p align="center">
  <img src="docs/images/update-flow.fr.svg" width="760"
       alt="La Freebox pousse la présence des appareils et les événements domotiques par un seul WebSocket ; le reste est demandé une requête à la fois : alarme et capteurs 10 s, état de l'alarme 30 s, état de la box et ports LAN 2 min, appels et Wi-Fi 5 min, liste des appareils 10 min, disques 30 min ; après une commande, toutes les 3 s pendant 60 s au plus">
</p>

- Les entités n'interrogent jamais la box elles-mêmes : chacune n'est mise à jour
  que lorsque ses données changent, ou quand la box devient joignable ou
  injoignable.
- **Poussé** : la présence des appareils en temps réel, et les changements
  domotiques sur les box qui les poussent (vérifié à chaque connexion).
- **Demandé** une requête à la fois, aux rythmes ci-dessus. La domotique passe à
  60 s sans équipement d'alarme et à 5 min quand elle est poussée ; la liste
  complète des appareils est lue toutes les 30 s quand la présence n'est pas
  poussée. L'état de l'alarme est aussi relu aussitôt qu'un de ses détecteurs
  change.
- **Après une commande** (volet, interrupteur, alarme), l'équipement est suivi
  toutes les 3 s jusqu'à ce qu'il atteigne sa cible ou ne change plus.

Les diagnostics de l'intégration montrent les intervalles en cours et les
événements que la box pousse.

## Endurance de la box

La Freebox est un serveur d'API fragile : sous un flux continu de requêtes,
certaines box se dégradent au bout d'un ou deux jours. Le plus souvent, la
**radio io-homecontrol** (volets Somfy io, Velux…) ne fait plus rien bouger
alors que la box répond toujours, et seul un redémarrage la relance.
L'intégration sollicite la box le moins possible, et la redémarre elle-même
quand la radio est bloquée.

<p align="center">
  <img src="docs/images/requests-per-hour.fr.svg" width="760"
       alt="Requêtes par heure : 1 654 en 2.0.0, 604 en 3.3.0 comme depuis la 2.1.0 (64 % de moins) ; liste domotique 720 à 360, détail de l'alarme 720 à 120, état de la box 120 à 60, ports LAN 60 à 30, appareils, appels, Wi-Fi et disques 34">
</p>

| | Comment |
|---|---|
| **Jamais de rafale** | Une requête à la fois, chaque donnée à son rythme. |
| **Poussé plutôt que demandé** | La présence des appareils arrive par le WebSocket : la liste complète n'est lue que toutes les 10 min. Le WebSocket est connecté quelques secondes après le démarrage : un événement refusé par la box coûte une reconnexion immédiate, pas un délai croissant. |
| **Aucune requête inutile** | Détail de l'alarme toutes les 30 s au lieu de chaque interrogation ; trafic des ports LAN seulement pour les capteurs activés ; les fonctions refusées par la box (RAID, ports LAN, appareils en mode bridge, événements domotiques) ne sont plus redemandées. |
| **Une session, un WebSocket** | La session est réutilisée jusqu'à son expiration et fermée au déchargement. |

Pour garder la box stable, laissez les intervalles par défaut ou plus longs
(réduire l'un d'eux est la première chose à annuler si elle devient instable),
et n'activez les capteurs de trafic des ports LAN que là où ils servent. La
domotique à 5 s au lieu de 10 s rend les détecteurs plus réactifs mais double à
peu près la charge.

### Redémarrage quand io-homecontrol est bloqué

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.fr.svg" width="760"
       alt="Un volet qui n'est pas à sa cible reçoit l'ordre de bouger et il est suivi toutes les 3 s pendant 60 s au plus. S'il a bougé, échecs et alerte sont effacés. Sinon, au deuxième échec de suite en moins d'une heure, la box est redémarrée avec une alerte si l'option est active et la box allumée depuis 6 heures ou plus ; sinon une alerte conseille de la redémarrer.">
</p>

Deux mouvements de suite sans réaction en moins d'une heure signifient que la
radio est bloquée : la box est redémarrée et une alerte de réparation vous
prévient. Avec **Redémarrage → Redémarrer si io-homecontrol est bloqué**
désactivé, l'alerte conseille seulement de redémarrer.

- Seuls les mouvements comptent : un volet déjà à sa cible, un ordre d'arrêt ou
  un équipement qui n'est pas io-homecontrol n'entrent jamais en compte.
- Jamais dans les 6 heures qui suivent le dernier démarrage de la box : un
  redémarrage qui n'aide pas ne peut pas tourner en boucle.
- L'alerte disparaît dès qu'un équipement réagit de nouveau.

> [!TIP]
> Cela remplace un redémarrage quotidien : une automatisation qui appuie sur
> **Redémarrer** chaque nuit, ou **Redémarrer tous les N jours**, peut être
> désactivée. Un blocage n'est vu que lorsqu'un volet reçoit un ordre : des
> volets commandés chaque jour par une automatisation le révèlent en deux
> mouvements.

| Où | Quoi chercher |
|---|---|
| **Paramètres → Réparations** | *Freebox redémarrée : io-homecontrol était bloqué*, ou *Les appareils io-homecontrol de la Freebox ne répondent plus* si l'option est désactivée |
| Journal de Home Assistant (en anglais) | `io-homecontrol device … did not react to a command`, puis `io-homecontrol of Freebox … looks hung: rebooting the box` |
| Diagnostics | `io_homecontrol_hung`, `box_uptime` (secondes depuis le démarrage de la box), `poll_intervals`, `events` |

## Mise à jour depuis la 1.x

Les entrées créées en 1.x ne sont plus converties : elles restent en *Erreur de
migration*, avec une alerte de réparation. Soit vous **gardez identifiants
d'entités et historique** en installant d'abord la
[2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) et en
redémarrant Home Assistant une fois (lisez avant les notes de la 2.0.0 dans le
[journal des modifications](CHANGELOG.md)), soit vous **repartez de zéro** en
supprimant la Freebox dans **Paramètres → Appareils et services** puis en
l'ajoutant de nouveau.

L'action `freebox_home.reboot` est obsolète : utilisez `button.press` sur le
bouton *Redémarrer* de la box. Elle sera supprimée avec Home Assistant 2027.6.

## Exemples

Les identifiants d'entités dépendent des noms de vos appareils : vérifiez-les
dans **Paramètres → Appareils et services → Entités**.

<details>
<summary><b>Être prévenu quand une porte s'ouvre alarme armée</b></summary>

```yaml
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
```

</details>

<details>
<summary><b>Fermer les volets au coucher du soleil</b></summary>

```yaml
automation:
  - alias: "Fermer les volets au coucher du soleil"
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: cover.close_cover
        target:
          entity_id: [cover.cuisine, cover.salon]
```

</details>

<details>
<summary><b>Être prévenu quand la connexion internet tombe</b></summary>

```yaml
automation:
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
```

</details>

<details>
<summary><b>Utiliser la dernière action d'une télécommande dans un modèle</b></summary>

```yaml
template:
  - binary_sensor:
      - name: "Alarme armée depuis la télécommande"
        state: "{{ states('sensor.telecommande_derniere_action') in ['alarm_1_on', 'alarm_2_on'] }}"
```

</details>

<details>
<summary><b>Carte de tableau de bord avec l'alarme et les appels manqués</b></summary>

```yaml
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
| **Nouvelle authentification demandée** | La box a refusé le jeton d'application (révoqué, ou box remplacée). Ouvrez la notification, validez et acceptez la nouvelle demande sur l'écran de la box. |
| **Connexion impossible** | Vérifiez l'hôte et le port ; le domaine `fbxos.fr` demande l'accès à distance activé dans Freebox OS. Home Assistant réessaie tout seul. |
| **Erreur de migration** après une mise à jour | L'entrée a été créée en 1.x : voir [Mise à jour depuis la 1.x](#mise-à-jour-depuis-la-1x). |
| **Équipements domotiques absents** | Accordez le droit *home* dans Freebox OS (une alerte de réparation le signale) : ils apparaissent en moins d'une minute, sans rechargement. |
| **Les volets io-homecontrol ne bougent plus** | La radio de la box est bloquée : redémarrez-la, ou laissez l'intégration le faire ([Endurance de la box](#redémarrage-quand-io-homecontrol-est-bloqué)). |
| **Réparation : action de redémarrage obsolète** | Remplacez `freebox_home.reboot` par `button.press` sur le bouton *Redémarrer*. |
| **Un appareil ne se met pas à jour** | Téléchargez ses diagnostics (page de l'appareil → ⋮ → *Télécharger les diagnostics*) : données brutes de la box, identifiants et adresses masqués. |
| **Un appareil a été retiré de la Freebox** | Ses entités deviennent indisponibles : supprimez-le depuis sa page (⋮ → *Supprimer*). |

<details>
<summary><b>Journaux de débogage et signalement d'un problème</b></summary>

Dans **Freebox Home → ⋮**, activez la journalisation de débogage, reproduisez
le problème, puis désactivez-la pour télécharger le journal. Ou dans
`configuration.yaml` :

```yaml
logger:
  logs:
    custom_components.freebox_home: debug
```

Pour signaler un problème, indiquez le modèle et le firmware de la Freebox, la
version de Home Assistant, celle de l'intégration et les lignes de journal utiles.

</details>

## Limites connues

- L'alarme Freebox n'a pas de mode « nuit ».
- Une alarme armée ou désarmée hors de Home Assistant (télécommande, application
  Freebox) peut mettre jusqu'à 30 s à s'afficher, sauf si l'un de ses détecteurs
  change entre-temps.
- Les détecteurs de mouvement et d'ouverture sont interrogés toutes les 10 s sauf
  si la box les pousse : un mouvement plus bref peut passer inaperçu (la box le
  voit quand même et déclenche l'alarme).
- Une radio io-homecontrol bloquée n'est détectée que lorsqu'un volet reçoit un
  ordre.
- Températures, ventilateurs et ports LAN dépendent du modèle : les entités
  n'existent que pour ce que la box rapporte.
- En mode bridge, la box ne connaît pas les appareils connectés : seul le suivi
  du routeur reste.
- Les caméras sont jointes à leur adresse sur le réseau de la Freebox : leurs
  flux et instantanés demandent que Home Assistant soit sur ce réseau, même s'il
  joint la box à distance.
- Couper le Wi-Fi coupe aussi Home Assistant s'il joint la box en Wi-Fi.

## Désinstallation

1. **Paramètres → Appareils et services → Freebox Home → ⋮ → Supprimer** : le
   jeton d'application et la planification du redémarrage sont supprimés aussi.
2. Dans Freebox OS, **Paramètres de la Freebox → Gestion des accès →
   Applications**, révoquez Home Assistant.
3. Retirez le dépôt de HACS, ou supprimez `config/custom_components/freebox_home/`,
   puis redémarrez Home Assistant.

## Contribuer

Signalements, traductions et code sont les bienvenus. L'intégration a deux
suites de tests (la logique qui lit les données de la Freebox, et l'intégration
dans Home Assistant avec une box simulée) et suit l'[échelle de
qualité](quality_scale.yaml) de Home Assistant jusqu'au niveau platine, images de
marque exceptées. Voir [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais) pour
l'architecture, les vérifications et l'ajout d'une langue.

## Crédits et licence

Fondée sur l'intégration Freebox du cœur de Home Assistant, étendue à Freebox
Home. Mainteneurs : [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) et
[@echauvet](https://github.com/echauvet).

Publiée sous [licence Apache 2.0](LICENSE).

<sub>Freebox est une marque de Free SAS. Ce projet n'est ni affilié à Free ni
approuvé par Free ; les illustrations sont dessinées pour ce README.</sub>
