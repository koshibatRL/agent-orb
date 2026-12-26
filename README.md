<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/demo-dark.webp">
    <img src="assets/demo-light.webp" width="560" alt="A sphere made of characters turning in a terminal. Rings of brighter characters spread from numbered points on it, and a list below says what agents 1, 2 and 3 are doing.">
  </picture>
</p>

# agent-orb

A sphere for the terminal that ripples when your coding agents work. It follows Claude Code and Codex.

```bash
curl -fsSL https://raw.githubusercontent.com/koshibatRL/agent-orb/main/agent-orb -o agent-orb
chmod +x agent-orb
./agent-orb --demo
```

It is one Python file with no dependencies, for Python 3.9 or later on macOS and Linux. With uv, `uvx --from git+https://github.com/koshibatRL/agent-orb agent-orb` runs it without installing anything.

## Reading the sphere

Each agent has a numbered spot. When it calls a tool, a drop lands there and a ring runs outwards. Reading a file makes a small ring, editing one a larger ring, and your own prompts make the largest. A call that fails leaves a dent. The rings cross to the far side and close up at the opposite point, so work on the back of the sphere reaches you too.

When an agent finishes its turn or asks a question, the sphere stops turning, brings that agent's number round to you and taps on it. An agent that has finished leaves the sphere after ten minutes without an answer.

The color is the day's output. The sphere is coated with 300 nm of silicon nitride, and every 1,000 output tokens etch away one nanometer. At zero you get a new wafer, and at midnight too.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/film-dark.webp">
    <img src="assets/film-light.webp" width="100%" alt="Seven spheres with film from 300 nm down to 0 nm: green and brown, teal, violet and orange, olive, blue, brown and purple, and grey.">
  </picture>
</p>

The hues are computed from the interference of light reflected at the top and the bottom of the film, the way a wafer color chart comes about. Only the hue is physical. Brightness follows the shading, and pale colors are strengthened so the characters stay readable.

## Using it

| Command | What it does |
|:--|:--|
| `agent-orb` | follow the agents running now |
| `agent-orb --replay` | play today back in one minute, silences cut short; also `yesterday` or a date |
| `agent-orb --demo` | made-up agents |
| `agent-orb --once` | print a single frame |
| `agent-orb --green` | the green of the first version |

While it runs, click the sphere to drop something on it and scroll to spin it. `p` switches the palette, `r` replays today, `d` starts the demo, `?` shows the keys and `q` quits.

It reads the background color of the terminal and adapts to light and dark. Without true color it uses 256 colors, and it respects `NO_COLOR`.

## How it works

**The waves** are sums of 41 Legendre polynomials, the round modes of a sphere. A wave depends only on the angle from where the drop fell, so one table serves every drop. Wavefronts are drawn with `-`, `/`, `|` and `\`, whichever runs along the ring.

**The sphere** turns about a fixed axis, so everything that depends on a cell's position is computed once per window size. Turning is an offset into a table of the surface, and a drop costs one dot product and two lookups per cell. A frame of 100 by 46 characters takes 1.4 ms on an M2 Pro when nothing happens and 7 ms with 14 rings at once, the most it keeps.

**The agents** are followed through the session logs that Claude Code and Codex write under `~/.claude` and `~/.codex`. agent-orb only reads them. It opens no network connection and writes no files.

## Limits

- Neither log format is documented, so an update to either tool can break this. Lines it does not understand are skipped.
- Claude Code does not log that it is waiting for a permission. Until you answer, the agent shows the tool it wants to run.
- Codex support follows the format in its source code and is tested against made-up logs only.

## Development

```bash
python3 -m unittest discover tests
python3 assets/record.py    # makes the pictures above; needs Pillow and macOS
```

MIT license.

<!-- 最終更新: 2026-12-26 -->
