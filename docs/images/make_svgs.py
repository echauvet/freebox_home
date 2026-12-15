"""Generate the README diagrams (docs/images/*.svg).

Run from the repository root: ``python docs/images/make_svgs.py docs/images``.
Each image is also written in French (``*.fr.svg``) for README.md (French, the default;
README.en.md uses the English ones).
The request counts come from the default polling intervals of each version.
"""  # noqa: INP001 - a standalone script, not a package

from pathlib import Path
import re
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
  .bad {{ fill: #fdecec; stroke: #d1242f; }}
  .icon {{ stroke: #257de0; fill: none; }}
  .dot {{ fill: #257de0; }}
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
    .bad {{ fill: #3b1a1c; stroke: #f85149; }}
    .icon {{ stroke: #338ced; }}
    .dot {{ fill: #338ced; }}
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
    ("3.3.3", [360, 60, 60, 30, 34]),  # alarm detail every 60 s
]

W, H = 760, 300
x0, plot_w, vmax = 80, 520, 1700
scale = plot_w / vmax
bar_h, row_gap, top = 34, 26, 84

parts = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
    f'viewBox="0 0 {W} {H}" role="img" aria-labelledby="t d" font-family="{FONT}">',
    '<title id="t">Requests sent to the Freebox per hour</title>',
    '<desc id="d">Version 2.0.0: 1,654 requests an hour (home automation list '
    "720, alarm detail 720, box state 120, LAN ports 60, devices, calls, Wi-Fi "
    "and disks 34). Version 3.3.3: 544 an hour (360, 60, 60, 30, 34), 67 % "
    "fewer.</desc>",
    STYLE,
    f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="8" class="surface"/>',
    text(24, 34, "Requests sent to the box per hour", size=17, weight="600"),
    text(
        24,
        56,
        "Alarm with sensors, default options, device presence pushed by the box;"
        " alarm detail every 60 s since 3.3.3",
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
    note = f"{total:,}" if i == 0 else f"{total:,}  (−67 % vs 2.0.0)"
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


def left_arrow(x1: float, x2: float, y: float) -> list[str]:
    """A horizontal arrow pointing left, from x1 to x2 (x2 < x1)."""
    tri = f"{x2},{y} {x2 + 9},{y - 5} {x2 + 9},{y + 5}"
    return [
        f'<line x1="{x1}" y1="{y}" x2="{x2 + 4}" y2="{y}" class="edge" stroke-width="1.5"/>',
        f'<polygon points="{tri}" class="arrow"/>',
    ]


# ------------------------------------------------------------- update flow
# What the box pushes and what is polled, one request at a time.
W3, H3 = 760, 420
LANES = [
    ("Alarm, sensors, keyfobs", "10 s"),
    ("Alarm state", "60 s"),
    ("Box state, LAN ports", "2 min"),
    ("Missed calls, Wi-Fi", "5 min"),
    ("Connected devices (safety net)", "10 min"),
    ("Disks", "30 min"),
]
q = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W3}" height="{H3}" '
    f'viewBox="0 0 {W3} {H3}" role="img" aria-labelledby="t3 d3" font-family="{FONT}">',
    '<title id="t3">How Home Assistant and the Freebox exchange data</title>',
    '<desc id="d3">The Freebox pushes device presence and, when it offers them, '
    "home automation events over one WebSocket. Everything else is polled through "
    "one queue, one request at a time: alarm and sensors every 10 s, alarm state "
    "every 60 s, box state and LAN ports every 2 min, missed calls and Wi-Fi every "
    "5 min, the full device list every 10 min as a safety net, disks every 30 min. "
    "After a command, the device is followed every 3 s for up to 60 s.</desc>",
    STYLE,
    f'<rect x="0.5" y="0.5" width="{W3 - 1}" height="{H3 - 1}" rx="8" class="surface"/>',
    text(24, 34, "How updates reach Home Assistant", size=17, weight="600"),
    text(
        24,
        56,
        "Pushed when the box offers it, otherwise polled at its own rate, never in a burst",
        cls="ink2",
        size=12.5,
    ),
]
top3, side_w, side_h = 84, 150, 300
q += node(
    24, top3, side_w, side_h, ["Home Assistant", "entities updated", "only on change"]
)
q += node(W3 - 24 - side_w, top3, side_w, side_h, ["Freebox", "server"])
mid_l, mid_r = 24 + side_w, W3 - 24 - side_w
# Pushed
q += left_arrow(mid_r, mid_l, top3 + 34)
q.append(
    text(
        (mid_l + mid_r) / 2,
        top3 + 24,
        "Pushed over one WebSocket",
        size=13,
        anchor="middle",
        weight="600",
    )
)
q.append(
    text(
        (mid_l + mid_r) / 2,
        top3 + 54,
        "device presence, home events when offered",
        cls="ink2",
        size=12,
        anchor="middle",
    )
)
# Polled queue
qx, qy, qw = mid_l + 26, top3 + 78, mid_r - mid_l - 52
qh = 34 + 24 * len(LANES)
q.append(
    f'<rect x="{qx}" y="{qy}" width="{qw}" height="{qh}" rx="8" class="box" '
    'stroke-width="1.5"/>'
)
q.append(text(qx + 14, qy + 22, "Polled, one request at a time", size=13, weight="600"))
for k, (name, every) in enumerate(LANES):
    ly = qy + 48 + 24 * k
    q.append(text(qx + 14, ly, name, size=12.5))
    q.append(
        text(qx + qw - 14, ly, every, cls="ink2", size=12.5, anchor="end", weight="600")
    )
q += arrow(qx + qw, qy + qh / 2, mid_r, qy + qh / 2)
q += left_arrow(qx, mid_l, qy + qh / 2 + 18)
q += arrow(mid_l, qy + qh / 2 - 18, qx, qy + qh / 2 - 18)
# Follow-up after a command
fy = qy + qh + 26
q.append(
    text(
        (mid_l + mid_r) / 2,
        fy,
        "After a command: the device is followed",
        cls="ink2",
        size=12,
        anchor="middle",
    )
)
q.append(
    text(
        (mid_l + mid_r) / 2,
        fy + 17,
        "every 3 s, for up to 60 s",
        cls="ink2",
        size=12,
        anchor="middle",
    )
)
q.append("</svg>")
(OUT / "update-flow.svg").write_text("\n".join(q) + "\n", encoding="utf-8")


# ---------------------------------------------------------- supported boxes
def _gradient(gid: str, *stops: str) -> str:
    """Vertical linear gradient, stops spread evenly from top to bottom."""
    last = max(len(stops) - 1, 1)
    return (
        f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
        + "".join(
            f'<stop offset="{i / last:.2f}" stop-color="{color}"/>'
            for i, color in enumerate(stops)
        )
        + "</linearGradient>"
    )


def _digits(x: float, y: float, value: str, color: str, size: float = 9) -> str:
    """Digits of a box clock display."""
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="700" fill="{color}" '
        f'font-family="monospace">{value}</text>'
    )


def _display(x: float, y: float, w: float, h: float, *lines: tuple[str, str]) -> str:
    """Dark front display, each line (text, colour) in a clock-like font."""
    parts = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="#121214"/>']
    size = min(11.0, (h - 4) / max(len(lines), 1))
    for i, (value, color) in enumerate(lines):
        parts.append(_digits(x + 6, y + 3 + size * (i + 0.85), value, color, size))
    return "".join(parts)


def _shine(x1: float, x2: float, y: float) -> str:
    """Light catching the front top edge."""
    return (
        f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#ffffff" '
        'stroke-opacity="0.45" stroke-width="1"/>'
    )


# Each box drawn around (0, 0), the middle of the ground line, at most 150 x 96,
# all the same way: seen from the front and slightly above, light top face,
# darker front face, thin outline. Inspired by the real shapes and colours, with
# no logo or brand name.
BOX_DRAWINGS = {
    # White pebble, black strip with a round key on top
    "ultra": [
        _gradient("ultra-top", "#ffffff", "#e6e8eb"),
        _gradient("ultra-front", "#d9dbde", "#a4a7ac"),
        '<path d="M-48 -34 H48 A20 13 0 0 1 48 -8 H-48 A20 13 0 0 1 -48 -34 Z" '
        'fill="url(#ultra-front)" stroke="#9b9ea3"/>',
        '<rect x="-68" y="-39" width="136" height="18" fill="url(#ultra-front)"/>',
        '<path d="M-68 -39 V-21 M68 -39 V-21" stroke="#9b9ea3"/>',
        '<path d="M-48 -52 H48 A20 13 0 0 1 48 -26 H-48 A20 13 0 0 1 -48 -52 Z" '
        'fill="url(#ultra-top)" stroke="#b9bcc0"/>',
        '<rect x="-12" y="-44" width="40" height="10" rx="5" fill="#1c1c1e"/>',
        '<circle cx="24" cy="-39" r="6.5" fill="#2b2b2e" stroke="#5a5a5f"/>',
    ],
    # White rounded triangle, amber dot clock shining through the front band
    "delta": [
        _gradient("delta-top", "#ffffff", "#e9eaec"),
        _gradient("delta-front", "#f1f2f3", "#c3c5c9"),
        '<path d="M-67 -45 V-18 C-67 -10 -63 -7 -56 -7 H56 C63 -7 67 -10 67 -18 '
        'V-45 C68 -41 64 -39 57 -39 H-57 C-64 -39 -68 -41 -67 -45 Z" '
        'fill="url(#delta-front)" stroke="#a9acb0"/>',
        '<path d="M-57 -39 H57 C70 -39 70 -49 58 -54 C40 -62 20 -72 2 -72 '
        'C-18 -72 -40 -62 -58 -54 C-70 -49 -70 -39 -57 -39 Z" fill="url(#delta-top)" '
        'stroke="#b9bcc0" stroke-linejoin="round"/>',
        '<text x="-52" y="-16" font-size="16" font-weight="700" fill="#f0a24f" '
        'font-family="monospace" letter-spacing="2" stroke="#f3f4f5" '
        'stroke-width="0.9" stroke-dasharray="1.2 1.2">12:44</text>',
    ],
    # Light grey disc, small black display on top, a light on the front
    "pop": [
        _gradient("pop-top", "#f6f5f3", "#d9d6d1"),
        _gradient("pop-front", "#cbc8c2", "#8e8b85"),
        '<path d="M-64 -38 V-20 A64 13 0 0 0 64 -20 V-38 Z" fill="url(#pop-front)" '
        'stroke="#86837d"/>',
        '<ellipse cx="0" cy="-38" rx="64" ry="13" fill="url(#pop-top)" stroke="#b5b2ac"/>',
        '<rect x="-4" y="-44" width="38" height="9" rx="4.5" fill="#1c1c1e"/>',
        '<circle cx="0" cy="-12" r="1.6" fill="#ffffff"/>',
    ],
    # Black upright slab on a ring stand, yellow clock on the front
    "revolution": [
        _gradient("rev-top", "#6a6a70", "#4a4a50"),
        _gradient("rev-front", "#3a3a3e", "#111113"),
        '<ellipse cx="0" cy="-11" rx="30" ry="6" fill="none" stroke="#a3a7ad" '
        'stroke-width="3"/>',
        '<path d="M-18 -84 L-12 -92 H12 L18 -84 Z" fill="url(#rev-top)" '
        'stroke="#2a2a2e" stroke-linejoin="round"/>',
        '<rect x="-18" y="-84" width="36" height="70" rx="2" fill="url(#rev-front)" '
        'stroke="#2a2a2e"/>',
        _shine(-16, 16, -83),
        _display(-11, -62, 22, 26, ("11", "#f2c200"), ("42", "#f2c200")),
        '<circle cx="0" cy="-20" r="1.6" fill="#e5484d"/>',
    ],
    # Flat black box, yellow clock on the left, arrow keys
    "mini-4k": [
        _gradient("mini-top", "#4a4a4f", "#323236"),
        _gradient("mini-front", "#26262a", "#0b0b0c"),
        '<path d="M-66 -38 L-58 -48 H58 L66 -38 Z" fill="url(#mini-top)" '
        'stroke="#1e1e21" stroke-linejoin="round"/>',
        '<rect x="-66" y="-38" width="132" height="32" rx="3" fill="url(#mini-front)" '
        'stroke="#1e1e21"/>',
        _shine(-64, 64, -37),
        _display(-58, -33, 26, 22, ("13", "#f2c200"), ("37", "#f2c200")),
        '<circle cx="6" cy="-22" r="7" fill="none" stroke="#77777c" stroke-width="1.2"/>',
        '<circle cx="6" cy="-22" r="1.5" fill="#77777c"/>',
    ],
    # Brushed silver box, clock display on the front
    "one": [
        _gradient("one-top", "#fbfcfd", "#e0e3e6"),
        _gradient("one-front", "#e8eaed", "#a9adb2"),
        '<path d="M-66 -40 L-58 -50 H58 L66 -40 Z" fill="url(#one-top)" '
        'stroke="#a7abb0" stroke-linejoin="round"/>',
        '<rect x="-66" y="-40" width="132" height="34" rx="6" fill="url(#one-front)" '
        'stroke="#9a9ea4"/>',
        _shine(-62, 62, -39),
        _display(-40, -34, 64, 22, ("13", "#f26d6d"), ("37", "#f6f6f6")),
    ],
}

# One card per box: its drawing, what tells it apart and what the integration
# offers on it.
# (name, year, model id, hints, Freebox Home, model-specific features, drawing)
BOXES = [
    ("Freebox Ultra", "2024", "fbxgw9-r1", ["Wi-Fi 7"], False, [], "ultra"),
    (
        "Freebox Delta",
        "2018",
        "fbxgw7-r1",
        ["Wi-Fi 5"],
        True,
        [("4G aggregation", True), ("Player control", True)],
        "delta",
    ),
    (
        "Freebox Pop",
        "2020",
        "fbxgw8-r1",
        ["Wi-Fi 5, 6 or 7"],
        False,
        [("Player control", True)],
        "pop",
    ),
    (
        "Freebox Revolution",
        "2010",
        "fbxgw-r…/full",
        ["Wi-Fi 4, 5 from r3"],
        False,
        [("LCD screen brightness", True), ("4G aggregation", False)],
        "revolution",
    ),
    (
        "Freebox Mini 4K",
        "2015",
        "fbxgw-r…/mini",
        ["Wi-Fi 4, 5 on r2"],
        False,
        [],
        "mini-4k",
    ),
    ("Freebox One", "2018", "fbxgw-r…/one", ["Wi-Fi 4"], False, [], "one"),
]
COLS4, ch4 = 3, 342
W4, H4 = 760, 76 + 2 * ch4 + 16 + 24
gap4 = 16
cw = (W4 - 48 - (COLS4 - 1) * gap4) / COLS4
c = [
    f'<svg xmlns="http://www.w3.org/2000/svg" width="{W4}" height="{H4}" '
    f'viewBox="0 0 {W4} {H4}" role="img" aria-labelledby="t4 d4" font-family="{FONT}">',
    '<title id="t4">Supported Freebox servers</title>',
    '<desc id="d4">Freebox Delta (2018, model fbxgw7): router, network, storage '
    "and Freebox Home. Freebox Ultra (2024, fbxgw9), Freebox Pop (2020, "
    "fbxgw8), Freebox Revolution (2010, fbxgw-r…/full), Freebox Mini 4K (2015, "
    "fbxgw-r…/mini) and Freebox One (2018, fbxgw-r…/one): router, network and "
    "storage, no home automation. Every model: Wi-Fi networks, parental filters, "
    "port forwards, shares, downloads and Wake-on-LAN. Delta: 4G aggregation and "
    "Player control. Pop: Player control. Revolution: LCD screen brightness, no 4G "
    "aggregation.</desc>",
    STYLE,
    '<defs><radialGradient id="shadow"><stop offset="0" stop-color="#000" '
    'stop-opacity="0.28"/><stop offset="1" stop-color="#000" stop-opacity="0"/>'
    "</radialGradient></defs>",
    f'<rect x="0.5" y="0.5" width="{W4 - 1}" height="{H4 - 1}" rx="8" class="surface"/>',
    text(24, 34, "Supported Freebox servers", size=17, weight="600"),
    text(
        24,
        56,
        "The name shown in Freebox OS, the Freebox app and Home Assistant",
        cls="ink2",
        size=12.5,
    ),
]
for k, (name, year, model, hints, home, extras, drawing) in enumerate(BOXES):
    bx = 24 + (k % COLS4) * (cw + gap4)
    by = 76 + (k // COLS4) * (ch4 + gap4)
    c.append(
        f'<rect x="{bx}" y="{by}" width="{cw}" height="{ch4}" rx="10" class="box" '
        'stroke-width="1.5"/>'
    )
    # Drawing (150 x 96, standing on the ground line) over a ground shadow
    sx, sy = bx + cw / 2, by + 104
    c.append(f'<ellipse cx="{sx}" cy="{sy}" rx="74" ry="5" fill="url(#shadow)"/>')
    c.append(f'<g transform="translate({sx:.1f},{sy})">')
    c.extend(BOX_DRAWINGS[drawing])
    c.append("</g>")
    c.append(text(bx + cw / 2, by + 122, name, size=14, anchor="middle", weight="600"))
    c.append(
        text(
            bx + cw / 2,
            by + 140,
            f"{year} · {model}",
            cls="ink2",
            size=12,
            anchor="middle",
        )
    )
    for h, hint in enumerate(hints):
        c.append(
            text(
                bx + cw / 2,
                by + 158 + 16 * h,
                hint,
                cls="ink2",
                size=12,
                anchor="middle",
            )
        )
    rows = [
        ("Router, network, storage", True),
        ("Freebox Home", home),
        ("Wi-Fi, parental control", True),
        ("Port forwards, Wake-on-LAN", True),
        ("Shares, downloads", True),
        *extras,
    ]
    for r, (label, ok) in enumerate(rows):
        ry = by + 186 + 24 * r
        cls = "good" if ok else "bad"
        c.append(
            f'<rect x="{bx + 12}" y="{ry - 15}" width="{cw - 24}" height="21" '
            f'rx="10" class="{cls}" stroke-width="1"/>'
        )
        shown = f"✓ {label}" if ok else f"✗ {label}"
        c.append(text(bx + cw / 2, ry, shown, size=11.5, anchor="middle"))
c.append("</svg>")
(OUT / "supported-boxes.svg").write_text("\n".join(c) + "\n", encoding="utf-8")


def svg_open(w: int, h: int, tid: str, title: str, desc: str) -> list[str]:
    """Start of an SVG on its themed surface."""
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-labelledby="{tid} {tid}d" '
        f'font-family="{FONT}">',
        f'<title id="{tid}">{title}</title>',
        f'<desc id="{tid}d">{desc}</desc>',
        STYLE,
        f'<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" class="surface"/>',
    ]


def icon(kind: str, cx: float, cy: float) -> list[str]:
    """A line icon about 40 px wide, centred on (cx, cy)."""
    a = 'class="icon" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"'
    if kind == "presence":  # signal arcs over a dot
        return [
            f'<path {a} d="M{cx - 18},{cy - 4} a26,26 0 0 1 36,0"/>',
            f'<path {a} d="M{cx - 11},{cy + 3} a16,16 0 0 1 22,0"/>',
            f'<circle cx="{cx}" cy="{cy + 11}" r="3.5" class="dot"/>',
        ]
    if kind == "alarm":  # shield with a check
        return [
            f'<path {a} d="M{cx},{cy - 18} l15,6 v9 c0,10 -7,17 -15,21 '
            f'c-8,-4 -15,-11 -15,-21 v-9 z"/>',
            f'<path {a} d="M{cx - 7},{cy} l5,5 l9,-10"/>',
        ]
    if kind == "shutter":  # window with slats, half closed
        out = [f'<rect {a} x="{cx - 17}" y="{cy - 18}" width="34" height="36" rx="3"/>']
        out += [
            f'<line {a} x1="{cx - 17}" y1="{cy - 18 + 6 * k}" x2="{cx + 17}" '
            f'y2="{cy - 18 + 6 * k}"/>'
            for k in range(1, 4)
        ]
        return out
    if kind == "router":  # box with rising bars
        return [
            f'<rect {a} x="{cx - 19}" y="{cy + 4}" width="38" height="14" rx="3"/>',
            f'<circle cx="{cx + 11}" cy="{cy + 11}" r="2.5" class="dot"/>',
            f'<line {a} x1="{cx - 10}" y1="{cy - 2}" x2="{cx - 10}" y2="{cy - 8}"/>',
            f'<line {a} x1="{cx}" y1="{cy - 2}" x2="{cx}" y2="{cy - 14}"/>',
            f'<line {a} x1="{cx + 10}" y1="{cy - 2}" x2="{cx + 10}" y2="{cy - 20}"/>',
        ]
    # heal: circular arrow around a heart beat
    return [
        f'<path {a} d="M{cx + 16},{cy - 6} a17,17 0 1 0 1,12"/>',
        f'<path {a} d="M{cx + 18},{cy - 17} v11 h-11"/>',
        f'<path {a} d="M{cx - 10},{cy + 1} h5 l3,-6 l4,11 l3,-5 h5"/>',
    ]


# ------------------------------------------------------------------ highlights
TILES = [
    ("presence", "Presence", ["Devices pushed", "in real time"]),
    ("alarm", "Alarm", ["Arm, disarm,", "sensors, keyfobs"]),
    ("shutter", "Shutters, cameras", ["io-homecontrol, RTS,", "streams"]),
    ("router", "Router", ["Connection, ports,", "disks, Wi-Fi, calls"]),
    ("heal", "Self-healing", ["Reboots the box when", "io-homecontrol hangs"]),
]
W5, H5, tw, tg = 760, 176, 136, 10
h5 = svg_open(
    W5,
    H5,
    "t5",
    "What Freebox Home brings to Home Assistant",
    "Presence of devices pushed in real time; the Freebox alarm with its sensors "
    "and keyfobs; io-homecontrol and RTS shutters and camera streams; the router: "
    "connection, ports, disks, Wi-Fi and calls; and a box rebooted on its own when "
    "io-homecontrol hangs.",
)
for k, (kind, title, lines) in enumerate(TILES):
    tx = 20 + k * (tw + tg)
    h5.append(
        f'<rect x="{tx}" y="18" width="{tw}" height="{H5 - 36}" rx="10" class="box" '
        'stroke-width="1.2"/>'
    )
    h5 += icon(kind, tx + tw / 2, 58)
    h5.append(text(tx + tw / 2, 106, title, size=14, anchor="middle", weight="600"))
    for n, line in enumerate(lines):
        h5.append(
            text(tx + tw / 2, 126 + 16 * n, line, cls="ink2", size=12, anchor="middle")
        )
h5.append("</svg>")
(OUT / "highlights.svg").write_text("\n".join(h5) + "\n", encoding="utf-8")


# ----------------------------------------------------------------- setup steps
STEPS = [
    ("Add the integration", ["Settings → Devices &amp; services", "→ Freebox Home"]),
    ("Accept on the box", ["Front panel of the Server,", "or the Freebox Connect app"]),
    ("Grant permissions", ["Freebox OS → Access", "management → Applications"]),
]
W6, H6, sw, sg = 760, 150, 212, 38
st = svg_open(
    W6,
    H6,
    "t6",
    "Setting up Freebox Home in three steps",
    "1. Add Freebox Home in Settings, Devices and services. 2. Accept the request "
    "on the front panel of the Freebox Server or in the Freebox Connect app. "
    "3. Grant the permissions in Freebox OS, Access management, Applications.",
)
for k, (title, lines) in enumerate(STEPS):
    sx = 24 + k * (sw + sg)
    st.append(
        f'<rect x="{sx}" y="22" width="{sw}" height="{H6 - 44}" rx="10" class="box" '
        'stroke-width="1.2"/>'
    )
    st.append(f'<circle cx="{sx + 30}" cy="52" r="14" class="dot"/>')
    st.append(
        f'<text x="{sx + 30}" y="57" font-size="14" font-weight="700" '
        f'text-anchor="middle" fill="#ffffff">{k + 1}</text>'
    )
    st.append(text(sx + 54, 57, title, size=14, weight="600"))
    for n, line in enumerate(lines):
        st.append(text(sx + 20, 88 + 17 * n, line, cls="ink2", size=12))
    if k < len(STEPS) - 1:
        st += arrow(sx + sw + 6, H6 / 2, sx + sw + sg - 6, H6 / 2)
st.append("</svg>")
(OUT / "setup-steps.svg").write_text("\n".join(st) + "\n", encoding="utf-8")


# ---------------------------------------------------------- architecture diagrams
architecture = svg_open(
    760,
    360,
    "t7",
    "Freebox Home architecture",
    "Home Assistant uses the Freebox Home integration, which keeps one serialized "
    "API session. REST polling and WebSocket events update one router state; "
    "change topics then update only the affected entities.",
)
architecture += [
    text(24, 34, "One session, one state, only what changed", size=17, weight="600"),
    text(
        24,
        56,
        "REST and WebSocket data converge before reaching Home Assistant",
        cls="ink2",
        size=12.5,
    ),
]

arch_boxes = [
    (24, 96, 150, 88, "Home Assistant", "Entities and services", "s1"),
    (216, 96, 150, 88, "Freebox Home", "Integration", "s2"),
    (408, 96, 150, 88, "Freebox API", "Serialized session", "s3"),
    (600, 96, 136, 88, "Freebox Server", "REST + WebSocket", "s4"),
]
for x, y, w, h, title, subtitle, cls in arch_boxes:
    architecture.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" class="box" '
        'stroke-width="1.4"/>'
    )
    architecture.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="8" rx="4" class="{cls}"/>'
    )
    architecture.append(
        text(x + w / 2, y + 43, title, size=14, anchor="middle", weight="600")
    )
    architecture.append(
        text(x + w / 2, y + 65, subtitle, cls="ink2", size=11.5, anchor="middle")
    )

architecture += arrow(174, 140, 216, 140, "commands")
architecture += arrow(366, 140, 408, 140, "API calls")
architecture += arrow(558, 140, 600, 140, "data")

for x, y, w, h, title, subtitle, cls in [
    (216, 226, 150, 88, "Router state", "Latest values", "s3"),
    (408, 226, 150, 88, "Change topics", "Only changed data", "s1"),
    (600, 226, 136, 88, "Entities", "Write state", "s5"),
]:
    architecture.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" class="box" '
        'stroke-width="1.4"/>'
    )
    architecture.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="8" rx="4" class="{cls}"/>'
    )
    architecture.append(
        text(x + w / 2, y + 43, title, size=14, anchor="middle", weight="600")
    )
    architecture.append(
        text(x + w / 2, y + 65, subtitle, cls="ink2", size=11.5, anchor="middle")
    )

architecture += arrow(483, 184, 483, 226, "snapshot")
architecture += arrow(366, 270, 408, 270, "publish")
architecture += arrow(558, 270, 600, 270, "notify")
architecture += arrow(668, 226, 99, 184, "state")
architecture.append("</svg>")
(OUT / "architecture.svg").write_text("\n".join(architecture) + "\n", encoding="utf-8")


entity_map = svg_open(
    760,
    430,
    "t8",
    "Freebox Home entity map",
    "The Freebox Server provides router, Freebox Home and network or storage "
    "data. The integration turns them into alarm, cover, camera, sensor, "
    "button, switch, tracker and LAN port entities.",
)
entity_map += [
    text(24, 34, "From the Freebox to Home Assistant", size=17, weight="600"),
    text(
        24,
        56,
        "One source of data, the right entity for every capability",
        cls="ink2",
        size=12.5,
    ),
]

entity_map.append(
    '<rect x="270" y="82" width="220" height="74" rx="14" class="good" '
    'stroke-width="1.6"/>'
)
entity_map.append(
    text(380, 112, "Freebox Server", size=17, anchor="middle", weight="700")
)
entity_map.append(
    text(
        380,
        135,
        "Router · Home · Network · Storage",
        cls="ink2",
        size=12,
        anchor="middle",
    )
)

sources = [
    (24, 194, 150, 58, "Router", "s1"),
    (205, 194, 150, 58, "Freebox Home", "s2"),
    (386, 194, 150, 58, "Network", "s3"),
    (567, 194, 169, 58, "Storage", "s4"),
]
for x, y, w, h, label, cls in sources:
    entity_map.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" class="box" '
        'stroke-width="1.3"/>'
    )
    entity_map.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="7" rx="3" class="{cls}"/>'
    )
    entity_map.append(
        text(x + w / 2, y + 37, label, size=13, anchor="middle", weight="600")
    )
    entity_map += arrow(380, 156, x + w / 2, y)

groups = [
    (24, 292, 150, 88, "Sensors", "Rates · battery · calls", "s1"),
    (205, 292, 150, 88, "Alarm &amp; covers", "Arm · move · stop", "s2"),
    (386, 292, 150, 88, "Cameras &amp; trackers", "Stream · presence", "s3"),
    (567, 292, 169, 88, "Ports &amp; storage", "Link · traffic · RAID", "s4"),
]
for x, y, w, h, title, subtitle, cls in groups:
    entity_map.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" class="box" '
        'stroke-width="1.3"/>'
    )
    entity_map.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="7" rx="3" class="{cls}"/>'
    )
    entity_map.append(
        text(x + w / 2, y + 39, title, size=13, anchor="middle", weight="600")
    )
    entity_map.append(
        text(x + w / 2, y + 62, subtitle, cls="ink2", size=11, anchor="middle")
    )

entity_map += arrow(99, 252, 99, 292)
entity_map += arrow(280, 252, 280, 292)
entity_map += arrow(461, 252, 461, 292)
entity_map += arrow(651, 252, 651, 292)
entity_map.append("</svg>")
(OUT / "entity-map.svg").write_text("\n".join(entity_map) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------- French
# README.md shows the same images in French: each English text is replaced
# as a whole, and a text that is no longer drawn fails here instead of staying
# in English.
NBSP = " "
FR: dict[str, dict[str, str]] = {
    "highlights": {
        "What Freebox Home brings to Home Assistant": (
            "Ce que Freebox Home apporte à Home Assistant"
        ),
        "Presence": "Présence",
        "Devices pushed": "Appareils poussés",
        "in real time": "en temps réel",
        "Alarm": "Alarme",
        "Arm, disarm,": "Armement, capteurs,",
        "sensors, keyfobs": "télécommandes",
        "Shutters, cameras": "Volets, caméras",
        "streams": "flux vidéo",
        "Router": "Routeur",
        "Connection, ports,": "Connexion, ports,",
        "disks, Wi-Fi, calls": "disques, Wi-Fi, appels",
        "Self-healing": "Autoréparation",
        "Reboots the box when": "Redémarre la box quand",
        "io-homecontrol hangs": "io-homecontrol bloque",
    },
    "supported-boxes": {
        "Supported Freebox servers": "Freebox compatibles",
        "The name shown in Freebox OS, the Freebox app and Home Assistant": (
            "Le nom affiché dans Freebox OS, l'application Freebox et Home Assistant"
        ),
        "Wi-Fi 5, 6 or 7": "Wi-Fi 5, 6 ou 7",
        "Wi-Fi 4, 5 from r3": "Wi-Fi 4, 5 dès la r3",
        "Wi-Fi 4, 5 on r2": "Wi-Fi 4, 5 sur la r2",
        "✓ Router, network, storage": "✓ Routeur, réseau, stockage",
        "✓ 4G aggregation": "✓ Agrégation 4G",
        "✗ 4G aggregation": "✗ Agrégation 4G",
        "✓ LCD screen brightness": "✓ Luminosité écran LCD",
        "✓ Player control": "✓ Pilotage du Player",
        "✓ Wi-Fi, parental control": "✓ Wi-Fi, contrôle parental",
        "✓ Port forwards, Wake-on-LAN": "✓ Redirections, réveil LAN",
        "✓ Shares, downloads": "✓ Partages, téléchargements",
    },
    "setup-steps": {
        "Setting up Freebox Home in three steps": (
            "Configurer Freebox Home en trois étapes"
        ),
        "Add the integration": "Ajouter l'intégration",
        "Settings → Devices &amp; services": "Paramètres → Appareils et services",
        "Accept on the box": "Accepter sur la box",
        "Front panel of the Server,": "Sur l'écran du Server,",
        "or the Freebox Connect app": "ou l'app Freebox Connect",
        "Grant permissions": "Donner les droits",
        "Freebox OS → Access": "Freebox OS → Gestion des",
        "management → Applications": "accès → Applications",
    },
    "architecture": {
        "Freebox Home architecture": "Architecture de Freebox Home",
        "One session, one state, only what changed": (
            "Une session, un état, seulement ce qui change"
        ),
        "REST and WebSocket data converge before reaching Home Assistant": (
            "Les données REST et WebSocket convergent avant Home Assistant"
        ),
        "Home Assistant": "Home Assistant",
        "Entities and services": "Entités et services",
        "Freebox Home": "Freebox Home",
        "Integration": "Intégration",
        "Freebox API": "API Freebox",
        "Serialized session": "Session sérialisée",
        "Freebox Server": "Freebox Server",
        "REST + WebSocket": "REST + WebSocket",
        "Router state": "État du routeur",
        "Latest values": "Dernières valeurs",
        "Change topics": "Topics de changement",
        "Only changed data": "Seulement les données modifiées",
        "Entities": "Entités",
        "Write state": "Écrire l'état",
        "commands": "commandes",
        "API calls": "appels API",
        "data": "données",
        "snapshot": "instantané",
        "publish": "publier",
        "notify": "notifier",
        "state": "état",
    },
    "entity-map": {
        "Freebox Home entity map": "Carte des entités Freebox Home",
        "From the Freebox to Home Assistant": "De la Freebox à Home Assistant",
        "One source of data, the right entity for every capability": (
            "Une source de données, la bonne entité pour chaque fonctionnalité"
        ),
        "Freebox Server": "Freebox Server",
        "Router · Home · Network · Storage": "Routeur · Domotique · Réseau · Stockage",
        "Router": "Routeur",
        "Freebox Home": "Freebox Home",
        "Network": "Réseau",
        "Storage": "Stockage",
        "Sensors": "Capteurs",
        "Rates · battery · calls": "Débits · batterie · appels",
        "Alarm &amp; covers": "Alarme et volets",
        "Arm · move · stop": "Armer · bouger · arrêter",
        "Cameras &amp; trackers": "Caméras et suivis",
        "Stream · presence": "Flux · présence",
        "Ports &amp; storage": "Ports et stockage",
        "Link · traffic · RAID": "Lien · trafic · RAID",
    },
    "update-flow": {
        "How Home Assistant and the Freebox exchange data": (
            "Comment Home Assistant et la Freebox échangent leurs données"
        ),
        "How updates reach Home Assistant": "Comment les données arrivent",
        "Pushed when the box offers it, otherwise polled at its own rate, never in a burst": (
            "Poussées quand la box le propose, sinon demandées chacune à son rythme,"
            " jamais en rafale"
        ),
        "entities updated": "entités mises à jour",
        "only on change": "si elles changent",
        "Pushed over one WebSocket": "Poussé par un seul WebSocket",
        "device presence, home events when offered": (
            "présence des appareils, événements domotiques si proposés"
        ),
        "Polled, one request at a time": "Demandé, une requête à la fois",
        "Alarm, sensors, keyfobs": "Alarme, capteurs, télécommandes",
        "Alarm state": "État de l'alarme",
        "Box state, LAN ports": "État de la box, ports LAN",
        "Missed calls, Wi-Fi": "Appels manqués, Wi-Fi",
        "Connected devices (safety net)": "Appareils connectés (secours)",
        "Disks": "Disques",
        "After a command: the device is followed": (
            "Après une commande, l'appareil est suivi"
        ),
        "every 3 s, for up to 60 s": "toutes les 3 s, jusqu'à 60 s",
    },
    "requests-per-hour": {
        "Requests sent to the Freebox per hour": "Requêtes envoyées à la Freebox par heure",
        "Requests sent to the box per hour": "Requêtes envoyées à la box par heure",
        "Alarm with sensors, default options, device presence pushed by the box;"
        " alarm detail every 60 s since 3.3.3": (
            "Alarme avec capteurs, options par défaut, présence poussée par la box ;"
            " détail de l'alarme toutes les 60 s depuis la 3.3.3"
        ),
        "1,000": f"1{NBSP}000",
        "1,500": f"1{NBSP}500",
        "1,654": f"1{NBSP}654",
        "544  (−67 % vs 2.0.0)": f"544  (−67{NBSP}% par rapport à la 2.0.0)",
        "Home automation list": "Liste domotique",
        "Alarm detail": "Détail de l'alarme",
        "Box state": "État de la box",
        "LAN ports": "Ports LAN",
        "Devices, calls, Wi-Fi, disks": "Appareils, appels, Wi-Fi, disques",
    },
    "io-homecontrol-watchdog": {
        "How a hung io-homecontrol stack is detected": (
            "Comment un blocage d'io-homecontrol est détecté"
        ),
        "Reboot when io-homecontrol hangs": "Redémarrer si io-homecontrol est bloqué",
        "What happens after each move asked of an io-homecontrol shutter": (
            "Ce qui suit chaque mouvement demandé à un volet io-homecontrol"
        ),
        "Shutter told to move": "Volet commandé",
        "not already at its target": "pas déjà à sa cible",
        "Followed every 3 s": "Suivi toutes les 3 s",
        "for up to 60 s": "jusqu'à 60 s",
        "Did it move?": f"A-t-il bougé{NBSP}?",
        "Radio fine": "Radio en forme",
        "failures and issue cleared": "échecs et alerte effacés",
        "Second failure in a row": "Deuxième échec de suite",
        "within an hour?": f"en moins d'une heure{NBSP}?",
        "Failure recorded": "Échec noté",
        "wait for the next move": "attente du prochain mouvement",
        "Option on, box up": "Option active, box allumée",
        "for 6 hours or more?": f"depuis 6 h ou plus{NBSP}?",
        "Box rebooted": "Box redémarrée",
        "and a repair issue says so": "et une alerte le signale",
        "Repair issue": "Alerte de réparation",
        "advises to reboot the box": "qui conseille de redémarrer",
        "yes": "oui",
        "no": "non",
    },
}
FR_DESC = {
    "highlights": "Présence des appareils poussée en temps réel ; l'alarme Freebox "
    "avec ses capteurs et télécommandes ; volets io-homecontrol et RTS, flux des "
    "caméras ; le routeur : connexion, ports, disques, Wi-Fi et appels ; et la box "
    "redémarrée seule quand io-homecontrol bloque.",
    "supported-boxes": "Freebox Delta (2018, fbxgw7) : routeur, réseau, stockage "
    "et Freebox Home. Freebox Ultra (2024, fbxgw9), Freebox Pop (2020, "
    "fbxgw8), Freebox Revolution (2010, fbxgw-r…/full), Freebox Mini 4K (2015, "
    "fbxgw-r…/mini) et Freebox One (2018, fbxgw-r…/one) : routeur, réseau et "
    "stockage, sans domotique. Tous les modèles : réseaux Wi-Fi, filtres parentaux, "
    "redirections de ports, partages, téléchargements et réveil par le réseau. "
    "Delta : agrégation 4G et pilotage du Player. Pop : pilotage du Player. "
    "Revolution : luminosité de l'écran LCD, sans agrégation 4G.",
    "setup-steps": "1. Ajouter Freebox Home dans Paramètres, Appareils et services. "
    "2. Accepter la demande sur l'écran du Freebox Server ou dans l'app Freebox "
    "Connect. 3. Donner les droits dans Freebox OS, Gestion des accès, Applications.",
    "architecture": "Home Assistant utilise l'intégration Freebox Home, qui conserve "
    "une seule session API sérialisée. Les interrogations REST et les événements "
    "WebSocket mettent à jour un état central ; les topics de changement actualisent "
    "ensuite uniquement les entités concernées.",
    "entity-map": "La Freebox Server fournit les données du routeur, de Freebox Home "
    "et du réseau ou du stockage. L'intégration les transforme en entités d'alarme, "
    "de volet, de caméra, de capteur, de bouton, d'interrupteur, de suivi et de port "
    "LAN.",
    "update-flow": "La Freebox pousse la présence des appareils et, quand elle les "
    "propose, les événements domotiques par un seul WebSocket. Le reste est demandé "
    "une requête à la fois : alarme et capteurs toutes les 10 s, état de l'alarme "
    "toutes les 60 s, état de la box et ports LAN toutes les 2 min, appels manqués "
    "et Wi-Fi toutes les 5 min, liste complète des appareils toutes les 10 min par "
    "sécurité, disques toutes les 30 min. Après une commande, l'appareil est suivi "
    "toutes les 3 s pendant 60 s au plus.",
    "requests-per-hour": "Version 2.0.0 : 1 654 requêtes par heure (liste domotique "
    "720, détail de l'alarme 720, état de la box 120, ports LAN 60, appareils, "
    "appels, Wi-Fi et disques 34). Version 3.3.3 : 544 par heure (360, 60, 60, "
    "30, 34), soit 67 % de moins.",
    "io-homecontrol-watchdog": "Un volet qui n'est pas à sa cible reçoit l'ordre de "
    "bouger et il est suivi. S'il bouge, la radio va bien et l'alerte éventuelle est "
    "effacée. S'il ne bouge pas, un échec est noté ; un premier échec attend le "
    "mouvement suivant. Un deuxième échec de suite en moins d'une heure signifie "
    "que la radio est bloquée : si l'option est active et la box allumée depuis "
    "6 heures ou plus, la box est redémarrée et une alerte le signale ; sinon une "
    "alerte conseille de redémarrer.",
}


def write_french(name: str) -> None:
    """Write ``name.fr.svg``, the French version of ``name.svg``."""
    svg = (OUT / f"{name}.svg").read_text(encoding="utf-8")
    for en, fr in FR[name].items():
        found = False
        for tag in ("text", "title"):
            if f">{en}</{tag}>" in svg:
                svg = svg.replace(f">{en}</{tag}>", f">{fr}</{tag}>")
                found = True
        if not found:
            msg = f"{name}.svg: no text {en!r} to translate"
            raise SystemExit(msg)
    svg = re.sub(r"(<desc [^>]*>)[^<]*(</desc>)", rf"\g<1>{FR_DESC[name]}\g<2>", svg)
    svg = svg.replace("<svg ", '<svg xml:lang="fr" ', 1)
    (OUT / f"{name}.fr.svg").write_text(svg, encoding="utf-8")


for svg_name in FR:
    write_french(svg_name)
