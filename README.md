# ProNote+

Client web alternatif à Pronote, en Python (Flask). Chaque élève crée son compte, connecte son Pronote, et retrouve ses notes, devoirs, emploi du temps et vie scolaire dans une interface claire, installable sur téléphone (PWA), avec des outils de révision assistés par IA.

> ⚠️ Projet non officiel, sans lien avec Index Éducation. La récupération des données passe par la bibliothèque open source [pronotepy](https://github.com/bain3/pronotepy) : une mise à jour de Pronote peut temporairement casser la connexion.

## Fonctionnalités

| Section | Contenu |
|---|---|
| **Accueil** | Moyenne générale illuminée selon l'objectif (vert = atteint, bleu = proche, orange, rouge), accès rapides Vie scolaire / Révision / Planning, cartes des dernières notes (note, coef, moyenne de classe), travail à faire, programme du jour mis à jour en direct (cours en cours, « dans 10 min »), prochaines vacances, notes perso « À retenir », bilan de la semaine (notes, évolution, comparaison classe, assiduité). Bouton ⚙ pour choisir, réordonner les widgets, la couleur, le mode compact… |
| **Notes** | Graphique d'évolution par trimestre / semestre / année (moyenne générale, par matière, ou nuage de toutes les notes), carrousel de toutes les notes, ligne par matière avec position de ta moyenne entre min / max / classe / objectif et dernier contrôle + coef. Au clic : détail complet (moyennes, min, max, toutes les notes, note nécessaire pour atteindre l'objectif, prochains cours). |
| **Devoirs** | Tri par jour ou par matière, filtres Tout / À faire / Contrôles, case « fait » synchronisée avec Pronote, récap des séances (cahier de textes), compte à rebours des contrôles. |
| **Planning** | Emploi du temps semaine (grille sur ordinateur, onglets par jour sur mobile), statuts annulé / déplacé / changement de salle / remplacement / contrôle, ligne « maintenant ». Au clic : contenu de la séance, devoirs associés et prochaines séances avec ce qui est noté. |
| **Vie scolaire** | Absences, retards (justifiés ou non), punitions & sanctions, informations de l'établissement, menu de la cantine. |
| **Révision** | Matières à remonter (écart à l'objectif), contrôles à venir, flashcards (système de Leitner), quiz QCM, planning de révision : générés par l'IA à partir de ton cahier de textes, ou créés à la main. |

Connexion Pronote : **QR code** (recommandé, marche avec tous les ENT), **ENT** (43 ENT supportés par pronotepy), **identifiants directs**, ou **mode démo** (données fictives).

## Lancer en local

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
.venv/bin/python run.py
```

Ouvre http://127.0.0.1:5000, crée un compte et choisis « Mode démo » pour tester sans Pronote.

## Déploiement sur VPS (Debian / Ubuntu)

```bash
git clone <ce dépôt> && cd Pro-Note
sudo ./deploy/install.sh
```

Le script installe l'app dans `/opt/pronote-plus`, génère `SECRET_KEY` et `ENCRYPTION_KEY`, crée le service systemd (Gunicorn) et la config Nginx. Ensuite :

1. Édite `/opt/pronote-plus/.env` : `GEMINI_API_KEY`, `INVITE_CODE` (conseillé pour limiter l'inscription à tes 16 élèves), `SESSION_COOKIE_SECURE=1`.
2. Mets ton domaine dans `/etc/nginx/sites-available/pronote-plus`, puis `nginx -t && systemctl reload nginx && certbot --nginx -d ton-domaine`.
3. `systemctl restart pronote-plus`.

**Sauvegarde** : tout est dans `/opt/pronote-plus/instance/pronote.db` (SQLite) et `.env`. Ne perds pas `ENCRYPTION_KEY`, sinon les identifiants Pronote enregistrés deviennent illisibles (les élèves devront se reconnecter).

## IA : modèle local + Gemini

`AI_PROVIDER` dans `.env` :
- `local` : uniquement le modèle sur le VPS ;
- `gemini` : uniquement Gemini (clé unique `GEMINI_API_KEY`) ;
- `auto` (défaut) : modèle local, et Gemini en secours s'il ne répond pas.

`AI_DAILY_LIMIT` limite le nombre de générations par élève et par jour.

### Brancher ton modèle (fichier GGUF) avec Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh
sudo mkdir -p /opt/models && sudo cp ton-modele.gguf /opt/models/model.gguf
ollama create qwen-local -f deploy/Modelfile
ollama run qwen-local "Bonjour"     # test
```

Puis dans `.env` : `LOCAL_LLM_URL=http://127.0.0.1:11434/v1` et `LOCAL_LLM_MODEL=qwen-local`.
Tout serveur compatible OpenAI marche aussi (ex. `llama-server -m model.gguf --port 8080` → `LOCAL_LLM_URL=http://127.0.0.1:8080/v1`).

**Avec 16 Go de RAM** : garde une version quantifiée Q4_K_M dont le fichier fait moins de ~9 Go (modèles jusqu'à ~14 milliards de paramètres), pour laisser de la place au système et à l'app. Sans GPU, compte 20 s à 1 min par génération. Les demandes passent une par une (file d'attente intégrée). Les balises `<think>` des modèles Qwen3 sont ignorées automatiquement.

## Sécurité & données personnelles

- Mots de passe des comptes hachés, identifiants Pronote chiffrés (Fernet) avec `ENCRYPTION_KEY`.
- Protection CSRF sur tous les formulaires et appels API.
- Chaque élève peut supprimer son compte et toutes ses données (Paramètres).
- Tu héberges des données d'élèves (souvent mineurs) : informe-les de ce qui est stocké, garde le serveur à jour et limite l'inscription avec `INVITE_CODE`.

## Structure

```
app/
  services/pronote_service.py  connexion pronotepy + normalisation des données
  services/data.py             cache en base + rafraîchissement en arrière-plan
  services/analytics.py        moyennes, évolution, bilan, contrôles, vacances
  services/ai.py               flashcards / quiz / planning (Ollama ou Gemini)
  services/demo.py             données de démonstration
  routes/                      pages (main, revision) + API JSON + authentification
  templates/ static/           interface (Jinja, CSS, JS, Chart.js, jsQR, PWA)
deploy/                        systemd, nginx, Modelfile Ollama, script d'installation
```
