# The 6 prompts

Same prompt, same inputs, first try, for both models. Paste them into Gemini (Nano Banana 3), ChatGPT (GPT Image 2.6) or any other image model. Input files are in [`inputs/`](./inputs/).

## Round 1 · Restore a photo from the 1870s
Input: `inputs/R1_old_photo.jpg`
```
Restore and naturally colorize this damaged 19th-century photograph. Fill the frame with only the restored photo: remove the black plate borders, scratches, dust, stains and the handwritten marks on the edge. Use natural, historically accurate colors. Keep her exact face, eyes, gaze, age, expression, cap, earrings, posture and hands identical to the original. Do not beautify or modernize her. Photorealistic, natural grain.
```

## Round 2 · Three traps in one image (full glass, 11:15, mirror text)
No input.
```
Candid photo, photorealistic, 3:2, warm bistro daylight. On a rustic wooden café table stands a clear wine glass filled with red wine completely to the very brim, the liquid forming a curved meniscus at the rim without spilling. A waiter's left hand enters from the left, pouring the last drop from a glass carafe. On the wall behind, in sharp focus, a round analog clock with Roman numerals shows exactly 11:15. On the right, a tilted antique mirror on the table reflects a small chalkboard card that reads "TABLE 7", so the text appears mirrored in the reflection.
```

## Round 3 · From a map arrow to a street photo
Input: `inputs/R3_map_arrow.jpg`
```
This is a map. Generate the photo a person would take standing exactly at the base of the red arrow, facing exactly in the direction the arrow points. Match the real place, buildings and perspective accurately. Realistic daylight street photo, 16:9. Do not show the arrow or any map markings.
```

## Round 4 · Collectible figurine
Input: `inputs/R4_botanist.jpg`
```
Create a photorealistic 1/7 scale collectible figurine of the person in this photo, standing on a clear round acrylic base on a sunlit wooden computer desk. Keep her face, round glasses, curly hair, olive apron and fern pin identical. On the monitor behind the figurine, show a 3D modeling program with the grey clay model of this same figurine. Next to the monitor, place a collector's toy box with her illustrated artwork and the text "BOTANIST SERIES · NO. 04". Photorealistic, shallow depth of field, 16:9.
```

## Round 5 · Empty room to Japandi living room
Input: `inputs/R5_empty_room.jpg`
```
Redesign this exact empty room into a warm Japandi living room. Keep every architectural detail identical: both windows with the same size, position and black frames, the brick building outside, the white baseboards, the wall corners, the dark wooden floor and the sunlight patches on the floor and wall. Add a low oak and linen sofa, a round travertine coffee table on a cream wool rug, a ceramic floor lamp, an oak sideboard under the right window and a potted olive tree. Photorealistic interior photography, same camera angle.
```

## Round 6 · Change only the shirt (then measure it)
Inputs, in this order: `inputs/R6_image1_cafe.png`, `inputs/R6_image2_overshirt.png`
```
Dress the person in image 1 in the exact overshirt from image 2, replacing only her grey hoodie. Match the fabric folds, the daylight and the shadows, and update her reflection in the window. Keep everything else in image 1 exactly the same: face, glasses, hair, expression, hands, cup, table, background, framing and lighting. Photorealistic.
```
Then measure what changed outside the shirt with [`tools/drift.py`](./tools/) (see the README).
