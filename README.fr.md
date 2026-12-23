# Renamer

[English](README.md)

Quand vous enregistrez ou téléchargez un fichier, Renamer propose un nom conventionnel :

    scan0001.pdf  →  2024_Facture_EDF_Electricite-mars.pdf
                     année_catégorie_auteur_titre

La notification offre trois choix : **Renommer**, **Modifier…** (titre, année, catégorie, auteur)
ou **Ignorer** (ne plus demander pour ce fichier). Chaque renommage peut être annulé.

## Installation

Téléchargez `renamer_1.2.0_all.deb` depuis la [page des versions](https://github.com/tes-maker/renamer/releases),
puis, dans le dossier de téléchargement :

    sudo apt install ./renamer_1.2.0_all.deb

Ubuntu 24.04 ou plus récent. Pour le retirer : `sudo apt remove renamer`.

### Depuis les sources, sans sudo

    ./install.sh

Sans sudo, pour votre compte seulement. Le service démarre ensuite à chaque session. Pour le retirer : `./uninstall.sh`.

### Construire le .deb

    ./build-deb.sh
    sudo apt install ./dist/renamer_1.2.0_all.deb

Ubuntu 24.04 ou plus récent, pour tous les utilisateurs du PC. Si vous aviez utilisé `install.sh`,
lancez d'abord `./uninstall.sh`. Pour le retirer : `sudo apt remove renamer`.

Avant de distribuer le paquet, indiquez un contact (il sera public) :

    MAINTAINER="Nom <adresse@exemple.fr>" ./build-deb.sh

## Fonctionnement

- Dossiers surveillés par défaut : Documents, Téléchargements, Bureau, Images, Vidéos, Musique
  et leurs sous-dossiers. Réglable dans l'application « Renamer ».
- Ignorés : code source, fichiers de configuration, exécutables, fichiers cachés ou temporaires,
  fichiers sans extension, et tout dossier de projet (`.git`, `Cargo.toml`, `package.json`…).
- Titre, date et catégorie sont devinés sur votre machine, d'après le nom, les métadonnées et le
  contenu (PDF, Word, LibreOffice, texte, photos). Rien n'est envoyé sur Internet.
- Un fichier ouvert dans LibreOffice n'est proposé qu'après sa fermeture. Avec un autre logiciel,
  fermez le fichier avant de le renommer, sinon il risque d'être recréé sous l'ancien nom.
- Un fichier existant n'est jamais écrasé : `-2`, `-3`… est ajouté si le nom est pris.
- Un même fichier n'est pas reproposé avant 10 minutes.
- Pour un fichier précis : `renamer chemin/du/fichier.pdf`

L'interface suit la langue du système : français si le système est en français, sinon anglais. Les
catégories fournies suivent la langue ; les fichiers déjà renommés dans l'autre restent reconnus.

Les catégories et leurs mots-clés se modifient dans `~/.config/renamer/config.json`, puis
`systemctl --user restart renamer`.

## Tests

    /usr/bin/python3 -m pytest

## Licence

GPL-3.0 ou ultérieure, voir [LICENSE](LICENSE).
