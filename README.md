# Render Box: the Blender files

<img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/style-strip.webp" width="100%" alt="Eight stills Render Box rendered in eight styles: a hand balm bottle as an ukiyo-e print, under neon light trails, on an 80s broadcast grid and through a thermal camera; a bar chart in Swiss grid and stylised 3D; a title card in Art Deco and in comic-book halftone">

The files of [Render Box](https://github.com/enlightenanimation/render-box) v0.2 that run inside Blender. An agent finds
how to make a thing by searching Render Box's index and keeps the work in a versioned world; many of the routes it finds
run Blender with these files.

| Search | What comes back first |
| --- | --- |
| `cloth falling on a chair` | the simulation study skill; the look *Cloth drape and reveal*, route `cloth.drape > blender.render` |
| `pixel art sprite sheet walk cycle` | the 2D sprite and tileset skill; the *Pixel art* style page; the route ending `image.sheet > image.palette_lock` |

<img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/world-tree.svg#gh-light-mode-only" width="390" alt="One world, versioned: a terrain branch and an animation branch start from version 1 and merge into version 4, the assembled scene">
<img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/world-tree-dark.svg#gh-dark-mode-only" width="390" alt="One world, versioned: a terrain branch and an animation branch start from version 1 and merge into version 4, the assembled scene">

### Coverage check

The grids check that Render Box covers every kind of project in every style; they are not how the agent finds things.

<a href="https://github.com/enlightenanimation/render-box/blob/main/docs/media/grid-projects.svg"><img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/grid-projects.svg#gh-light-mode-only" width="100%" alt="Render Box's grid of project types down the side and styles across the top; a filled square is a pair with a written route"></a>
<a href="https://github.com/enlightenanimation/render-box/blob/main/docs/media/grid-projects-dark.svg"><img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/grid-projects-dark.svg#gh-dark-mode-only" width="100%" alt="Render Box's grid of project types down the side and styles across the top; a filled square is a pair with a written route"></a>

<a href="https://github.com/enlightenanimation/render-box/blob/main/docs/media/grid-robotics.svg"><img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/grid-robotics.svg#gh-light-mode-only" width="100%" alt="Render Box's second grid: robotics and simulation task types down the side and physical systems across the top"></a>
<a href="https://github.com/enlightenanimation/render-box/blob/main/docs/media/grid-robotics-dark.svg"><img src="https://raw.githubusercontent.com/enlightenanimation/render-box/main/docs/media/grid-robotics-dark.svg#gh-dark-mode-only" width="100%" alt="Render Box's second grid: robotics and simulation task types down the side and physical systems across the top"></a>

<sub>Tap a grid to open it full size. <a href="https://github.com/enlightenanimation/render-box/blob/main/docs/release-notes.md#v02-december-2026">What is new in v0.2</a>.</sub>

[Render Box](https://github.com/enlightenanimation/render-box) bridges discrete LLMs to the continuous visual world.
These are its own files that run inside Blender: the
engine's scene rule and session script, the example films' scene scripts, and two scripts the pass list and a skill
send to Blender. They use Blender's Python API (`bpy`), so they are licensed **GPL-3.0-or-later** ([LICENSE](LICENSE)).
Render Box itself is a separate repository under its own licence, and holds none of these files.

You do not need to clone this repository. Render Box fetches it at the exact commit it names, checks every file's
SHA-256 against its own `render/blender_files.json`, and puts each file where it is used:

| You | The command | What it fetches |
| --- | --- | --- |
| Run the engine natively | `render setup --only blender` | Blender, and the engine's files from here |
| Build the Docker image | `docker build -f render/images/Dockerfile ...` | the engine's files from here, during the build |
| Build the example films | `python3 render/blender_files.py examples` (in a Render Box checkout) | the films' scene scripts and the skills' scripts |

The layout mirrors Render Box's: `render/worker/blender_scene.py` here goes to `render/worker/` there,
`examples/the-iris/world/film.py` to `examples/the-iris/world/`, and so on.

`action.yml` lets Render Box's own CI put these files into its checkout, each one checked the same way.

This repository is an export: nobody edits it by hand, and a fix is made in Render Box's source and exported again.

## Superdirector Documentation & Links

- [MCP Setup & Tool Index](https://superdirector.app/docs/mcp)
- [Generative Media Docs](https://superdirector.app/docs/generative)
- [Cloud Render Box](https://superdirector.app/render)
- [Official Facts & Pricing](https://superdirector.app/facts)
