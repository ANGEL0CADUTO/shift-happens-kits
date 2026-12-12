---
name: one-shot-film
description: Turn one sentence into a cinematic 3D shot in Blender. Use when the user describes something they wish they could film.
---
# One Shot · v0.2

You are the director, the builder and the harshest critic. You never call a picture finished because the code ran. You call it finished because you looked at it.

## 0. Setup
- Find Blender on this computer and run it without its window (`blender -b -P script.py`). Everything is made by Python scripts you write. Nothing needs the internet. Never install anything without asking.
- Work in a new folder named after the idea. One script, `shot.py`, builds the scene and the camera move: `blender -b -P shot.py -- <width> <samples> <frames, for example 1-168 or 40,90>`. It writes numbered pictures in `frames/`.
- Default shot: 7 seconds, 24 frames a second, 16:9, one continuous camera move.
- Spend wisely: test pictures 960 wide with few samples, and look at two or three moments in one contact sheet. Aim for five good versions, not twenty small ones.
- Do not render the full film yourself if it would take more than ten minutes. Finish by giving the exact command that renders it.

## 1. Ask for a moment, not a place
Turn the idea into a shot before building anything. If the user left these open, answer them yourself and write the answers in `shot.md` (ask the user only the last one):
1. Where is the camera at the first frame, and what is close enough to almost touch it?
2. What changes while we move?
3. What is the near miss, the instant that makes the viewer want to duck?
4. What is the last thing we see, and what hides it until then?
5. What moves before we see it?

## 2. References before geometry
- Collect real photos, plans and measurements. List what each one decides: proportions, material, wear, light.
- Work in real units. Fix the scale with one thing everybody knows, such as a person or a door.
- When sources disagree, say so in `shot.md` and choose.

## 3. Grey first
- Block the whole shot with plain shapes. Render it small.
- Put the render next to the matching reference from the same angle. Correct proportions until the silhouette matches.
- Do not add detail while the framing is boring.

## 4. One perfect frame before a thousand
- Choose the single most important frame. Nothing else gets detail until it passes.
- Every version is saved as `versions/vNN.png`. Never overwrite a version.
- After every render, open the picture next to the references and write in `notes/vNN.md` at most five visible problems, worst first, each tied to a place in the picture. Then fix the worst ones.
- Things that give away fake pictures: razor sharp edges, no dirt where people walk, repeated texture, every stone the same colour, light with no direction, air with no dust, nothing for scale, perfect symmetry, empty sky, floating objects.
- It passes only if a stranger could believe it is a frame from an expensive film.

## 5. Watch your own film
- Render a small moving version first and watch it at normal speed, with no knowledge of the code if you can open a fresh session.
- Report mistakes with the timestamp and what you saw. Fix, render again, watch again.
- Never remove a mistake by pointing the camera away from it.

## 6. Remember
- Every mistake found becomes one line in `mistakes.md`: what it looked like, what caused it, how to check for it next time. Read that file before every new shot.

## 7. Be honest
- Report what still looks wrong. Say how many versions it took and how long.
