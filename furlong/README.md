# Furlong

A one-page site for a placeholder cigarette brand, styled from [`../DESIGN.md`](../DESIGN.md).
Open `index.html` in a browser. There is no build step and no server.

## Before it goes live

- **Check that you may publish it.** Many countries ban or restrict tobacco advertising, including online.
- **Age limit:** `MIN_AGE` in `index.html` is 21. The check is a self-declared date of birth, which some places don't accept.
- **Warnings:** the texts are the US ones. Use the wording, size and rotation your market requires, on the page and on the packs.
- **Placeholders:** the name Furlong, the blend, the pack sizes, the sales policy and `trade@example.com` are all invented.

## Changing the packs

Colours, sizes and warnings are in `PACKS`, in both `source/artwork.mjs` and `index.html`. Re-render after changing them:

```sh
cd source
node artwork.mjs textures              # flat artwork (needs playwright)
python render.py textures renders all  # 3D renders (needs bpy)
python export.py renders ../img        # WebP files (needs pillow, numpy)
```

`render.py` takes a scale and a sample count after the shot name, so `render.py textures draft pack84 0.35 16` gives a quick draft.
