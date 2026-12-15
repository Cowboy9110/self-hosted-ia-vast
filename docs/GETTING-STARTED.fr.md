# Démarrer

**Objectif :** un modèle d'IA privé sur un GPU loué, accessible à `http://127.0.0.1:8321` sur ton ordinateur, qui s'éteint tout seul
quand tu arrêtes de t'en servir. Coût : environ 0,20 à 0,80 $ par heure d'usage, rien quand c'est éteint.

## D'abord, choisis où tourne `ia`

| | **A. Sur ton PC** | **B. Sur un VPS / serveur** |
|---|---|---|
| Convient pour | essayer, usage occasionnel | serveur toujours allumé, plusieurs appareils, filet de sécurité automatique après redémarrage |
| `ia` est installé sur | ton PC | le VPS |
| Le modèle est joignable à | `127.0.0.1:8321` sur ton PC | `127.0.0.1:8321` sur le VPS, puis redirigé vers ton PC |
| L'arrêt auto marche si le PC se met en veille ? | **non** (lance `ia down` avant de fermer le capot) | **oui** (le VPS reste allumé) |

Pas sûr ? Commence par **A**. Les deux demandent le même compte, juste après.

## 0. Ton compte Vast.ai (une fois, dans un navigateur)
1. Crée un compte sur https://cloud.vast.ai/ et ajoute du crédit (*Billing* ; 5 $ suffisent largement pour commencer).
2. Ouvre https://cloud.vast.ai/account/ → *API Keys* → crée une clé → garde-la sous la main.

---

## A. Étapes sur ton PC (Linux, macOS, ou Windows avec WSL)

Il te faut Python 3.9+ et `ssh` (`python3 --version`, `ssh -V`).

1. **Installer** : `pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast`
   (pas de pipx ? `curl -fsSL https://raw.githubusercontent.com/Cowboy9110/self-hosted-ia-vast/main/install.sh | sh`). Vérifie : `ia --version`.
2. **Configurer** : `ia init` : colle la clé API (rien ne s'affiche) et le prix horaire maximum (ex. `0.8`).
3. **Démarrer** : `ia up`, choisis un profil par son numéro (`code` est un bon premier choix), confirme. Attends environ 6 minutes.
   Garde le terminal ouvert (Ctrl-C, ou le fermer, détruit la machine et arrête la facturation). Quand tu vois `Prêt … http://127.0.0.1:8321/v1`, ça marche.
4. **L'utiliser** depuis tes outils : voir *Brancher tes outils* plus bas.
5. **Arrêter** : `ia down` (automatique après 15 min sans usage).
6. **Recommandé, une fois** : `ia install-timer` : l'arrêt automatique marche alors aussi après un redémarrage de ton PC.

## B. Étapes sur le VPS, puis sur ton PC

### Sur le VPS (en SSH)
Il faut Python 3.9+ et `ssh`. Debian/Ubuntu : `sudo apt install pipx python3-venv openssh-client`.
1. **Installer** : `pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast` puis `pipx ensurepath` (rouvre la session).
2. **Configurer** : `ia init` (clé API + prix horaire maximum).
3. **Filet de sécurité, une fois** : `ia install-timer && loginctl enable-linger "$USER"`. Une machine oubliée est arrêtée même après un redémarrage ou une déconnexion.
4. **Démarrer** : `ia up`, choisis un profil, confirme, attends ~6 minutes. Le modèle est alors à `127.0.0.1:8321` **sur le VPS**.

### Sur ton PC
5. **Rediriger le port** pour que le `127.0.0.1:8321` du VPS apparaisse sur ton PC :
   `ssh -N -L 8321:127.0.0.1:8321 toi@ton-vps` (laisse-le tourner, ou ajoute `-f` pour l'exécuter en arrière-plan).
6. **L'utiliser** depuis tes outils à `http://127.0.0.1:8321/v1` : voir plus bas.
7. **Arrêter** : sur le VPS, `ia down` (aussi automatique après 15 min d'inactivité). **N'expose jamais le port 8321 sur Internet** : le serveur du modèle n'a pas d'authentification.

---

## Brancher tes outils (sur la machine où tu travailles)

| Outil | Réglage |
|---|---|
| **Outils compatibles OpenAI** (Aider, Continue, OpenCode, scripts…) | URL de base `http://127.0.0.1:8321/v1`, clé API n'importe quoi (`none`), modèle `ia` |
| **Outils qui parlent l'API Anthropic** | `ANTHROPIC_BASE_URL=http://127.0.0.1:8321`, `ANTHROPIC_AUTH_TOKEN=none` |
| **Une page web de discussion** | voir la section suivante |

Test rapide : `curl http://127.0.0.1:8321/v1/chat/completions -H 'Content-Type: application/json' -d '{"model":"ia","messages":[{"role":"user","content":"Dis bonjour."}]}'`

## Une page web de discussion (Open WebUI) devant

`ia` fournit le serveur de modèle, pas de page web. [Open WebUI](https://github.com/open-webui/open-webui) est une page de chat toute faite que tu lances
à côté. *(Les commandes suivent la documentation d'Open WebUI ; ce projet ne les a pas testées.)*

```bash
docker run -d --name open-webui --network=host -e PORT=3000 -e HOST=127.0.0.1 \
  -e OPENAI_API_BASE_URL=http://127.0.0.1:8321/v1 -e OPENAI_API_KEY=none \
  -e ANONYMIZED_TELEMETRY=false -e SCARF_NO_ANALYTICS=true -e DO_NOT_TRACK=true \
  -v open-webui:/app/backend/data ghcr.io/open-webui/open-webui:main
```
Ouvre ensuite `http://localhost:3000`, crée le compte administrateur local, choisis le modèle `ia`.
- **Montage A :** lance-la sur ton PC.
- **Montage B :** lance-la sur le VPS et redirige le port 3000 comme à l'étape 5 (`-L 3000:127.0.0.1:3000`), ou lance-la sur ton PC.

Démarrer et arrêter le GPU se fait toujours avec `ia up` / `ia down`.

## Quand quelque chose ne va pas

| Ce que tu vois | Que faire |
|---|---|
| `ia` lance un autre programme | l'outil d'Internet Archive porte le même nom : `pipx uninstall internetarchive`, ou installe `ia` sur un autre compte |
| `ia: command not found` | `pipx ensurepath`, ouvre un nouveau terminal |
| `Vast.ai a refusé la clé` | recopie la clé depuis https://cloud.vast.ai/account/ , relance `ia init` |
| *Aucune machine sous ton plafond* | réessaie dans quelques minutes, ou `ia up --max-price 1.0` (jamais au-dessus du plafond des réglages) |
| *Machine non conforme à l'annonce* | normal : elle a été détruite et une autre est essayée (2 max). Rien ne reste en route |
| *la destruction … n'est PAS confirmée* | Vast n'a pas confirmé : ouvre https://cloud.vast.ai/instances/ et détruis-la là-bas. `ia` réessaie toutes les 2 minutes |
| Un doute sur la facturation | `ia status`, ou https://cloud.vast.ai/instances/ |
| Autre chose | `ia doctor`, puis ouvre un ticket avec la sortie de `ia report` (aucun secret dedans) |

Ensuite : [Personnaliser le modèle, la machine, le prix](CUSTOMIZE.fr.md) · [Référence des profils](PROFILES.md) · [Modèle de sécurité](SECURITY-MODEL.md)
