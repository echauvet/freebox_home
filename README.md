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

| Fonction | Delta | Ultra, Pop, Revolution, Mini 4K, One |
|---|:---:|:---:|
| Routeur, appareils du réseau, Wi-Fi, appels, disques | ✅ | ✅ |
| Contrôle parental, redirections de ports, partages, téléchargements | ✅ | ✅ |
| **Freebox Home** : alarme, détecteurs, volets, caméras, prises | ✅ | ❌ |
| Ligne ADSL/VDSL ou fibre, secours 4G, écran de la box, téléphones, Freebox Player | *auto* | *auto* |

*auto* : détecté selon votre matériel et votre abonnement. L'alarme Qiara de
l'Ultra ne passe pas par la Freebox et n'apparaît donc pas ici.

## Installation

Il faut Home Assistant 2026.9 ou plus récent.

- **Avec HACS** (recommandé) : ⋮ → **Dépôts personnalisés**, ajoutez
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
   Home**. Chez vous : hôte `mafreebox.freebox.fr`, port `443`.
2. Acceptez la demande sur l'écran de la Freebox ou dans l'app Freebox Connect.
3. Dans Freebox OS, **Paramètres de la Freebox → Gestion des accès →
   Applications**, donnez à Home Assistant les droits utiles :

   | Droit | Pour |
   |---|---|
   | Domotique et alarme | L'alarme, les détecteurs, les volets |
   | Caméras | Les images des caméras |
   | Réglages de la Freebox | Le Wi-Fi, le redémarrage, les réglages |
   | Appels | Les appels manqués |
   | Contrôle parental et profils, téléchargements, Freebox Player | Les entités du même nom, si vous les activez |

**Depuis l'extérieur** : ouvrez http://mafreebox.freebox.fr/api_version et
utilisez `api_domain` comme hôte et `https_port` comme port.

## Entités

<p align="center">
  <img src="docs/images/entity-map.fr.svg" width="760"
       alt="Carte des entités : routeur, Freebox Home, réseau et stockage produisent des capteurs, l'alarme, les volets, les caméras, les suivis, les ports LAN, les disques et les RAID">
</p>

| Type | Ce que vous obtenez |
|---|---|
| Alarme | Absent, présent, désarmé ; code facultatif |
| Capteurs | Températures, ventilateurs, débits, appels manqués, disques, piles, télécommandes ; ligne\*, téléchargements\* |
| Détecteurs | Mouvement, ouverture, sabotage, câbles réseau, disques en défaut |
| Volets | io-homecontrol (Somfy io, Velux…) avec position ; Somfy RTS sans position |
| Caméras | Vidéo en direct et images |
| Présence | Les appareils connectés à la Freebox |
| Boutons | Redémarrer, marquer les appels comme lus ; faire sonner les téléphones\*, WPS\*, réveiller un appareil\* |
| Interrupteurs | Wi-Fi, prises et relais ; réseaux Wi-Fi\*, contrôle parental\*, redirections\*, partages\*, secours 4G\*… |
| Lecteurs et réglages | Freebox Players\*, luminosité de l'écran\*, mode de téléchargement\* |

\* Désactivées au départ : la box n'est interrogée que pour celles que vous
activez.

La box est interrogée le moins possible : toutes les 10 secondes quand l'alarme
est armée, chaque minute sinon. Pour relire un volet ou un détecteur tout de
suite, utilisez l'action `homeassistant.update_entity`.

## Options

**Paramètres → Appareils et services → Freebox Home → Configurer** : code
d'alarme, rythme de mise à jour et redémarrage automatique.

**Gardez les rythmes par défaut** : trop sollicitées, certaines Freebox
deviennent instables au bout d'un ou deux jours, et les volets io-homecontrol
ne bougent plus.

### Redémarrage quand les volets ne répondent plus

<p align="center">
  <img src="docs/images/io-homecontrol-watchdog.fr.svg" width="760"
       alt="Un volet reçoit un ordre et ne bouge pas ; si deux volets de suite, ou trois fois le même, échouent en moins d'une heure : la box est redémarrée et une alerte prévient ; sinon une alerte conseille de la redémarrer.">
</p>

Si deux volets io-homecontrol de suite, ou trois fois le même, ignorent un ordre
en moins d'une heure, la box est redémarrée et une alerte vous prévient. Jamais
dans les 6 heures qui suivent un démarrage. Option activée au départ ; sinon,
l'alerte conseille seulement de redémarrer.

> [!WARNING]
> Un redémarrage coupe internet, le téléphone et le lien avec l'alarme pendant
> quelques minutes.

## Comment faire ?

| Vous voulez… | Faites |
|---|---|
| Savoir qui est à la maison | Associez la *Présence* de votre téléphone à votre personne : **Paramètres → Personnes** |
| Activer une entité désactivée | **Freebox Home → Entités**, choisissez-la, puis ⚙ → *Activée* ; donnez aussi le droit dans Freebox OS |
| Changer l'hôte ou le port | **Freebox Home → ⋮ → Reconfigurer** |
| Ajouter un téléchargement | Action `freebox_home.add_download` avec un lien |
| Automatiser | Partez des exemples ci-dessous |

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
| **Nouvelle autorisation demandée** | Ouvrez la notification, validez, puis acceptez sur l'écran de la box. |
| **Connexion impossible** | Vérifiez l'hôte et le port ; depuis l'extérieur, activez l'accès à distance dans Freebox OS. |
| **Pas d'alarme ni de volets** | Donnez le droit *Domotique et alarme*. |
| **Les volets io-homecontrol ne bougent plus** | Redémarrez la box. |
| **Alerte : fausses positions de volets** | Redémarrez la box quand cela vous arrange. |
| **« Erreur de migration »** | Depuis une 1.x, installez d'abord la [2.1.0](https://github.com/echauvet/freebox_home/releases/tag/v2.1.0), ou supprimez puis rajoutez la Freebox. |

**Pour signaler un problème**, joignez les diagnostics (page de l'appareil →
⋮ → *Télécharger les diagnostics*), le modèle de votre Freebox et vos versions
de Home Assistant et de l'intégration.

## Limites connues

- **Volet io-homecontrol actionné par sa télécommande** : sa position peut
  rester fausse, car la Freebox ne signale pas toujours ces mouvements.
  Relisez-la avec `homeassistant.update_entity`, et ne vous y fiez pas dans une
  automatisation.
- Alarme désarmée, une porte ou un mouvement peut mettre une minute à
  s'afficher.
- Une alarme armée ou désarmée hors de Home Assistant peut mettre une minute à
  s'afficher ; elle n'a pas de mode « nuit ».
- Un mouvement très bref peut ne pas apparaître (l'alarme se déclenche quand
  même).
- Les caméras demandent que Home Assistant soit sur le réseau de la Freebox.

## Désinstallation

Supprimez **Freebox Home** dans **Appareils et services**, retirez Home
Assistant des applications de Freebox OS, puis retirez le dépôt de HACS et
redémarrez Home Assistant.

## Contribuer, crédits et licence

Voir [CONTRIBUTING.md](CONTRIBUTING.md) (en anglais). Fondée sur l'intégration
Freebox de Home Assistant. Mainteneurs : [@hacf-fr](https://github.com/hacf-fr),
[@Quentame](https://github.com/Quentame) et
[@echauvet](https://github.com/echauvet). [Licence Apache 2.0](LICENSE).

<sub>Freebox est une marque de Free SAS. Ce projet n'est ni affilié à Free ni
approuvé par Free ; les illustrations sont dessinées pour ce README.</sub>
