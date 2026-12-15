# Self-Hosted IA through Vast.ai

*Outil en ligne de commande : `gpuhop`. Créé par [Imad Bouzalmata](https://github.com/Cowboy9110).* · [English](README.md)

**Fais tourner ton propre modèle d'IA sur un GPU loué, seulement le temps de t'en servir.** Une commande pour démarrer, une pour arrêter,
un plafond de prix strict, et arrêt automatique à l'inactivité. Modèles open source (via [llama.cpp](https://github.com/ggml-org/llama.cpp) ou [Ollama](https://ollama.com)) sur [Vast.ai](https://vast.ai).
Tu obtiens un serveur de modèle privé sur `http://127.0.0.1:8321` qui parle les API OpenAI et Anthropic : branche une appli de chat,
un assistant de code ou un script.

> **Priorité : la ligne de commande.** `gpuhop claude` ouvre [Claude Code](https://docs.claude.com/claude-code) sur ton ordinateur, servi par *ton* modèle, avec recherche web. Une page web de discussion est optionnelle (Open WebUI, voir le guide).

## Pour commencer : 4 étapes

Il te faut un ordinateur Linux/macOS (ou un serveur), Python 3.9+, `ssh`, et un compte [Vast.ai](https://cloud.vast.ai/) avec quelques dollars de crédit et une clé API.

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast   # 1. installer
gpuhop init     # 2. colle ta clé API Vast.ai, choisis ton prix horaire maximum
gpuhop up       # 3. choisis un profil → il loue, vérifie et prépare la machine (~6 min)
gpuhop down     # 4. arrêter (automatique aussi après 15 min sans usage)
```
Puis, pendant qu'il tourne : **`gpuhop claude`** (assistant de code dans ton terminal, 100 % ton modèle).

## Modèles mis en avant : choisis, change quand tu veux

| Profil | Modèle | Moteur | Mémoire GPU | Pour |
|---|---|---|---|---|
| `uncensored-code` | Qwen4 35B-A3B *abliterated*, Q6_K, contexte 128k | Ollama | 38 Go | agent de code rapide, 100 % sur le GPU (mesuré sur une RTX 6000 Ada : ~185 tok/s sur un prompt court, ~145 entre 13 et 53k tokens de contexte, ~100 à 65k) |
| `uncensored-xl` / `-xl-q3` | MiniMax-M2.7 *abliterated*, Q4_K_M / Q3_K_M | llama.cpp | 46 Go + beaucoup de RAM | le plus fort, plus lent (licence non commerciale) |
| `code`, `chat`, `big` | Modèles Apache-2.0, non modifiés | llama.cpp | 24-40 Go | le choix neutre |

*Abliterated* = fine-tune communautaire dont les refus sont retirés : lis chaque fiche de modèle, tu es responsable de ce que tu fais tourner.

```bash
gpuhop up uncensored-code                      # lancer directement un modèle mis en avant
gpuhop up uncensored-code --engine llama.cpp   # même modèle, autre moteur, une fois
gpuhop config default_profile uncensored-code  # ce que lance un simple `gpuhop up`
gpuhop profile new mien --from uncensored-code # ta variante (modèle, contexte, mémoire GPU…)
```

## Claude Code + recherche web sur ton PC

```bash
gpuhop config search_url http://127.0.0.1:8890   # optionnel : ton propre SearXNG (format JSON activé)
gpuhop claude                                    # Claude Code → ton modèle loué
gpuhop claude -c                                 # les arguments en plus vont à Claude Code (-c, -r…)
gpuhop claude --url http://127.0.0.1:8321        # modèle lancé sur ton VPS et redirigé vers ce PC
```
Il faut [Claude Code](https://docs.claude.com/claude-code) installé, mais **aucun compte Anthropic ni clé** : il utilise son propre dossier de configuration, retire toutes les variables `ANTHROPIC_*`/`CLAUDE_*`, coupe la télémétrie et remplace son outil web par une recherche via *ton* SearXNG. Les demandes d'autorisation restent actives sauf si tu ajoutes `--auto-approve`. Détails : [docs/CLAUDE-CODE.fr.md](docs/CLAUDE-CODE.fr.md).
**Sur ton PC ou sur un VPS ? Les deux chemins ont des étapes distinctes dans le guide. Première fois ? Lis-le d'abord : [docs/GETTING-STARTED.fr.md](docs/GETTING-STARTED.fr.md)** (prérequis, où trouver la clé API,
brancher tes outils, que faire en cas d'échec).

## Fais-le à ta façon

Rien n'est figé : tu choisis le modèle, la machine, le budget.

```bash
gpuhop config                              # plafond de prix, inactivité, port, langue… (les liste et les change)
gpuhop profile new mon-modele --from code  # ton modèle et les exigences de machine (mémoire GPU, RAM, disque, marque du GPU…)
```
Guide complet : **[docs/CUSTOMIZE.fr.md](docs/CUSTOMIZE.fr.md)**. Profils prêts à l'emploi : voir le tableau ci-dessus. Chaque fichier de modèle est épinglé sur un commit et vérifié par sha256.

## Ce dont il te protège

| Problème | Ce que fait gpuhop |
|---|---|
| « J'ai oublié de l'arrêter » | Détruit la machine après **15 min d'inactivité** (réglable), au bout de **12 h maximum**, et si elle ne répond plus. Une longue réponse en cours n'est jamais coupée. |
| « Ça a coûté plus que prévu » | Un **plafond horaire strict**, disque compris. Une seule machine à la fois. Démarrage raté ou interrompu (terminal fermé compris) = machine détruite, avec vérification. Les machines de ton compte que gpuhop n'a pas créées ne sont jamais touchées. |
| « La machine n'était pas celle de l'annonce » | Avant tout téléchargement, il mesure **sur la machine** : RAM réellement disponible, VRAM libre, cœurs, disque, PCIe, bande passante RAM. Non conforme → détruite, la suivante est essayée. |
| « Je ne fais pas confiance à une machine louée » | Clé SSH dédiée, tunnel limité à `127.0.0.1`, aucun secret envoyé à la machine, ses réponses lues strictement et jamais exécutées. Aucune télémétrie. Voir [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md). |

## À savoir

* **Confidentialité :** le modèle tourne chez un tiers : son propriétaire et Vast.ai peuvent en principe lire tes requêtes et les réponses. N'envoie pas ce que tu ne peux pas exposer.
* **Argent :** le plafond s'applique au prix horaire tout compris. Les gardes sont « au mieux » : jette un œil à [cloud.vast.ai/instances](https://cloud.vast.ai/instances/) après une longue session. Non affilié à Vast.ai.
* **Sur un serveur :** lance une fois `gpuhop install-timer` pour que le filet de sécurité survive aux redémarrages. N'expose jamais le port 8321 sur Internet.
* **Portable :** s'il se met en veille, la machine continue de facturer jusqu'au réveil : lance `gpuhop down` avant de fermer le capot.
* **Licences :** vérifie la licence de chaque modèle (les profils l'indiquent).
* **État :** version 0.1. Couverte par des tests hors ligne (`python -m unittest discover -s tests -b`) ; **pas encore validée sur un vrai GPU dans ce dépôt**. Les retours réels sont les bienvenus : `gpuhop report` affiche quoi joindre.

[Guide pas à pas](docs/GETTING-STARTED.fr.md) · [Personnaliser](docs/CUSTOMIZE.fr.md) · [Profils](docs/PROFILES.md) · [Sécurité](docs/SECURITY-MODEL.md)

Licence MIT — © 2026 Imad Bouzalmata.
