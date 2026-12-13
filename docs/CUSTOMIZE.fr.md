# Personnalise-le

Tout ce qui est personnel vit à **deux endroits**, et aucun ne demande de toucher au code.

| Ce que tu veux changer | Où | Comment |
|---|---|---|
| **Le modèle** (quel LLM tourne) | un *profil* | `gpuhop profile new mon-modele --from code`, puis édite le fichier |
| **La machine** (mémoire GPU, RAM, disque, marque du GPU, débit…) | le même *profil*, `[requirements]` | même fichier |
| **Ton budget et tes habitudes** (plafond de prix, inactivité, port, langue) | les *réglages* | `gpuhop config` |
| **Le comportement du modèle** (longueur de contexte, options llama.cpp) | le profil, `[server]` | même fichier |

## Les réglages : `gpuhop config`

```
gpuhop config                       # liste tous les réglages avec une explication
gpuhop config idle_minutes 30       # en changer un
gpuhop config max_price_per_hour 1  # le plafond strict, dans ta devise
gpuhop config currency EUR          # USD ou EUR
```
| Réglage | Défaut | Sens |
|---|---|---|
| `max_price_per_hour` | 0.80 | plafond **strict**, tout compris (GPU + disque). Une demande au-dessus est refusée |
| `currency` | USD | `EUR` convertit le plafond au taux de la BCE |
| `idle_minutes` | 15 | minutes sans usage avant destruction de la machine |
| `max_session_hours` | 12 | une machine est détruite après cette durée, quoi qu'il arrive |
| `local_port` | 8321 | où le modèle apparaît sur ton ordinateur (`127.0.0.1` seulement) |
| `language` | auto | `en` ou `fr` |
| `llama_cpp_tag` | b13171 | version de llama.cpp installée sur la machine louée |
| `ollama_tag` | v0.40.21 | version d'Ollama installée sur la machine (profils `engine = "ollama"`) |
| `default_profile` | *(empty)* | profil lancé par un simple `gpuhop up` (vide = demander) |
| `search_url` | *(empty)* | adresse de ton SearXNG : active la recherche web dans `gpuhop claude` |

## Ton propre profil : le modèle et la machine

```bash
gpuhop profile new mon-modele --from code    # copie le profil 'code' dans <dossier de config>/profiles/mon-modele.toml
$EDITOR ~/.config/gpuhop/profiles/mon-modele.toml
gpuhop estimate mon-modele                   # prix et attente du moment, ne loue rien
gpuhop up mon-modele
```
Le fichier a trois parties (référence complète et façon de trouver l'URL et l'empreinte d'un modèle : [PROFILES.md](PROFILES.md)) :

**`[model]` — quel modèle.** Les liens de téléchargement des fichiers `.gguf` (tout modèle de Hugging Face au format GGUF), chacun épinglé sur un
commit avec son sha256, et `main` = le premier fichier.

**`[requirements]` — quelle machine tu veux.** Exemple :

```toml
[requirements]
gpu_ram_gb   = 24      # modèle plus petit → des cartes moins chères conviennent
cpu_ram_gb   = 32
disk_gb      = 32      # taille du modèle + ~10 Go
cores        = 4
inet_mbps    = 500     # téléchargement rapide = attente courte
cuda         = "12.8"
max_wait_min = 8       # ignore les machines dont l'attente estimée est plus longue
gpus = ["RTX_4090", "RTX_3090"]    # seulement ces cartes (facultatif)
# gpu_mem_bw = 900     # bande passante mémoire GPU minimale en Go/s (facultatif) : tokens plus rapides
```
Règle pratique : `gpu_ram_gb` ≈ fichier du modèle + environ 2 Go par 16k tokens de contexte + 2 Go. Demander plus que nécessaire
réduit le choix de machines et fait monter le prix ; demander moins fait échouer le chargement du modèle.
gpuhop mesure la vraie machine avant de télécharger et la remplace si elle ne correspond pas.

**`[server]` — comment le modèle tourne.** `context` (tokens), `tool_test`, `args` supplémentaires pour llama-server (ex. `--temp 0.7`).

## Plusieurs profils

Crée-en autant que tu veux (`code-rapide`, `chat-gros`, `traduction`…). `gpuhop profiles` les liste ; `gpuhop up` affiche un menu.
Un profil à toi du même nom qu'un profil fourni le remplace. Tes fichiers sont dans ton dossier de configuration :
mettre à jour gpuhop ne les écrase jamais.
