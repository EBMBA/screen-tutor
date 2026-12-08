"""The second film, "Go-live day": a company switches to a new CRM; the trainer records each key task once
and everyone is guided in the real tool. soundtrack.py --film=golive reads this script."""

import numpy as np

NARRATOR, SOFIA, MALIK, TUTOR = "ryan", "serena", "eric", "vivian"

INSTRUCT = {
    SOFIA: "A friendly, confident trainer showing a colleague how to do something, clear and relaxed.",
    MALIK: "A busy salesperson asking a quick practical question, curious, a little in a hurry.",
}
STYLE = {
    "golive": "Punchy, enthusiastic opening line of an ad: bright, energetic, playful, grabbing attention right away.",
    "same": "Light and amused, a little wry smile, matter-of-fact, not dramatic at all.",
}

# scene: (minimum length, pause before the first line, hold after the last line)
SCENES = {
    "s1": (5.0, 0.6, 0.7), "s2": (5.6, 0.5, 0.8), "s3": (6.5, 0.4, 1.0), "s4": (6.0, 0.4, 1.2),
    "s5": (8.0, 0.3, 2.2), "s6": (4.8, 0.4, 1.0), "s7": (5.0, 0.5, 2.0),
}
# (scene, cue, speaker, pause after, English, French)
LINES = [
    ("s1", "golive", NARRATOR, 0.0, "Monday, nine a.m. The whole company switches to a new CRM.",
     "Lundi, neuf heures. Toute l'entreprise passe à un nouveau CRM."),
    ("s2", "people", NARRATOR, 0.35, "Five hundred people. Three trainers.", "Cinq cents personnes. Trois formateurs."),
    ("s2", "same", NARRATOR, 0.0, "And the same questions, a thousand times.", "Et les mêmes questions, mille fois."),
    ("s3", "record", NARRATOR, 0.0, "So before go-live, Sofia records each key task once, out loud. "
                                     "Claude turns them into guided tutorials.",
     "Alors avant le lancement, Sofia enregistre chaque geste clé une fois, à voix haute. "
     "Claude en fait des tutos guidés."),
    ("s4", "dayone", NARRATOR, 0.0, "On day one, everyone is guided in the real tool, on their own accounts.",
     "Le jour J, chacun est guidé dans le vrai outil, sur ses propres comptes."),
    ("s5", "stuck", NARRATOR, 0.3, "Stuck? Just ask.", "Bloqué ? Demande."),
    ("s5", "malik", MALIK, 0.3, "How do I move this deal to negotiation?", "Comment je passe cette affaire en négociation ?"),
    ("s5", "reply", TUTOR, 0.0, "Drag it to Negotiation. It's in Sofia's tutorial.",
     "Glisse-la dans Négociation. C'est dans le tuto de Sofia."),
    ("s6", "teach", NARRATOR, 0.0, "Your trainers teach once. Everyone learns by doing.",
     "Tes formateurs enseignent une fois. Tout le monde apprend en faisant."),
    ("s7", "end", NARRATOR, 0.0, "Screen Tutor. Go-live, without the queue.", "Screen Tutor. Le jour J, sans la file d'attente."),
]
EARLIEST = {"malik": 1.4}


def effects(duration: float, cues: dict, scenes: dict, kit) -> np.ndarray:
    """Matches the events in golive.html (same cue arithmetic)."""
    track = np.zeros(int(duration * kit.RATE), dtype=np.float32)
    place = kit.place
    for k in range(14):  # the questions piling up, faster and faster
        place(track, kit.pop_sound(560 + 37 * (k % 7)), scenes["s2"] + 0.4 + 3.4 * (k / 14) ** 0.8, 0.6)
    for k in range(4):  # each recorded task stamped into the library
        place(track, kit.stamp_sound(), scenes["s3"] + 1.4 + k * 0.6, 0.7)
    place(track, kit.chime(kit.note(77)), cues["record_end"] + 0.1, 0.4)
    for k in range(4):  # a ring on each screen
        place(track, kit.pop_sound(700 + 60 * k), scenes["s4"] + 1.2 + k * 0.35, 0.5)
    place(track, kit.pop_sound(700), cues["malik"] - 0.1, 0.8)
    place(track, kit.pop_sound(820), cues["reply"] - 0.1, 0.8)
    grab = cues["reply_end"] + 0.2
    place(track, kit.click_sound(), grab)
    place(track, kit.click_sound(), grab + 0.9)
    place(track, kit.chime(kit.note(81)), grab + 1.0, 0.6)
    for k in range(12):  # ticks over the crowd
        place(track, kit.pop_sound(900 + 25 * (k % 5)), scenes["s6"] + 0.9 + k * 0.12, 0.25)
    for scene in scenes:
        place(track, kit.stamp_sound(), scenes[scene] + 0.35, 0.45)
    return track
