# Renamer

[English](README.md)

Quand vous enregistrez ou téléchargez un fichier, Renamer propose un nom conventionnel :

    scan0001.pdf  →  2024_Facture_EDF_Electricite-mars.pdf
                     année_catégorie_auteur_titre

La notification offre trois choix : **Renommer**, **Modifier…** (titre, année, catégorie, auteur)
ou **Ignorer** (ne plus demander pour ce fichier). Chaque renommage peut être annulé.

## Installation

Pour Ubuntu 24.04 ou plus récent. Choisissez **une seule** méthode : deux copies sur le même
ordinateur se gêneraient.

### Paquet .deb (conseillé)

1. Téléchargez `renamer_1.3.0_all.deb` depuis la [page des versions](https://github.com/tes-maker/renamer/releases).
2. Dans le dossier de téléchargement, lancez :

       sudo apt install ./renamer_1.3.0_all.deb

Renamer démarre avec votre session. Ses réglages sont dans l'application « Renamer ».
Pour le retirer : `sudo apt remove renamer`.

### Snap

Le snap `save-renamer` est en cours de vérification par le Snap Store et ne peut pas encore y être
installé. Pour le construire et l'installer vous-même, une fois [Snapcraft](https://snapcraft.io/snapcraft)
et [LXD](https://snapcraft.io/lxd) configurés :

    git clone https://github.com/tes-maker/renamer.git
    cd renamer
    snapcraft pack
    sudo snap install --dangerous ./save-renamer_1.3.0_*.snap

`--dangerous` signifie seulement que le fichier ne vient pas du Store. Ouvrez Renamer une fois : il
démarre ensuite avec votre session. Pour le retirer : `sudo snap remove save-renamer`.

### Depuis les sources, sans sudo

Installation pour votre compte seulement :

    git clone https://github.com/tes-maker/renamer.git
    cd renamer
    ./install.sh

S'il manque des paquets, le script affiche la commande qui les installe.
Pour le retirer : `./uninstall.sh`.

### Vérifier que tout marche

1. Enregistrez dans Documents un fichier texte nommé `facture test 2024.txt`, avec quelques mots.
2. Fermez-le et attendez une dizaine de secondes : une notification propose `2024_Facture_Test.txt`
   (`2024_Invoice_Test.txt` si le système est en anglais).

Rien à l'écran ? Désactivez « Ne pas déranger » (cliquez sur l'heure, en haut de l'écran). Les
propositions sont aussi listées dans l'application « Renamer ».

### Construire le .deb

    ./build-deb.sh

Le paquet est créé dans `dist/`. Avant de distribuer votre propre version, indiquez un contact (il
sera public) :

    MAINTAINER="Nom <adresse@exemple.fr>" ./build-deb.sh

## Fonctionnement

- Dossiers surveillés par défaut : Documents, Téléchargements, Bureau, Images, Vidéos, Musique
  et leurs sous-dossiers. Réglable dans l'application « Renamer ».
- Ignorés : code source, fichiers de configuration, exécutables, fichiers cachés ou temporaires,
  fichiers sans extension, et tout dossier de projet (`.git`, `Cargo.toml`, `package.json`…).
- Titre, date et catégorie sont devinés sur votre machine, d'après le nom, les métadonnées et le
  contenu (PDF, Word, LibreOffice, texte, photos). Rien n'est envoyé sur Internet.
- Un fichier ouvert dans LibreOffice ou Nextcloud Office/ONLYOFFICE n'est proposé qu'après sa fermeture. Avec un autre logiciel,
  fermez le fichier avant de le renommer, sinon il risque d'être recréé sous l'ancien nom.
- Un fichier existant n'est jamais écrasé : `-2`, `-3`… est ajouté si le nom est pris.
- Un même fichier n'est pas reproposé avant 10 minutes.
- Pour un fichier précis : `renamer chemin/du/fichier.pdf`

L'interface suit la langue du système : français si le système est en français, sinon anglais. Les
catégories fournies suivent la langue ; les fichiers déjà renommés dans l'autre restent reconnus.

Les catégories et leurs mots-clés se modifient dans `~/.config/renamer/config.json`, puis
`systemctl --user restart renamer`. Avec le snap, le fichier est
`~/snap/save-renamer/current/.config/renamer/config.json` ; fermez puis rouvrez ensuite la session.

## Tests

    /usr/bin/python3 -m pytest

## Licence

GPL-3.0 ou ultérieure, voir [LICENSE](LICENSE).
