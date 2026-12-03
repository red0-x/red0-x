#!/usr/bin/env python3
"""Builds assets/*.svg for the profile README in the red0xx v2 sticker style.

Tokens come from red0xx-web app/globals.css (v2-site). Fonts are subset and
embedded as base64 because GitHub serves SVGs through <img>, which can't load
external fonts.

Requirements: Python 3.9+, fonttools. The avatar and font files are vendored
under assets/, and icons come from a pinned simple-icons version, so the only
network dependency is the icon CDN. Contribution and language data need an
authenticated `gh` CLI, or pass --offline to use the snapshots in assets/data/.

Run: python3 scripts/build_assets.py [--offline]
"""
import argparse, base64, io, json, pathlib, re, shutil, subprocess, sys, urllib.error, urllib.request
from fontTools.ttLib import TTFont
from fontTools.subset import Subsetter, Options
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
DATA = OUT / "data"
AVATAR = OUT / "avatar.png"
FONT_DIR = OUT / "fonts"

RED900, RED700, RED600, RED500, RED300 = "#6E0B0F", "#B3141C", "#C4161F", "#E01E2C", "#F26B74"
LOGO_RED, PAPER, INK, SHADOW, MANGO = "#E64949", "#FAF7F2", "#111111", "#190306", "#FFB000"
INK_DIM = "#3A3A3A"

FONTS = {
    "mona": FONT_DIR / "MonaSans.ttf",
    "hand": FONT_DIR / "Caveat.ttf",
}
SIMPLE_ICONS_VERSION = "14.0.0"  # pinned so icon SVGs do not drift between builds
# simpleicons slugs, recoloured red. Ableton isn't on simpleicons, drawn by hand below.
STACK = [
    ["typescript", "javascript", "react", "nextdotjs", "tailwindcss", "nodedotjs", "bun", "electron", "html5", "css"],
    ["python", "cplusplus", "go", "redis", "docker", "linux", "archlinux", "git", "vercel", "ableton"],
]
ABLETON = '<path d="M2 4h2v16H2zM6 4h2v16H6zM10 4h2v16h-2zM14 4h2v16h-2zM18 6h4v2h-4zM18 10h4v2h-4zM18 14h4v2h-4zM18 18h4v2h-4z"/>'
ROLES = ["dev", "homelabber", "music producer", "chart watcher", "linguist"]
SECTIONS = {"about": "about me", "stack": "stack", "stats": "stats", "commits": "commits", "projects": "projects"}
# Hand-placed sticker angles, one per section rather than keyed off name length.
ROTATIONS = (-1.5, 1.2, -2.0, 1.6, -1.0)


class IconError(RuntimeError):
    pass


def font(name, text, axes=None):
    """Return (base64 woff, TTFont) subset to `text`."""
    path = FONTS[name]
    if not path.exists():
        raise SystemExit(f"Missing vendored font {path}; restore it from assets/fonts/.")
    f = TTFont(path, recalcTimestamp=False)  # keep output byte-identical across runs
    if axes:
        f = instantiateVariableFont(f, axes)
    opts = Options()
    opts.flavor = "woff"
    sub = Subsetter(opts)
    sub.populate(text=text)
    sub.subset(f)
    buf = io.BytesIO()
    f.flavor = "woff"
    f.save(buf)
    return base64.b64encode(buf.getvalue()).decode(), f


def width(f, text, size):
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    return sum(hmtx[cmap[ord(c)]][0] for c in text) * size / f["head"].unitsPerEm


def face(family, b64):
    return f"@font-face{{font-family:{family};src:url(data:font/woff;base64,{b64}) format('woff')}}"


def extrude(text_el, depth, color):
    """Stepped 1px hard offset, same trick as .rail-name__handle on the site."""
    return "".join(f'<g transform="translate({i} {i})" fill="{color}">{text_el}</g>' for i in range(depth, 0, -1))


def sticker(x, y, w, h, rot, body, r=22, cut=8, fill=PAPER, shadow=8):
    cx, cy = x + w / 2, y + h / 2
    return (
        f'<g transform="rotate({rot} {cx} {cy})">'
        f'<rect x="{x - cut + shadow}" y="{y - cut + shadow}" width="{w + 2 * cut}" height="{h + 2 * cut}" rx="{r + cut}" fill="{SHADOW}"/>'
        f'<rect x="{x - cut}" y="{y - cut}" width="{w + 2 * cut}" height="{h + 2 * cut}" rx="{r + cut}" fill="#fff"/>'
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>{body}</g>'
    )


def banner():
    """Avatar + wordmark + typing role. Nothing else."""
    handle = "red0-x"
    mona_text = handle + "@.·" + "".join(ROLES) + "> _"
    mona_b64, mona = font("mona", mona_text, {"wght": 900, "wdth": 112.5})
    mono_b64, mono = font("mona", mona_text, {"wght": 600, "wdth": 75})

    av = base64.b64encode(AVATAR.read_bytes()).decode()
    big, hx, hy = 118, 268, 158
    handle_el = f'<text x="{hx}" y="{hy}" font-family="M" font-size="{big}" letter-spacing="-3">{handle}</text>'
    H = 270

    # typing roles: each word gets a 3s slot in a 15s loop, revealed by a stepped clip
    n, slot = len(ROLES), 3
    role_size, role_x, role_y = 30, 290, 214
    role_css, role_els = [], []
    for i, role in enumerate(ROLES):
        rw = width(mono, role, role_size) + 6
        a0 = i / n * 100
        a1 = a0 + 0.30 / n * 100  # typed by 30% of the slot
        a2 = a0 + 0.80 / n * 100
        a3 = a0 + 0.95 / n * 100
        role_css.append(
            f"@keyframes t{i}{{0%,{a0:.2f}%{{transform:scaleX(0)}}{a1:.2f}%,{a2:.2f}%{{transform:scaleX(1)}}{a3:.2f}%,100%{{transform:scaleX(0)}}}}"
            f"#c{i} rect{{transform-box:fill-box;transform-origin:left;animation:t{i} {n * slot}s steps({len(role)}) infinite}}"
        )
        role_els.append(
            f'<clipPath id="c{i}"><rect x="{role_x + 34}" y="{role_y - 30}" width="{rw:.0f}" height="42"/></clipPath>'
            f'<text clip-path="url(#c{i})" x="{role_x + 34}" y="{role_y}" font-family="S" font-size="{role_size}" fill="#fff">{role}</text>'
        )
    pill_w = 26 + max(width(mono, r, role_size) for r in ROLES) + 30
    W = max(hx + width(mona, handle, big), role_x + pill_w) + 44

    css = (
        face("M", mona_b64) + face("S", mono_b64)
        + "@keyframes pop{0%,70%,100%{transform:translate(0,0)}78%,92%{transform:translate(-5px,-5px)}}"
        + "@keyframes deep{0%,70%,100%{opacity:0}78%,92%{opacity:1}}"
        + ".face{animation:pop 4s cubic-bezier(.3,1.6,.5,1) infinite}.deep{animation:deep 4s cubic-bezier(.3,1.6,.5,1) infinite}"
        + "@media (prefers-reduced-motion:reduce){*{animation:none!important}"
        + ",".join(f"#c{i} rect" for i in range(1, len(ROLES))) + "{transform:scaleX(0)}}"
        + "".join(role_css)
    )

    dots = '<pattern id="d" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1.6" fill="#fff" opacity=".09"/></pattern>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="red0-x: {", ".join(ROLES)}">
<title>red0-x</title><style>{css}</style>
<defs>{dots}<clipPath id="av"><rect x="44" y="56" width="160" height="160" rx="16"/></clipPath></defs>
<rect width="{W}" height="{H}" rx="26" fill="{RED600}"/><rect width="{W}" height="{H}" rx="26" fill="url(#d)"/>
{sticker(44, 56, 160, 160, -3, f'<image href="data:image/png;base64,{av}" x="44" y="56" width="160" height="160" clip-path="url(#av)"/>', r=16, cut=8)}
<g class="deep">{extrude(handle_el, 6, SHADOW)}</g>
{extrude(handle_el, 1, SHADOW)}
<g class="face" fill="#fff">{handle_el}</g>
<rect x="{role_x}" y="{role_y - 32}" width="{pill_w:.0f}" height="48" rx="12" fill="{RED900}"/>
<text x="{role_x + 14}" y="{role_y}" font-family="S" font-size="{role_size}" fill="{RED300}">&gt;</text>
{"".join(role_els)}
</svg>'''


def label(text, rot):
    size = 40
    b64, f = font("mona", text, {"wght": 900, "wdth": 112.5})
    tw = width(f, text, size)
    pad, cut, sh = 24, 6, 6
    w, h = tw + pad * 2, 60
    W, H = w + 2 * cut + sh + 28, h + 2 * cut + sh + 28
    x, y = cut + 12, cut + 12
    t = f'<text x="{x + pad}" y="{y + 43}" font-family="M" font-size="{size}" letter-spacing="-1">{text}</text>'
    body = f'<g fill="{SHADOW}" transform="translate(3 3)">{t}</g><g fill="{RED600}">{t}</g>'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" width="{W:.0f}" height="{H:.0f}" role="img" aria-label="{text}">'
           f'<title>{text}</title><style>{face("M", b64)}</style>'
           + sticker(x, y, w, h, rot, body, r=14, cut=cut, shadow=sh) + "</svg>")
    return svg


def icon(slug):
    if slug == "ableton":
        return ABLETON
    url = (
        f"https://cdn.jsdelivr.net/npm/simple-icons@{SIMPLE_ICONS_VERSION}"
        f"/icons/{slug}.svg"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read().decode()
    except urllib.error.HTTPError as exc:
        raise IconError(f"{slug}: HTTP {exc.code} from {url}") from exc
    except Exception as exc:
        raise IconError(f"{slug}: could not fetch {url}: {exc}") from exc
    if status != 200:
        raise IconError(f"{slug}: HTTP {status} from {url}")
    match = re.search(r"<svg[^>]*>(.*)</svg>", body, re.S)
    if not match:
        raise IconError(f"{slug}: response is not an SVG")
    inner = re.sub(r"<title>.*?</title>", "", match.group(1), flags=re.S).strip()
    if not inner:
        raise IconError(f"{slug}: SVG has no drawable content")
    return inner


def stack():
    tile, gap, pad = 64, 22, 18
    cols = max(len(r) for r in STACK)
    W = pad * 2 + cols * tile + (cols - 1) * gap + 6
    H = pad * 2 + len(STACK) * tile + (len(STACK) - 1) * gap + 6
    rots = [-3, 2, -1.5, 4, -2, 1]
    out = []
    for ri, row in enumerate(STACK):
        x0 = (W - (len(row) * tile + (len(row) - 1) * gap)) / 2
        for ci, slug in enumerate(row):
            x, y = x0 + ci * (tile + gap), pad + ri * (tile + gap)
            s = (tile - 28) / 24
            glyph = f'<g transform="translate({x + 14} {y + 14}) scale({s:.3f})" fill="{RED600}">{icon(slug)}</g>'
            out.append(sticker(x, y, tile, tile, rots[(ri * 3 + ci) % len(rots)], glyph, r=14, cut=4, shadow=5))
    names = ", ".join(s for r in STACK for s in r)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.0f} {H:.0f}" width="{W:.0f}" height="{H:.0f}" role="img" aria-label="{names}">'
            f'<title>{names}</title>{"".join(out)}</svg>')


def fetch_contributions():
    """Contribution calendar for the last year, same data the snake used.

    Actions is locked on this account (billing), so this is generated locally
    instead of nightly. --offline reads the committed snapshot instead.
    """
    q = ('query{user(login:"red0-x"){contributionsCollection{contributionCalendar'
         '{totalContributions weeks{contributionDays{date contributionCount weekday}}}}}}')
    out = subprocess.run(["gh", "api", "graphql", "-f", f"query={q}"],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def contributions(cal):
    """Render a contribution heatmap from a calendar snapshot."""
    weeks, total = cal["weeks"], cal["totalContributions"]
    ramp = ["#F1ECE4", "#FBE7E8", "#F26B74", "#E01E2C", "#B3141C", "#6E0B0F"]
    cell, gap, pad, top = 12, 3, 20, 62
    cols = len(weeks)
    w = pad * 2 + cols * (cell + gap) - gap
    h = pad + top + 7 * (cell + gap) - gap
    f_b64, f = font("mona", "contributions in the last yearJanFebMarAprMayJunJulAugSepOctNovDec0123456789", {"wght": 700, "wdth": 100})
    out_el = [f'<text x="{pad}" y="32" font-family="M" font-size="18" fill="{INK}">{total} contributions in the last year</text>']
    seen = set()
    for ci, wk in enumerate(weeks):
        days = wk["contributionDays"]
        for d in days:
            x = pad + ci * (cell + gap)
            y = top + d["weekday"] * (cell + gap)
            n = d["contributionCount"]
            lvl = 0 if n == 0 else min(5, 1 + (n > 1) + (n > 3) + (n > 6) + (n > 11))
            out_el.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3" fill="{ramp[lvl]}"/>')
        m = days[0]["date"][5:7]
        mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][int(m) - 1]
        if mon not in seen and days[0]["date"][8:10] <= "07":
            seen.add(mon)
            out_el.append(f'<text x="{pad + ci * (cell + gap)}" y="{top - 8}" font-family="M" font-size="11" fill="{INK_DIM}">{mon}</text>')
    W, H = w + 12, h + 12
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="contribution graph">'
            f'<title>contributions</title><style>{face("M", f_b64)}</style>'
            f'<rect x="6" y="6" width="{w}" height="{h}" rx="16" fill="{SHADOW}"/>'
            f'<rect width="{w}" height="{h}" rx="16" fill="#FFF"/>'
            f'<rect x="6" y="6" width="{w - 12}" height="{h - 12}" rx="12" fill="{PAPER}"/>'
            f'{"".join(out_el)}</svg>')


def fetch_language_totals():
    """Sum bytes per language across owned, non-fork repos via one GraphQL query.

    Paginates repositories 100 at a time, so it does not depend on the REST
    --paginate behaviour that breaks past 100 repos. --offline reads the
    committed snapshot instead.
    """
    q = ('query($cursor:String){user(login:"red0-x"){repositories(first:100, '
         'ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC, after:$cursor){'
         'pageInfo{hasNextPage endCursor}'
         'nodes{languages(first:20){edges{size node{name}}}}}}}')
    totals, cursor = {}, None
    while True:
        args = ["gh", "api", "graphql", "-f", f"query={q}"]
        if cursor:
            args += ["-f", f"cursor={cursor}"]
        out = subprocess.run(args, capture_output=True, text=True, check=True).stdout
        repos = json.loads(out)["data"]["user"]["repositories"]
        for repo in repos["nodes"]:
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                totals[name] = totals.get(name, 0) + edge["size"]
        if not repos["pageInfo"]["hasNextPage"]:
            break
        cursor = repos["pageInfo"]["endCursor"]
    return totals


def top_langs(totals, count=8):
    """Most-used-languages card, drawn here so the dots follow one cream
    brightness ramp instead of GitHub's per-language colours."""
    top = sorted(totals.items(), key=lambda kv: -kv[1])[:count]
    grand = sum(totals.values())

    f_b64, _ = font("mona", "Most Used Languages" + "".join(k for k, _ in top) + "0123456789.%", {"wght": 700, "wdth": 100})
    W, pad, title_y, bar_y, rows_y = 440, 24, 36, 54, 92
    rows = (len(top) + 1) // 2
    H = rows_y + rows * 28 + 8
    inner = W - pad * 2
    ramp = [1.0, 0.9, 0.78, 0.68, 0.58, 0.5, 0.42, 0.36][:len(top)]
    out = [f'<text x="{pad}" y="{title_y}" font-family="M" font-size="18" fill="{PAPER}">Most Used Languages</text>']

    x = pad
    for (name, n), op in zip(top, ramp):
        seg = inner * n / grand
        out.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{seg:.1f}" height="8" fill="{PAPER}" opacity="{op}"/>')
        x += seg
    for i, ((name, n), op) in enumerate(zip(top, ramp)):
        cx = pad + (i % 2) * (inner / 2 + 8)
        cy = rows_y + (i // 2) * 28
        out.append(f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{PAPER}" opacity="{op}"/>')
        out.append(f'<text x="{cx + 17}" y="{cy}" font-family="M" font-size="13" fill="{PAPER}" opacity="{max(op, .72)}">{name} {n / grand * 100:.2f}%</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="most used languages">'
            f'<title>Most Used Languages</title><style>{face("M", f_b64)}</style>'
            f'<rect width="{W}" height="{H}" rx="22" fill="{RED600}"/>{"".join(out)}</svg>')


def load_snapshot(name):
    path = DATA / name
    if not path.exists():
        raise SystemExit(f"Offline snapshot missing: {path}")
    return json.loads(path.read_text())


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rebuild the profile SVG assets.")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="use the committed snapshots in assets/data/ instead of calling gh",
    )
    args = parser.parse_args(argv)

    if args.offline:
        cal = load_snapshot("contributions.json")
        totals = load_snapshot("languages.json")
    else:
        if shutil.which("gh") is None:
            print(
                "gh CLI not found. Install it and run `gh auth login`, or pass --offline.",
                file=sys.stderr,
            )
            return 2
        cal = fetch_contributions()
        totals = fetch_language_totals()

    generators = [
        ("banner.svg", banner),
        ("stack-icons.svg", stack),
        ("commits-graph.svg", lambda: contributions(cal)),
        ("top-langs.svg", lambda: top_langs(totals)),
    ]
    for i, (key, text) in enumerate(SECTIONS.items()):
        rot = ROTATIONS[i % len(ROTATIONS)]
        generators.append((f"{key}.svg", lambda text=text, rot=rot: label(text, rot)))

    built, failures = {}, []
    for name, build in generators:
        try:
            built[name] = build()
        except Exception as exc:  # keep going so every failure is reported
            failures.append((name, exc))
            print(f"FAILED {name}: {exc}", file=sys.stderr)

    if failures:
        print(
            f"{len(failures)} asset(s) failed; no files were written. "
            "The committed set is unchanged.",
            file=sys.stderr,
        )
        return 1

    OUT.mkdir(exist_ok=True)
    for name, svg in built.items():
        (OUT / name).write_text(svg)

    if not args.offline:
        DATA.mkdir(parents=True, exist_ok=True)
        (DATA / "contributions.json").write_text(json.dumps(cal, indent=2, sort_keys=True) + "\n")
        (DATA / "languages.json").write_text(json.dumps(totals, indent=2, sort_keys=True) + "\n")

    for p in sorted(OUT.glob("*.svg")):
        print(f"{p.stat().st_size:>8}  {p.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
