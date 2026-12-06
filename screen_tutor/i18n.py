"""What the user sees and hears around Claude's answers, in French or English."""

LANGUAGES = ("fr", "en")

MESSAGES = {
    "fr": {
        "listening": "J'écoute…",
        "looking": "Je regarde ton écran…",
        "looking_step": "Je regarde…",
        "heard_nothing": "Je n'ai rien entendu.",
        "checking_manual": "Je vérifie dans le manuel…",
        "mic_unavailable": "Micro indisponible : {error}",
        "mic_dead": "Le micro « {mic} » ne renvoie aucun son. Vérifie qu'il est bien connecté à ce Mac "
                    "(Réglages Système > Son > Entrée), ou lance l'app avec --mic MacBook.",
        "error": "Erreur : {error}",
        "quote": "« {text} »",
        "dialog_prompt": "Ta question sur {app} ?",
        "dialog_ask": "Demander",
        "dialog_cancel": "Annuler",
        "units": ("heure", "minute", "seconde", "zéro"),
        "tutorial_ready": "Tutoriel « {title} » prêt. Passe sur {app}, puis appuie sur {key} pour commencer.",
        "step_progress": "Étape {n}/{total}",
    },
    "en": {
        "listening": "Listening…",
        "looking": "Looking at your screen…",
        "looking_step": "Looking…",
        "heard_nothing": "I didn't hear anything.",
        "checking_manual": "Let me check the manual…",
        "mic_unavailable": "Microphone unavailable: {error}",
        "mic_dead": "The microphone “{mic}” sends no sound. Check that it is connected to this Mac "
                    "(System Settings > Sound > Input), or start the app with --mic MacBook.",
        "error": "Error: {error}",
        "quote": "“{text}”",
        "dialog_prompt": "Your question about {app}?",
        "dialog_ask": "Ask",
        "dialog_cancel": "Cancel",
        "units": ("hour", "minute", "second", "zero"),
        "tutorial_ready": "Tutorial \u201c{title}\u201d ready. Switch to {app}, then press {key} to start.",
        "step_progress": "Step {n}/{total}",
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
