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
  <img src="docs/images/highlights.fr.svg" width="760"
       alt="Présence des appareils en temps réel ; alarme Freebox avec détecteurs et télécommandes ; volets io-homecontrol et RTS, caméras ; le routeur : connexion, ports, disques, Wi-Fi et appels ; autoréparation : la box est redémarrée quand io-homecontrol bloque">
</p>

<p align="center">
  <a href="#box-compatibles"><img src="docs/images/nav-boxes.fr.svg" width="240" alt="Box compatibles : quelle Freebox ?"></a>
  <a href="#installation"><img src="docs/images/nav-install.fr.svg" width="240" alt="Installation : avec HACS ou à la main"></a>
  <a href="#configuration"><img src="docs/images/nav-configuration.fr.svg" width="240" alt="Configuration : autoriser Home Assistant"></a>
  <br>
  <a href="#entités"><img src="docs/images/nav-entities.fr.svg" width="240" alt="Entités : ce que vous obtenez"></a>
  <a href="#comment-faire-"><img src="docs/images/nav-faq.fr.svg" width="240" alt="Comment faire ? Les questions fréquentes"></a>
  <a href="#dépannage"><img src="docs/images/nav-troubleshooting.fr.svg" width="240" alt="Dépannage : un souci ? Les solutions"></a>
</p>

## Box compatibles

<p align="center">
  <img src="docs/images/supported-boxes.fr.svg" width="760"
       alt="Freebox compatibles : Delta avec Freebox Home ; Ultra, Pop, Revolution, Mini 4K et One sans. Tous les modèles : routeur, réseau, stockage, Wi-Fi, contrôle parental, redirections de ports, réveil par le réseau, partages, téléchargements.">
  <br><sub>Box dessinées pour ce README, d'après leurs vraies formes et couleurs.</sub>
</p>

Pour les voir en photo : [Freebox Ultra sur free.fr](https://www.free.fr/freebox/freebox-ultra)
· [toutes les Freebox sur Wikipédia](https://fr.wikipedia.org/wiki/Freebox).

| Votre box | Sortie | Comment la reconnaître |
|---|:---:|---|
| **Freebox Ultra** (et Ultra Essentiel) | 2024 | Livrée avec le Player Pop ou une Apple TV 4K |
| **Freebox Delta** (et Delta S) | 2018 | Player conçu avec Devialet ; le Server porte la centrale d'alarme |
| **Freebox Pop** | 2020 | Player Android TV (Player Pop) |
| **Freebox Revolution** | 2010 | Server noir dessiné par Philippe Starck, horloge en façade |
| **Freebox Mini 4K** | 2015 | Petit Server, Player Android TV |
| **Freebox One** | 2018 | Un seul boîtier (Server et Player réunis), écran en façade. Service arrêté par Free fin 2025 |

Le modèle s'affiche aussi dans Freebox OS, dans l'application Freebox et, une
fois la box ajoutée, sur sa page dans Home Assistant.

**Ce que vous obtenez selon votre box.** ✅ oui · ❌ non · *auto* : selon votre
matériel ou votre abonnement, détecté tout seul.

| Fonction | Ultra | Delta | Pop | Revolution | Mini 4K | One |
|---|:---:|:---:|:---:|:---:|:---:|:---:|
| Routeur, appareils du réseau, Wi-Fi, appels, disques | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Freebox Home : alarme, détecteurs, volets, caméras | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ |
| Réseaux Wi-Fi, contrôle parental, redirections de ports, partages, téléchargements, réveil des appareils | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Détails de la ligne (ADSL/VDSL ou fibre) | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| Secours 4G | *auto* | ✅ | *auto* | ❌ | *auto* | *auto* |
| Luminosité de l'écran de la box | *auto* | *auto* | *auto* | ✅ | *auto* | *auto* |
| Faire sonner les téléphones | *auto* | *auto* | *auto* | *auto* | *auto* | *auto* |
| Freebox Player (pas l'Apple TV) | *auto* | ✅ | ✅ | *auto* | *auto* | *auto* |

**Freebox Home** (Delta uniquement) : alarme, détecteurs de mouvement et
d'ouverture, télécommandes, caméras, volets et fenêtres io-homecontrol (Somfy
io, Velux…), volets Somfy RTS et prises ou relais appairés. Le Pack Sécurité n'existe pas
sur l'Ultra ; l'alarme Qiara proposée à la place passe par sa propre
application, pas par la Freebox, et n'apparaît donc pas ici.

## Installation

Il faut Home Assistant 2026.9 ou plus récent ; rien d'autre à installer.

- **Avec HACS** (recommandé) : menu ⋮ → **Dépôts personnalisés**, ajoutez
  `https://github.com/echauvet/freebox_home` en tant qu'**Intégration**,
  installez **Freebox Home**, puis redémarrez Home Assistant.
- **À la main** : copiez ce dépôt dans `config/custom_components/freebox_home/`,
  puis redémarrez Home Assistant.

## Configuration

<p align="center">
  <img src="docs/images/setup-steps.fr.svg" width="760"
       alt="Trois étapes : 1. ajouter Freebox Home dans Paramètres, Appareils et services ; 2. accepter la demande sur l'écran du Freebox Server ou dans l'app Freebox Connect ; 3. donner les droits dans Freebox OS, Gestion des accès, Applications">
</p>

1. **Paramètres → Appareils et services → Ajouter une intégration → Freebox
   Home**, ou acceptez la Freebox trouvée automatiquement. Chez vous : hôte
   `mafreebox.freebox.fr`, port `443`.
2. Acceptez la demande sur l'écran de la Freebox (ou dans l'app Freebox
   Connect).
3. Dans Freebox OS, **Paramètres de la Freebox → Gestion des accès →
   Applications**, cochez pour Home Assistant :

   | Droit | Pour |
   |---|---|
   | Domotique et alarme | L'alarme, les détecteurs, les volets |
   | Caméras | Les images des caméras |
   | Réglages de la Freebox | Le Wi-Fi, le redémarrage et les réglages optionnels |
   | Appels | Les appels manqués |
   | Contrôle parental\* | Les filtres parentaux |
   | Gestionnaire de téléchargements\* | Les téléchargements |
   | Contrôle du Freebox Player\* | Les Freebox Players |

   \* Seulement si vous activez ces entités, désactivées au départ.

**Depuis l'extérieur de chez vous** : ouvrez
http://mafreebox.freebox.fr/api_version et utilisez `api_domain` comme hôte et
`https_port` comme port (par ex. `xxxxxxxx.fbxos.fr` et `44392`).

Pour changer l'hôte ou le port plus tard : **⋮ → Reconfigurer** ; la box ne
redemande pas d'autorisation.

## Entités

<p align="center">
  <img src="docs/images/entity-map.fr.svg" width="760"
       alt="Carte des entités : routeur, Freebox Home, réseau et stockage produisent des capteurs, l'alarme, les volets, les caméras, les suivis, les ports LAN, les disques et les RAID">
</p>

| Type | Ce que vous obtenez |
|---|---|
| Alarme | L'alarme Freebox : absent, présent, désarmé ; code facultatif |
| Capteurs | Températures, ventilateurs, connexion et débits, appels manqués, espace disque, piles, dernière touche des télécommandes ; ligne ADSL/VDSL ou fibre\*, téléchargements\* |
| Détecteurs | Mouvement, porte ou fenêtre ouverte, sabotage, câbles réseau branchés, disques en défaut |
| Volets | Volets io-homecontrol avec position, affichés en ouverture ou en fermeture pendant leur course ([limite avec la télécommande](#limites-connues)) ; volets RTS (monter, descendre, stop) |
| Caméras | Vidéo en direct et images |
| Présence | Les appareils connectés à votre Freebox |
| Boutons | Redémarrer la Freebox, marquer les appels comme lus ; faire sonner les téléphones\*, WPS\*, réveiller un appareil\* |
| Interrupteurs | Wi-Fi, prises et relais ; réseaux Wi-Fi\*, contrôle parental\*, redirections de ports\*, partages\*, secours 4G\*… |
| Lecteurs | Freebox Players\* : état, volume, lecture |
| Réglages | Luminosité de l'écran\*, mode de téléchargement\* |

\* Désactivées au départ : activez celles qui vous servent, la box n'est
sollicitée que pour elles.

- Les nouveaux équipements Freebox Home apparaissent tout seuls.
- Un équipement renommé dans l'application Freebox l'est aussi dans Home
  Assistant, sauf si vous l'avez renommé dans Home Assistant.
- L'action `freebox_home.add_download` ajoute un téléchargement depuis un lien.

## Options

**Paramètres → Appareils et services → Freebox Home → Configurer.**

- **Code d'alarme** : demandé pour armer et désarmer, si vous en mettez un.
- **Rythme de mise à jour** de chaque type de donnée (alarme et détecteurs,
  appareils connectés, état de la box…). Les valeurs par défaut conviennent à
  la plupart des cas : plus court réagit plus vite mais fatigue la box.
- **Redémarrage automatique** quand les volets io-homecontrol ne répondent
  plus (activé), ou tous les N jours à heure fixe (désactivé).

> [!WARNING]
> Un redémarrage coupe internet, le téléphone et le lien avec l'alarme pendant
> quelques minutes.

## Comment faire ?

**Armer ou désarmer l'alarme ?** Avec l'entité d'alarme (absent, présent,
désarmé), par exemple dans une carte *Panneau d'alarme* ([exemple](#exemples)).
Pour exiger un code : [Options](#options).

**Savoir qui est à la maison ?** Chaque appareil connecté à la Freebox a une
entité de *Présence* : « À la maison » quand il est connecté. Associez celle de
votre téléphone à votre personne dans **Paramètres → Personnes**.

**Fermer les volets automatiquement, être prévenu d'une porte ouverte ou d'une
coupure d'internet ?** Copiez les automatisations prêtes à l'emploi des
[Exemples](#exemples).

**Activer le Wi-Fi invités, le contrôle parental, les téléchargements… ?**
Ces entités sont désactivées au départ. **Paramètres → Appareils et services →
Freebox Home → Entités**, choisissez-la, puis ⚙ → *Activée*. Cochez aussi le
droit correspondant dans Freebox OS ([Configuration](#configuration)).

**Redémarrer la Freebox ?** Bouton *Redémarrer* sur la page de la Freebox, ou
laissez l'intégration le faire quand les volets ne répondent plus
([Options](#options)).

**Joindre la Freebox depuis ailleurs, ou changer son adresse ?** Sur la page
**Freebox Home → ⋮ → Reconfigurer** ; voir aussi
[Configuration](#configuration) pour l'hôte et le port à distance.

**Ajouter un téléchargement à la Freebox ?** Action
`freebox_home.add_download` avec la Freebox et le lien, depuis **Outils de développement →
Actions** ou une automatisation.

**Supprimer l'intégration ?** Voir [Désinstallation](#désinstallation).

## Une box ménagée

Interrogées sans arrêt, certaines Freebox fatiguent au bout d'un ou deux jours :
le plus souvent, les volets io-homecontrol ne bougent plus alors que la box
répond toujours. L'intégration la sollicite donc le moins possible :

- la box signale elle-même les appareils qui arrivent ou partent, sans qu'on
  ait à lui demander ;
- une seule question à la fois, chacune à son rythme ;
- rien n'est demandé pour les entités désactivées ou les fonctions que la box
  n'a pas ;
- quand la box redémarre, ses entités passent en indisponible, puis reviennent
  dès qu'elle répond ;
- si seule la partie domotique ne répond plus, seules ses entités passent en
  indisponible.

Gardez les rythmes par défaut : en réduire un est la première chose à annuler si
la box devient instable.

### Redémarrage quand les volets ne répondent plus

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.fr.svg" width="760"
       alt="Un volet reçoit un ordre et ne bouge pas ; si deux volets de suite, ou trois fois le même, échouent en moins d'une heure : la box est redémarrée et une alerte prévient ; sinon une alerte conseille de la redémarrer.">
</p>

Si deux volets io-homecontrol de suite, ou trois fois le même, ignorent un ordre
en moins d'une heure, l'intégration redémarre la box et vous prévient dans
**Paramètres → Réparations**. Option désactivée : l'alerte vous conseille
seulement de la redémarrer.

- Jamais deux fois de suite : pas dans les 6 heures qui suivent un démarrage.
- L'alerte disparaît dès qu'un volet réagit de nouveau.
- Cela remplace une automatisation de redémarrage chaque nuit.

## Exemples

<details>
<summary><b>Automatisations et carte</b> (les noms d'entités dépendent de vos appareils)</summary>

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

| Problème | Que faire |
|---|---|
| **Home Assistant demande une nouvelle autorisation** | L'autorisation a été retirée ou la box remplacée : ouvrez la notification, validez, acceptez sur l'écran de la box. |
| **Connexion impossible** | Vérifiez l'hôte et le port ; depuis l'extérieur, l'accès à distance doit être activé dans Freebox OS. Home Assistant réessaie tout seul. |
| **Pas d'alarme ni de volets** | Cochez le droit *Domotique et alarme* (une alerte vous le rappelle) : ils apparaissent en moins d'une minute. |
| **Les volets io-homecontrol ne bougent plus** | Redémarrez la box, ou laissez l'intégration le faire ([voir plus haut](#redémarrage-quand-les-volets-ne-répondent-plus)). |
| **Alerte : fausses positions de volets** | La box indique une position que le volet n'a pas rejointe : redémarrez-la quand cela vous arrange. L'intégration ne le fait pas pour cela. |
| **« Erreur de migration » après une mise à jour** | Votre installation date de la 1.x : installez d'abord la [2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0) pour garder votre historique, ou supprimez puis rajoutez la Freebox. |
| **Un appareil ne se met pas à jour** | Sur sa page : ⋮ → *Télécharger les diagnostics* (vos identifiants y sont masqués), et joignez-les à votre signalement. |
| **Un appareil a été retiré de la Freebox** | Supprimez-le depuis sa page (⋮ → *Supprimer*). |

**Pour signaler un problème** : sur la page **Freebox Home → ⋮**, activez la
journalisation de débogage, reproduisez le problème, puis désactivez-la pour
télécharger le journal. Indiquez le modèle de votre Freebox et les versions de
Home Assistant et de l'intégration.

## Limites connues

- L'alarme Freebox n'a pas de mode « nuit ».
- Une alarme armée ou désarmée hors de Home Assistant peut mettre jusqu'à une
  minute à s'afficher.
- Un mouvement très bref peut ne pas apparaître dans Home Assistant (l'alarme
  se déclenche quand même).
- Un volet io-homecontrol actionné par sa télécommande peut garder une position
  fausse dans Home Assistant : la Freebox ne signale pas toujours ces
  mouvements, ou seulement en partie. Ne vous fiez pas à cette position dans
  une automatisation.
- Les caméras ne s'affichent que si Home Assistant est chez vous, sur le réseau
  de la Freebox.
- Si Home Assistant est relié à la box en Wi-Fi, couper le Wi-Fi le coupe aussi.

## Désinstallation

1. **Paramètres → Appareils et services → Freebox Home → ⋮ → Supprimer**.
2. Dans Freebox OS, **Paramètres de la Freebox → Gestion des accès →
   Applications**, retirez Home Assistant.
3. Retirez le dépôt de HACS (ou supprimez
   `config/custom_components/freebox_home/`), puis redémarrez Home Assistant.

## Contribuer, crédits et licence

Depuis la 3.4, l'intégration parle directement à la Freebox, sans bibliothèque
externe ([détails techniques](api/README.md)).

Signalements, traductions et code sont les bienvenus : voir
[CONTRIBUTING.md](CONTRIBUTING.md) (en anglais), qui décrit aussi
l'organisation du code. L'intégration atteint le niveau platine de l'[échelle de
qualité](quality_scale.yaml) de Home Assistant, et chaque ligne de code est
testée.

Fondée sur l'intégration Freebox de Home Assistant, étendue à Freebox Home.
Mainteneurs : [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) et
[@echauvet](https://github.com/echauvet). Publiée sous
[licence Apache 2.0](LICENSE).

<sub>Freebox est une marque de Free SAS. Ce projet n'est ni affilié à Free ni
approuvé par Free ; les illustrations sont dessinées pour ce README.</sub>
