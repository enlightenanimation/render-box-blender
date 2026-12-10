# Render Box: the Blender files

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
