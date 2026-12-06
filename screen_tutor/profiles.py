"""Knowledge packs, one per app, keyed by the app's process name (as macOS reports it)."""

RESOLVE = """DaVinci Resolve 21.1 (Blackmagic Design), interface en anglais : cite les libellés en anglais,
explique dans la langue de l'utilisateur.

Pages, dans la barre en bas au centre de la fenêtre, de gauche à droite : Media, Cut, Edit, Fusion,
Color, Fairlight, Deliver. Raccourcis : Shift+2 Media, Shift+3 Cut, Shift+4 Edit, Shift+5 Fusion,
Shift+6 Color, Shift+7 Fairlight, Shift+8 Deliver. Identifie d'abord la page affichée sur la capture.

Page Color : viewer au centre en haut ; Node Editor à droite du viewer ; Gallery à gauche ;
palettes en bas (à gauche les roues et outils primaires, au centre Curves, Color Warper, Qualifier,
Window, Tracker, Magic Mask, Blur, Key, Sizing, 3D ; à droite Keyframes et les Scopes).
La barre d'icônes juste au-dessus du viewer est dense : les icônes y sont petites et voisines.
Nodes (Mac) : Option+S node série, Option+P node parallèle, Option+L node layer,
Cmd+D active ou désactive le node sélectionné, Shift+D active ou coupe tout l'étalonnage,
Shift+H affiche la sélection d'un qualifier ou d'une fenêtre (Highlight).

Page Edit : timeline en bas, viewers source et programme en haut. Cmd+T ajoute la transition
standard au point de montage sélectionné, Cmd+B coupe les clips sous la tête de lecture,
A outil de sélection, B outil lame.

Pour un bouton de barre d'outils, décris sa position par rapport à des repères visibles et sûrs
(nom de palette, titre de panneau) ; si tu hésites entre deux icônes, donne le raccourci ou le menu
(View, Color, Timeline, Clip…) plutôt que de pointer au hasard. Si une fonction a pu changer
dans la version 21.1, dis-le."""

PROFILES = {
    "Resolve": RESOLVE,
    "DaVinci Resolve": RESOLVE,
}

# Manuals shipped with the app: (folder name in the manuals cache, PDF path).
MANUALS = {
    "Resolve": ("davinci-resolve", "/Applications/DaVinci Resolve/DaVinci Resolve Manual.pdf"),
}
MANUALS["DaVinci Resolve"] = MANUALS["Resolve"]


def profile_for(app: str) -> str | None:
    return PROFILES.get(app)


def manual_for(app: str) -> tuple[str, str] | None:
    return MANUALS.get(app)
