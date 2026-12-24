"""
Build assets/workflow.svg: a 12-second looping animation of how a question
moves through OmniQuery, for the README.

Plain SVG with SMIL animation and embedded fonts, so it plays inside an <img>
on GitHub with nothing else to load.

    python scripts/make_workflow_svg.py
"""
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "frontend" / "static" / "fonts"
OUT = ROOT / "assets" / "workflow.svg"

DUR = 12.0          # seconds per loop
END = 11.3          # everything fades out from here

# Palette (see DESIGN.md)
NAVY, NAVY_2, GOLD = "#1d2a44", "#26365a", "#c9a95c"
PAPER, TINT, RULE = "#f3f1ea", "#e4ece6", "#d9d6cc"
MRZ, INK, INK_2 = "#e8e4d8", "#0f1720", "#4a5560"
TEAL, RED, RED_WASH = "#2f6b5c", "#9d2a3c", "#f3e1e1"
COVER_TEXT = "#dfe5ef"


def anim(attr: str, frames: list[tuple[float, object]], **extra) -> str:
    """SMIL <animate> from (time, value) pairs; times in seconds."""
    if frames[0][0] > 0:
        frames = [(0.0, frames[0][1])] + frames
    if frames[-1][0] < DUR:
        frames = frames + [(DUR, frames[-1][1])]
    key_times = ";".join(f"{t / DUR:.4f}" for t, _ in frames)
    values = ";".join(str(v) for _, v in frames)
    tag = extra.pop("tag", "animate")
    attrs = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in extra.items())
    name = "type" if tag == "animateTransform" else "attributeName"
    head = f'attributeName="transform" type="{attr}"' if tag == "animateTransform" else f'{name}="{attr}"'
    return (f'<{tag} {head} dur="{DUR}s" repeatCount="indefinite" '
            f'keyTimes="{key_times}" values="{values}" {attrs}/>')


def fade(t_in: float, t_out: float = END, d: float = 0.3) -> str:
    return anim("opacity", [(t_in, 0), (t_in + d, 1), (t_out, 1), (t_out + d, 0)])


def move(points: list[tuple[float, float, float]]) -> str:
    """Translate along (time, x, y) points."""
    return anim("translate", [(t, f"{x} {y}") for t, x, y in points], tag="animateTransform")


def font_face(family: str, file: str, weight: str) -> str:
    data = base64.b64encode((FONTS / file).read_bytes()).decode()
    return (f"@font-face{{font-family:'{family}';font-weight:{weight};"
            f"src:url(data:font/woff2;base64,{data}) format('woff2');}}")


def build() -> str:
    style = (
        font_face("Public Sans", "public-sans-latin.woff2", "100 900")
        + font_face("B612 Mono", "b612-mono-400-latin.woff2", "400")
        + ".s{font-family:'Public Sans',system-ui,sans-serif}"
        ".m{font-family:'B612 Mono',ui-monospace,Consolas,monospace}"
    )

    captions = [
        (0.2, 2.4, "You ask a question on your own machine."),
        (2.4, 3.9, "The model runs here, so it can read all of it. It writes a search."),
        (3.9, 5.4, "At the border, private details are taken out of that search."),
        (5.4, 7.0, "Only the cleaned query leaves the laptop, and it gets stamped."),
        (7.0, 8.2, "Tavily sends back sources. The model reads them locally."),
        (8.2, END, "The answer arrives with a record of exactly what left."),
    ]
    caption_svg = "".join(
        f'<text class="s" x="24" y="446" font-size="17" font-weight="600" fill="{INK}" opacity="0">'
        f"{text}{fade(a, b, 0.25)}</text>"
        for a, b, text in captions
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 470" width="960" height="470" role="img" aria-label="Animation: the local model reads a question and writes a search, the border removes the street address, the cleaned query leaves with an exit stamp, and the answer comes back with a record of what left.">
<style>{style}</style>
<defs>
  <clipPath id="typing"><rect x="36" y="62" height="44" width="0">{anim("width", [(0.3, 0), (2.0, 580)])}</rect></clipPath>
</defs>
<rect width="960" height="470" fill="#ebe8df"/>
<g opacity="0">{anim("opacity", [(0, 0), (0.25, 1), (END + 0.4, 1), (END + 0.65, 0)])}

  <!-- the laptop and the web -->
  <rect x="12" y="12" width="630" height="392" rx="6" fill="{PAPER}" stroke="{RULE}"/>
  <text class="m" x="32" y="40" font-size="12" letter-spacing="1.5" fill="{INK_2}">THIS LAPTOP</text>
  <rect x="660" y="12" width="288" height="392" rx="6" fill="{NAVY}"/>
  <text class="m" x="680" y="40" font-size="12" letter-spacing="1.5" fill="{GOLD}">THE WEB</text>
  <line x1="651" y1="12" x2="651" y2="404" stroke="{RED}" stroke-width="1.5" stroke-dasharray="5 5" opacity="0.6"/>

  <!-- 1. the question, typed -->
  <rect x="32" y="60" width="590" height="48" rx="2" fill="{TINT}"/>
  <g clip-path="url(#typing)">
    <text class="s" x="48" y="90" font-size="16" fill="{INK}">I live at 42 MG Road, Bangalore. Any music festivals nearby?</text>
  </g>

  <!-- 2. the local model -->
  <line x1="150" y1="108" x2="150" y2="150" stroke="{TEAL}" stroke-width="2" opacity="0">{fade(2.2)}</line>
  <rect x="32" y="150" width="236" height="64" rx="2" fill="#ffffff" stroke="{TEAL}" stroke-width="1.5">
    {anim("stroke-width", [(2.3, 1.5), (2.5, 3.5), (2.7, 1.5), (2.9, 3.5), (3.1, 1.5)])}
  </rect>
  <text class="s" x="48" y="177" font-size="16" font-weight="700" fill="{INK}">Local model</text>
  <text class="m" x="48" y="199" font-size="12" fill="{INK_2}">llama3.1:8b via Ollama</text>

  <!-- the search it wrote, cleaned at the border -->
  <g opacity="0">{fade(3.0, 5.2, 0.2)}
    <text class="s" x="286" y="164" font-size="13" fill="{INK_2}">Search it wrote</text>
    <rect x="286" y="172" width="336" height="30" rx="2" fill="#ffffff" stroke="{RULE}" stroke-width="1.5"/>
    <text class="m" x="296" y="192" font-size="12" fill="{INK}">music festivals near <tspan>42 MG Road{anim("fill", [(4.0, INK), (4.2, RED)])}</tspan> Bangalore</text>
    <line x1="458" y1="188" x2="540" y2="188" stroke="{RED}" stroke-width="2" opacity="0">{fade(4.2, 5.2, 0.15)}</line>
  </g>
  <g opacity="0">{fade(4.3)}
    <text class="m" x="286" y="226" font-size="12" fill="{RED}">KEPT HERE: ADDRESS</text>
  </g>

  <!-- 3. the query crosses the border -->
  <g transform="translate(512 286) rotate(-5)">
    <g opacity="0">{fade(5.95, END, 0.12)}
      <g>{anim("scale", [(5.95, 1.35), (6.2, 1)], tag="animateTransform")}
        <rect x="-108" y="-46" width="216" height="92" rx="6" fill="{PAPER}" stroke="{RED}" stroke-width="2.5"/>
        <rect x="-102" y="-40" width="204" height="80" rx="4" fill="none" stroke="{RED}" stroke-width="1"/>
        <text class="m" x="-92" y="-16" font-size="18" font-weight="700" letter-spacing="2" fill="{RED}">EXIT</text>
        <text class="m" x="92" y="-16" font-size="11" text-anchor="end" fill="{RED}">24 DEC 05:07</text>
        <line x1="-92" y1="-6" x2="92" y2="-6" stroke="{RED}" stroke-dasharray="3 3"/>
        <text class="m" x="-92" y="11" font-size="9.5" fill="{RED}">music festivals near Bangalore</text>
        <line x1="-92" y1="21" x2="92" y2="21" stroke="{RED}" stroke-dasharray="3 3"/>
        <text class="m" x="-92" y="34" font-size="10" letter-spacing="0.5" fill="{RED}">SENT TO TAVILY</text>
      </g>
    </g>
  </g>

  <!-- the web side -->
  <rect x="680" y="150" width="248" height="128" rx="2" fill="{NAVY_2}"/>
  <text class="s" x="696" y="176" font-size="16" font-weight="700" fill="#ffffff">Tavily search</text>
  <g opacity="0">{fade(6.7, 7.4, 0.2)}
    <rect x="690" y="182" width="234" height="30" rx="2" fill="#ffffff"/>
    <text class="m" x="700" y="202" font-size="11" fill="{RED}">music festivals near Bangalore</text>
  </g>
  <g opacity="0">{fade(6.9)}
    <rect x="696" y="230" width="196" height="6" rx="1" fill="{COVER_TEXT}" opacity="0.55"/>
    <rect x="696" y="244" width="164" height="6" rx="1" fill="{COVER_TEXT}" opacity="0.55"/>
    <rect x="696" y="258" width="180" height="6" rx="1" fill="{COVER_TEXT}" opacity="0.55"/>
  </g>

  <!-- the query travelling across, drawn over the web panel -->
  <g opacity="0">{fade(5.3, 6.9, 0.2)}
    <g>{move([(5.3, 370, 182), (6.4, 690, 182)])}
      <rect width="234" height="30" rx="2" fill="#ffffff" stroke="{RED}" stroke-width="1.5"/>
      <text class="m" x="10" y="20" font-size="11" fill="{RED}">music festivals near Bangalore</text>
    </g>
  </g>
  <!-- 4. sources come back -->
  <g opacity="0">{fade(7.2, 8.2, 0.2)}
    <g>{move([(7.2, 700, 222), (8.0, 286, 222)])}
      <rect width="104" height="28" rx="2" fill="#ffffff" stroke="{TEAL}" stroke-width="1.5"/>
      <text class="m" x="12" y="19" font-size="12.5" fill="{TEAL}">5 sources</text>
    </g>
  </g>

  <!-- 5. the answer and its record -->
  <g opacity="0">{fade(8.2)}
    <text class="s" x="32" y="286" font-size="17" fill="{INK}">Two of them: Bengaluru Jatre</text>
    <text class="s" x="32" y="310" font-size="17" fill="{INK}">and Echoes of Earth.</text>
    <rect x="32" y="328" width="214" height="3" fill="{TEAL}"/>
    <text class="m" x="256" y="333" font-size="12" fill="{INK_2}">24.0 s</text>
  </g>
  <rect x="32" y="352" width="400" height="34" rx="2" fill="{MRZ}" opacity="0">{fade(8.6)}</rect>
  <clipPath id="mrz"><rect x="32" y="352" height="34" width="0">{anim("width", [(8.8, 0), (10.0, 400)])}</rect></clipPath>
  <text class="m" x="44" y="374" font-size="14" letter-spacing="1.5" fill="{INK}" clip-path="url(#mrz)" opacity="0">{fade(8.8)}WEB&lt;&lt;1&lt;SEARCH&lt;&lt;24DEC2026&lt;&lt;KEPT&lt;1&lt;&lt;</text>

  {caption_svg}
</g>
</svg>
"""


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KB)")
