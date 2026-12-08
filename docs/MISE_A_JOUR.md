# Mettre à jour ISSINDUST-SPI chez vous — v9.4.0 TAKT

La base utilisateur est séparée du code. Le chemin historique reste `~/ISSINDUST_DATA/issindust_v7.db` si la variable `ISSINDUST_DATA_DIR` n'est pas définie. **Ne supprimez ni ne remplacez jamais `~/ISSINDUST_DATA` pendant l'installation du code.**

> **État de publication :** la v9.4.0 est **publiée sur la branche principale `main` de ce dépôt** (vérifications : suite de l'expert 26/26 OK, non-régression 64/64 PASS, stress 88/88 PASS — 178/178). `git pull origin main` depuis votre clone local est donc la voie de mise à jour ; la procédure de sauvegarde ci-dessous reste obligatoire avant toute mise à jour.

## 1. Arrêter et sauvegarder les données

1. Fermez ISSINDUST-SPI et attendez l'arrêt du serveur. Ne copiez pas la base pendant que l'application écrit dedans.
2. Faites une copie complète, horodatée :

```bash
cp -a "$HOME/ISSINDUST_DATA" "$HOME/ISSINDUST_DATA_avant_maj_$(date +%Y%m%d_%H%M%S)"
```

3. Vérifiez la présence de la base et des sauvegardes :

```bash
ls -lah "$HOME/ISSINDUST_DATA"
ls -lah "$HOME"/ISSINDUST_DATA_avant_maj_*/
```

Vous pouvez aussi créer une sauvegarde via **Command Center → Sauvegarde DB**. Gardez le fichier `.sha256` associé à la sauvegarde.

## 2. Installer le code 9.4.0 dans un nouveau dossier

### À partir du paquet source fourni

Téléchargez les deux fichiers joints (`ISSINDUST-SPI-v9.4.0-source.zip` et `ISSINDUST-SPI-v9.4.0-source.zip.sha256`) dans le même dossier, par exemple `~/Téléchargements`. Il faut d'abord **se placer dans ce dossier** : le terminal ne trouve pas un téléchargement simplement parce que son nom est saisi depuis `~`.

```bash
cd "$HOME/Téléchargements"   # remplacez par ~/Downloads si c'est votre dossier
ls -lh ISSINDUST-SPI-v9.4.0-source.zip ISSINDUST-SPI-v9.4.0-source.zip.sha256
sha256sum -c ISSINDUST-SPI-v9.4.0-source.zip.sha256
```

Ne continuez que si les deux fichiers sont listés et si le résultat de `sha256sum` est `OK`. Puis extrayez et installez le code dans un nouveau dossier :

```bash
mkdir -p "$HOME/issindust_spi_9.4.0"
unzip ISSINDUST-SPI-v9.4.0-source.zip -d "$HOME/issindust_spi_9.4.0"
cd "$HOME/issindust_spi_9.4.0/ISSINDUST-SPI-v9.4.0"
source ~/mon_environnement/bin/activate
python -m pip install -r requirements.txt
```

Le paquet inclut le code, les tests et la documentation, mais **pas** `.git`, la base, vos sauvegardes, des secrets ou un environnement virtuel. Gardez l'ancienne version en place jusqu'à la fin de la recette.

### Si vous utilisez Git après publication sur `main`

Cette méthode n'est valable qu'après publication effective de la version :

```bash
cd ~/issindust_spi-v7
git status --short
```

Si des modifications locales sont affichées, sauvegardez-les avant de continuer. Après publication seulement :

```bash
git fetch origin
git pull --ff-only origin main
source ~/mon_environnement/bin/activate
python -m pip install -r requirements.txt
```

## 3. Tester la nouvelle version sur une copie isolée

La v9.4.0 accepte `ISSINDUST_DATA_DIR` afin de faire une recette sans toucher à la base active. L'application doit être arrêtée avant de copier les données. Dans le dossier du code 9.4.0, créez la copie et gardez ces commandes dans le même terminal :

```bash
export ISSINDUST_DATA_TEST="$HOME/ISSINDUST_DATA_TEST_9_4_$(date +%Y%m%d_%H%M%S)"
cp -a "$HOME/ISSINDUST_DATA" "$ISSINDUST_DATA_TEST"
export ISSINDUST_DATA_DIR="$ISSINDUST_DATA_TEST"
python -c 'from app.config import Config; print(Config.PATHS.db_path)'
```

Vérifiez que le chemin affiché contient `ISSINDUST_DATA_TEST_`. Si ce n'est pas le cas, arrêtez-vous et ne lancez pas l'application. Puis, dans le même terminal et depuis le dossier du projet :

```bash
python -m unittest discover -s tests -v
python run_issindust_spi.py
```

La recette doit utiliser **uniquement la copie**. Vérifiez la connexion, les tableaux de bord, les données visibles, la création et clôture d'un OT fictif, les exports et une sauvegarde. N'utilisez pas une panne ou un incident réel comme donnée de test.

Arrêtez le serveur avec `Ctrl+C`. La variable de recette doit être enlevée avant l'usage normal :

```bash
unset ISSINDUST_DATA_DIR
```

## 4. Bascule sur vos données habituelles

Depuis le nouveau dossier du code, avec la variable précédente enlevée :

```bash
source ~/mon_environnement/bin/activate
python run_issindust_spi.py
```

Le lancement sans variable de chemin reprend `~/ISSINDUST_DATA/issindust_v7.db`. Vérifiez vos comptes existants, les historiques, les modules et les sauvegardes. L'archive ne contient aucune donnée d'entreprise. La sauvegarde préalable reste indispensable; une ancienne version peut ne pas comprendre une base modifiée par une version ultérieure.

## 5. Revenir en arrière

1. Arrêtez le serveur.
2. Mettez de côté le dossier de données courant sans le supprimer.
3. Restaurez la copie horodatée faite avant l'installation, si la base de production a été modifiée et que le retour arrière est nécessaire.
4. Relancez l'ancien code et son environnement Python.

Ne restaurez pas de base pendant que l'application fonctionne. Si de nouvelles saisies ont été faites après la mise à jour, conservez-les séparément avant toute restauration.

## Sécurité

- Le serveur reste sur `127.0.0.1:8787`; ne l'exposez pas au réseau de l'atelier sans architecture adaptée.
- Ne transmettez pas votre base, vos mots de passe ou vos sauvegardes par un lien public.
- En cas de doute, arrêtez l'application et testez une restauration sur une copie séparée.
