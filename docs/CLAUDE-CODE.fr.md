# Claude Code sur ton PC, servi par ton modèle

`gpuhop claude` lance [Claude Code](https://docs.claude.com/claude-code) (à installer avant) branché sur le modèle que gpuhop a loué pour toi.
Aucun compte Anthropic, aucune clé API.

```bash
gpuhop up uncensored-code      # 1. louer et démarrer un modèle (profils : voir le README)
gpuhop claude                  # 2. assistant de code dans le dossier courant
gpuhop down                    # 3. couper la facturation quand tu as fini
```

## Ce qu'il fait (et ne fait pas)

* Ouvre (ou réutilise) le tunnel SSH vers `127.0.0.1:<local_port>` et y branche Claude Code.
* Utilise **son propre dossier de configuration** (`<config gpuhop>/claude`) : ta connexion et tes réglages habituels de Claude Code ne sont jamais lus ni modifiés.
* **Retire toutes les variables `ANTHROPIC_*`, `CLAUDE_*`, `AWS_BEARER*`, `CLOUD_ML*`** de l'environnement, puis pose les siennes : une vraie clé ne peut jamais atteindre la machine louée.
* Coupe la télémétrie, les rapports d'erreur, la mise à jour automatique et le trafic non essentiel. La taille de contexte suit le profil (`[server] context`).
* Refuse l'outil `WebSearch` intégré de Claude Code (il n'existe qu'avec le service d'Anthropic) et le remplace par `web_search` (ci-dessous).
* Les demandes d'autorisation restent **actives**. `--auto-approve` les retire : le modèle peut alors lancer des commandes sur ton PC sans demander, à n'utiliser que dans un dossier jetable ou une VM.

Modèle sur ton **VPS** (`gpuhop up` y a tourné) et Claude Code sur ton PC ? Redirige le port, puis donne l'adresse :

```bash
ssh -N -L 8321:127.0.0.1:8321 toi@ton-vps      # laisse-le ouvert
gpuhop claude --url http://127.0.0.1:8321 --model gpuhop
```
`--url` n'accepte que `http://127.0.0.1:PORT` ou `http://localhost:PORT` : tes requêtes ne partent jamais en clair vers une autre adresse.

## Recherche web

La recherche passe par **ton propre** [SearXNG](https://docs.searxng.org/) : aucun compte ni clé de recherche, rien n'est envoyé à un tiers que tu n'as pas choisi.

1. Lance SearXNG sur ton PC (par exemple avec Docker : `docker run -d --name searxng -p 127.0.0.1:8890:8080 searxng/searxng`) et active le format JSON dans son `settings.yml` : `search: { formats: [html, json] }`.
2. `gpuhop config search_url http://127.0.0.1:8890`
3. `gpuhop claude` : le modèle dispose d'un outil `web_search` (requête, langue, nombre). Les résultats sont étiquetés *non fiables* pour le modèle.

Sans `search_url`, il n'y a simplement pas d'outil de recherche. Le serveur (`gpuhop mcp-search`) est un programme MCP d'une centaine de lignes, sans dépendance : lis `src/gpuhop/mcp_search.py`.

## Moteurs : llama.cpp ou Ollama

Un profil dit `engine = "llama.cpp"` (défaut) ou `engine = "ollama"`. Pour une fois : `gpuhop up NOM --engine ollama`.

| | llama.cpp | Ollama |
|---|---|---|
| Modèles découpés (plusieurs fichiers) | oui | **non** (un seul `.gguf`) |
| Disque nécessaire | taille du modèle | environ **2 × la taille** (il importe une copie, l'original est ensuite supprimé) |
| Réglages d'échantillonnage | `[server] args` (options) | `[server.options]` (nombres : `temperature`, `top_p`, `top_k`, `repeat_penalty`…) |
| Notes | `--fit` place les experts sur le GPU automatiquement | flash attention, cache KV q8, modèle gardé en mémoire |

> Le moteur Ollama et `gpuhop claude` ne sont couverts que par des tests hors ligne ; ils n'ont pas encore tourné sur un vrai GPU dans ce dépôt.
