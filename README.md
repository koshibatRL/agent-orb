# agent-orb

A sphere for the terminal that ripples when Claude Code or Codex calls a tool, and turns to show you which agent is waiting for you.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/demo-dark.webp">
    <img src="assets/demo-light.webp" width="560" alt="A sphere made of characters turning in a terminal. Rings of denser characters spread from numbered points on it, and a list below says what agents 1, 2 and 3 are doing.">
  </picture>
</p>

```bash
curl -fsSL https://raw.githubusercontent.com/koshibatRL/agent-orb/main/agent-orb -o agent-orb
chmod +x agent-orb
./agent-orb --demo
```

Without options it follows your own agents. Put the file on your `PATH` to call it as `agent-orb`. With uv, one command is enough:

```bash
uvx --from git+https://github.com/koshibatRL/agent-orb agent-orb --demo
```

It is one Python file with no dependencies, for Python 3.9 or later on macOS and Linux. It only reads the agents' session logs. It opens no network connection and writes no files.

## Reading the sphere

Each agent has a numbered spot, and its subagents land around it. When an agent calls a tool, a drop falls there and a ring runs outwards. Reading a file makes a faint ring, editing one a stronger ring, and your own prompts the strongest. A failed call makes a dip instead of a crest (Claude Code only). Each ring runs to the far side and closes up at the opposite point, so a call on the back shows on the front within about two seconds.

When an agent finishes its turn or asks a question, the sphere turns that agent's number to the front, stops there and taps on it. A finished agent leaves after ten minutes if you do not reply. One with an open question stays for four hours.

The color shows how much the agents have written today. The sphere is coated with 300 nm of silicon nitride, and every 1,000 output tokens etch away one nanometer. A new wafer starts at zero and at midnight.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/film-dark.webp">
    <img src="assets/film-light.webp" width="100%" alt="Five spheres with film from 300 nm down to 0 nm: green and brown, blue and violet, olive and teal, blue and red, and grey.">
  </picture>
</p>

The film is uneven by up to about 70 nm, so one sphere shows several neighboring colors. The number is the nominal thickness.

The hues are computed from the interference between light reflected at the top and at the bottom of the film, the effect behind the color charts used to judge film thickness. The refractive indices are measured ones, from Philipp (1973) for the nitride and Green (2008) for the silicon below it. Only the hue comes from the physics. Brightness follows the shading, and saturation is evened out so the characters stay readable.

## Using it

| Command | What it does |
|:--|:--|
| `agent-orb` | follow the agents running now |
| `agent-orb --replay [DAY]` | play a day back in a minute, with silences cut short; `DAY` is `today`, `yesterday` or `YYYY-MM-DD` |
| `agent-orb --demo` | made-up agents |
| `agent-orb --once` | print a single frame |
| `agent-orb --green` | one green instead of the film colors |
| `agent-orb --theme light` | for a light background that is not detected (or `dark`) |

Click the sphere to make a wave and scroll to spin it. `p` switches the palette, `r` replays today, `d` turns the demo on and off, `?` shows the keys and `q` quits.

The bottom line shows the film, today's tokens, messages and calls, and the CPU and memory in use. Those two come from `ps`, `vm_stat` and `sysctl` on macOS and from `/proc` on Linux.

Without true color it uses 256 colors, and it respects `NO_COLOR`.

## How it works

**The waves** are sums of the Legendre polynomials P₁ to P₄₁, the modes of a sphere that are symmetric about the point of impact. At a given age a wave depends only on the angle from that point, so one table serves every drop. Wavefronts are drawn with `-`, `/`, `|` or `\`, whichever is closest to the direction of the ring.

**The sphere** turns about a fixed axis, so everything that depends on a cell's position is computed once per window size. Turning is an offset into a table of the surface, and a drop costs one dot product and two lookups per cell. Drawing a window of 100 by 46 characters takes about 2 ms on an M2 Pro when nothing happens and 10 ms with 14 rings, the maximum.

**The agents** are read from the session logs that Claude Code and Codex write under `~/.claude` and `~/.codex`.

## Limits

- Neither log format is documented, so an update to either tool can break this. Lines it does not understand are skipped.
- Claude Code does not log that it is waiting for a permission, so the sphere cannot turn to that agent. The list shows the tool it wants to run.
- An agent whose log is silent for 30 minutes leaves the sphere, even if a long command is still running.
- Codex support follows the format in its source code and is tested against made-up logs only.

## Development

```bash
python3 -m unittest discover tests
python3 assets/record.py    # makes the pictures above; needs Pillow and macOS
```

MIT license.

<!-- 最終更新: 2026-12-26 -->
