# Démarrer : de zéro à une IA qui répond, en 10 minutes

Ce guide te mène de rien à un modèle qui répond à tes questions, dans l'ordre. Suis les numéros.

**À la fin, tu auras :** un modèle d'IA privé (un LLM open source) qui tourne sur un GPU loué, accessible depuis ton ordinateur à
`http://127.0.0.1:8321`, et qui **s'éteint tout seul** quand tu arrêtes de t'en servir. Coût : environ **0,20 à 0,80 $ par heure d'usage**,
rien quand c'est éteint.

**Ce qu'est cet outil, et ce qu'il n'est pas.** gpuhop loue le GPU, installe le modèle et ouvre la connexion. Il **n'inclut pas** de
page web de discussion : tu branches l'adresse ci-dessus dans l'outil de ton choix (appli de chat, assistant de code, script). L'étape 5 montre comment.

---

## 0. Ce qu'il te faut (5 minutes, une seule fois)

| Il te faut | Où le trouver |
|---|---|
| Un ordinateur ou serveur **Linux ou macOS** (Windows : WSL) | – |
| **Python 3.9+** et la commande **`ssh`** | déjà présents sur la plupart des systèmes (`python3 --version`, `ssh -V`) |
| Un **compte Vast.ai avec du crédit** (≥ 5 $ suffit largement) | https://cloud.vast.ai/ → créer un compte → *Billing* → ajouter du crédit |
| Une **clé API Vast.ai** | https://cloud.vast.ai/account/ → *API Keys* → en créer une → la copier |

## 1. Installer

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast
```
Pas de `pipx` ? Utilise l'installeur (il crée son propre environnement virtuel) :
```bash
curl -fsSL https://raw.githubusercontent.com/Cowboy9110/self-hosted-ia-vast/main/install.sh | sh
```
Vérifie : `gpuhop --version` affiche un numéro de version.

## 2. Configurer (une seule fois)

```bash
gpuhop init
```
Deux questions : ta **clé API** (colle-la, rien ne s'affiche) et le **prix horaire maximum** que tu acceptes (ex. `0.8`). Il crée ensuite
une clé SSH dédiée et teste la connexion à Vast.ai. `gpuhop doctor` revérifie tout et dit quoi corriger. Tu veux un autre modèle, une autre machine, un autre prix ou délai d'inactivité ? Voir [CUSTOMIZE.fr.md](CUSTOMIZE.fr.md).

## 3. Démarrer l'IA

```bash
gpuhop up
```
Choisis un profil (tape son numéro) : **`code`** est un bon premier choix (modèle de code 30B, ~6 minutes). gpuhop trouve la meilleure
machine sous ton plafond → affiche son prix et l'attente → **te demande confirmation** → la loue, vérifie qu'elle correspond à l'annonce,
télécharge le modèle, le démarre, ouvre la connexion. La dernière ligne annonce que c'est prêt :

```
✔ Prêt en 6 min. API compatible OpenAI : http://127.0.0.1:8321/v1
```
La facturation commence à la création de la machine, pas quand elle est prête. **Ne ferme pas le terminal pendant la préparation** ;
Ctrl-C détruit la machine et arrête la facturation.

## 4. Vérifier que ça marche

```bash
curl http://127.0.0.1:8321/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"gpuhop","messages":[{"role":"user","content":"Dis bonjour en une phrase."}]}'
```
Tu obtiens une réponse JSON avec la réponse du modèle.

## 5. L'utiliser depuis tes outils

L'adresse est la même pour tout. Choisis ce que tu utilises :

| Outil | Réglage |
|---|---|
| **Tout outil compatible OpenAI** (Aider, Continue, OpenCode, scripts…) | URL de base `http://127.0.0.1:8321/v1`, clé API : n'importe quoi (ex. `none`), modèle `gpuhop` |
| **Un outil qui parle l'API Anthropic** (certains assistants de code) | `ANTHROPIC_BASE_URL=http://127.0.0.1:8321`, `ANTHROPIC_AUTH_TOKEN=none` |
| **Une page web de discussion** comme [Open WebUI](https://github.com/open-webui/open-webui) ou [LobeChat](https://github.com/lobehub/lobe-chat), lancée avec Docker sur ton ordinateur | ajoute une connexion « OpenAI » avec l'URL de base ci-dessus (depuis un conteneur : `http://host.docker.internal:8321/v1`) |

## 6. Arrêter (important)

```bash
gpuhop down
```
Ça se fait aussi tout seul après **15 minutes sans requête** (et jamais pendant que le modèle écrit encore une réponse).
`gpuhop status` montre ce qui tourne et ce que ça a coûté. Après une longue session, jette un œil à https://cloud.vast.ai/instances/.

---

## Sur un serveur / VPS

Fais les étapes 0 à 3 en SSH, puis lance une fois :
```bash
gpuhop install-timer && loginctl enable-linger "$USER"
```
C'est un filet de sécurité qui survit aux déconnexions et aux redémarrages. Pour joindre le modèle depuis ton portable, redirige le port :
`ssh -L 8321:127.0.0.1:8321 toi@ton-serveur`. **N'expose jamais le port 8321 sur Internet** (le serveur du modèle n'a pas d'authentification).

## Quand quelque chose ne va pas

| Ce que tu vois | Que faire |
|---|---|
| `gpuhop: command not found` | `pipx ensurepath` (ou ajoute `~/.local/bin` à ton PATH), ouvre un nouveau terminal |
| `Vast.ai a refusé la clé` | recopie la clé depuis https://cloud.vast.ai/account/ , relance `gpuhop init` |
| *Aucune machine sous ton plafond* | le marché change à la minute : réessaie dans quelques minutes, ou relève le plafond avec `gpuhop up --max-price 1.0` (jamais au-dessus du plafond de `config.toml`) |
| *Machine non conforme à l'annonce* | normal : gpuhop l'a détruite et en essaie une autre (2 max par tentative). Rien ne reste en route |
| Un doute sur une facturation en cours | `gpuhop status`, ou https://cloud.vast.ai/instances/ |
| Autre chose | `gpuhop doctor`, puis ouvre un ticket avec la sortie de `gpuhop report` (elle ne contient aucun secret) |

Pour aller plus loin : [Comment ça marche](HOW-IT-WORKS.md) · [Personnaliser](CUSTOMIZE.fr.md) · [Référence des profils](PROFILES.md) · [Modèle de sécurité](SECURITY-MODEL.md)
