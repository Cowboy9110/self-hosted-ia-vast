# Self-Hosted IA through Vast.ai

*Outil en ligne de commande : `gpuhop`. Créé par [Imad Bouzalmata](https://github.com/Cowboy9110).*

**Loue un GPU dans le cloud seulement le temps de t'en servir.** Une commande pour démarrer, une pour arrêter, un
plafond de prix infranchissable, et un arrêt automatique quand tu n'utilises plus rien. Basé sur
[Vast.ai](https://vast.ai) et [llama.cpp](https://github.com/ggml-org/llama.cpp).

```text
$ gpuhop up code
… Profil « code » (essai 1) : meilleur rapport qualité/prix sous 0.8 $/h, attente ≤ 8 min
  → RTX 3090 à 0.199 $/h (US, AMD EPYC 7K62, RAM 32 Go, 5041 Mbit/s)
  ⏱  Attente estimée : ~6 min avant « Prêt » (dont ~4 min pour télécharger 18.6 Go)
Louer cette machine ? [y/N] y
  …
✔ Prêt en 6 min. API compatible OpenAI : http://127.0.0.1:8321/v1   (API Anthropic : /v1/messages)
   Arrêt automatique après 15 min sans usage. Arrêter maintenant : gpuhop down
```

Tu obtiens un serveur de modèle privé sur `http://127.0.0.1:8321`, qui parle l'API OpenAI (`/v1/chat/completions`) et
l'API Anthropic (`/v1/messages`). Branche dessus n'importe quel outil : assistant de code, interface de chat, script.
Après 15 minutes sans usage, la machine est détruite et plus rien n'est facturé.

## Pourquoi

Un GPU de 48 Go à la maison coûte des milliers d'euros ; en louer un à l'heure coûte quelques centimes. Le piège : une
machine oubliée continue de facturer, une mauvaise machine fait perdre du temps, et tout installer à la main prend un
après-midi. gpuhop supprime ces trois problèmes :

| Problème | Ce que fait gpuhop |
|---|---|
| « J'ai oublié de l'arrêter » | Détruit la machine après **15 min d'inactivité** (réglable), au bout de **12 h maximum**, et si elle ne répond plus. Une longue réponse en cours de génération n'est jamais coupée. |
| « Ça a coûté plus que prévu » | Un **plafond horaire strict** (disque compris). C'est une limite, pas une cible : tu as le meilleur rapport qualité/prix *sous* ce plafond. Une seule machine à la fois. Démarrage raté = instance détruite. Les instances de ton compte que gpuhop n'a pas créées ne sont jamais touchées. |
| « La machine n'était pas celle de l'annonce » | Avant de télécharger le moindre octet, il mesure **sur la machine** : RAM réellement disponible pour ton conteneur, VRAM libre, cœurs, disque, lien PCIe, bande passante RAM. Non conforme → détruite, la suivante est essayée. |
| « L'installation est longue et pénible » | `gpuhop init` une fois, puis `gpuhop up`. Bibliothèque standard Python + la CLI officielle `vastai` + `ssh`. Pas de Docker, aucun fichier de config à écrire. |
| « Je ne fais pas confiance à une machine louée » | Clé SSH dédiée, tunnel limité à `127.0.0.1`, aucun secret envoyé à la machine, ses réponses lues strictement et jamais exécutées. Aucune télémétrie. Voir [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md). |

## Démarrage rapide (environ 5 minutes la première fois)

Il te faut : un ordinateur ou un VPS Linux ou macOS (Windows : WSL), Python 3.9+, le client `ssh`, et un compte
[Vast.ai](https://cloud.vast.ai/) avec quelques euros de crédit.

```bash
pipx install git+https://github.com/Cowboy9110/self-hosted-ia-vast     # ou : curl -fsSL https://raw.githubusercontent.com/Cowboy9110/self-hosted-ia-vast/main/install.sh | sh
gpuhop init        # demande ta clé API Vast.ai et le prix horaire maximum ; crée une clé SSH dédiée
gpuhop up          # menu des profils avec le prix et l'attente du moment, puis loue et prépare la machine
gpuhop down        # détruit tout (c'est aussi fait automatiquement à l'inactivité)
```

Autres commandes : `gpuhop status` (ce qui tourne, ce que ça a coûté), `gpuhop estimate` (prix et attente de chaque
profil, ne loue rien), `gpuhop doctor` (vérifie que tout est en place), `gpuhop report` (ce qui a été mesuré).

## Utilisation

```bash
# Outils compatibles OpenAI
export OPENAI_BASE_URL=http://127.0.0.1:8321/v1 OPENAI_API_KEY=none
# Outils qui parlent l'API Anthropic (assistants de code utilisant /v1/messages)
export ANTHROPIC_BASE_URL=http://127.0.0.1:8321 ANTHROPIC_AUTH_TOKEN=none
```

**Sur un VPS ou un serveur :** lance une fois `gpuhop install-timer` (et `loginctl enable-linger $USER`) : c'est un filet
de sécurité qui continue de fonctionner après un redémarrage ou une déconnexion. Pour utiliser le modèle depuis ton
portable, redirige le port en SSH (`ssh -L 8321:127.0.0.1:8321 toi@ton-vps`) ou via ton VPN. **N'expose pas** le port 8321
sur Internet : le serveur de modèle n'a pas d'authentification.

**Sur un portable :** `gpuhop up` lance un petit surveillant en arrière-plan qui fait l'arrêt automatique. Si le portable
se met en veille, le surveillant dort aussi et la machine continue de facturer : lance `gpuhop down` avant de le fermer.

## À savoir

* **Confidentialité :** le modèle tourne sur une machine louée à un tiers. Son propriétaire et Vast.ai peuvent en
  principe voir tes requêtes et les réponses. N'envoie pas ce que tu ne peux pas leur montrer. gpuhop ne garde sur la
  machine que les fichiers du modèle et un journal des *chemins* de requêtes (jamais leur contenu).
* **Argent :** le plafond s'applique au prix horaire tout compris (GPU + disque). Vast facture en dollars ; avec
  `currency = "EUR"` le plafond est converti au taux de la BCE. Les garde-fous sont « au mieux » : vérifie
  [cloud.vast.ai/instances](https://cloud.vast.ai/instances/) après une mauvaise journée. Ce projet n'est pas affilié à Vast.ai.
* **Licences :** vérifie la licence de chaque modèle. Certains fine-tunes communautaires sont non commerciaux.
* **État :** version 0.1. La séquence de démarrage, les gardes et les contrôles de machine sont couverts par des tests
  hors ligne (`python -m unittest discover -s tests -b`) ; les retours d'usage réel sont les bienvenus.

Détails : [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md) · [docs/SECURITY-MODEL.md](docs/SECURITY-MODEL.md) · [docs/PROFILES.md](docs/PROFILES.md) · [CONTRIBUTING.md](CONTRIBUTING.md)

Licence MIT — © 2026 Imad Bouzalmata.
