"""What the user sees and hears around Claude's answers, in French or English."""

LANGUAGES = ("fr", "en")

MESSAGES = {
    "fr": {
        "listening": "J'écoute…",
        "looking": "Je regarde ton écran…",
        "looking_step": "Je regarde…",
        "heard_nothing": "Je n'ai rien entendu.",
        "checking_manual": "Je vérifie…",
        "mic_unavailable": "Micro indisponible : {error}",
        "mic_dead": "Le micro « {mic} » ne renvoie aucun son. Vérifie qu'il est bien connecté à ce Mac "
                    "(Réglages Système > Son > Entrée), ou lance l'app avec --mic MacBook.",
        "error": "Erreur : {error}",
        "quote": "« {text} »",
        "dialog_prompt": "Ta question sur {app} ?",
        "dialog_ask": "Demander",
        "dialog_cancel": "Annuler",
        "units": ("heure", "minute", "seconde", "zéro"),
        "tutorial_ready": "Tutoriel « {title} » prêt. Passe sur {app}, puis appuie sur {hotkey} pour commencer.",
        "step_progress": "Étape {n}/{total}",
        "ui_tagline": "Le tuteur qui te montre où cliquer. Tu fais, il t'accompagne.",
        "ui_help": "Demander de l'aide",
        "ui_help_sub": "Pose ta question à voix haute sur n'importe quel logiciel",
        "ui_record": "Enregistrer un tuto",
        "ui_record_sub": "Fais la tâche une fois, Claude écrit le tuto pour l'équipe",
        "ui_import": "Ajouter un tuto",
        "ui_import_sub": "Depuis un fichier .tutor.md ou un lien",
        "ui_library": "Tutos de l'équipe",
        "ui_col_title": "Tutoriel",
        "ui_col_app": "Logiciel",
        "ui_col_steps": "Étapes",
        "ui_col_author": "Auteur",
        "ui_play": "Suivre ce tuto",
        "ui_share": "Partager…",
        "ui_show": "Afficher dans le Finder",
        "ui_delete": "Supprimer",
        "ui_stop": "Arrêter",
        "ui_finish": "Terminer l'enregistrement",
        "ui_open": "Ouvrir Screen Tutor",
        "ui_quit": "Quitter Screen Tutor",
        "ui_language": "Langue",
        "ui_settings": "Réglages…",
        "ui_settings_title": "Réglages",
        "ui_voice_engine": "Voix",
        "ui_engine": "Moteur",
        "ui_voice_name": "Nom de la voix",
        "ui_voice_default": "voix par défaut",
        "ui_stt": "Transcription",
        "ui_stt_none": "Aucune (question tapée)",
        "ui_mic": "Micro",
        "ui_mic_default": "Micro du système",
        "ui_api_key": "Clé API",
        "ui_local": "local",
        "ui_online": "en ligne",
        "ui_not_installed": "non installé",
        "ui_settings_hint": "Les clés API restent dans le Trousseau de ce Mac. Les changements servent au prochain lancement.",
        "ui_model": "Modèle",
        "ui_model_default": "Modèle par défaut",
        "ui_next_start": "Réglages enregistrés : ils servent au prochain lancement.",
        "ui_voice": "Lire les réponses à voix haute",
        "ui_ready": "Prêt.",
        "ui_empty": "Aucun tuto pour l'instant. Enregistre le premier !",
        "ui_live_help": "À l'écoute : maintiens Option droite et pose ta question.",
        "ui_live_tutorial": "Tuto prêt : passe sur le logiciel et appuie sur Option droite pour commencer.",
        "ui_countdown": "Passe sur le logiciel à enregistrer… {n}",
        "ui_recording": "Enregistrement : fais la tâche. Maintiens Option droite pour expliquer à voix haute.",
        "ui_recording_action": "Enregistrement : action notée.",
        "ui_recording_comment": "Commentaire noté : « {text} »",
        "ui_writing": "Claude rédige le tuto (environ une minute)…",
        "ui_writing_skill": "Tuto écrit. Claude rédige aussi le skill…",
        "ui_written": "Nouveau tuto ajouté à la bibliothèque ({steps} étapes).",
        "ui_nothing_recorded": "Rien n'a été enregistré : aucune action dans le logiciel.",
        "ui_question": "Question : « {text} »",
        "ui_step": "Tuto : étape {n} sur {total}.",
        "ui_tutorial_done": "Tuto terminé. Bravo !",
        "ui_bad_tutorial": "Ce fichier n'est pas un tuto lisible.",
        "ui_stopped": "Arrêté.",
        "ui_need_accessibility": "Autorise Screen Tutor dans Réglages Système > Confidentialité et sécurité > Accessibilité.",
        "ui_busy": "Screen Tutor est déjà en cours. Arrête-le d'abord.",
        "ui_record_title": "Enregistrer un tuto",
        "ui_record_text": "1. Clique sur Commencer : tu as 5 secondes pour passer sur le logiciel.\n"
                          "2. Fais la tâche normalement. Maintiens Option droite pour expliquer une étape à voix haute.\n"
                          "3. Quand c'est fini, reviens sur Screen Tutor (son icône dans le Dock) et clique sur "
                          "« Terminer l'enregistrement ».\n\nClaude rédige alors le tuto et l'ajoute à la bibliothèque.",
        "ui_start": "Commencer",
        "ui_cancel": "Annuler",
        "ui_import_title": "Ajouter un tuto",
        "ui_import_text": "Colle le lien d'un tuto, ou choisis un fichier .tutor.md sur ce Mac.",
        "ui_import_file": "Choisir un fichier…",
        "ui_import_link": "Ajouter le lien",
        "ui_imported": "Tuto « {title} » ajouté.",
        "ui_import_failed": "Impossible d'ajouter ce tuto : {error}",
        "ui_delete_title": "Mettre « {title} » à la corbeille ?",
        "ui_delete_text": "Tu pourras le récupérer dans la corbeille.",
        "ui_steps_unit": "{n} étapes",
    },
    "en": {
        "listening": "Listening…",
        "looking": "Looking at your screen…",
        "looking_step": "Looking…",
        "heard_nothing": "I didn't hear anything.",
        "checking_manual": "Let me check…",
        "mic_unavailable": "Microphone unavailable: {error}",
        "mic_dead": "The microphone “{mic}” sends no sound. Check that it is connected to this Mac "
                    "(System Settings > Sound > Input), or start the app with --mic MacBook.",
        "error": "Error: {error}",
        "quote": "“{text}”",
        "dialog_prompt": "Your question about {app}?",
        "dialog_ask": "Ask",
        "dialog_cancel": "Cancel",
        "units": ("hour", "minute", "second", "zero"),
        "tutorial_ready": "Tutorial \u201c{title}\u201d ready. Switch to {app}, then press {hotkey} to start.",
        "step_progress": "Step {n}/{total}",
        "ui_tagline": "The tutor that shows you where to click. You do it, it has your back.",
        "ui_help": "Ask for help",
        "ui_help_sub": "Ask out loud about any software",
        "ui_record": "Record a tutorial",
        "ui_record_sub": "Do the task once, Claude writes the tutorial for your team",
        "ui_import": "Add a tutorial",
        "ui_import_sub": "From a .tutor.md file or a link",
        "ui_library": "Team tutorials",
        "ui_col_title": "Tutorial",
        "ui_col_app": "Software",
        "ui_col_steps": "Steps",
        "ui_col_author": "Author",
        "ui_play": "Follow this tutorial",
        "ui_share": "Share…",
        "ui_show": "Show in Finder",
        "ui_delete": "Delete",
        "ui_stop": "Stop",
        "ui_finish": "Finish recording",
        "ui_open": "Open Screen Tutor",
        "ui_quit": "Quit Screen Tutor",
        "ui_language": "Language",
        "ui_settings": "Settings…",
        "ui_settings_title": "Settings",
        "ui_voice_engine": "Voice",
        "ui_engine": "Engine",
        "ui_voice_name": "Voice name",
        "ui_voice_default": "default voice",
        "ui_stt": "Transcription",
        "ui_stt_none": "None (typed question)",
        "ui_mic": "Microphone",
        "ui_mic_default": "System microphone",
        "ui_api_key": "API key",
        "ui_local": "local",
        "ui_online": "online",
        "ui_not_installed": "not installed",
        "ui_settings_hint": "API keys stay in this Mac's Keychain. Changes apply from the next start.",
        "ui_model": "Model",
        "ui_model_default": "Default model",
        "ui_next_start": "Settings saved: they apply from the next start.",
        "ui_voice": "Read answers aloud",
        "ui_ready": "Ready.",
        "ui_empty": "No tutorial yet. Record the first one!",
        "ui_live_help": "Listening: hold Right Option and ask your question.",
        "ui_live_tutorial": "Tutorial ready: switch to the software and press Right Option to start.",
        "ui_countdown": "Switch to the software to record… {n}",
        "ui_recording": "Recording: do the task. Hold Right Option to explain out loud.",
        "ui_recording_action": "Recording: action noted.",
        "ui_recording_comment": "Comment noted: “{text}”",
        "ui_writing": "Claude is writing the tutorial (about a minute)…",
        "ui_writing_skill": "Tutorial written. Claude is writing the skill too…",
        "ui_written": "New tutorial added to the library ({steps} steps).",
        "ui_nothing_recorded": "Nothing was recorded: no action in the software.",
        "ui_question": "Question: “{text}”",
        "ui_step": "Tutorial: step {n} of {total}.",
        "ui_tutorial_done": "Tutorial finished. Well done!",
        "ui_bad_tutorial": "This file is not a readable tutorial.",
        "ui_stopped": "Stopped.",
        "ui_need_accessibility": "Allow Screen Tutor in System Settings > Privacy & Security > Accessibility.",
        "ui_busy": "Screen Tutor is already running. Stop it first.",
        "ui_record_title": "Record a tutorial",
        "ui_record_text": "1. Click Start: you have 5 seconds to switch to the software.\n"
                          "2. Do the task as usual. Hold Right Option to explain a step out loud.\n"
                          "3. When you are done, come back to Screen Tutor (its icon in the Dock) and click "
                          "“Finish recording”.\n\nClaude then writes the tutorial and adds it to the library.",
        "ui_start": "Start",
        "ui_cancel": "Cancel",
        "ui_import_title": "Add a tutorial",
        "ui_import_text": "Paste the link to a tutorial, or choose a .tutor.md file on this Mac.",
        "ui_import_file": "Choose a file…",
        "ui_import_link": "Add the link",
        "ui_imported": "Tutorial “{title}” added.",
        "ui_import_failed": "Could not add this tutorial: {error}",
        "ui_delete_title": "Move “{title}” to the Trash?",
        "ui_delete_text": "You can get it back from the Trash.",
        "ui_steps_unit": "{n} steps",
    },
}

_current = {"language": "fr"}


def system_language() -> str:
    """fr when macOS is set to French, otherwise en."""
    try:
        from Foundation import NSLocale

        preferred = NSLocale.preferredLanguages()
        return "fr" if preferred and str(preferred[0]).startswith("fr") else "en"
    except Exception:
        return "en"


def set_language(language: str) -> None:
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {', '.join(LANGUAGES)}")
    _current["language"] = language


def language() -> str:
    return _current["language"]


def t(key: str, **values) -> str:
    text = MESSAGES[_current["language"]][key]
    return text.format(**values) if values else text
