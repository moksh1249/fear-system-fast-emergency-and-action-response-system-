"""
The look shared by dashboard.html and heatmap.html: the control room's
neo-brutalist style (front-end/css/style.css) - cream page, thick ink borders,
hard offset shadows, Space Grotesk - with chart colours that pass the
colour-blindness and contrast checks on both the light and the dark page.

Mode colours (the project's own blue, orange and green, magenta for
FEAR-NCO and brown for its full planner):
  light page  #4361ee  #f77f00  #06a77d  #b5179e  #8a5a00   (orange is under 3:1 on white, so
                                           every chart also has a table view
                                           and a legend)
  dark page   #6b83f2  #e8730a  #05a87d  #d04fc0  #946000   (checked against #1a1a2e)
Colours of the two engines, where those are what is compared:
  light page  #7209b7  #a67c00      dark page  #b56cf0  #b08a00
"""

FONT_LINKS = """<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet">"""

# Light, like the control room, unless the address asks otherwise:
# ?theme=dark, or ?theme=auto to follow the computer's setting.
THEME_SCRIPT = """<script>
(function () {
  var t = new URLSearchParams(location.search).get("theme");
  if (t !== "auto") document.documentElement.setAttribute("data-theme", t === "dark" ? "dark" : "light");
})();
</script>"""

HEAD = FONT_LINKS + "\n" + THEME_SCRIPT

CSS = r"""
.viz-root {
  color-scheme: light;
  --font: 'Space Grotesk', 'Segoe UI', system-ui, -apple-system, Arial, sans-serif;
  --page: #f5f0e8; --band: #faf3e0; --surface-1: #ffffff; --ink: #1a1a2e; --shadow: #1a1a2e;
  --text-primary: #1a1a2e; --text-secondary: #5f5870; --grid: #e6dfd2; --axis: #1a1a2e;
  --accent: #4361ee; --highlight: #ffd166; --good: #0a7a50; --danger: #ef476f; --road: #d8d0c2;
  --series-1: #4361ee; --series-2: #f77f00; --series-3: #06a77d; --series-4: #b5179e; --series-5: #8a5a00;
  --engine-1: #7209b7; --engine-2: #a67c00;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #10101f; --band: #1a1a2e; --surface-1: #1a1a2e; --ink: #f5f0e8; --shadow: #000000;
    --text-primary: #f5f0e8; --text-secondary: #b4adbf; --grid: #2e2e4a; --axis: #b4adbf;
    --accent: #6b83f2; --highlight: #ffd166; --good: #3ddc97; --danger: #ef476f; --road: #34344f;
    --series-1: #6b83f2; --series-2: #e8730a; --series-3: #05a87d; --series-4: #d04fc0; --series-5: #946000; --engine-1: #b56cf0; --engine-2: #b08a00;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --page: #10101f; --band: #1a1a2e; --surface-1: #1a1a2e; --ink: #f5f0e8; --shadow: #000000;
  --text-primary: #f5f0e8; --text-secondary: #b4adbf; --grid: #2e2e4a; --axis: #b4adbf;
  --accent: #6b83f2; --highlight: #ffd166; --good: #3ddc97; --danger: #ef476f; --road: #34344f;
  --series-1: #6b83f2; --series-2: #e8730a; --series-3: #05a87d; --series-4: #d04fc0; --series-5: #946000; --engine-1: #b56cf0; --engine-2: #b08a00;
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--page); color: var(--text-primary); font: 14px/1.45 var(--font); min-height: 100vh; }
.band { background: var(--band); border-bottom: 3px solid var(--ink); padding: 16px clamp(14px, 3vw, 36px) 14px; }
.band .kicker { display: inline-block; font-weight: 700; font-size: 12px; letter-spacing: .6px; text-transform: uppercase;
  background: var(--accent); color: #fff; border: 2px solid var(--ink); border-radius: 6px; padding: 2px 8px; box-shadow: 2px 2px 0 var(--shadow); }
h1 { font-size: 26px; font-weight: 700; letter-spacing: -0.5px; margin: 10px 0 4px; }
h2 { font-size: 19px; font-weight: 700; letter-spacing: -0.3px; margin: 38px 0 4px; display: flex; align-items: center; gap: 10px; }
h2::before { content: ""; width: 14px; height: 14px; background: var(--highlight); border: 2px solid var(--ink); border-radius: 3px; box-shadow: 2px 2px 0 var(--shadow); }
h3 { font-size: 15px; font-weight: 700; margin: 0 0 2px; }
.content { padding: 8px clamp(14px, 3vw, 36px) 60px; }
.sub { color: var(--text-secondary); margin: 0 0 14px; max-width: 72em; }
.card { background: var(--surface-1); border: 3px solid var(--ink); border-radius: 8px; box-shadow: 5px 5px 0 var(--shadow); padding: 16px 18px 14px; position: relative; min-width: 0; }
.chip { display: inline-flex; align-items: center; gap: 6px; background: var(--surface-1); border: 2px solid var(--ink); border-radius: 6px; padding: 3px 9px; box-shadow: 2px 2px 0 var(--shadow); font-size: 13px; }
.chip b { font-weight: 700; }
.key-box { width: 14px; height: 14px; border-radius: 3px; display: inline-block; border: 2px solid var(--ink); flex-shrink: 0; }
.key-line { width: 16px; height: 3px; border-radius: 2px; display: inline-block; }
button.tv, select, .btn { font: 600 12.5px var(--font); color: var(--text-primary); background: var(--surface-1); border: 2px solid var(--ink); border-radius: 6px;
  padding: 3px 10px; cursor: pointer; box-shadow: 2px 2px 0 var(--shadow); transition: transform .1s, box-shadow .1s; }
button.tv:hover, .btn:hover { transform: translate(1px, 1px); box-shadow: 1px 1px 0 var(--shadow); }
button.tv:active, .btn:active { transform: translate(2px, 2px); box-shadow: none; }
button:focus-visible, select:focus-visible, input:focus-visible, [tabindex]:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
table { border-collapse: collapse; width: 100%; font-size: 13px; }
th, td { text-align: right; padding: 6px 8px; border-bottom: 1px solid var(--grid); white-space: nowrap; font-variant-numeric: tabular-nums; }
th:first-child, td:first-child { text-align: left; white-space: normal; }
th { font-weight: 700; font-size: 12px; text-transform: uppercase; letter-spacing: .3px; border-bottom: 2px solid var(--ink); white-space: normal; vertical-align: bottom; }
td.best { background: var(--highlight); color: #1a1a2e; font-weight: 700; }
.best-tag { font-weight: 700; font-size: 12px; margin-left: 4px; }
.table-wrap { overflow-x: auto; }
.hidden { display: none !important; }
.tip { position: fixed; pointer-events: none; background: var(--surface-1); color: var(--text-primary); border: 2px solid var(--ink); border-radius: 6px;
  padding: 8px 10px; box-shadow: 3px 3px 0 var(--shadow); font: 12.5px var(--font); z-index: 10; min-width: 160px; max-width: 340px; }
.tip .t { color: var(--text-secondary); margin-bottom: 4px; font-weight: 600; }
.tip .r { display: flex; align-items: center; gap: 8px; }
.tip .r b { font-weight: 700; min-width: 52px; }
.tip .r span:not(.key-line) { color: var(--text-secondary); }
svg { display: block; width: 100%; height: auto; overflow: visible; }
svg text { font: 11.5px var(--font); fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
svg text.val { fill: var(--text-primary); font-size: 12.5px; font-weight: 600; }
svg .gridline { stroke: var(--grid); stroke-width: 1; }
svg .baseline { stroke: var(--axis); stroke-width: 1; }
svg .xhair { stroke: var(--text-secondary); stroke-width: 1; }
"""
