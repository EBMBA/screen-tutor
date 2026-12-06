---
title: Soft glow on highlights
author: Screen Tutor
app: DaVinci Resolve
version: 21.1
level: beginner
duration: 5 min
language: en
---

# Soft glow on highlights

Give your shot a dreamy, soft glow that only blooms from its brightest areas, using the Glow effect from Resolve FX on its own node, so you can switch it off at any time.

You need a project open with at least one clip in the timeline.

## 1. Open the Color page
Do: Switch to the Color page.
Target: Color, in the page bar at the bottom of the window (Shift+6)
Check: The viewer is in the middle and the Node Editor at the top right.

## 2. Pick the clip
Do: Click the clip you want to work on in the thumbnail timeline under the viewer.
Target: The clip's thumbnail in the strip under the viewer
Check: The thumbnail is outlined and the clip shows in the viewer.

## 3. Add a node for the effect
Do: Add a serial node after the current one.
Target: Option+S on a Mac, or the menu Color > Nodes > Add Serial
Check: A new node, usually 02, appears in the Node Editor and is selected.
Tip: Keep each effect on its own node. You can then turn it off, tweak it or delete it without touching the rest of your grade.

## 4. Open the Effects Library
Do: Open the Effects panel.
Target: The Effects button at the top right of the Color page
Check: The Effects panel opens on the right of the Node Editor and shows the Library.

## 5. Find the Glow effect
Do: Find Glow in the Resolve FX Light category.
Target: Resolve FX Light > Glow (or open the Library's Search field with its magnifier and type "Glow")
Check: Glow is visible in the list.

## 6. Apply it to the new node
Do: Drag Glow from the Library onto the new node.
Target: The new node in the Node Editor
Check: The node shows an FX badge, the panel switches to the Glow settings, and the image starts to glow.
Tip: Dropping it on an empty spot of the Node Editor would create another node. Aim for the one you just added.

## 7. Choose what glows
Do: Raise Shine Threshold until only the brightest parts of the image glow.
Target: The Shine Threshold slider in the Glow settings
Check: Skies, lights and reflections glow; faces and shadows stay clean.
Tip: Switch the view output to Source Regions to see exactly what will glow, then back to Final Result.

## 8. Shape the glow
Do: Use Spread to set how far the glow reaches, then Gain to set how bright it is.
Target: Spread (Shape and Spread) and Gain (Color and Composite)
Check: A soft halo surrounds the highlights without washing out the image.

## 9. Ease it off
Do: Lower Opacity until the glow feels natural.
Target: The Opacity slider in the Glow settings
Check: The effect is still visible, but subtle.
Tip: Opacity is the quickest way to keep a glow you like but that is too strong for the shot.

## 10. Compare before and after
Do: Turn the node off and on again to judge the effect.
Target: Cmd+D with the node selected
Check: The glow disappears, then comes back.
Tip: If it looks better off, lower Gain or Opacity a little more. A glow should be felt more than seen.
