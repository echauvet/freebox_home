"""Generate the README diagrams (docs/images/*.svg).

Run from the repository root: ``python docs/images/make_svgs.py docs/images``.
The request counts come from the default polling intervals of each version.
"""  # noqa: INP001 - a standalone script, not a package

from pathlib import Path
import sys

OUT = Path(sys.argv[1])
OUT.mkdir(parents=True, exist_ok=True)

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"

# Light / dark tokens (reference palette); the SVG follows the reader's theme.
STYLE = f"""
<style>
  svg {{ font-family: {FONT}; }}
  .surface {{ fill: #ffffff; stroke: #d0d7de; }}
  .ink {{ fill: #191919; }}
  .ink2 {{ fill: #666666; }}
  .grid {{ stroke: #e6e6e6; }}
  .s1 {{ fill: #257de0; }} .s2 {{ fill: #f47230; }} .s3 {{ fill: #00b894; }}
  .s4 {{ fill: #f2a600; }} .s5 {{ fill: #ee7fac; }}
  .gap {{ stroke: #ffffff; }}
  .box {{ fill: #f6f8fa; stroke: #8c959f; }}
  .edge {{ stroke: #8c959f; fill: none; }}
  .arrow {{ fill: #8c959f; }}
  .good {{ fill: #e8f7ea; stroke: #0aac23; }}
  .serious {{ fill: #fdeee6; stroke: #f18a59; }}
  .warn {{ fill: #fff6e0; stroke: #f2a600; }}
  @media (prefers-color-scheme: dark) {{
    .surface {{ fill: #191919; stroke: #3d444d; }}
    .ink {{ fill: #efefef; }}
    .ink2 {{ fill: #9c9c9c; }}
    .grid {{ stroke: #333333; }}
    .s1 {{ fill: #338ced; }} .s2 {{ fill: #e76624; }} .s3 {{ fill: #00a888; }}
    .s4 {{ fill: #d28e05; }} .s5 {{ fill: #e24d8b; }}
    .gap {{ stroke: #191919; }}
    .box {{ fill: #22272e; stroke: #768390; }}
    .edge {{ stroke: #768390; }}
    .arrow {{ fill: #768390; }}
    .good {{ fill: #13301a; stroke: #0aac23; }}
    .serious {{ fill: #3a2116; stroke: #f18a59; }}
    .warn {{ fill: #3a2e10; stroke: #d28e05; }}
  }}
</style>
"""


def text(
    x: float,
    y: float,
    s: str,
    cls: str = "ink",
    size: float = 13,
    anchor: str = "start",
    weight: str = "normal",
) -> str:
    """One SVG text element."""
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" font-size="{size}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{s}</text>'
    )


# ------------------------------------------------------------- requests chart
# Requests per hour, alarm with sensors, defaults, presence pushed, no LAN port
# traffic sensor. Computed from the polling intervals of each version.
SEGMENTS = [
    ("Home automation list", "s1"),
    ("Alarm detail", "s2"),
    ("Box state", "s3"),
    ("LAN ports", "s4"),
    ("Devices, calls, Wi-Fi, disks", "s5"),
]
ROWS = [
    ("2.0.0", [720, 720, 120, 60, 34]),
    ("2.1.0", [360, 120, 60, 30, 34]),
]

W, H = 760, 300
x0, plot_w, vmax = 80, 540, 1700
scale = plot_w / vmax
bar_h, row_gap, top = 34, 26, 84

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
    f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d" font-family="{FONT}">',
    '<title id="t">Requests sent to the Freebox per hour</title>',
    '<desc id="d">Version 2.0.0: 1,654 requests an hour (home automation list '
    "720, alarm detail 720, box state 120, LAN ports 60, devices, calls, Wi-Fi "
    "and disks 34). Version 2.1.0: 604 an hour (360, 120, 60, 30, 34), "
    "64 % fewer.</desc>",
    STYLE,
    f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" class="surface"/>',
    text(24, 34, "Requests sent to the box per hour", size=17, weight="600"),
    text(
        24,
        56,
        "Alarm with sensors, default options, device presence pushed by the box",
        cls="ink2",
        size=12.5,
    ),
]
# Recessive grid
for v in range(0, 1800, 500):
    gx = x0 + v * scale
    parts.append(
        f'<line x1="{gx:.1f}" y1="{top - 8}" x2="{gx:.1f}" '
        f'y2="{top + 2 * bar_h + row_gap + 8}" class="grid" stroke-width="1"/>'
    )
    parts.append(
        text(
            gx,
            top + 2 * bar_h + row_gap + 24,
            f"{v:,}",
            cls="ink2",
            size=11,
            anchor="middle",
        )
    )

for i, (label, values) in enumerate(ROWS):
    y = top + i * (bar_h + row_gap)
    parts.append(
        text(x0 - 12, y + bar_h / 2 + 5, label, size=14, anchor="end", weight="600")
    )
    x: float = x0
    total = sum(values)
    for j, value in enumerate(values):
        w = value * scale
        cls = SEGMENTS[j][1]
        last = j == len(values) - 1
        if last:
            # Rounded data end (4 px), square at the stack join
            r = 4
            parts.append(
                f'<path class="{cls}" d="M{x:.1f},{y} h{w - r:.1f} '
                f"a{r},{r} 0 0 1 {r},{r} v{bar_h - 2 * r} "
                f'a{r},{r} 0 0 1 -{r},{r} h-{w - r:.1f} z"/>'
            )
        else:
            parts.append(
                f'<rect class="{cls}" x="{x:.1f}" y="{y}" width="{w:.1f}" height="{bar_h}"/>'
            )
        # 2 px surface gap between segments
        if j:
            parts.append(
                f'<line class="gap" x1="{x:.1f}" y1="{y}" x2="{x:.1f}" '
                f'y2="{y + bar_h}" stroke-width="2"/>'
            )
        x += w
    note = f"{total:,}" if i == 0 else f"{total:,}  (−64 %)"
    parts.append(text(x + 10, y + bar_h / 2 + 5, note, size=14, weight="600"))

# Legend, with both values: identity never relies on color alone
ly = top + 2 * bar_h + row_gap + 52
cols = [24, 400]
for j, (name, cls) in enumerate(SEGMENTS):
    lx = cols[j % 2]
    yy = ly + (j // 2) * 22
    v_old, v_new = ROWS[0][1][j], ROWS[1][1][j]
    parts.append(
        f'<rect class="{cls}" x="{lx}" y="{yy - 10}" width="12" height="12" rx="2"/>'
    )
    parts.append(text(lx + 18, yy, f"{name}", size=12.5))
    parts.append(
        text(lx + 330, yy, f"{v_old} → {v_new}", cls="ink2", size=12.5, anchor="end")
    )
parts.append("</svg>")
(OUT / "requests-per-hour.svg").write_text("\n".join(parts) + "\n", encoding="utf-8")


# ----------------------------------------------------- io-homecontrol watchdog
# One column of steps and checks; each check sends its outcome to the right.
W2, H2 = 760, 640


def node(
    x: float,
    y: float,
    w: float,
    h: float,
    lines: list[str],
    cls: str = "box",
    rx: float = 8,
) -> list[str]:
    """A rounded box with centred lines, the first one bold."""
    out = [
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" '
        f'class="{cls}" stroke-width="1.5"/>'
    ]
    n = len(lines)
    for k, line in enumerate(lines):
        ty = y + h / 2 + (k - (n - 1) / 2) * 18 + 5
        weight = "600" if k == 0 else "normal"
        out.append(text(x + w / 2, ty, line, size=13, anchor="middle", weight=weight))
    return out


def diamond(cx: float, cy: float, w: float, h: float, lines: list[str]) -> list[str]:
    """A decision diamond with centred lines."""
    pts = f"{cx},{cy - h / 2} {cx + w / 2},{cy} {cx},{cy + h / 2} {cx - w / 2},{cy}"
    out = [f'<polygon points="{pts}" class="box" stroke-width="1.5"/>']
    n = len(lines)
    for k, line in enumerate(lines):
        ty = cy + (k - (n - 1) / 2) * 17 + 5
        out.append(text(cx, ty, line, size=12.5, anchor="middle"))
    return out


def arrow(
    x1: float, y1: float, x2: float, y2: float, label: str | None = None
) -> list[str]:
    """A straight arrow, vertical or horizontal, with an optional label."""
    out = [
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" class="edge" stroke-width="1.5"/>'
    ]
    if x1 == x2:
        tri = f"{x2},{y2} {x2 - 5},{y2 - 9} {x2 + 5},{y2 - 9}"
        if label:
            out.append(
                text(
                    x1 + 10, (y1 + y2) / 2 + 5, label, cls="ink2", size=12, weight="600"
                )
            )
    else:
        tri = f"{x2},{y2} {x2 - 9},{y2 - 5} {x2 - 9},{y2 + 5}"
        if label:
            out.append(
                text(
                    (x1 + x2) / 2,
                    y1 - 8,
                    label,
                    cls="ink2",
                    size=12,
                    anchor="middle",
                    weight="600",
                )
            )
    out.append(f'<polygon points="{tri}" class="arrow"/>')
    return out


cx, bw = 210, 300  # main column centre and box width
dw, dh = 250, 86  # check size
ox, ow, oh = 450, 280, 58  # outcome boxes

p = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W2}" height="{H2}" '
    f'viewBox="0 0 {W2} {H2}" role="img" aria-labelledby="t2 d2" font-family="{FONT}">',
    '<title id="t2">How a hung io-homecontrol stack is detected</title>',
    '<desc id="d2">A shutter not at its target is told to move and followed. '
    "If it moves, the radio is fine and any issue is cleared. If it never moves, "
    "a failure is recorded; a first failure only waits for the next move. A "
    "second failure in a row within an hour means the radio stack is hung: with "
    "the option on and the box up for 6 hours or more, the box is rebooted and "
    "a repair issue says so; otherwise a repair issue advises a reboot.</desc>",
    STYLE,
    f'<rect x="0.5" y="0.5" width="{W2 - 1}" height="{H2 - 1}" rx="8" class="surface"/>',
    text(24, 34, "Reboot when io-homecontrol hangs", size=17, weight="600"),
    text(
        24,
        56,
        "What happens after each move asked of an io-homecontrol shutter",
        cls="ink2",
        size=12.5,
    ),
]
y = 80
p += node(cx - bw / 2, y, bw, 52, ["Shutter told to move", "not already at its target"])
p += arrow(cx, y + 52, cx, y + 76)
y += 76
p += node(cx - bw / 2, y, bw, 52, ["Followed every 3 s", "for up to 60 s"])
p += arrow(cx, y + 52, cx, y + 76)
checks = [
    (["Did it move?"], "yes", ["Radio fine", "failures and issue cleared"], "good"),
    (
        ["Second failure in a row", "within an hour?"],
        "no",
        ["Failure recorded", "wait for the next move"],
        "box",
    ),
    (
        ["Option on, box up", "for 6 hours or more?"],
        "yes",
        ["Box rebooted", "and a repair issue says so"],
        "serious",
    ),
]
cy = y + 76 + dh / 2
for k, (question, branch, outcome, cls) in enumerate(checks):
    p += diamond(cx, cy, dw, dh, question)
    p += arrow(cx + dw / 2, cy, ox, cy, branch)
    p += node(ox, cy - oh / 2, ow, oh, outcome, cls=cls)
    down = "no" if branch == "yes" else "yes"
    if k < len(checks) - 1:
        p += arrow(cx, cy + dh / 2, cx, cy + dh / 2 + 30, down)
        cy += dh + 30
    else:
        p += arrow(cx, cy + dh / 2, cx, cy + dh / 2 + 30, down)
        p += node(
            cx - bw / 2,
            cy + dh / 2 + 30,
            bw,
            oh,
            ["Repair issue", "advises to reboot the box"],
            cls="warn",
        )
p.append("</svg>")
(OUT / "io-homecontrol-watchdog.svg").write_text("\n".join(p) + "\n", encoding="utf-8")
