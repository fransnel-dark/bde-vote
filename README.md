# BDE-Vote

Application Django de gestion des élections du Bureau des Étudiants, réalisée d'après le
dossier `BDE-Vote_dossier_simplifie.pdf`.

L'administration organise le scrutin. Chaque liste publie son programme par l'intermédiaire de
son Directeur de campagne. Les étudiants inscrits votent en ligne, **une seule fois** et **de
manière anonyme**.

**Site en ligne : <https://bde-vote.onrender.com>** (Render et Supabase, offres gratuites : la
première visite après 15 minutes d'inactivité prend environ une minute).

## Installation (développement)

Prérequis : Python 3.12 ou plus récent.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env          # puis adaptez les valeurs
.\.venv\Scripts\python.exe manage.py migrate
```

Ensuite, choisissez une option :

```powershell
# Option A : données de démonstration (2 élections, 6 listes avec logos, 43 électeurs)
.\.venv\Scripts\python.exe manage.py peupler_demo

# Option B : partir de zéro avec votre propre compte administrateur
.\.venv\Scripts\python.exe manage.py createsuperuser
```

Lancez le serveur :

```powershell
.\.venv\Scripts\python.exe manage.py runserver
```

Ouvrez ensuite <http://127.0.0.1:8000/>.

### Comptes de démonstration (`peupler_demo`)

| Rôle | Matricule | Mot de passe |
|---|---|---|
| Administrateur | `ADMIN` | `Admin-Demo-2026` |
| Administration de démonstration | `ADMINDEMO` | `Admin-Demo-2026` |
| Directeurs de campagne | `DIR001` à `DIR003` | `Directeur-Demo-2026` |
| Étudiants | `ETU2026001` à `ETU2026040` | `Etudiant-Demo-2026` |

Ces comptes servent uniquement à la démonstration, qui contient deux élections :

- **[Démo] Élection du Bureau des Étudiants** (année en cours), en préparation : trois listes avec
  logo, dont « Les Éclaireurs », encore à valider, et un programme PDF. La plage de vote s'étend sur
  7 jours à partir de sa création. Pour ouvrir le vote, l'administrateur valide la liste « Les
  Éclaireurs » (facultatif), puis clique sur **Ouvrir le vote** ;
- **[Démo] Élection du BDE** de l'année précédente, terminée : résultats publiés, participation par
  filière et procès-verbal, sans avoir à rejouer tout le scrutin.

Une fois la plage dépassée, le bouton « Ouvrir le vote » est grisé. Recréez alors la démo avec un
calendrier à jour (les votes de la démo sont effacés), par le bouton **Réinitialiser la
démonstration** du tableau de bord ou par la commande :

```powershell
.\.venv\Scripts\python.exe manage.py peupler_demo --reinitialiser
```

Sur le site en ligne (`DJANGO_DEBUG=0`), ces mots de passe publics ne sont jamais utilisés. La
démonstration n'y existe que si la variable `DEMO_MOT_DE_PASSE` est définie (10 caractères au
moins) : tous les comptes de démonstration reçoivent alors ce mot de passe privé. `build.sh` la
charge au déploiement si elle n'existe pas encore, et le bouton du tableau de bord la réinitialise
avant une présentation. Sans cette variable, ni la commande ni le bouton ne la créent. Pour changer
ce mot de passe, il suffit de modifier la variable dans Render : au déploiement suivant, tous les
comptes de démonstration (`ADMINDEMO`, directeurs et étudiants) reçoivent le nouveau.

Le compte `ADMIN` du site en ligne garde toujours son propre mot de passe. Pour parcourir l'espace
administration sans le connaître, l'équipe utilise `ADMINDEMO` : un administrateur de l'application
sans droits de super-utilisateur, qui reçoit le mot de passe de démonstration. Il ne peut pas
réinitialiser le mot de passe d'un autre administrateur, et la réinitialisation de la démo le
conserve (on peut donc cliquer sur le bouton avec ce compte sans être déconnecté).

### Captures d'écran

Les captures de [`docs/captures/`](docs/captures/) montrent la démonstration : page d'accueil
publique, tableau de bord, validation d'une liste, bulletin de vote, participation, résultats et
procès-verbal. Elles illustrent le manuel, le rapport et la présentation.

Le travail en équipe (installation identique, Git, répartition, tâches restantes) est décrit dans
[`GUIDE_EQUIPE.md`](GUIDE_EQUIPE.md).

## Parcours

Un visiteur non connecté arrive sur la **page de présentation** (`/`, aussi accessible à tous
sur `/decouvrir/`) : photo d'accueil, règles du scrutin, étapes de l'élection, rôles et bouton de
connexion. Elle affiche le titre, la phase et le calendrier du scrutin en cours, sans rien
révéler des listes, des programmes ni des résultats. Une fois connecté, `/` ouvre le tableau de
bord correspondant au rôle.

| Acteur | Où | Ce qu'il fait |
|---|---|---|
| Administrateur | Tableau de bord → élection | Crée l'élection et son calendrier. Importe les étudiants (CSV/Excel). Enregistre les listes, ce qui crée le compte du Directeur. Valide les fiches et les programmes ou demande des corrections. Ouvre puis clôture le vote et suit la participation. Publie les résultats et les exporte (CSV, Excel, procès-verbal imprimable). |
| Directeur de campagne | « Ma liste » | Complète la fiche (nom, slogan, logo, membres). Rédige le programme (résumé, axes, PDF). Soumet chacun à validation et corrige si l'administration le demande. |
| Étudiant | Accueil | Consulte les listes validées et leurs programmes. Vote (ou vote blanc) pendant la plage horaire, avec une étape de confirmation. Consulte les résultats publiés. |

Les comptes créés par import, ou lors de l'enregistrement d'une liste, reçoivent un **mot de passe
provisoire**. L'administrateur le télécharge (fichier CSV) ou le lit **une seule fois**.
L'utilisateur doit le changer à sa première connexion. Le lien « Mot de passe oublié » envoie un
e-mail de réinitialisation : sans serveur SMTP configuré, l'e-mail s'affiche dans la console.

Format d'import : la première ligne contient les en-têtes `matricule`, `nom`, `prenom`, `email`,
`filiere`. Seuls `matricule` et `nom` sont obligatoires. Exemples : `exemples/etudiants_exemple.csv`
et `exemples/etudiants_exemple.xlsx`.

## Règles du dossier et leur mise en œuvre

| Règle | Implémentation |
|---|---|
| Seuls les inscrits votent | `InscriptionElectorale` (élection × électeur) est vérifiée à chaque vote (`vote/services.py`). |
| Un seul vote, définitif | L'émargement passe `a_vote` de faux à vrai par une mise à jour conditionnelle, dans la même transaction que le dépôt du bulletin. Deux requêtes simultanées ne peuvent pas réussir toutes les deux. Un vote qui arrive pendant la clôture est refusé. |
| Vote limité à la plage horaire | Le vote exige le statut « Vote ouvert » **et** `debut_vote ≤ maintenant ≤ fin_vote`. |
| Programme visible seulement après validation, figé une fois le vote ouvert | Le statut de validation est contrôlé à l'affichage et pour le PDF. Le PDF est stocké hors de `media/` et servi par une vue qui vérifie les droits. Toute modification est refusée hors de la phase « En préparation ». |
| Vote secret | `Bulletin` n'a **aucun lien** vers l'électeur ni **aucune date**, et son identifiant est un UUID aléatoire. L'émargement ne garde pas non plus d'heure de vote. À la clôture, l'urne est brassée : les bulletins sont recréés dans un ordre aléatoire et toutes les lignes de l'élection prennent le même numéro de transaction, pour qu'un accès direct à PostgreSQL ne permette plus de relier un bulletin à un votant. Le choix ne passe jamais par l'URL, la session ou les messages. Les bulletins ne sont pas exposés dans l'admin Django. |
| Aucun résultat avant la clôture | Le dépouillement n'est accessible (même à l'administrateur) qu'après la clôture. Les étudiants ne le voient qu'après la publication. Avant, l'administration ne voit que la participation, c'est-à-dire qui a voté et jamais pour qui. |

Le procès-verbal et la page de résultats affichent un contrôle d'intégrité : le nombre de bulletins
dans l'urne doit être égal au nombre d'émargements.

## Architecture

Le projet `bde_vote` contient cinq applications :

- **comptes** : utilisateur personnalisé (connexion par matricule, rôles admin, directeur et étudiant), mots de passe provisoires, import CSV/Excel.
- **elections** : élection, calendrier, liste électorale, ouverture, clôture et publication, participation.
- **campagnes** : listes candidates, membres, programmes et axes, validation.
- **vote** : bulletin anonyme et enregistrement du vote.
- **resultats** : dépouillement, exports CSV et Excel, procès-verbal.

La logique métier se trouve dans les fichiers `services.py` de chaque application. Les vues ne font
qu'orchestrer. Le [guide de lecture du code](GUIDE_CODE.md) détaille l'architecture, la base
PostgreSQL et les règles, avec des liens vers chaque ligne de code et les questions probables du jury. L'interface utilise Bootstrap 5 (via CDN) et s'adapte aux smartphones.

## Charte graphique et marque blanche

L'interface reprend l'identité du **Dakar Institute of Technology** ([dit.sn](https://dit.sn)) :

- le logo et les icônes (dossier `static/img/`) ;
- le bleu pétrole `#004955` (fond du logo) et la sarcelle `#008080` pour les accents ;
- la police Open Sans ;
- le mot accentué en couleur dans les titres ;
- le slogan façon « code » (`>Codez votre futur !`), animé sur la page de présentation et l'écran de connexion.

Le logo de l'école figure dans l'en-tête blanc, le pied de page pétrole (le fond du logo s'y
confond), le procès-verbal imprimable et les icônes du navigateur. Il apparaît aussi dans la
signature des e-mails.

### Photos d'illustration

Les photos de `static/img/photos/` (page de présentation, connexion, bandeaux des tableaux de
bord, page « A voté ») ont été **générées par IA** (Higgsfield) pour ce projet : elles ne
représentent ni des personnes réelles ni le campus du DIT. Le pied de page le signale. Elles sont
enregistrées en WebP (environ 800 Ko au total). Pour les remplacer par de vraies photos de
l'école, gardez les mêmes noms de fichiers et des proportions voisines :

| Fichier | Format | Utilisation |
|---|---|---|
| `heros-1920.webp`, `heros-1200.webp` | 21:9 | Photo d'accueil (ordinateur), bandeau étudiant |
| `heros-mobile.webp` | 3:2 | Photo d'accueil (téléphone) |
| `campagne.webp` | 3:2 | Étape « campagne », bandeau administration |
| `vote.webp` | 4:3 | Étape « vote » |
| `resultats.webp` | 3:2 | Étape « résultats » |
| `connexion.webp` | 4:5 | Écran de connexion, section « rôles » |
| `appel.webp` | 4:3 | Appel final, page « A voté » |

L'identité de l'établissement n'est écrite dans aucun gabarit. Elle est lue dans le réglage
`ETABLISSEMENT` (`bde_vote/settings.py`). Pour équiper une autre école :

1. Déposez ses logos dans `static/img/`.
2. Renseignez les variables `ETABLISSEMENT_*` dans `.env` (voir `.env.example`).
3. Ajustez au besoin les couleurs `--dit-*` en tête de `static/css/app.css`.

Les polices Google Fonts et Bootstrap sont chargées depuis des CDN : l'interface a besoin d'un
accès à Internet pour s'afficher avec la bonne typographie.

## Tests

```powershell
.\.venv\Scripts\python.exe manage.py test
```

Résultat attendu : `Ran 75 tests … OK`, sous Python 3.12 (version du dossier) comme sous 3.14.

Les tests couvrent notamment : le vote unique, le refus hors plage horaire ou pour un non-inscrit,
l'absence de lien entre bulletin et électeur, la visibilité des programmes et des résultats,
l'import CSV/Excel, le mot de passe provisoire et les droits d'accès par rôle.

## Base de données

SQLite sert par défaut en développement : il n'y a rien à installer. Le dossier exige
PostgreSQL : le pilote `psycopg` est déjà dans `requirements.txt`, et une base PostgreSQL
hébergée chez **Supabase** est prête (projet « bde-vote », région Francfort).

### Utiliser la base Supabase

Le modèle `.env.supabase.example` contient tous les réglages sauf le mot de passe. Copiez-le une
fois ; la copie `.env.supabase` n'est jamais envoyée sur GitHub :

```powershell
copy .env.supabase.example .env.supabase
```

Seul le propriétaire du projet Supabase accède à son tableau de bord. Il invite les deux autres
membres dans son organisation Supabase (**Organization settings > Team**), ou leur transmet le
mot de passe en privé, jamais par GitHub ni Trello.

1. Dans Supabase, ouvrez le projet « bde-vote », puis **Project Settings > Database** et cliquez
   sur **Reset database password**. Copiez le mot de passe.
2. Collez-le après `DB_PASSWORD=` dans `.env.supabase`.
3. Vérifiez l'hôte : bouton **Connect** en haut du projet, puis **Session pooler**. Si l'hôte
   affiché diffère de `DB_HOST` (par exemple `aws-1-…` au lieu de `aws-0-…`), corrigez `DB_HOST`.
4. Créez les tables, puis lancez les tests sur PostgreSQL :

```powershell
$env:DJANGO_ENV_FILE = ".env.supabase"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py test
Remove-Item Env:DJANGO_ENV_FILE
```

La dernière ligne revient au fichier `.env` habituel (SQLite). Les tests créent une base
temporaire `test_postgres` sur le serveur, puis la suppriment.

### PostgreSQL ou MySQL installé sur votre machine

Renseignez `.env` (pour MySQL, décommentez d'abord `mysqlclient` dans `requirements.txt` et
installez-le) :

```
DB_ENGINE=postgresql        # ou mysql
DB_NAME=bde_vote
DB_USER=bde_vote
DB_PASSWORD=...
DB_HOST=localhost
DB_PORT=5432                # 3306 pour MySQL
```

## Déploiement sur Render et Supabase (bonus)

Le site se déploie en offre gratuite :

- **GitHub** contient le code ;
- **Render** construit et héberge l'application (gunicorn, fichiers statiques servis par
  WhiteNoise, HTTPS automatique) ;
- **Supabase** fournit la base PostgreSQL et le stockage des fichiers téléversés.

Supabase publie les tables du schéma `public` via son API REST, accessible avec la clé publique
du projet. Django n'utilise pas cette API : le script [`docs/supabase_securite.sql`](docs/supabase_securite.sql)
retire tout droit aux rôles publics (`anon`, `authenticated`) et active la sécurité par ligne (RLS)
sur chaque nouvelle table. Il est déjà appliqué sur le projet `bde-vote` ; exécutez-le dans le
**SQL Editor** de tout nouveau projet Supabase, avant le premier déploiement.

Le stockage Supabase a deux compartiments, déjà créés :

- `logos`, public, pour les logos des listes ;
- `programmes`, privé, pour les PDF des programmes, toujours servis par la vue qui vérifie les
  droits.

Fichiers utilisés :

- `render.yaml` : le plan Render (« Blueprint ») ;
- `build.sh` : dépendances, `collectstatic`, `migrate`, création du compte administrateur, puis
  chargement de la démonstration si `DEMO_MOT_DE_PASSE` est défini (si elle existe déjà, ses
  comptes reprennent ce mot de passe) ;
- `requirements-production.txt` : ajoute `gunicorn` et `django-storages`.

### Mise en ligne

1. Envoyez le code sur GitHub (voir `GUIDE_EQUIPE.md`, section 3).
2. Sur [render.com](https://render.com), connectez-vous avec GitHub, puis cliquez sur
   **New + > Blueprint** et choisissez le dépôt.
3. Render lit `render.yaml`. L'hôte de la base, l'utilisateur et les adresses du stockage y sont
   déjà inscrits (`DB_HOST`, `DB_USER`, `S3_ENDPOINT`, `S3_PUBLIC_DOMAIN`). Render ne demande que
   les secrets :

| Variable | Valeur |
|---|---|
| `DB_PASSWORD` | le mot de passe de la base (section « Base de données ») |
| `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | Supabase : **Project Settings > Storage > S3 Access Keys > New access key** |
| `DJANGO_ADMIN_MATRICULE`, `DJANGO_ADMIN_MOT_DE_PASSE` | le compte administrateur créé au premier déploiement |
| `DEMO_MOT_DE_PASSE` (facultatif) | mot de passe privé des comptes de démonstration ; vide = pas de démonstration |

   Si Supabase affiche un autre hôte de « Session pooler » (bouton **Connect**), corrigez
   `DB_HOST` dans l'onglet **Environment** du service Render.

4. Render construit puis lance l'application. Ouvrez l'adresse en `.onrender.com` qu'il affiche,
   connectez-vous avec le compte administrateur, puis importez les étudiants.
5. Téléversez le logo d'une liste pour vérifier que le stockage fonctionne.

Les autres réglages (clé secrète générée, `DJANGO_DEBUG=0`, HTTPS, fuseau `Africa/Dakar`) sont déjà
dans `render.yaml`. L'adresse fournie par Render est ajoutée automatiquement aux hôtes autorisés.

### Limites des offres gratuites

- Render met le site en veille après 15 minutes sans visite : la première page suivante met
  environ une minute à s'afficher. Ouvrez le site quelques minutes avant une démonstration.
- Supabase met en pause un projet resté inactif pendant 7 jours. Il se réactive depuis son
  tableau de bord.
- Pour un scrutin officiel, prévoyez une offre payante ou un serveur de l'école.

### Autre hébergement

- Dans `.env` : `DJANGO_DEBUG=0`, une `DJANGO_SECRET_KEY` longue et aléatoire, `DJANGO_ALLOWED_HOSTS`, et `DJANGO_TIME_ZONE` réglé sur le fuseau de l'établissement.
- Installez `requirements-production.txt` et exécutez `python manage.py collectstatic`.
- Lancez l'application avec un serveur WSGI, par exemple `gunicorn bde_vote.wsgi` sous Linux.
- Sans stockage S3, servez `media/` (logos) avec le serveur web, par exemple Nginx. **Ne servez jamais `media_prive/`** : les PDF des programmes passent par l'application.
- Derrière un proxy HTTPS, ajoutez `DJANGO_BEHIND_PROXY=1` et `DJANGO_SECURE_SSL_REDIRECT=1`.
