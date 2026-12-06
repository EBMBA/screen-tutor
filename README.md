# Screen Tutor

Maintiens une touche, pose ta question à voix haute, relâche : Claude regarde ton écran, te répond à voix haute et en sous-titre, et entoure le contrôle à utiliser. Il se souvient de la conversation en cours. Il guide seulement : c'est toi qui cliques.

Pensé d'abord pour DaVinci Resolve (fiche, manuel officiel, atlas d'icônes), il marche avec n'importe quelle app macOS.

## Prérequis

- Un Mac **Apple Silicon** (les moteurs de voix et de transcription locaux tournent sur MLX), macOS 14 ou plus récent.
- [Claude Code](https://claude.com/claude-code) installé et connecté (`claude` dans le terminal) : Screen Tutor s'en sert comme cerveau, avec ton propre compte.
- [uv](https://docs.astral.sh/uv/) et `ffmpeg` (`brew install uv ffmpeg`).

## Installer et lancer

En outil, depuis GitHub :

```bash
uv tool install "screen-tutor[all] @ git+https://github.com/EBMBA/screen-tutor"
```

```bash
screen-tutor --model sonnet
```

Ou depuis les sources :

```bash
git clone https://github.com/EBMBA/screen-tutor && cd screen-tutor
```

```bash
uv sync --extra all
```

```bash
uv run screen-tutor --model sonnet
```

Maintiens la touche **Option droite** (⌥ à droite de la barre d'espace), parle, relâche. Un petit son marque le début et la fin de l'écoute, et ta question transcrite s'affiche pendant que Claude réfléchit. Si tu tapes une autre touche pendant que tu maintiens Option droite (⌥+( pour « { »…), l'enregistrement est annulé. Réappuyer coupe la réponse en cours. Ton prochain clic (ou 30 s) fait disparaître l'overlay, qui laisse passer les clics.

Le premier lancement télécharge les modèles locaux (une fois, quelques minutes).

**Plusieurs écrans** : Screen Tutor regarde l'écran où se trouve ta souris au moment où tu appuies sur la touche, et y affiche le cercle et le sous-titre. Pendant un tutoriel, il suit l'écran où tu viens de cliquer.

## Latence

Environ **2 s** entre le relâchement de la touche et le premier son (mesuré sur M1 Pro, voix `qwen`) ; la toute première question après le lancement prend ~6 s.

- Un seul processus Claude Code reste ouvert : pas de démarrage du CLI à chaque question, et la conversation garde sa mémoire. Elle repart à zéro après 5 min sans question (ou 15 questions), en arrière-plan.
- La capture part directement dans le message (pas d'outil de lecture), et le processus tourne sans serveurs MCP ni réglages perso : ~3 000 tokens par question au lieu de ~110 000.
- La réponse arrive en streaming ; la voix démarre dès la première phrase (ou la première virgule), et la phrase suivante se prépare pendant que la précédente est lue.

## Tutoriel pas à pas

Pour une tâche en plusieurs actions (« ajoute un node série après le node 3 et renomme-le Contraste »), Claude ne donne qu'une étape à la fois. Dès que tu agis (clic ou raccourci), Screen Tutor attend 1,2 s que l'écran se mette à jour, refait une capture et demande la suite à Claude, sans que tu réappuies sur la touche. Claude vérifie au passage que l'étape a réussi et corrige sinon (« ton clic est tombé sur le node 02… »). Le tutoriel s'arrête quand la tâche est finie, après 25 étapes ou 10 min sans action ; une nouvelle question vocale le remplace.

## Atlas d'icônes

Pour que Claude reconnaisse les petites icônes sans libellé, Screen Tutor apprend leur nom à partir des infobulles de l'app :

```bash
uv run screen-tutor --learn-icons
```

Tu as 5 s pour passer sur l'app (par exemple Resolve, sur la page Color) ; l'écran appris est celui où est la souris. Claude repère ensuite les icônes zone par zone, puis la souris survole chacune d'elles, **sans jamais cliquer** : l'infobulle est lue par OCR (Vision, en local) et enregistrée avec l'image de l'icône. Compte environ 2 s par icône, soit quelques minutes pour tout l'écran. Ne touche pas la souris pendant ce temps : la bouger interrompt l'apprentissage. Ce qui est appris est enregistré au fur et à mesure, et une relance reprend là où il s'est arrêté (icônes déjà apprises et icônes sans infobulle sautées). Recommence sur chaque page de Resolve ; l'atlas se complète à chaque passage (`~/Library/Application Support/screen-tutor/atlas`). L'atlas est propre à ta machine et n'est pas fourni avec le projet : sur les 8 pages de Resolve 21.1, compte ~300 icônes et une vingtaine de minutes. Une position déjà apprise n'est sautée que si la même icône y est visible : deux pages peuvent avoir des icônes différentes au même endroit.

À chaque question, les icônes de l'atlas présentes à l'écran sont retrouvées par comparaison de pixels (~0,3 s). Une icône n'est reconnue que si l'écart est faible par rapport à son propre contraste ; sinon une icône sombre d'une autre page « collerait » sur n'importe quelle zone sombre. Claude reçoit leur nom et leur position exacte (« Timeline Resolution », « Bypass Color Grades and Fusion Effects »…), et le cercle se place directement dessus. Si la disposition de la fenêtre change (ou si tu passes l'app sur un autre écran), relance l'apprentissage.

## Connaissance des apps et pointage

- **Manuel officiel** : pour Resolve, le manuel 21.1 installé avec l'app (4 351 pages) est converti en texte au premier lancement (~12 s, une fois, dans `~/Library/Caches/screen-tutor/manuals`). Claude y cherche lui-même, en anglais, seulement quand il a un doute ; tu entends alors « Je vérifie dans le manuel » (compte 5 à 10 s de plus).

- **Menus réels** : à la première question sur une app, Screen Tutor lit sa barre de menus via l'Accessibilité de macOS (tous les chemins de la version installée, ~0,5 s) et la donne à Claude. Il cite donc des chemins exacts (« View > Bypass Color and Fusion > Bypass All Grades ») au lieu de les deviner. Ça marche pour n'importe quelle app.
- **Profils** (`screen_tutor/profiles.py`) : une fiche courte par app, aujourd'hui DaVinci Resolve 21.1 (pages, disposition de la page Color, raccourcis sûrs).
- **Pointage en deux regards** : Claude donne un pointage sur la capture entière ; une seconde session Claude regarde un agrandissement net (pleine résolution Retina) de la zone et place le cercle au centre exact du contrôle. Le cercle n'apparaît que si les deux regards concordent (moins de 20 points d'écart) : pas de cercle plutôt qu'un cercle faux.
- Quand Claude n'est pas sûr de l'identité d'une icône absente de l'atlas, il le marque (`POINT?`) : pas de cercle, et il donne le raccourci ou le menu.

## Reconnaissance vocale : trois moteurs au choix

| `--stt` | Où | Vitesse (M1 Pro, une phrase) | Points forts | Limites |
|---|---|---|---|---|
| `parakeet` (défaut) | local | ~0,5 s | Le plus rapide, 25 langues européennes | Écorche certains noms propres |
| `whisper` | local | ~1,4 s | 99 langues, prend le nom de l'app comme indice de vocabulaire | Plus lent |
| `voxtral` | API Mistral | dépend du réseau | Meilleur en français selon les classements, ~0,003 $/min | Clé `MISTRAL_API_KEY`, l'audio sort de la machine |
| `none` | — | — | Question tapée dans une fenêtre | — |

`--language fr` fixe la langue pour `whisper` et `voxtral` (sinon détection auto). Un filtre d'énergie écarte les enregistrements sans voix : sur du silence, les moteurs locaux inventent du texte.

## Voix : trois moteurs au choix

| `--tts` | Où | Premier son | Points forts | Limites |
|---|---|---|---|---|
| `qwen` (défaut) | local (Qwen3-TTS 0,6B, MLX) | ~0,3-0,7 s | Naturelle, en streaming, gratuite | ~2 Go de mémoire ; voix d'origine anglaise ou chinoise qui parlent français |
| `say` | local (macOS) | ~1 s | Rien à installer | Robotique, sauf voix « Premium » téléchargée |
| `elevenlabs` | API ElevenLabs (Flash v2.5) | ~0,2 s + réseau | La plus naturelle | Payant, clé `ELEVENLABS_API_KEY` |

- `--voice` choisit la voix : pour `qwen`, `serena` (défaut), `vivian`, `ryan`, `aiden`… ; pour `say`, un nom macOS (`say -v '?' | grep fr_`) ; pour `elevenlabs`, un identifiant de voix (ou `ELEVENLABS_VOICE_ID`).
- `--mute` désactive la lecture.
- Voix `say` plus naturelle : télécharge une voix « Premium » dans Réglages Système > Accessibilité > Contenu énoncé > Voix du système, puis passe son nom à `--voice`.

## Autres options

- `--once "Où est la page Color ?"` : une question tapée, sans raccourci.
- `--hotkey` : une touche seule (`right_option`, `right_cmd`, `right_ctrl`, `right_shift`) ou une combinaison (`"ctrl+alt+cmd+t"`).
- `--mic MacBook` : impose un micro par une partie de son nom (sinon le micro du système). Utile avec des AirPods : macOS les met souvent en micro par défaut alors qu'ils sont attachés à l'iPhone et ne renvoient aucun son. L'app le détecte et te le dit.
- `--model opus` ou `haiku` (ou `SCREEN_TUTOR_MODEL`).

## Prérequis macOS

- `ffmpeg` (`brew install ffmpeg`), utilisé par les moteurs locaux pour lire l'audio.
- Dans Réglages Système > Confidentialité et sécurité, pour le terminal qui lance l'app :
  - **Enregistrement de l'écran** : sinon la capture est vide.
  - **Accessibilité** : sinon le raccourci global n'est pas détecté (un avertissement s'affiche au lancement).
  - **Micro** : demandé au premier enregistrement.

Relance le terminal après avoir accordé une permission.

## Confidentialité

- **Envoyé à Anthropic** (via Claude Code, avec ton compte) : la capture de l'écran sous la souris à chaque question, le texte de ta question, les noms d'icônes reconnues et la liste des menus de l'app. Ne pose pas de question pendant qu'une information sensible est affichée.
- **Reste sur le Mac** : ta voix (moteurs `parakeet` et `whisper`), la synthèse vocale (`qwen`, `say`), le manuel converti, l'atlas d'icônes. Les moteurs `voxtral` et `elevenlabs` envoient respectivement l'audio et le texte à Mistral et à ElevenLabs.
- Aucune donnée n'est conservée par Screen Tutor en dehors du cache du manuel et de l'atlas (`~/Library/Caches/screen-tutor`, `~/Library/Application Support/screen-tutor`) ; les captures sont effacées après chaque question.

## Développer

```bash
uv sync --extra all --group dev
```

```bash
uv run pytest
```

## Structure

- `screen_tutor/capture.py` : écrans connectés, capture de l'écran sous la souris en pleine résolution, copie réduite à 1,15 Mpx pour Claude, recadrages nets pour le zoom.
- `screen_tutor/menus.py` : lecture de la barre de menus d'une app via l'Accessibilité.
- `screen_tutor/profiles.py` : fiches par app (DaVinci Resolve 21.1) et emplacement de leur manuel.
- `screen_tutor/atlas.py` : apprentissage des icônes par leurs infobulles (survol, OCR Vision) et reconnaissance par comparaison de pixels.
- `screen_tutor/manuals.py` : conversion d'un manuel PDF en texte (un fichier par section, via PDFKit).
- `screen_tutor/audio.py` : enregistrement micro 16 kHz (via `mic_process.py`, un processus tué à l'arrêt : l'arrêt de PortAudio peut se bloquer sur macOS), filtre de silence, détection de micro muet.
- `screen_tutor/stt.py` : interface `Transcriber` et les trois moteurs de reconnaissance.
- `screen_tutor/brain.py` : `ClaudeSessionBrain`, la session Claude Code persistante en streaming (ligne `POINT x y libellé`, puis le texte parlé) ; `locate()` pour le regard zoomé.
- `screen_tutor/speech.py` : interface `Voice`, les trois moteurs de voix, et `Speaker` (file de phrases, coupure immédiate).
- `screen_tutor/player.py` : lecteur audio dans un processus à part, qu'on peut tuer instantanément.
- `screen_tutor/overlay.py` : fenêtre AppKit transparente, cercle + étiquette + sous-titre.
- `screen_tutor/hotkey.py` : raccourci global « maintenir » via `NSEvent` (suit la disposition du clavier, AZERTY compris).
- `screen_tutor/ui.py` : boîte de dialogue de la question tapée.
- `screen_tutor/__main__.py` : boucle AppKit sur le thread principal ; micro, transcription, voix et Claude chacun sur leur thread.

## Licence

[MIT](LICENSE). Les modèles téléchargés au premier lancement ont leur propre licence : Parakeet TDT 0.6B v3 (NVIDIA, CC BY 4.0), Whisper large-v3-turbo (OpenAI, MIT), Qwen3-TTS (Alibaba, Apache 2.0).

Projet indépendant, sans lien avec Blackmagic Design ni Anthropic. DaVinci Resolve est une marque de Blackmagic Design ; son manuel est lu depuis ton installation et n'est pas redistribué.
