# Guide de l'équipe BDE-Vote

Ce guide sert à trois choses :

- que chacun des trois membres ait **exactement le même projet** qui tourne sur sa machine ;
- que l'on travaille ensemble sans écraser le travail des autres ;
- que chacun ait **sa partie à lui**, qu'il comprend, qu'il fait avancer et qu'il présente à la soutenance.

> Remplacez « Membre 1 », « Membre 2 » et « Membre 3 » par vos prénoms.

## 1. Où en est le projet

Toutes les fonctionnalités du dossier `BDE-Vote_dossier_simplifie.pdf` existent déjà :

- les 3 acteurs ;
- les 6 modèles ;
- les 5 applications ;
- les 6 règles de sécurité ;
- 75 tests automatiques, réussis sous Python 3.12 et 3.14.

Une **première version** existe aussi pour tout ce qui accompagne le code :

| Élément | Où le trouver | Qui le relit et le complète |
|---|---|---|
| Diagrammes UML : cas d'utilisation, classes, séquence du vote, états de l'élection | `docs/diagrammes/` | Membre 2 |
| Rapport de projet | Google Docs (lien ci-dessous) | Membre 1, et chacun pour sa partie |
| Manuel d'utilisation | Google Docs (lien ci-dessous) | Membre 3 |
| Diapositives de soutenance | Google Slides (lien ci-dessous) | Chacun ses diapositives (section 4) |
| Base PostgreSQL | Supabase, projet « bde-vote » | Membre 2 |
| Configuration de mise en ligne | `render.yaml`, `build.sh` | Membre 3 |

Ce sont des premières versions. Chacun relit, corrige et **reformule avec ses mots** ce qui
concerne sa partie. À la soutenance, chacun doit pouvoir présenter et défendre seul sa partie.

### Outils de l'équipe

- Tableau Trello des tâches : <https://trello.com/b/czGo2Mtp/bde-vote-projet-de-groupe>
- Dossier Google Drive « BDE-Vote » : <https://drive.google.com/drive/folders/1kEv-sTXCbMXnIk2Z5VeYRNwnT8SUIoQQ>
- Rapport : <https://docs.google.com/document/d/1ruTlQJM_J3EB4I9XwNAVRP-c8mfDfE41dnxIUWOAIOY/edit>
- Manuel d'utilisation : <https://docs.google.com/document/d/19u94Aag7vIClenZKmNEfxjufXvTE-qFK25kssPPr3oM/edit>
- Diapositives : <https://docs.google.com/presentation/d/1xPBNNPxWH3UEZL2K3rz7JMGQj2CAEdZFVshUtr-wRVM/edit>

Le créateur du tableau et du dossier les partage avec les deux autres membres, en modification :
bouton « Partager » dans Trello et dans Google Drive.

## 2. Avoir le même projet que les autres (installation)

**Prérequis**

- Python **3.12**, la version demandée par le dossier. Installez-le depuis python.org en cochant « Add python.exe to PATH ».
- Git, depuis git-scm.com.
- Un compte GitHub.

### Récupérer le code (Membre 2 et Membre 3)

```powershell
git clone https://github.com/fransnel-dark/bde-vote.git
cd bde-vote
```

### Installer (tout le monde, une seule fois)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py peupler_demo
```

### Vérifier que l'installation est identique

```powershell
.\.venv\Scripts\python.exe manage.py test
```

Le résultat doit être `Ran 75 tests … OK` (le nombre augmentera quand on ajoutera des tests). Si
c'est le cas, votre projet se comporte exactement comme celui des autres.

### Lancer le site

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

Ouvrez ensuite <http://127.0.0.1:8000/>. Les comptes de démonstration sont dans le `README.md`.

Sur le site en ligne (<https://bde-vote.onrender.com>), les comptes de démonstration utilisent tous
le même mot de passe privé, transmis en message privé (jamais dans Trello ni sur GitHub) :

| Rôle | Matricule |
|---|---|
| Administration | `ADMINDEMO` |
| Directeurs de campagne (élection en cours) | `DIR001` (Ensemble pour le Campus), `DIR002` (Cap Avenir), `DIR003` (Les Éclaireurs) |
| Étudiants | `ETU2026001` à `ETU2026040` |

Le compte `ADMIN` reste personnel : son mot de passe n'est pas celui de la démonstration.

**À savoir**

- Quand l'administration crée une **nouvelle liste** avec un matricule de directeur qui n'existe pas
  encore (par exemple `DIR004`), le site crée ce compte avec **son propre mot de passe provisoire**,
  affiché une seule fois juste après. Ce n'est pas le mot de passe de la démonstration. S'il est
  perdu : ouvrir la liste, puis **Nouveau mot de passe** dans le cadre « Directeur de campagne ».
  Au déploiement suivant, ce compte reçoit aussi le mot de passe de la démonstration.
- Si le mot de passe de la démonstration change dans Render (`DEMO_MOT_DE_PASSE`), tous les comptes
  de démonstration le reçoivent au déploiement suivant.

- La **base de données n'est pas partagée** : chacun a la sienne (`db.sqlite3`), remplie par `peupler_demo`.
- On partage le **code** par GitHub, jamais la base, le dossier `.venv` ni le fichier `.env`. Ils sont déjà exclus dans `.gitignore`.

## 3. Travailler à trois avec Git et GitHub

### Mise en place (Membre 1, une seule fois)

Le dépôt existe : <https://github.com/fransnel-dark/bde-vote>. Il est **public** pour rester dans
les offres gratuites de GitHub et de Render. Aucun secret n'y figure : `.env`, `.env.supabase` et
la base sont exclus par `.gitignore`. Il reste à :

1. ouvrir *Settings → Collaborators* et inviter Membre 2 et Membre 3 ;
2. dans *Settings → Branches*, protéger `main` : on ne pousse plus directement dessus, tout passe par une *pull request*.

Render redéploie le site en ligne à chaque fusion dans `main`.

### Chaque tâche, pour tout le monde

```powershell
git switch main
git pull                                   # récupérer le travail des autres
.\.venv\Scripts\python.exe manage.py migrate
git switch -c prenom/nom-de-la-tache       # ex. : awa/postgresql
# … travailler, tester …
.\.venv\Scripts\python.exe manage.py test
git add .
git commit -m "Ajoute la configuration PostgreSQL"
git push -u origin prenom/nom-de-la-tache
```

Ensuite, sur GitHub :

1. Ouvrez une **pull request**.
2. Un autre membre la relit et l'approuve.
3. On fusionne (*merge*).

L'historique GitHub montre ainsi clairement qui a fait quoi, et chacun connaît aussi le travail des
deux autres.

### Règles simples

- Une branche par tâche, et des petits commits avec un message clair au présent : « Ajoute… », « Corrige… ».
- Lancer `manage.py test` avant chaque *push*. On ne fusionne jamais une PR dont les tests échouent.
- Pour les **migrations** : seul le responsable d'une application crée celles de son application (`makemigrations nom_app`). Les autres font simplement `migrate` après un `git pull`.
- On écrit le code en français, comme l'existant. La logique métier va dans `services.py` : les vues ne font qu'appeler ces services.
- Chaque nouvelle fonctionnalité vient avec au moins un test.

## 4. Répartition : chacun est responsable de sa partie

| | Membre 1 | Membre 2 | Membre 3 |
|---|---|---|---|
| **Applications** | `comptes` + configuration (`bde_vote/`) + interface (`templates/`, `static/`) | `elections` + `vote` | `campagnes` + `resultats` |
| **Ce qu'il explique à la soutenance** | Connexion par matricule, rôles, mots de passe provisoires, import des étudiants, charte graphique DIT, marque blanche | Cycle de vie d'une élection, plage horaire, liste électorale, **vote secret** et vote unique | Listes candidates, programmes, validation par l'administration, dépouillement, exports et procès-verbal |
| **Rôle dans l'équipe** | Coordination, dépôt GitHub, rapport final | Base de données PostgreSQL | Mise en ligne (Render) |
| **Diapositives** | 1 à 3, 8 et 14 | 4 à 6 et 9 | 7, 10, 12 et 13 |
| **Démonstration** | Connexion et import des étudiants | Ouverture du vote, vote, refus du second vote | Validation d'une liste, clôture, publication, procès-verbal |

Les notes de l'orateur de chaque diapositive indiquent qui la présente.

Chacun commence par **lire et comprendre le code de ses applications**, avec le
[guide de lecture du code](GUIDE_CODE.md) : architecture, base PostgreSQL, explication de chaque
règle, questions probables du jury et exercices. Dans chaque application :

- `models.py` : les données ;
- `services.py` : les règles ;
- `views.py` : les pages ;
- `tests.py` : ce qui est vérifié.

Notez vos questions et posez-les à l'équipe. À la soutenance, chacun doit pouvoir répondre seul
sur sa partie.

## 5. Ce qui reste à faire

Les mêmes tâches sont sur le tableau Trello (section 1) ; chaque carte commence par son
responsable (M1, M2, M3 ou Tous). Déplacez votre carte dans « En cours » quand vous commencez,
puis dans « En revue » quand votre *pull request* est ouverte.

### Membre 1

- [x] Créer le dépôt GitHub : <https://github.com/fransnel-dark/bde-vote>.
- [ ] **En premier** : inviter l'équipe et protéger `main` (section 3).
- [ ] Rendre l'interface **indépendante d'Internet**. Bootstrap, les icônes et les polices sont aujourd'hui chargés depuis Internet. Téléchargez-les dans `static/vendor/` et modifiez `templates/base.html`. Sans cela, si la salle de soutenance n'a pas de Wi-Fi, le site perd sa mise en page.
- [ ] Relire le **rapport** en entier, le coordonner et rassembler les relectures des deux autres.
- [ ] Demander à l'école l'**autorisation d'utiliser le logo du DIT**.
- [ ] (Optionnel) Ajouter l'**envoi par e-mail des identifiants provisoires** aux étudiants importés (`comptes/services.py`).

### Membre 2

- [x] Faire tourner le projet sur **PostgreSQL** (Supabase), comme l'exige le dossier : c'est le cas du site en ligne.
- [ ] (Optionnel) Lancer aussi les tests sur PostgreSQL depuis son poste : `README.md`, section « Base de données ».
- [ ] Ajouter au moins un test à `vote` ou à `elections`, et savoir l'expliquer.
- [ ] Maîtriser les **diagrammes** (`docs/diagrammes/`, sources `.mmd` modifiables avec Mermaid) et l'explication du **vote secret** : pourquoi `Bulletin` n'a ni électeur ni date.

### Membre 3

- [x] **Mettre le site en ligne** sur Render : <https://bde-vote.onrender.com>.
- [ ] Sur le site en ligne, se connecter en administrateur puis envoyer le logo d'une liste, pour vérifier le stockage Supabase.
- [ ] Relire le **manuel d'utilisation** en refaisant chaque parcours sur le site en ligne (l'adresse y est déjà notée).
- [ ] Enregistrer une **vidéo de démonstration** de 3 à 5 minutes du scénario complet (section 6). Elle sert de secours si la démo en direct échoue.

### Ensemble

- [ ] Remplacer `[Prénom NOM]` et `[Nom de l'enseignant]` dans le rapport et les diapositives (Ctrl+H dans Google Docs et Slides).
- [ ] Reformuler avec ses mots les sections du rapport et les diapositives de sa partie.
- [ ] Relire les *pull requests* des deux autres.
- [ ] Faire une répétition générale de la démo, la veille, après avoir cliqué sur **Réinitialiser la démonstration** (tableau de bord de l'administrateur, sur le site en ligne). Chacun répond seul à trois questions des deux autres sur sa partie.

## 6. Pourquoi certaines options n'apparaissent pas

Les boutons s'affichent **selon le rôle** de la personne connectée **et selon la phase** de
l'élection. C'est voulu, et c'est imposé par le dossier. Exemple : aucun résultat n'est visible
avant la clôture.

| Phase | Administrateur | Directeur de campagne | Étudiant |
|---|---|---|---|
| **En préparation** | Calendrier, import des électeurs, enregistrement des listes, validation, **Ouvrir le vote** | Fiche de la liste, programme, soumission, corrections | Listes validées et leurs programmes |
| **Vote ouvert** | Participation en direct, **Clôturer le vote** | Programme figé, plus modifiable | Bouton **Voter** (ou vote blanc) |
| **Vote clos** | Dépouillement, **Publier les résultats**, procès-verbal, exports CSV et Excel | — | « Résultats bientôt publiés » |
| **Résultats publiés** | Tout ce qui précède | Résultats | **Résultats** |

Le bouton **Ouvrir le vote** reste grisé si la date de fin du vote est dépassée. Dans ce cas, en
démo, cliquez sur **Réinitialiser la démonstration** en bas du tableau de bord, ou relancez :

```powershell
.\.venv\Scripts\python.exe manage.py peupler_demo --reinitialiser
```

### Scénario pour voir toutes les options (démo de soutenance)

1. **ADMINDEMO** (ou **ADMIN** en local) : ouvrez l'élection, cliquez sur **Gérer**, validez la liste « Les Éclaireurs », puis cliquez sur **Ouvrir le vote**.
2. **ETU2026001** : cliquez sur **Voter**, choisissez une liste, puis **confirmez**. Revenez sur le bulletin : le site refuse un second vote.
3. **ADMINDEMO** : consultez la **Participation**, cliquez sur **Clôturer le vote** puis sur **Publier les résultats**, et ouvrez le **procès-verbal** et les exports.
4. **ETU2026001** : consultez les **résultats publiés**.
5. Les résultats complets d'un scrutin terminé sont aussi visibles tout de suite dans l'élection de l'année précédente.
6. Pour recommencer : bouton **Réinitialiser la démonstration**, ou `peupler_demo --reinitialiser`.
