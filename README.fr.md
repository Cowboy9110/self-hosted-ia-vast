# Self-Hosted IA through Vast.ai

*Outil en ligne de commande : `gpuhop`. Créé par [Imad Bouzalmata](https://github.com/Cowboy9110).* · [English](README.md)

**Fais tourner ton propre modèle d'IA sur un GPU loué, seulement le temps de t'en servir.** Une commande pour démarrer, une pour arrêter,
un plafond de prix strict, et arrêt automatique à l'inactivité. Modèles open source (via [llama.cpp](https://github.com/ggml-org/llama.cpp)) sur [Vast.ai](https://vast.ai).
Tu obtiens un serveur de modèle privé sur `http://127.0.0.1:8321` qui parle les API OpenAI et Anthropic : branche une appli de chat,
un assistant de code ou un script.

> gpuhop loue le GPU et prépare le modèle. Il **n'inclut pas** de page web de discussion : tu y connectes l'outil que tu aimes déjà (étape 5 du guide).

## Pour commencer : 4 étapes

Il te faut un ordinateur Linux/macOS (ou un serveur), Python 3.9+, `ssh`, et un compte [Vast.ai](https://cloud.vast.ai/) avec quelques dollars de crédit et une clé API.

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast   # 1. installer
gpuhop init     # 2. colle ta clé API Vast.ai, choisis ton prix horaire maximum
gpuhop up       # 3. choisis un profil → il loue, vérifie et prépare la machine (~6 min)
gpuhop down     # 4. arrêter (automatique aussi après 15 min sans usage)
```
**Sur ton PC ou sur un VPS ? Les deux chemins ont des étapes distinctes dans le guide. Première fois ? Lis-le d'abord : [docs/GETTING-STARTED.fr.md](docs/GETTING-STARTED.fr.md)** (prérequis, où trouver la clé API,
brancher tes outils, que faire en cas d'échec).

## Fais-le à ta façon

Rien n'est figé : tu choisis le modèle, la machine, le budget.

```bash
gpuhop config                              # plafond de prix, inactivité, port, langue… (les liste et les change)
gpuhop profile new mon-modele --from code  # ton modèle et les exigences de machine (mémoire GPU, RAM, disque, marque du GPU…)
```
Guide complet : **[docs/CUSTOMIZE.fr.md](docs/CUSTOMIZE.fr.md)**. Profils prêts à l'emploi : `code` (modèle de code 30B, GPU 24 Go), `chat` (35B, GPU 40 Go),
`big` (120B, expérimental) et [examples/](examples/). Chaque fichier de modèle est épinglé sur un commit et vérifié par sha256.

## Ce dont il te protège

| Problème | Ce que fait gpuhop |
|---|---|
| « J'ai oublié de l'arrêter » | Détruit la machine après **15 min d'inactivité** (réglable), au bout de **12 h maximum**, et si elle ne répond plus. Une longue réponse en cours n'est jamais coupée. |
| « Ça a coûté plus que prévu » | Un **plafond horaire strict**, disque compris. Une seule machine à la fois. Démarrage raté = machine détruite. Les machines de ton compte que gpuhop n'a pas créées ne sont jamais touchées. |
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
