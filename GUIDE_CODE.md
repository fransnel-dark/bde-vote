# Comprendre le code de BDE-Vote

Ce guide prépare la soutenance. Il explique comment le projet est construit, comment les données
sont rangées dans PostgreSQL et comment chaque règle du dossier est respectée dans le code.

Chaque explication renvoie à la ligne exacte du code : ouvrez le lien et lisez le code à côté du
texte. Sur GitHub, les liens s'ouvrent directement sur les lignes concernées.

**Comment l'utiliser**

1. Tout le monde lit les sections 1 à 3 (vue d'ensemble, parcours d'une requête, base de
   données) : le jury peut poser ces questions à n'importe lequel d'entre nous.
2. Chacun lit ensuite les trois parties (sections 4 à 6), puis approfondit celle qu'il présentera.
   Le [guide de l'équipe](GUIDE_EQUIPE.md) propose une répartition, mais rien n'est encore décidé.
3. Faites les exercices de la section 10 sur votre copie du projet : on comprend vraiment un code
   quand on l'a modifié et qu'on a vu un test échouer.
4. Entraînez-vous avec les questions du jury (section 9) : répondez à voix haute, sans lire.

Comptez environ une heure pour les sections 1 à 3, puis une heure par partie.

## Sommaire

1. [Vue d'ensemble](#1-vue-densemble)
2. [Suivre une requête : un étudiant vote](#2-suivre-une-requête--un-étudiant-vote)
3. [La base de données PostgreSQL](#3-la-base-de-données-postgresql)
4. [Partie A : comptes et interface](#4-partie-a--comptes-et-interface)
5. [Partie B : élections et vote](#5-partie-b--élections-et-vote)
6. [Partie C : campagnes et résultats](#6-partie-c--campagnes-et-résultats)
7. [La mise en ligne](#7-la-mise-en-ligne)
8. [Les tests](#8-les-tests)
9. [Questions probables du jury](#9-questions-probables-du-jury)
10. [Exercices](#10-exercices)
11. [Glossaire](#11-glossaire)

---

## 1. Vue d'ensemble

### Django en une minute

Django suit le schéma **Modèle – Vue – Gabarit** :

- le **modèle** (`models.py`) décrit les données ; Django en déduit les tables de la base ;
- la **vue** (`views.py`) reçoit une requête et décide quoi répondre ;
- le **gabarit** (`templates/*.html`) produit la page HTML.

BDE-Vote ajoute une quatrième couche, les **services** (`services.py`). Ils contiennent les règles
du dossier : qui peut voter, quand ouvrir le vote, comment compter les voix. Une vue vérifie les
droits, appelle un service, puis choisit la page à afficher. Trois avantages : une règle est écrite
à un seul endroit, elle se teste sans navigateur, et on sait toujours où la chercher.

```mermaid
flowchart LR
    N[Navigateur] -->|requête HTTP| M[Middlewares<br/>session, CSRF, utilisateur,<br/>mot de passe provisoire]
    M --> U[urls.py<br/>quelle vue ?]
    U --> V[Vue<br/>views.py<br/>droits d'accès]
    V --> S[Service<br/>services.py<br/>règles du dossier]
    S --> O[Modèles<br/>models.py<br/>ORM]
    O <--> DB[(PostgreSQL)]
    V --> G[Gabarit<br/>templates/*.html]
    G -->|page HTML| N
```

Quand un service refuse une action, il lève une exception qui porte un message destiné à
l'utilisateur. La vue l'attrape et l'affiche dans un bandeau :

| Exception | Fichier | Exemple de message |
|---|---|---|
| `VoteImpossible` | [vote/services.py](vote/services.py#L18-L19) | « Vous avez déjà voté pour cette élection. » |
| `TransitionImpossible` | [elections/services.py](elections/services.py#L11-L12) | « Aucune liste candidate n'a été validée. » |
| `ActionImpossible` | [campagnes/services.py](campagnes/services.py#L12-L13) | « Un programme ne se rejette pas : demandez des corrections. » |
| `ErreurFichier` | [comptes/services.py](comptes/services.py#L74-L75) | « Colonnes obligatoires absentes : matricule. » |

### Organisation des dossiers

```
bde-vote/
├── manage.py                  commandes Django : runserver, migrate, test, shell…
├── bde_vote/                  le projet : configuration commune
│   ├── settings.py            réglages : base de données, sécurité, fichiers, e-mails
│   ├── urls.py                aiguillage principal vers les 5 applications
│   ├── views.py               accueil (tableau de bord selon le rôle) et page publique
│   ├── forms.py               style Bootstrap appliqué à tous les formulaires
│   ├── context_processors.py  identité de l'école disponible dans toutes les pages
│   └── fabriques.py           raccourcis pour créer des données dans les tests
├── comptes/                   utilisateurs, connexion, mots de passe, import des étudiants
├── elections/                 élections, calendrier, liste électorale, cycle de vie, démo
├── campagnes/                 listes candidates, membres, programmes, validation
├── vote/                      bulletin anonyme et enregistrement du vote
├── resultats/                 dépouillement, procès-verbal, exports
├── templates/                 gabarits HTML, un sous-dossier par application
├── static/                    CSS, JavaScript, logo du DIT, photos
├── docs/                      diagrammes UML, captures, script de sécurité Supabase
├── build.sh, render.yaml      mise en ligne sur Render
└── requirements*.txt          bibliothèques Python nécessaires
```

Chaque application a la même structure :

| Fichier | Contenu |
|---|---|
| `models.py` | les données, donc les tables |
| `services.py` | les règles du dossier |
| `views.py` | les pages |
| `urls.py` | les adresses des pages |
| `forms.py` | les formulaires et leur validation |
| `tests.py` | ce qui est vérifié automatiquement |
| `migrations/` | l'historique des tables, généré par Django |
| `admin.py` | l'interface technique `/django-admin/` |

### Les 5 applications et les 6 modèles du dossier

| Application | Modèles | Ce qu'elle fait |
|---|---|---|
| `comptes` | **Utilisateur** | connexion par matricule, rôles, mots de passe provisoires, import CSV et Excel |
| `elections` | **Election**, **InscriptionElectorale** | calendrier, liste électorale, ouverture, clôture, publication, participation, démonstration |
| `campagnes` | **Candidature**, MembreListe, **Programme**, AxeProgramme | listes candidates, membres, programmes, validation par l'administration, PDF |
| `vote` | **Bulletin** | bulletin anonyme, vote unique |
| `resultats` | aucun | dépouillement à partir des bulletins, procès-verbal, exports |

Les six modèles du dossier sont en gras. `MembreListe` et `AxeProgramme` sont des tables de
détail : les membres d'une liste et les axes d'un programme.

`resultats` n'a pas de modèle : les résultats ne sont **jamais enregistrés**. Ils sont recalculés à
partir des bulletins à chaque affichage, ce qui empêche tout écart entre l'urne et les résultats.

### Les adresses du site

[bde_vote/urls.py](bde_vote/urls.py#L11-L20) envoie chaque début d'adresse vers une application :

| Adresse | Application | Exemples |
|---|---|---|
| `/`, `/decouvrir/` | `bde_vote` | accueil, page publique de présentation |
| `/comptes/` | `comptes` | `connexion/`, `mot-de-passe/`, `identifiants/` |
| `/elections/` | `elections` | `12/gestion/`, `12/electeurs/importer/`, `12/ouvrir/` |
| `/campagnes/` | `campagnes` | `listes/3/`, `listes/3/programme.pdf` |
| `/vote/` | `vote` | `12/`, `12/confirmer/`, `12/a-vote/` |
| `/resultats/` | `resultats` | `12/`, `12/proces-verbal/`, `12/export.xlsx` |
| `/django-admin/` | Django | interface technique réservée aux super-utilisateurs |

Chaque adresse a un nom, par exemple `elections:gestion`. Les gabarits l'utilisent avec
`{% url 'elections:gestion' election.pk %}` et les vues avec `redirect("elections:gestion", pk=…)`.
On n'écrit donc jamais une adresse à la main : si elle change, un seul fichier est à modifier.

---

## 2. Suivre une requête : un étudiant vote

Suivez les liens dans l'ordre : c'est le meilleur moyen de comprendre comment les fichiers
s'enchaînent.

1. **GET `/vote/12/`**. Avant toute vue, les middlewares
   ([settings.py](bde_vote/settings.py#L66-L76)) ont chargé la session, identifié l'utilisateur et
   vérifié qu'il n'a pas de mot de passe provisoire à changer. Ensuite,
   [bde_vote/urls.py](bde_vote/urls.py#L17) envoie tout ce qui commence par `vote/` à
   [vote/urls.py](vote/urls.py#L8), qui appelle la vue `bulletin`.
2. La vue [`bulletin`](vote/views.py#L17-L46) :
   - `@login_required` : un visiteur non connecté est renvoyé vers la page de connexion ;
   - `@never_cache` : le navigateur ne garde pas la page en mémoire (bouton « Retour ») ;
   - [`election_visible_ou_404`](elections/views.py#L25-L38) : un étudiant ne voit que les élections
     où il est inscrit. Pour les autres, il reçoit une erreur 404 : on ne lui révèle même pas
     qu'elles existent ;
   - [`verifier_droit_de_vote`](vote/services.py#L31-L44) contrôle quatre points : inscrit,
     pas encore voté, statut « Vote ouvert », dans la plage horaire ;
   - la page `templates/vote/bulletin.html` affiche les seules listes validées, plus le vote blanc.
3. **POST du choix**, toujours dans la vue `bulletin`. [`resoudre_choix`](vote/services.py#L47-L54)
   vérifie que le choix est une liste validée **de cette élection**, ou le vote blanc. Rien n'est
   encore enregistré : la page de confirmation renvoie le choix dans un champ caché du formulaire.
4. **POST `/vote/12/confirmer/`**. La vue [`confirmer`](vote/views.py#L49-L60) n'accepte que le
   POST (`@require_POST`) : on ne peut pas faire voter quelqu'un avec un simple lien. Elle vérifie
   le choix une seconde fois, puis appelle `enregistrer_vote`.
5. [`enregistrer_vote`](vote/services.py#L57-L82) travaille dans **une seule transaction**. Il
   relit l'élection, qui a pu être clôturée entre-temps, puis revérifie le droit de vote. Il émarge
   ensuite l'électeur par une mise à jour conditionnelle, vérifie que le vote n'a pas été clôturé
   pendant ce temps, et dépose le bulletin. Le détail est en sections 3.7 et 5.
6. **Redirection vers `/vote/12/a-vote/`** ([`a_vote`](vote/views.py#L63-L70)). La page confirme le
   vote sans rappeler le choix. Rediriger après un POST évite qu'un rafraîchissement de la page
   renvoie le formulaire.

Chaque formulaire POST contient `{% csrf_token %}`. Le middleware CSRF refuse un formulaire qui ne
vient pas du site lui-même : un autre site ne peut pas faire voter un étudiant à son insu.

![Séquence du vote](docs/diagrammes/3-sequence-vote.png)

---

## 3. La base de données PostgreSQL

### 3.1 Du modèle Python à la table

Avec l'**ORM** de Django, on écrit des classes Python et Django génère le SQL. Voici le modèle
[`Bulletin`](vote/models.py#L9-L35) :

```python
class Bulletin(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    election = models.ForeignKey(Election, on_delete=models.PROTECT, related_name="bulletins")
    candidature = models.ForeignKey(Candidature, on_delete=models.PROTECT, null=True, blank=True,
                                    related_name="bulletins", verbose_name="liste choisie")
```

La table qui existe réellement dans PostgreSQL (relevée sur Supabase) :

```sql
CREATE TABLE vote_bulletin (
    id             uuid   NOT NULL PRIMARY KEY,
    election_id    bigint NOT NULL REFERENCES elections_election (id) DEFERRABLE INITIALLY DEFERRED,
    candidature_id bigint          REFERENCES campagnes_candidature (id) DEFERRABLE INITIALLY DEFERRED
);
CREATE INDEX vote_bulletin_election_id_99741bd3    ON vote_bulletin (election_id);
CREATE INDEX vote_bulletin_candidature_id_7c2a2d64 ON vote_bulletin (candidature_id);
```

Ce qu'il faut retenir :

- le nom de la table est `application_modèle` en minuscules : `vote_bulletin` ;
- un champ `ForeignKey` nommé `election` devient une colonne `election_id`, avec un index ;
- `null=True` autorise la valeur NULL : ici, un bulletin sans liste est un vote blanc ;
- la clé primaire est par défaut un entier `bigint` qui s'incrémente
  ([`DEFAULT_AUTO_FIELD`](bde_vote/settings.py#L131)). `Bulletin` est l'exception : son identifiant
  est un UUID aléatoire, pour le secret du vote.

**Les migrations.** `python manage.py makemigrations` compare les modèles à l'historique et écrit
un fichier de migration, par exemple [vote/migrations/0001_initial.py](vote/migrations/0001_initial.py).
`python manage.py migrate` exécute les migrations qui manquent et les note dans la table
`django_migrations`. Chaque application a une seule migration, `0001_initial`, car les tables n'ont
pas changé depuis leur création : c'est ce que montre aussi `django_migrations` sur Supabase.

Pour voir le SQL d'une migration :

```powershell
.\.venv\Scripts\python.exe manage.py sqlmigrate vote 0001
```

En local, la commande montre le SQL pour SQLite : l'UUID y devient `char(32)`, car SQLite n'a pas
de type UUID. C'est le même modèle, traduit différemment selon la base.

### 3.2 Le schéma

```mermaid
erDiagram
    comptes_utilisateur ||--o{ elections_inscriptionelectorale : "est inscrit"
    elections_election ||--o{ elections_inscriptionelectorale : "liste électorale"
    elections_election ||--o{ campagnes_candidature : "listes candidates"
    comptes_utilisateur ||--o{ campagnes_candidature : "dirige"
    campagnes_candidature ||--o{ campagnes_membreliste : "membres"
    campagnes_candidature ||--|| campagnes_programme : "programme"
    campagnes_programme ||--o{ campagnes_axeprogramme : "axes"
    elections_election ||--o{ vote_bulletin : "urne"
    campagnes_candidature |o--o{ vote_bulletin : "voix"
    comptes_utilisateur |o--o{ elections_election : "a créé"

    comptes_utilisateur {
        bigint id PK
        varchar matricule UK
        varchar role "admin, directeur ou etudiant"
        varchar password "empreinte, jamais le mot de passe"
        boolean mot_de_passe_provisoire
        varchar filiere
    }
    elections_election {
        bigint id PK
        varchar titre
        timestamptz debut_campagne
        timestamptz fin_campagne
        timestamptz debut_vote
        timestamptz fin_vote
        varchar statut "preparation, ouvert, clos, publie"
    }
    elections_inscriptionelectorale {
        bigint id PK
        bigint election_id FK
        bigint electeur_id FK
        boolean a_vote "émargement, sans date"
    }
    campagnes_candidature {
        bigint id PK
        bigint election_id FK
        bigint directeur_id FK
        varchar nom
        varchar statut "brouillon, soumis, a_corriger, valide, rejete"
    }
    campagnes_membreliste {
        bigint id PK
        bigint candidature_id FK
        varchar poste
        smallint ordre
    }
    campagnes_programme {
        bigint id PK
        bigint candidature_id FK, UK
        text resume
        varchar document "chemin du PDF privé"
        varchar statut
    }
    campagnes_axeprogramme {
        bigint id PK
        bigint programme_id FK
        varchar titre
        smallint ordre
    }
    vote_bulletin {
        uuid id PK
        bigint election_id FK
        bigint candidature_id FK "NULL = vote blanc"
    }
```

Remarquez ce qui **manque** : aucune flèche entre `comptes_utilisateur` et `vote_bulletin`. C'est
le cœur du secret du vote (section 5.4).

À côté de ces 8 tables, Django crée les siennes : `django_session` (sessions de connexion),
`django_migrations`, `auth_group` et `auth_permission` (droits de l'interface technique),
`django_admin_log`, `django_content_type`.

### 3.3 Les contraintes : la base protège aussi les règles

| Contrainte dans PostgreSQL | Table | Ce qu'elle empêche | Code |
|---|---|---|---|
| `UNIQUE (matricule)` | `comptes_utilisateur` | deux comptes avec le même matricule | [comptes/models.py](comptes/models.py#L56) |
| `UNIQUE (election_id, electeur_id)` | `elections_inscriptionelectorale` | inscrire deux fois un étudiant, donc lui donner deux « droits de vote » | [elections/models.py](elections/models.py#L144-L146) |
| `UNIQUE (election_id, nom)` | `campagnes_candidature` | deux listes du même nom dans une élection | [campagnes/models.py](campagnes/models.py#L100-L103) |
| `UNIQUE (election_id, directeur_id)` | `campagnes_candidature` | une personne qui dirige deux listes dans la même élection | [campagnes/models.py](campagnes/models.py#L100-L103) |
| `UNIQUE (candidature_id)` | `campagnes_programme` | deux programmes pour une même liste (`OneToOneField`) | [campagnes/models.py](campagnes/models.py#L149) |
| `CHECK (ordre >= 0)` | `campagnes_membreliste`, `campagnes_axeprogramme` | un numéro d'ordre négatif (`PositiveSmallIntegerField`) | [campagnes/models.py](campagnes/models.py#L135) |
| index `(election_id, a_vote)` | `elections_inscriptionelectorale` | rien : il accélère le comptage des votants | [elections/models.py](elections/models.py#L147) |

Pourquoi vérifier deux fois, dans les formulaires **et** dans la base ? Le formulaire affiche un
message clair, par exemple « Une liste porte déjà ce nom pour cette élection »
([campagnes/forms.py](campagnes/forms.py#L33-L37)). La base, elle, garantit la règle quoi qu'il
arrive : requêtes simultanées, bug, script lancé à la main. C'est la dernière ligne de défense.

### 3.4 Que se passe-t-il quand on supprime ? (`on_delete`)

| Relation | `on_delete` | Effet | Pourquoi |
|---|---|---|---|
| Inscription → élection | `CASCADE` | supprimer une élection supprime sa liste électorale | l'une n'a pas de sens sans l'autre |
| Inscription → électeur | `PROTECT` | impossible de supprimer un étudiant inscrit sur une liste | garder la liste électorale complète |
| Liste → élection | `CASCADE` | supprimer une élection supprime ses listes | idem |
| Liste → directeur | `PROTECT` | impossible de supprimer le compte d'un directeur | la liste a toujours un responsable |
| Membres, programme, axes → liste | `CASCADE` | supprimés avec la liste | tables de détail |
| **Bulletin → élection et liste** | **`PROTECT`** | une élection ou une liste qui a reçu des voix **ne peut jamais être supprimée** | l'urne est intouchable |
| Élection → créateur | `SET_NULL` | supprimer le créateur garde l'élection | |

En plus, la vue [`supprimer`](elections/views.py#L116-L126) refuse de supprimer une élection qui
n'est plus en préparation ou qui contient des bulletins.

**Nuance vérifiée dans la base.** Les clés étrangères créées par Django 5.2 n'ont pas de clause
`ON DELETE` dans PostgreSQL : elles sont `DEFERRABLE INITIALLY DEFERRED`, c'est-à-dire vérifiées à
la fin de la transaction. C'est **Django** qui applique `CASCADE` ou `PROTECT` avant d'envoyer le
`DELETE`. Un `DELETE` tapé directement en SQL contourne donc Django : PostgreSQL le refuse (clé
étrangère violée) au lieu de supprimer en cascade.

### 3.5 SQLite en développement, PostgreSQL en production

[settings.py](bde_vote/settings.py#L100-L129) choisit la base selon la variable `DB_ENGINE` : SQLite
par défaut sur nos machines, PostgreSQL en ligne. Le code ne change pas : l'ORM traduit les
requêtes pour chaque base.

Pourquoi PostgreSQL en production :

- c'est la base demandée par le dossier ;
- elle supporte beaucoup de connexions et d'écritures simultanées, alors que SQLite verrouille tout
  le fichier à chaque écriture ;
- elle sait verrouiller une seule ligne (`SELECT … FOR NO KEY UPDATE`, section 3.7) ;
- elle a de vrais types : `uuid`, `timestamptz` (date avec fuseau horaire), `boolean` ;
- l'hébergeur (Supabase) la sauvegarde et la surveille.

La base en ligne :

| Élément | Valeur | Où |
|---|---|---|
| Hébergeur | Supabase, région Francfort, PostgreSQL 17 | |
| Connexion | « Session pooler » `aws-0-eu-central-1.pooler.supabase.com:5432` | [render.yaml](render.yaml#L26-L39) |
| Chiffrement | `sslmode=require` : la connexion entre Render et Supabase est chiffrée | [settings.py](bde_vote/settings.py#L119-L121) |
| Connexions persistantes | `CONN_MAX_AGE=60` : une connexion est réutilisée pendant 60 s ; `CONN_HEALTH_CHECKS` la teste avant | [settings.py](bde_vote/settings.py#L113-L114) |
| Mot de passe | variable `DB_PASSWORD`, saisie dans Render, jamais dans le code | |

Pourquoi le *pooler* ? L'adresse directe de la base Supabase n'est joignable qu'en IPv6, et Render
(offre gratuite) ne sort qu'en IPv4. Le pooler de Supabase sert d'intermédiaire en IPv4.

Les dates sont stockées en UTC (`USE_TZ = True`) et affichées à l'heure de Dakar
(`TIME_ZONE = "Africa/Dakar"`, [settings.py](bde_vote/settings.py#L147-L150)).

### 3.6 Sécuriser Supabase

Supabase publie automatiquement les tables du schéma `public` sur une API REST, accessible avec une
clé publique. Sans précaution, n'importe qui pourrait lire, voire modifier, les tables créées par
Django. Le script [docs/supabase_securite.sql](docs/supabase_securite.sql), exécuté une fois sur le
projet :

- retire tous les droits aux rôles publics `anon` et `authenticated` ;
- active la sécurité par ligne (RLS) sur chaque nouvelle table, par un déclencheur.

Django se connecte avec le rôle propriétaire des tables, qui n'est pas concerné. Vérifié dans la
base en ligne : RLS active et aucun droit pour `anon` ni `authenticated`.

### 3.7 Transactions et requêtes simultanées

Une **transaction** regroupe plusieurs écritures : soit toutes réussissent, soit aucune n'est
gardée.

- `ATOMIC_REQUESTS = True` ([settings.py](bde_vote/settings.py#L112)) : chaque requête s'exécute
  dans une transaction. Si une vue plante en cours de route, rien n'est enregistré à moitié.
- `transaction.atomic()` dans les services regroupe des écritures liées : l'émargement et le
  bulletin d'un vote, ou le compte du directeur, sa liste et son programme
  ([campagnes/services.py](campagnes/services.py#L16-L37)).

Deux techniques protègent contre les requêtes **simultanées** :

**1. La mise à jour conditionnelle (le vote).** [vote/services.py](vote/services.py#L72-L76)
produit ce SQL :

```sql
UPDATE elections_inscriptionelectorale
   SET a_vote = true
 WHERE election_id = 12 AND electeur_id = 34 AND a_vote = false;
```

Scénario : un étudiant double-clique et deux requêtes A et B arrivent en même temps. Toutes deux
passent `verifier_droit_de_vote`, car `a_vote` est encore faux.

1. A exécute l'`UPDATE` en premier : PostgreSQL verrouille la ligne de l'étudiant.
2. B veut modifier la même ligne : il attend.
3. A dépose le bulletin et valide sa transaction : la ligne est libérée.
4. B reprend. PostgreSQL réévalue la condition `a_vote = false` sur la nouvelle version de la
   ligne : elle est fausse, **0 ligne** est modifiée.
5. Le code voit 0 au lieu de 1, lève `VoteImpossible`, et la transaction de B est annulée : pas de
   second bulletin.

**2. Le verrou de ligne (les changements d'état).** [`_verrouiller`](elections/services.py#L53-L61)
utilise `select_for_update(no_key=True)`, c'est-à-dire `SELECT … FOR NO KEY UPDATE` : la ligne de
l'élection reste verrouillée jusqu'à la fin de la transaction. Si deux administrateurs cliquent sur
« Clôturer » en même temps, le second attend, puis voit le statut « clos » et reçoit « Seul un vote
ouvert peut être clôturé ».

Pourquoi « NO KEY » ? Quand un vote valide sa transaction, PostgreSQL vérifie que l'élection de son
bulletin existe (la clé étrangère `election_id`). Il pose pour cela un petit verrou de partage sur
la ligne de l'élection. `FOR NO KEY UPDATE` bloque les autres changements d'état, mais laisse passer
cette vérification. Avec un `FOR UPDATE` complet, le vote attendrait la clôture, qui attend
elle-même le vote (point 3) : les deux transactions s'attendraient l'une l'autre. C'est un
**interblocage**, et PostgreSQL annule l'une des deux. Nous l'avons constaté sur un vrai PostgreSQL :
le votant recevait une erreur.

**3. La clôture et les votes en cours.** Le vote ne verrouille pas l'élection : sinon, tous les
électeurs s'attendraient les uns les autres. Mais la clôture réécrit toutes les lignes d'émargement
de l'élection (le brassage de l'urne, section 5.4), et chaque vote en cours verrouille sa propre
ligne d'émargement. Deux cas :

- le vote a déjà émargé quand la clôture commence : la clôture l'attend, puis le compte. C'est
  l'électeur déjà dans l'isoloir quand le bureau ferme ;
- le vote arrive pendant la clôture : il attend qu'elle se termine, vérifie une dernière fois le
  statut ([L80-L81](vote/services.py#L80-L81)), et il est refusé : « Le vote vient d'être
  clôturé ».

Aucun bulletin n'entre donc dans l'urne après le brassage. Les comptes restent justes, car
l'émargement et le bulletin sont toujours enregistrés ensemble.

Avec SQLite, il n'y a pas de verrou de ligne : SQLite bloque toute la base pendant une écriture et
ignore `select_for_update()`. Le résultat est le même, mais sans parallélisme.

### 3.8 Explorer la base soi-même

Avec l'ORM, dans le terminal :

```powershell
.\.venv\Scripts\python.exe manage.py shell
```

Django importe automatiquement les modèles. Ensuite :

```python
from django.db.models import Count
e = Election.objects.get(titre__startswith="[Démo] Élection du BDE")
e.inscriptions.count()                       # inscrits : 43
e.inscriptions.filter(a_vote=True).count()   # votants : 25
e.bulletins.count()                          # bulletins dans l'urne : 25
voix = e.bulletins.values("candidature__nom").annotate(voix=Count("pk")).order_by("-voix")
list(voix)                                   # voix par liste, None = blancs
print(voix.query)                            # le SQL envoyé à la base
```

En SQL, dans l'éditeur SQL de Supabase (accès réservé au propriétaire du projet), une requête en
lecture seule qui donne la participation et le contrôle du procès-verbal :

```sql
SELECT e.titre, e.statut,
       count(i.id)                            AS inscrits,
       count(i.id) FILTER (WHERE i.a_vote)    AS votants,
       (SELECT count(*) FROM vote_bulletin b WHERE b.election_id = e.id) AS bulletins
FROM elections_election e
LEFT JOIN elections_inscriptionelectorale i ON i.election_id = e.id
GROUP BY e.id, e.titre, e.statut
ORDER BY e.debut_vote;
```

Sur la démonstration en ligne, l'élection terminée donne 43 inscrits, 25 votants et 25 bulletins :
autant de bulletins que de votants.

---

## 4. Partie A : comptes et interface

Applications et dossiers : `comptes`, `bde_vote`, `templates`, `static`.

### 4.1 Un utilisateur personnalisé

- [`Utilisateur`](comptes/models.py#L43-L93) hérite d'`AbstractUser` : il garde tout ce que Django
  sait faire (empreinte du mot de passe, dernière connexion, compte actif…), mais remplace le nom
  d'utilisateur par le matricule : `username = None` et `USERNAME_FIELD = "matricule"`
  ([L55-L66](comptes/models.py#L55-L66)).
- Le modèle est déclaré dans [settings.py](bde_vote/settings.py#L134) :
  `AUTH_USER_MODEL = "comptes.Utilisateur"`. Ce choix doit être fait avant la première migration,
  car toutes les autres tables pointent vers celle des utilisateurs.
- Le rôle est un champ à choix : `admin`, `directeur` ou `etudiant`
  ([L50-L53](comptes/models.py#L50-L53)). La propriété [`est_admin`](comptes/models.py#L87-L89)
  vaut vrai pour un super-utilisateur ou un administrateur ; tout le code l'utilise.
- Le matricule est normalisé, sans espaces et en majuscules, à l'enregistrement
  ([L80-L82](comptes/models.py#L80-L82)) et à la connexion ([comptes/forms.py](comptes/forms.py#L20-L21)).
  « etu2026001 » fonctionne donc comme « ETU2026001 ».
- Le gestionnaire [`UtilisateurManager`](comptes/models.py#L9-L40) adapte `create_user` et
  `create_superuser` au matricule.

### 4.2 Les mots de passe

- **Jamais en clair.** Django enregistre une empreinte PBKDF2-SHA256 calculée avec 1 000 000
  d'itérations et un sel aléatoire : `pbkdf2_sha256$1000000$<sel>$<empreinte>`. À la connexion,
  Django recalcule l'empreinte et compare. Même avec la base, on ne retrouve pas le mot de passe.
- **Règles de choix** ([settings.py](bde_vote/settings.py#L139-L144)) : 8 caractères au moins, pas
  un mot de passe courant, pas seulement des chiffres, pas trop proche du nom.
- **Mots de passe provisoires.** [`generer_mot_de_passe`](comptes/services.py#L19-L24) utilise le
  module `secrets` (hasard cryptographique, contrairement à `random`) et un alphabet sans caractères
  ambigus (O et 0, I, l et 1).
- **Changement obligatoire.** Un compte créé par import a `mot_de_passe_provisoire = True`. Le
  middleware [`ChangementMotDePasseObligatoireMiddleware`](comptes/middleware.py#L6-L22) renvoie
  alors chaque page vers le formulaire de changement. Une fois le mot de passe changé, la vue
  [`ChangementMotDePasseView`](comptes/views.py#L25-L36) enlève l'indicateur.
- **Affichés une seule fois.** Les identifiants provisoires sont gardés dans la session, puis
  retirés avec `session.pop` dès qu'ils sont affichés ([comptes/views.py](comptes/views.py#L85)) ou
  téléchargés ([elections/views.py](elections/views.py#L211)).
- **Réinitialisation par l'administration** ([comptes/views.py](comptes/views.py#L95-L104)) : seul
  un super-utilisateur peut réinitialiser le mot de passe d'un administrateur
  ([L99-L100](comptes/views.py#L99-L100)). C'est pourquoi `ADMINDEMO` ne peut pas prendre la main
  sur le compte `ADMIN`.
- **Mot de passe oublié** : vues de Django, avec un lien signé à usage unique. L'e-mail n'est
  envoyé que si un serveur d'e-mail est configuré (variable `EMAIL_HOST`) ; sinon il s'affiche dans
  la console du serveur ([settings.py](bde_vote/settings.py#L229-L237)). `render.yaml` n'en
  configure pas : en ligne, l'administration réinitialise donc le mot de passe à la place. C'est une
  limite à connaître.

### 4.3 Qui a le droit de faire quoi ?

| Mécanisme | Où | Effet |
|---|---|---|
| `@login_required` | Django | visiteur non connecté → page de connexion |
| [`@admin_requis`](comptes/permissions.py#L8-L18) | `comptes/permissions.py` | non-administrateur → erreur 403 |
| [`election_visible_ou_404`](elections/views.py#L25-L38) | `elections/views.py` | élection où l'on n'est ni inscrit ni directeur → erreur 404 |
| [`_candidature_du_directeur`](campagnes/views.py#L30-L34) | `campagnes/views.py` | modifier la liste d'un autre directeur → erreur 403 |
| [`_programme_visible`](campagnes/views.py#L51-L54) | `campagnes/views.py` | programme non validé caché aux étudiants |
| [`_election_si_resultats_visibles`](resultats/views.py#L17-L25) | `resultats/views.py` | aucun résultat avant la clôture ou la publication |
| `@require_POST` | toutes les actions qui modifient | impossible de déclencher une action par un simple lien |

Les droits sont vérifiés **dans chaque vue, sur le serveur**. Cacher un bouton dans le gabarit
n'est pas une sécurité : on peut toujours taper l'adresse à la main.

`admin_requis` est un **décorateur** : une fonction qui enveloppe une vue pour ajouter un contrôle
avant elle.

```python
def admin_requis(vue):
    @login_required
    @wraps(vue)
    def enveloppe(request, *args, **kwargs):
        if not request.user.est_admin:
            raise PermissionDenied("Réservé à l'administration.")
        return vue(request, *args, **kwargs)
    return enveloppe
```

### 4.4 L'import des étudiants

```mermaid
flowchart LR
    F[Fichier CSV ou Excel] --> L[lire_fichier_etudiants<br/>format, encodage, en-têtes]
    L --> I[importer_etudiants<br/>contrôle ligne par ligne,<br/>création ou mise à jour des comptes]
    I --> E[inscrire_electeurs<br/>ajout à la liste électorale]
    I --> C[Identifiants provisoires<br/>téléchargeables une fois]
```

1. [`lire_fichier_etudiants`](comptes/services.py#L120-L152) :
   - 5 Mo au plus ;
   - Excel `.xlsx` lu avec openpyxl ;
   - CSV : essai en UTF-8 puis en Windows-1252, séparateur `;`, `,` ou tabulation détecté
     automatiquement ;
   - en-têtes reconnus sans accents ni majuscules, avec des synonymes
     ([`COLONNES`](comptes/services.py#L43-L49)). `matricule` et `nom` sont obligatoires ;
   - correction des matricules qu'Excel transforme en « 12345.0 » ([L112-L113](comptes/services.py#L112-L113)).
2. [`importer_etudiants`](comptes/services.py#L155-L216) contrôle chaque ligne : matricule manquant,
   trop long, en double dans le fichier, nom manquant, e-mail invalide. Une ligne invalide est
   signalée dans le rapport et ignorée, les autres sont importées. Un nouveau compte reçoit un mot
   de passe provisoire. Un compte existant est mis à jour, mais garde son mot de passe et son rôle.
   Un matricule d'administrateur est ignoré ([L204-L208](comptes/services.py#L204-L208)).
3. [`inscrire_electeurs`](elections/services.py#L15-L25) ajoute tous les comptes en une requête
   (`bulk_create`). `ignore_conflicts` et la contrainte d'unicité évitent les doublons : réimporter
   le même fichier n'inscrit personne deux fois.

### 4.5 L'interface

- `templates/base.html` est le squelette commun : en-tête, menu selon le rôle, messages, pied de
  page. Chaque page commence par `{% extends "base.html" %}`.
- Bootstrap 5.3 (chargé depuis un CDN), plus `static/css/app.css` pour les couleurs du DIT.
- [bde_vote/forms.py](bde_vote/forms.py) et `templates/forms/` donnent le style Bootstrap à tous les
  formulaires, sans répéter le HTML ([`FORM_RENDERER`](bde_vote/settings.py#L96)).
- **Marque blanche** : l'identité de l'école est dans [`ETABLISSEMENT`](bde_vote/settings.py#L211-L221).
  Le [processeur de contexte](bde_vote/context_processors.py) la rend disponible dans toutes les
  pages : `{{ etablissement.nom }}`. Pour une autre école, on change des variables d'environnement
  et le logo, sans toucher au code.
- [elections/templatetags/bde_ui.py](elections/templatetags/bde_ui.py) : couleurs et icônes des
  badges de statut.
- L'accueil [`accueil`](bde_vote/views.py#L28-L58) dépend de l'utilisateur. Un visiteur voit la page
  publique. Un administrateur voit son tableau de bord, avec les chiffres de chaque élection
  calculés en une seule requête (`annotate` et `Count`). Un étudiant ou un directeur voit ses
  élections et ses listes. La page publique ne montre que le titre, la phase et le calendrier du
  scrutin ([`scrutin_a_la_une`](bde_vote/views.py#L10-L20)) : ni listes, ni chiffres.

### 4.6 La sécurité de la configuration

[settings.py](bde_vote/settings.py#L240-L253) :

- `SECRET_KEY` obligatoire en production ([L37-L41](bde_vote/settings.py#L37-L41)) : elle signe les
  sessions et les liens de réinitialisation ;
- `DEBUG = 0` en ligne : aucune page d'erreur technique n'est montrée aux visiteurs ;
- cookies `Secure` (HTTPS seulement) et `HttpOnly` (illisibles par JavaScript), session de 4 heures ;
- `X_FRAME_OPTIONS = "DENY"` : le site ne peut pas être affiché dans un cadre d'un autre site
  (protection contre le *clickjacking*) ;
- redirection vers HTTPS, HSTS, et `SECURE_PROXY_SSL_HEADER` car Render place un proxy devant
  l'application ;
- les secrets sont des variables d'environnement, jamais dans Git : `.env` est ignoré par Git et
  `render.yaml` marque les secrets `sync: false`.

### Tests de la partie A

[comptes/tests.py](comptes/tests.py), 15 tests. Par exemple :
`test_connexion_par_matricule_insensible_a_la_casse`,
`test_mot_de_passe_provisoire_a_changer_avant_tout`, `test_reimport_n_inscrit_pas_deux_fois`,
`test_seul_le_calendrier_du_scrutin_est_public`.

### À savoir expliquer

- [ ] Pourquoi un modèle utilisateur personnalisé, et comment le matricule remplace le nom d'utilisateur
- [ ] Comment un mot de passe est enregistré puis vérifié
- [ ] Le trajet d'un mot de passe provisoire, de l'import jusqu'au premier changement
- [ ] La différence entre `login_required`, `admin_requis` et `election_visible_ou_404`
- [ ] Ce que fait l'import d'une ligne invalide, d'un compte existant et d'un matricule d'administrateur
- [ ] Comment l'école change de nom et de logo sans toucher au code

---

## 5. Partie B : élections et vote

Applications : `elections`, `vote`.

### 5.1 Le modèle Election

- Quatre dates : début et fin de la campagne, ouverture et fermeture du scrutin. La méthode
  [`clean`](elections/models.py#L54-L63) impose leur ordre : la campagne se termine après son
  début, le scrutin ne s'ouvre pas avant la fin de la campagne, il se ferme après son ouverture.
- L'année universitaire est contrôlée par une expression régulière : deux années consécutives,
  comme `2026-2027` ([L10-L13](elections/models.py#L10-L13)).
- Le `statut` et les dates `ouvert_le`, `clos_le`, `publie_le` gardent la trace de chaque étape.
- Les propriétés servent partout : [`vote_en_cours`](elections/models.py#L74-L77),
  `resultats_disponibles`, `resultats_publies` et [`phase`](elections/models.py#L92-L108), un
  libellé lisible de la phase actuelle.

### 5.2 Le cycle de vie : une machine à états

![États de l'élection](docs/diagrammes/4-etats-election.png)

- L'élection avance dans un seul sens. Chaque transition est une fonction de
  [elections/services.py](elections/services.py#L64-L99) : elle verrouille la ligne, vérifie le
  statut de départ, change le statut et note l'heure. La clôture brasse aussi l'urne (section 5.4).
- Les boutons appellent les vues par POST. La fonction [`_transition`](elections/views.py#L237-L245)
  affiche le message de réussite ou l'erreur.
- Avant l'ouverture, [`controles_ouverture`](elections/services.py#L28-L50) distingue :
  - les points **bloquants** : aucun électeur inscrit, aucune liste validée, date de fermeture déjà
    passée ;
  - les **avertissements** : une liste non validée n'apparaîtra pas sur le bulletin, un programme
    non validé restera invisible et ne sera plus modifiable.
- **Ce qui est figé à l'ouverture** : la liste électorale (import et retrait refusés), les listes et
  les programmes (leur propriété `modifiable` exige « En préparation »), les décisions de
  l'administration. Du calendrier, seule la date de fermeture reste modifiable pendant le vote
  ([elections/forms.py](elections/forms.py#L37-L42)).

**Statut et plage horaire : pourquoi les deux ?** Le statut traduit une décision de
l'administration ; la plage horaire, une contrainte de temps. Le vote exige les deux
([`vote_en_cours`](elections/models.py#L74-L77)). L'administration peut clôturer en avance, et le
vote s'arrête de lui-même à l'heure de fermeture, même si personne ne clique sur « Clôturer ».

### 5.3 La liste électorale et l'émargement

[`InscriptionElectorale`](elections/models.py#L125-L150) : une ligne signifie « cet étudiant a le
droit de voter à cette élection ». Le booléen `a_vote` est l'émargement : il dit **si** l'étudiant a
voté, jamais **pour qui**.

Volontairement, l'heure du vote n'est pas enregistrée. `inscrit_le` est la date d'inscription sur
la liste, qui a lieu avant l'ouverture du vote.

La page [Participation](elections/views.py#L269-L295) montre qui a voté, et le taux par filière
calculé par un `GROUP BY` : jamais les choix.

### 5.4 Le secret du vote

Trois mesures :

1. **Le bulletin n'a aucun lien avec l'électeur** ([vote/models.py](vote/models.py#L9-L35)). Il ne
   contient que l'élection et la liste choisie : NULL pour un vote blanc. Pas d'électeur, pas de
   date.
2. **Un identifiant aléatoire** ([L19](vote/models.py#L19)). Avec un numéro qui s'incrémente
   (1, 2, 3…), l'ordre des bulletins donnerait l'ordre de passage des votants. Un UUID version 4
   contient 122 bits tirés au hasard : il ne dit rien de l'ordre.
3. **Le choix ne sort jamais du formulaire.** Il ne passe ni par l'adresse (elle apparaît dans
   l'historique et les journaux du serveur), ni par la session (elle est enregistrée dans la base),
   ni par les messages. La page « A voté » ne le rappelle pas ([vote/views.py](vote/views.py#L34-L40)).

De plus, les bulletins ne sont pas présentés dans l'interface technique de Django
([vote/admin.py](vote/admin.py)), et les résultats ne sont lus que par agrégation.

Les tests le vérifient : `test_le_bulletin_ne_contient_aucun_lien_vers_l_electeur` parcourt les
champs du modèle, et `test_l_identifiant_du_bulletin_est_aleatoire`,
`test_l_emargement_ne_contient_pas_de_date_de_vote`, `test_l_etape_de_confirmation_n_enregistre_rien`,
`test_page_a_vote_ne_revele_pas_le_choix` et `test_la_cloture_brasse_l_urne_sans_changer_les_voix`
complètent le contrôle.

**À la clôture, le brassage de l'urne.** PostgreSQL inscrit dans chaque ligne, dans une
colonne cachée nommée `xmin`, le numéro de la transaction qui l'a écrite. Pendant le vote,
l'émargement et le bulletin d'un même vote sont écrits dans la même transaction : ils portent le
même numéro. Une personne qui a un accès direct à la base, c'est-à-dire le compte Supabase, pourrait
donc les rapprocher avec une requête SQL. Dans l'application, personne ne le peut, pas même
l'administrateur.

C'est pourquoi la clôture brasse l'urne, comme on mélange les bulletins avant le dépouillement
([`brasser_l_urne`](vote/services.py#L85-L107)) :

1. toutes les lignes d'émargement de l'élection sont réécrites : elles prennent le numéro de la
   transaction de clôture ;
2. les bulletins sont recréés dans un ordre aléatoire, avec de nouveaux identifiants : ils portent
   eux aussi ce numéro ;
3. une fois la clôture validée, `VACUUM` efface les anciennes versions des lignes, que PostgreSQL
   garde sinon sur le disque. Le nettoyage est refait à la publication des résultats
   ([`nettoyer_l_urne`](vote/services.py#L110-L130)).

Le nombre de voix de chaque liste ne change pas. Tout se passe dans la transaction de clôture : si
une étape échoue, la clôture est annulée et l'urne reste telle quelle. Nous l'avons vérifié sur un
vrai PostgreSQL : avant la clôture, la colonne `xmin` reliait chacun des 20 votants de l'essai à son
bulletin ; après, les 30 émargements et les 21 bulletins portaient le même numéro.

> **Ce qui reste à savoir.** Pendant le vote, le rapprochement reste possible pour qui observe la
> base en direct. Les sauvegardes faites par Supabase pendant le vote gardent aussi ces numéros.
>
> **Réponse au jury.** Le secret est garanti dans l'application. L'accès direct à la base doit être
> réservé à une personne de confiance, comme la clé de l'urne, et la clôture efface la
> correspondance. Pour un scrutin officiel, un vote chiffré (chiffrement homomorphe, réseaux de
> mélange) supprimerait ce besoin de confiance.

### 5.5 Le vote unique

Trois niveaux de défense :

1. [`verifier_droit_de_vote`](vote/services.py#L36-L37) refuse un étudiant qui a déjà voté, avec un
   message clair.
2. La mise à jour conditionnelle, dans la transaction ([L72-L76](vote/services.py#L72-L76)), règle
   le cas des requêtes simultanées (section 3.7).
3. La contrainte `UNIQUE (election_id, electeur_id)` : un étudiant n'a qu'une ligne d'émargement par
   élection, donc qu'un seul « droit de vote ».

Le bulletin n'est déposé que si l'`UPDATE` a modifié exactement une ligne, dans la même
transaction. Soit les deux écritures sont gardées, soit aucune : il y a donc toujours autant de
bulletins que d'émargements, ce que le procès-verbal contrôle.

### 5.6 La plage horaire

[`dans_plage_de_vote`](elections/models.py#L70-L72) compare l'heure actuelle aux dates du scrutin.
Le contrôle est refait à la confirmation, dans la transaction : un étudiant qui a affiché le
bulletin à 17 h 59 et confirme à 18 h 01 est refusé si le scrutin ferme à 18 h.

### 5.7 La démonstration

[elections/demo.py](elections/demo.py) et la commande `peupler_demo` créent deux élections, 40
étudiants, 3 directeurs et le compte `ADMINDEMO`. En ligne, ils n'existent que si la variable
`DEMO_MOT_DE_PASSE` est définie ; le bouton « Réinitialiser la démonstration » recrée tout. À chaque
déploiement, une démonstration déjà présente n'est pas recréée, mais ses comptes reprennent le mot de
passe du moment (`aligner_mots_de_passe_demo`) : sans cela, changer le mot de passe dans Render ne
changeait que celui d'`ADMINDEMO`, et les étudiants ne pouvaient plus se connecter. Ce n'est pas une
exigence du dossier : c'est un outil de présentation.

### Tests de la partie B

[elections/tests.py](elections/tests.py), 24 tests, et [vote/tests.py](vote/tests.py), 18 tests. Par
exemple : `test_cycle_complet`, `test_un_vote_retenu_par_la_cloture_est_refuse`, `test_ouverture_impossible_sans_electeurs_ni_liste_validee`,
`test_liste_electorale_figee_apres_ouverture`, `test_un_etudiant_ne_vote_qu_une_seule_fois`,
`test_vote_impossible_apres_la_plage_horaire`, `test_liste_d_une_autre_election_refusee`.

### À savoir expliquer

- [ ] Les quatre états d'une élection et ce qui est figé à chaque étape
- [ ] Pourquoi le vote exige à la fois le statut « Vote ouvert » et la plage horaire
- [ ] Les mesures du secret du vote, et pourquoi la clôture brasse l'urne
- [ ] Ce qui se passe, ligne par ligne, quand un étudiant clique deux fois sur « Confirmer »
- [ ] Ce qui arrive à un vote en cours quand l'administrateur clôture
- [ ] La différence entre la mise à jour conditionnelle et `select_for_update`, et pourquoi
  `no_key=True`
- [ ] Pourquoi les bulletins n'apparaissent pas dans l'interface technique de Django

---

## 6. Partie C : campagnes et résultats

Applications : `campagnes`, `resultats`.

### 6.1 Les modèles

- [`Candidature`](campagnes/models.py#L78-L126) : la liste, son nom, son slogan, son logo, son
  directeur de campagne et son statut de validation.
- [`MembreListe`](campagnes/models.py#L129-L143) : les membres, avec leur poste et leur ordre
  d'affichage.
- [`Programme`](campagnes/models.py#L146-L183) : un par liste (`OneToOneField`), avec un résumé, un
  PDF facultatif et son propre statut de validation.
- [`AxeProgramme`](campagnes/models.py#L186-L198) : les axes du programme, dans l'ordre.

### 6.2 Le circuit de validation

La fiche de la liste et le programme suivent chacun ce circuit
([`StatutValidation`](campagnes/models.py#L67-L75)) :

```mermaid
stateDiagram-v2
    state "Brouillon" as Brouillon
    state "Soumis" as Soumis
    state "À corriger" as ACorriger
    state "Validé" as Valide
    state "Rejeté (fiche seulement)" as Rejete

    [*] --> Brouillon : l'administration enregistre la liste
    Brouillon --> Soumis : le directeur soumet un dossier complet
    Soumis --> Valide : Valider
    Soumis --> ACorriger : Demander des corrections
    Soumis --> Rejete : Rejeter
    ACorriger --> Soumis : le directeur corrige et soumet à nouveau
```

Règles ([campagnes/services.py](campagnes/services.py#L45-L88)) :

- le directeur ne modifie sa fiche et son programme qu'en « Brouillon » ou « À corriger », et
  seulement avant l'ouverture du vote ([`modifiable`](campagnes/models.py#L115-L118)) ;
- il ne peut soumettre qu'un dossier complet ([`manques_pour_soumission`](campagnes/models.py#L120-L126)) :
  slogan et au moins un membre pour la fiche, résumé et au moins un axe pour le programme ;
- « Demander des corrections » et « Rejeter » exigent un commentaire
  ([campagnes/forms.py](campagnes/forms.py#L125-L129)) ;
- un programme ne se rejette pas : on demande des corrections ;
- l'administration ne décide pas sur un brouillon que le directeur n'a pas soumis, mais elle peut
  revenir sur une décision tant que le vote n'est pas ouvert ([`decider`](campagnes/services.py#L74-L88)).

### 6.3 Enregistrer une liste

[`creer_candidature`](campagnes/services.py#L16-L37) travaille dans une transaction :

- elle crée le compte du directeur avec un mot de passe provisoire, ou fait d'un étudiant existant
  un directeur ;
- elle crée la liste en « Brouillon » et un programme vide.

Le formulaire vérifie avant ([campagnes/forms.py](campagnes/forms.py#L33-L46)) : nom unique dans
l'élection, matricule qui n'est pas celui d'un administrateur, personne qui ne dirige pas déjà une
liste dans cette élection.

### 6.4 Les formulaires de la fiche et du programme

Un formulaire de modèle (`ModelForm`) pour la liste ou le programme, plus un *formset* pour les
lignes répétées : 20 membres et 12 axes au plus. La fonction
[`_enregistrer_dans_l_ordre`](campagnes/views.py#L37-L48) numérote les lignes dans l'ordre affiché.
L'ensemble est enregistré dans une transaction ([L124-L127](campagnes/views.py#L124-L127)).

### 6.5 Les fichiers : logos publics, programmes privés

| | Logo | Programme PDF |
|---|---|---|
| Champ | `ImageField` : Pillow vérifie que c'est une image | `FileField` |
| Taille maximale | 2 Mo | 5 Mo |
| Contrôle du contenu | | le fichier doit commencer par `%PDF-` ([`valider_pdf`](campagnes/models.py#L54-L64)) |
| Nom du fichier | aléatoire ([`chemin_logo`](campagnes/models.py#L41-L42)) | aléatoire ([`chemin_programme`](campagnes/models.py#L45-L46)) |
| En local | `media/`, servi directement | `media_prive/`, jamais servi directement ([`StockagePrive`](campagnes/models.py#L17-L28)) |
| En ligne | Supabase Storage, compartiment public `logos` | Supabase Storage, compartiment **privé** `programmes` |
| Affichage | adresse publique | uniquement par la vue [`programme_pdf`](campagnes/views.py#L204-L219), après contrôle des droits |

- Les noms aléatoires évitent qu'un fichier en écrase un autre, qu'on devine l'adresse d'un fichier,
  et qu'une information personnelle apparaisse dans un nom.
- Le contrôle de `%PDF-` refuse un fichier renommé en `.pdf` qui n'en est pas un
  (`test_un_faux_pdf_est_refuse`).
- En ligne, les fichiers ne sont pas sur le serveur : le disque de Render est effacé à chaque
  redémarrage. Ils sont envoyés sur Supabase Storage, compatible avec l'API S3
  ([settings.py](bde_vote/settings.py#L176-L203)).

### 6.6 Ce que voit chacun

| | Listes | Programmes |
|---|---|---|
| Administration | toutes, à tous les stades | tous |
| Directeur de campagne | la sienne, même en brouillon, et les listes validées | le sien, et les programmes validés |
| Étudiant | seulement les listes validées des élections où il est inscrit | seulement les programmes validés de ces listes |

### 6.7 Le dépouillement

[`calculer_resultats`](resultats/services.py#L61-L103) :

- **les comptes** : inscrits, votants (émargements), bulletins, blancs (bulletins sans liste),
  exprimés = bulletins − blancs ;
- **les voix par liste**, en une seule requête avec `GROUP BY` ([L68-L72](resultats/services.py#L68-L72)) :

  ```sql
  SELECT candidature_id, COUNT(id)
  FROM vote_bulletin
  WHERE election_id = 12 AND candidature_id IS NOT NULL
  GROUP BY candidature_id;
  ```

- **deux pourcentages** : par rapport aux suffrages exprimés (les blancs exclus) et par rapport aux
  votants (tous les bulletins) ;
- **le classement avec égalités** : deux listes à égalité partagent le même rang, et la suivante
  prend le rang d'après, par exemple 1, 1, 3 ([L88-L92](resultats/services.py#L88-L92)) ;
- **les gagnantes** : toutes les listes qui ont le maximum de voix, s'il est supérieur à zéro.
  Plusieurs gagnantes signalent une égalité ([L94-L98](resultats/services.py#L94-L98)) ;
- **le contrôle d'intégrité** [`coherent`](resultats/services.py#L51-L54) : autant de bulletins que
  de votants. Il est affiché sur le procès-verbal.

Visibilité ([resultats/views.py](resultats/views.py#L17-L25)) : l'administration voit le
dépouillement après la clôture, les étudiants après la publication. Avant la clôture, **personne**
ne voit de résultat, pas même l'administrateur. Le procès-verbal et les exports sont réservés à
l'administration (`@admin_requis`).

Exports : CSV avec le séparateur `;` et un BOM, pour qu'Excel en français ouvre correctement les
accents ([L67-L83](resultats/views.py#L67-L83)) ; fichier Excel `.xlsx` créé avec openpyxl
([L86-L125](resultats/views.py#L86-L125)).

### Tests de la partie C

[campagnes/tests.py](campagnes/tests.py), 11 tests, et [resultats/tests.py](resultats/tests.py),
7 tests. Par exemple : `test_programme_visible_seulement_apres_validation`,
`test_pdf_du_programme_protege`, `test_corrections_exigent_un_commentaire`,
`test_egalite_et_rangs`, `test_aucun_resultat_avant_la_cloture_meme_pour_l_admin`.

### À savoir expliquer

- [ ] Le circuit de validation d'une liste et d'un programme, et qui fait chaque étape
- [ ] Pourquoi le PDF est dans un stockage privé et comment la vue le sert
- [ ] Ce que voit un étudiant, un directeur et l'administration
- [ ] Le calcul des pourcentages, du classement et des égalités
- [ ] Pourquoi les résultats ne sont jamais enregistrés et à quoi sert le contrôle d'intégrité

---

## 7. La mise en ligne

```mermaid
flowchart LR
    G[GitHub<br/>branche main] -->|chaque envoi| R[Render<br/>build.sh]
    R --> W[gunicorn<br/>2 processus]
    W -->|SQL chiffré, pooler IPv4| P[(Supabase<br/>PostgreSQL)]
    W -->|API S3| S[Supabase Storage<br/>logos publics,<br/>programmes privés]
    U[Navigateur] -->|HTTPS| W
```

[build.sh](build.sh) s'exécute à chaque déploiement :

1. installer les bibliothèques (`requirements-production.txt`) ;
2. `collectstatic` : rassembler CSS, JavaScript et images. WhiteNoise les sert ensuite, compressés
   et avec un nom qui change à chaque version ;
3. `migrate` : mettre les tables à jour ;
4. `creer_admin` : créer le compte administrateur s'il n'existe pas
   ([comptes/management/commands/creer_admin.py](comptes/management/commands/creer_admin.py)) ;
5. `peupler_demo --si-absente` : charger la démonstration si elle n'existe pas ; sinon, remettre le
   mot de passe de démonstration actuel sur ses comptes.

[render.yaml](render.yaml) décrit le service et ses variables d'environnement. Celles marquées
`sync: false` sont des secrets : mot de passe de la base, clés S3, mot de passe administrateur et
mot de passe de démonstration. Ils sont saisis dans Render et ne sont jamais dans le code.

Limites des offres gratuites : Render met le site en veille après 15 minutes sans visite (premier
affichage d'environ une minute), et Supabase met le projet en pause après 7 jours d'inactivité.

---

## 8. Les tests

```powershell
.\.venv\Scripts\python.exe manage.py test
```

Résultat attendu : `Ran 75 tests … OK`.

| Application | Tests | Ce qui est vérifié |
|---|---|---|
| `comptes` | 15 | import, connexion, mots de passe provisoires, page publique, création de l'administrateur |
| `elections` | 24 | calendrier, cycle de vie, liste figée, accès aux pages selon le rôle, démonstration |
| `campagnes` | 11 | enregistrement des listes, validation, droits des directeurs, visibilité, PDF |
| `vote` | 18 | secret du vote, brassage de l'urne, vote unique, plage horaire, choix invalides |
| `resultats` | 7 | comptage, égalités, visibilité des résultats et des exports |

- Django crée une base de test vide, puis l'efface à la fin. Chaque test s'exécute dans une
  transaction annulée ensuite : les tests ne dépendent pas les uns des autres.
- [bde_vote/fabriques.py](bde_vote/fabriques.py) fournit des raccourcis : `creer_utilisateur`,
  `creer_election`, `creer_liste`, `inscrire`.
- Pendant les tests seulement, un hachage rapide remplace PBKDF2
  ([settings.py](bde_vote/settings.py#L257-L259)) : les 75 tests tournent en quelques secondes.
- Un test se lit en trois temps : préparer, agir, vérifier. Par exemple
  [`test_un_etudiant_ne_vote_qu_une_seule_fois`](vote/tests.py#L99-L103) : un étudiant vote pour la
  liste A, puis tente de voter pour la liste B ; on vérifie qu'il n'y a qu'un bulletin, pour la
  liste A.

Pour lancer les tests d'une seule application : `manage.py test vote`.

---

## 9. Questions probables du jury

Chaque réponse tient en quelques phrases. Entraînez-vous à la dire avec vos mots, puis montrez le
code.

### Architecture

**Pourquoi Django ?**
C'est le cadre demandé par le dossier, et il fournit l'essentiel : l'ORM, l'authentification, les
formulaires, la protection CSRF, les migrations et les tests. On écrit surtout les règles propres à
l'élection.

**Expliquez l'architecture du projet.**
Cinq applications, une par domaine. Dans chacune : les modèles pour les données, les services pour
les règles, les vues pour les pages. Les vues restent courtes : elles vérifient les droits, appellent
un service et affichent une page (section 1).

**Pourquoi une couche « services » ?**
Pour écrire chaque règle à un seul endroit, la tester sans navigateur et la réutiliser. Par exemple,
`verifier_droit_de_vote` sert à l'affichage du bulletin et à l'enregistrement du vote.

**Comment une adresse arrive-t-elle à une vue ?**
`bde_vote/urls.py` envoie le début de l'adresse vers le `urls.py` de l'application, qui désigne la
vue. Les middlewares s'exécutent avant (section 2).

### Base de données

**Pourquoi PostgreSQL et pas SQLite en production ?**
PostgreSQL gère de nombreuses écritures simultanées, verrouille une seule ligne au lieu de toute la
base, offre de vrais types (UUID, dates avec fuseau) et est sauvegardé par l'hébergeur. SQLite reste
pratique en développement : rien à installer (section 3.5).

**Combien de tables ? Montrez le schéma.**
Huit tables pour le projet : les six modèles du dossier et deux tables de détail. Plus les tables
internes de Django, comme les sessions (section 3.2).

**Qu'est-ce qu'une migration ?**
Un fichier Python, généré par `makemigrations`, qui décrit les changements de tables.
`migrate` l'applique à la base et le note dans `django_migrations`. Tout le monde obtient ainsi les
mêmes tables.

**Comment empêchez-vous les doublons ?**
Par des contraintes d'unicité dans la base : matricule, inscription par élection, nom de liste et
directeur par élection. Les formulaires vérifient aussi, pour afficher un message clair (section 3.3).

**Que se passe-t-il si on supprime une liste qui a reçu des voix ?**
C'est refusé : la relation entre le bulletin et la liste est en `PROTECT`. Une élection qui contient
des bulletins ne peut pas non plus être supprimée (section 3.4).

**Qu'est-ce qu'une transaction ? Où l'utilisez-vous ?**
Un groupe d'écritures entièrement gardé ou entièrement annulé. Chaque requête est une transaction
(`ATOMIC_REQUESTS`), et le vote regroupe l'émargement et le bulletin (section 3.7).

**Un étudiant clique deux fois sur « Confirmer ». Que se passe-t-il ?**
Les deux requêtes passent la première vérification, mais la mise à jour conditionnelle n'en laisse
réussir qu'une. La seconde modifie 0 ligne, est annulée et affiche « Vous avez déjà voté »
(section 3.7).

**Un étudiant vote au moment où l'administrateur clôture. Que se passe-t-il ?**
Si son vote a déjà émargé, la clôture l'attend et le compte. S'il arrive pendant la clôture, il
attend, puis il est refusé : « Le vote vient d'être clôturé ». Aucun bulletin n'entre dans l'urne
après le brassage (section 3.7).

**Pourquoi un UUID pour le bulletin ?**
Un numéro qui s'incrémente révélerait l'ordre des votes, qu'on pourrait rapprocher de l'ordre des
émargements. Un UUID aléatoire ne révèle rien, et la clôture recrée de toute façon les bulletins
dans un ordre aléatoire (section 5.4).

**Où est la base en ligne et comment Django s'y connecte-t-il ?**
Chez Supabase, à Francfort. Django passe par le pooler en IPv4, avec une connexion chiffrée. Les
paramètres sont des variables d'environnement, le mot de passe est un secret saisi dans Render.

### Sécurité et secret du vote

**Comment garantissez-vous le secret du vote ?**
Le bulletin n'a aucun lien vers l'électeur ni aucune date, son identifiant est aléatoire, et le choix
ne passe jamais par l'adresse, la session ou les messages. L'émargement dit seulement si l'étudiant a
voté (section 5.4).

**L'administrateur peut-il savoir pour qui j'ai voté ?**
Pas dans l'application : aucune page ni aucune table ne relie un bulletin à un électeur. Avec un
accès direct à PostgreSQL, pendant le vote, le numéro de transaction caché (`xmin`) est le même pour
l'émargement et le bulletin d'un vote. C'est pourquoi la clôture brasse l'urne : toutes les lignes
prennent le même numéro, et les bulletins sont recréés dans un ordre aléatoire (section 5.4).
Pendant le vote, cet accès doit être réservé à une personne de confiance.

**Et si un étudiant modifie le formulaire HTML pour voter pour une liste non validée, ou d'une autre
élection ?**
Le serveur ne fait pas confiance au formulaire : `resoudre_choix` n'accepte que les listes validées
de cette élection, et `enregistrer_vote` vérifie à nouveau. Tests : `test_liste_non_validee_absente_du_bulletin`
et `test_liste_d_une_autre_election_refusee`.

**Un étudiant peut-il voir les résultats avant leur publication ?**
Non : il ne les voit qu'après la publication, et personne ne les voit avant la clôture. Tests :
`test_etudiant_attend_la_publication`, `test_aucun_resultat_avant_la_cloture_meme_pour_l_admin`.

**Comment vous protégez-vous des injections SQL et du XSS ?**
L'ORM envoie les valeurs séparément de la requête SQL (requêtes paramétrées) : une valeur ne peut pas
devenir du SQL. Les gabarits échappent automatiquement le HTML : un nom de liste contenant `<script>`
s'affiche comme du texte.

**Qu'est-ce que le CSRF ?**
Une attaque où un autre site fait envoyer un formulaire à notre site par le navigateur de la victime.
Chaque formulaire contient un jeton que l'autre site ne connaît pas, et Django refuse les formulaires
sans jeton valide.

### Partie A

**Pourquoi le matricule comme identifiant ?**
Chaque étudiant en a un, il est unique et l'école le fournit dans ses fichiers. Pas besoin d'inventer
des noms d'utilisateur.

**Que se passe-t-il si on importe deux fois le même fichier ?**
Les comptes existants sont mis à jour sans changer leur mot de passe, et personne n'est inscrit deux
fois : la contrainte d'unicité et `ignore_conflicts` l'empêchent (test `test_reimport_n_inscrit_pas_deux_fois`).

**Comment obligez-vous à changer le mot de passe provisoire ?**
Un middleware renvoie chaque page vers le formulaire de changement tant que l'indicateur
`mot_de_passe_provisoire` est vrai (section 4.2).

### Partie B

**Pourquoi ne peut-on plus modifier la liste électorale après l'ouverture ?**
Pour que les règles ne changent pas pendant le scrutin : le nombre d'inscrits sert au calcul de la
participation et au procès-verbal.

**Un étudiant affiche le bulletin à 17 h 59 et confirme à 18 h 01, après la fermeture ?**
Refusé : la plage horaire est revérifiée à la confirmation, dans la transaction.

**L'administration clôture pendant qu'un étudiant vote ?**
Le vote est relu dans la transaction. S'il a commencé juste avant la clôture, il est enregistré en
entier, sinon il est refusé. Il n'y a jamais d'émargement sans bulletin.

### Partie C

**Comment protégez-vous le PDF du programme ?**
Il est dans un stockage privé, jamais servi directement. La vue `programme_pdf` vérifie les droits :
un étudiant ne voit que les programmes validés des élections où il est inscrit (section 6.5).

**Comment calculez-vous les pourcentages ? Et les blancs ?**
Les blancs sont comptés comme votants mais pas comme suffrages exprimés. Chaque liste a deux
pourcentages : par rapport aux exprimés et par rapport aux votants.

**Et en cas d'égalité ?**
Les listes à égalité partagent le même rang. S'il y a plusieurs gagnantes, la page et le
procès-verbal signalent l'égalité (test `test_egalite_et_rangs`).

**Comment être sûr que les résultats sont justes ?**
Ils ne sont jamais enregistrés : ils sont recalculés à partir des bulletins. Le procès-verbal vérifie
qu'il y a autant de bulletins que de votants, et des tests contrôlent les calculs.

### Mise en ligne

**Où sont les secrets ?**
Dans les variables d'environnement de Render. Le code les lit avec `os.environ` ; ils ne sont jamais
dans Git.

**Pourquoi les fichiers ne sont-ils pas sur le serveur ?**
Le disque de Render est effacé à chaque redémarrage. Les fichiers vont sur Supabase Storage : un
compartiment public pour les logos, un privé pour les programmes.

### Limites et améliorations

**Quelles sont les limites de votre application ?**

- Pendant le vote, le secret repose sur la confiance envers la personne qui a un accès direct à
  la base ; la clôture efface ensuite la correspondance (section 5.4).
- Sans serveur d'e-mail configuré, « mot de passe oublié » n'envoie rien : l'administration
  réinitialise le mot de passe.
- L'hébergement gratuit met le site en veille ; un scrutin officiel demande une offre payante ou un
  serveur de l'école.
- Pas de double authentification pour l'administration, pas de journal des actions de
  l'administration.
- Un seul tour, un vote par liste.

**Quelles améliorations proposeriez-vous ?**
Un vote chiffré pour un scrutin officiel, qui supprimerait le besoin de confiance pendant le vote ;
l'envoi des identifiants par e-mail ; la double authentification pour l'administration ; un journal
des actions ; un hébergement payant.

---

## 10. Exercices

Faites-les sur votre copie du projet, dans une branche à vous, puis annulez vos changements avec
`git checkout -- .` si vous ne voulez pas les garder.

**1. La ligne qui empêche le double vote.** Dans [vote/services.py](vote/services.py#L72-L74),
retirez `a_vote=False` du filtre, puis lancez `manage.py test vote`.

<details>
<summary>Ce qui se passe</summary>

Les 18 tests passent encore ! `verifier_droit_de_vote` arrête déjà un second vote fait *après* le
premier. La condition `a_vote=False` protège contre deux requêtes *simultanées*, et aucun test ne
simule ce cas. Remettez la ligne, puis faites l'exercice 2.
</details>

**2. Écrire le test qui manque.** Écrivez un test qui échoue quand on retire `a_vote=False`, et qui
passe quand la condition est là. Indice : simulez la seconde requête en désactivant la vérification
avec `unittest.mock.patch`,
comme le fait déjà `test_un_vote_retenu_par_la_cloture_est_refuse`.

<details>
<summary>Une solution</summary>

À ajouter dans la classe `RegleDeVoteTests` de [vote/tests.py](vote/tests.py), qui importe déjà
`mock` :

```python
def test_deux_requetes_simultanees_un_seul_bulletin(self):
    enregistrer_vote(self.etudiant, self.election, self.liste_a)
    # La seconde requête a passé la vérification avant que la première n'émarge :
    # on simule ce moment en désactivant la vérification.
    with mock.patch("vote.services.verifier_droit_de_vote"):
        with self.assertRaises(VoteImpossible):
            enregistrer_vote(self.etudiant, self.election, self.liste_b)
    self.assertEqual(Bulletin.objects.count(), 1)
```

Sans la condition, l'`UPDATE` modifie une ligne et un second bulletin est déposé : le test échoue.
Avec la condition, il passe. Si l'équipe garde ce test, pensez à mettre à jour le nombre de tests
(75) dans le README, le guide de l'équipe, le rapport et les diapositives.
</details>

**3. Voir le SQL.** Dans `manage.py shell`, affichez le SQL du comptage des voix (section 3.8),
puis celui de `elections_visibles(utilisateur)`, importé de `elections.views`. Repérez la jointure
et le `DISTINCT`.

**4. Une migration.** Ajoutez un champ `telephone = models.CharField(max_length=20, blank=True)` au
modèle `Utilisateur`, lancez `makemigrations`, lisez le fichier créé dans `comptes/migrations/`,
puis affichez son SQL avec `sqlmigrate comptes 0002`. Supprimez ensuite le fichier et le champ.

**5. Un décorateur et un test.** Retirez `@admin_requis` de la vue `participation`
([elections/views.py](elections/views.py#L269)), puis lancez tous les tests.

<details>
<summary>Ce qui se passe</summary>

Aucun test n'échoue, alors que n'importe qui pourrait voir la page Participation ! Le test
[`test_etudiant_n_accede_pas_a_l_administration`](elections/tests.py#L81-L87) ne vérifie que trois
pages. Ajoutez `reverse("elections:participation", args=[self.election.pk])` à sa liste d'adresses
([L84-L85](elections/tests.py#L84-L85)) : le test échoue sans le décorateur et passe avec. Remettez
le décorateur.
</details>

**6. L'interface technique.** En local, connectez-vous à <http://127.0.0.1:8000/django-admin/> avec
le compte `ADMIN`. Quelles tables voyez-vous ? Pourquoi les bulletins n'y sont-ils pas ?

**7. Une transition interdite.** Écrivez un test qui vérifie qu'une élection en préparation ne peut
pas être clôturée : `cloturer_vote` doit lever `TransitionImpossible`.

---

## 11. Glossaire

| Terme | Définition |
|---|---|
| ORM | Couche qui transforme des classes Python en tables et des appels Python en requêtes SQL |
| QuerySet | Requête Django pas encore exécutée, par exemple `Election.objects.filter(statut="ouvert")` |
| Migration | Fichier qui décrit un changement de tables, appliqué par `migrate` |
| Clé étrangère | Colonne qui pointe vers une ligne d'une autre table (`election_id`) |
| Contrainte d'unicité | Règle de la base qui interdit deux lignes avec les mêmes valeurs |
| Index | Structure qui accélère la recherche dans une table |
| Transaction | Groupe d'écritures entièrement gardé ou entièrement annulé |
| Verrou de ligne | `SELECT … FOR UPDATE` : les autres transactions attendent avant de modifier cette ligne |
| Interblocage | Deux transactions qui s'attendent l'une l'autre ; PostgreSQL en annule une |
| `xmin` | Colonne cachée de PostgreSQL : le numéro de la transaction qui a écrit la ligne |
| VACUUM | Nettoyage de PostgreSQL qui efface les anciennes versions des lignes |
| Middleware | Code exécuté pour chaque requête, avant et après la vue |
| Décorateur | Fonction qui enveloppe une vue pour ajouter un contrôle (`@login_required`) |
| Gabarit | Fichier HTML avec des variables et des balises Django (`{{ … }}`, `{% … %}`) |
| Session | Données gardées côté serveur entre deux requêtes d'un même utilisateur |
| CSRF | Attaque par formulaire envoyé depuis un autre site ; bloquée par un jeton |
| Empreinte (hachage) | Transformation à sens unique d'un mot de passe, impossible à inverser |
| UUID | Identifiant de 128 bits tiré au hasard |
| Formset | Ensemble de formulaires identiques sur une page (les membres d'une liste) |
| gunicorn | Serveur qui exécute l'application Django en production |
| S3 | Protocole de stockage de fichiers dans le nuage, proposé par Supabase Storage |
