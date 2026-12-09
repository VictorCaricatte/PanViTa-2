# File: report.py
# Description: panvita_overview.html, a navigation panel for the whole run
#
# This report is COMPLEMENTARY. Every Results_<database>_<timestamp> folder keeps
# producing exactly the same CSV/XLSX/PDF/PNG/HTML files as before, because that
# is the raw material a data scientist needs for reanalysis and auditing. What is
# added here is a single page at the root of the run that summarises the
# execution, previews the figures and links into those folders.
#
# The layout is generated with Jinja2 so the HTML stays out of the analysis code.
# Everything is self contained (inline CSS/JS, PNG previews embedded as data
# URIs), which means the file can be moved or e-mailed together with its
# Results_* folders and still work offline.

import base64
import html
import os
from datetime import datetime

from .cli import VERSION, get_options
from .logger import get_logger

try:
    from jinja2 import Environment
except ImportError:  # pragma: no cover - jinja2 is a declared dependency
    Environment = None

LOGGER = get_logger("report")

DEFAULT_FILENAME = "panvita_overview.html"

#: PNG figures larger than this are linked instead of embedded, to keep the page
#: reasonable in size. A linked PNG still shows up in the page as long as the
#: Results_* folders sit next to the report, which is the normal case.
MAX_EMBED_BYTES = 1024 * 1024

#: Figures previewed for each database, in this order. Everything else stays one
#: click away in the file list, so the page does not grow with every new plot.
PREVIEW_FIGURES = [
    ("heatmap", "Heatmap"),
    ("clustermap", "Clustermap"),
    ("rarefaction", "Rarefaction curve"),
]

CATEGORY_LABELS = {
    "resistance": "Resistance",
    "virulence": "Virulence",
    "other": "Other",
}

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PanViTa overview</title>
<style>
  :root {
    --bg: #f6f7f9; --panel: #ffffff; --ink: #1c2024; --muted: #5b6570;
    --line: #e2e5e9; --resistance: #2171b5; --virulence: #cb181d;
    --other: #737373; --accent: #6a51a3;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #14161a; --panel: #1d2126; --ink: #e8eaed; --muted: #9aa4af;
      --line: #2c3238;
    }
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink);
         font: 15px/1.55 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
  header { padding: 28px 24px 18px; border-bottom: 1px solid var(--line);
           background: var(--panel); }
  h1 { margin: 0 0 6px; font-size: 24px; letter-spacing: -0.01em; }
  h2 { font-size: 19px; margin: 28px 0 12px; }
  h3 { font-size: 16px; margin: 20px 0 8px; }
  .sub { color: var(--muted); font-size: 13px; }
  main { max-width: 1180px; margin: 0 auto; padding: 0 24px 64px; }
  .cards { display: grid; gap: 12px; margin: 20px 0 8px;
           grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); }
  .card { background: var(--panel); border: 1px solid var(--line);
          border-radius: 10px; padding: 14px 16px; }
  .card .value { font-size: 26px; font-weight: 650; letter-spacing: -0.02em; }
  .card .label { color: var(--muted); font-size: 12px; text-transform: uppercase;
                 letter-spacing: 0.04em; }
  .tabs { display: flex; flex-wrap: wrap; gap: 6px; margin: 26px 0 0;
          border-bottom: 1px solid var(--line); }
  .tabs button { background: none; border: 1px solid transparent; border-bottom: none;
                 padding: 9px 14px; font: inherit; font-size: 14px; color: var(--muted);
                 cursor: pointer; border-radius: 8px 8px 0 0; }
  .tabs button[aria-selected="true"] { background: var(--panel); color: var(--ink);
                 border-color: var(--line); font-weight: 600; }
  .panel { display: none; background: var(--panel); border: 1px solid var(--line);
           border-top: none; border-radius: 0 0 10px 10px; padding: 22px 24px 30px; }
  .panel[data-active="true"] { display: block; }
  table { border-collapse: collapse; width: 100%; font-size: 14px; }
  th, td { text-align: left; padding: 7px 10px; border-bottom: 1px solid var(--line); }
  th { color: var(--muted); font-weight: 600; font-size: 12px;
       text-transform: uppercase; letter-spacing: 0.03em; }
  .scroll { overflow-x: auto; }
  .tag { display: inline-block; padding: 2px 9px; border-radius: 999px;
         font-size: 12px; font-weight: 600; color: #fff; }
  .tag.resistance { background: var(--resistance); }
  .tag.virulence { background: var(--virulence); }
  .tag.other { background: var(--other); }
  .figs { display: grid; gap: 16px; margin-top: 14px;
          grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
  figure { margin: 0; border: 1px solid var(--line); border-radius: 10px;
           overflow: hidden; background: var(--bg); }
  figure img { display: block; width: 100%; height: auto; }
  figure iframe, figure object { display: block; width: 100%; height: 320px; border: 0;
           background: #fff; }
  figcaption { padding: 8px 12px; font-size: 13px; color: var(--muted);
               display: flex; justify-content: space-between; gap: 8px; }
  .embed { border: 1px solid var(--line); border-radius: 10px; overflow: hidden;
           margin: 14px 0; }
  .embed iframe { display: block; width: 100%; height: 520px; border: 0; background: #fff; }
  ul.files { list-style: none; padding: 0; margin: 6px 0 0;
             columns: 2; column-gap: 24px; font-size: 14px; }
  ul.files li { margin: 0 0 4px; break-inside: avoid; }
  a { color: var(--resistance); }
  @media (prefers-color-scheme: dark) { a { color: #7fb3e8; } }
  .note { background: rgba(106, 81, 163, 0.10); border-left: 3px solid var(--accent);
          padding: 10px 14px; border-radius: 6px; font-size: 14px; margin: 12px 0; }
  .warn { background: rgba(203, 24, 29, 0.10); border-left: 3px solid var(--virulence); }
  pre { background: var(--bg); border: 1px solid var(--line); border-radius: 8px;
        padding: 12px 14px; overflow-x: auto; font-size: 13px; }
  footer { color: var(--muted); font-size: 13px; padding: 24px;
           text-align: center; border-top: 1px solid var(--line); }
</style>
</head>
<body>
<header>
  <h1>PanViTa overview</h1>
  <div class="sub">
    Version {{ version }} &middot; generated {{ generated_at }} &middot;
    total time {{ elapsed }}
  </div>
</header>

<main>
  <div class="cards">
    <div class="card"><div class="value">{{ genomes }}</div>
      <div class="label">Genomes</div></div>
    <div class="card"><div class="value">{{ databases|length }}</div>
      <div class="label">Analyses</div></div>
    <div class="card"><div class="value">{{ aligners|join(' + ') or '&mdash;' }}</div>
      <div class="label">Aligner</div></div>
    <div class="card"><div class="value">{{ identity }}% / {{ coverage }}%</div>
      <div class="label">Min. identity / coverage</div></div>
    <div class="card"><div class="value">{{ errors|length }}</div>
      <div class="label">Errors reported</div></div>
  </div>

  <div class="tabs" role="tablist">
    <button role="tab" aria-selected="true" data-target="summary">Summary</button>
    {% for database in databases %}
    <button role="tab" aria-selected="false" data-target="db{{ loop.index }}">
      {{ database.name }}</button>
    {% endfor %}
    {% if comparative %}
    <button role="tab" aria-selected="false" data-target="comparative">
      Resistance &times; virulence</button>
    {% endif %}
    {% if association %}
    <button role="tab" aria-selected="false" data-target="association">
      Genotype &times; phenotype</button>
    {% endif %}
    {% if errors %}
    <button role="tab" aria-selected="false" data-target="errors">Errors</button>
    {% endif %}
  </div>

  <section class="panel" id="summary" data-active="true">
    <h2>Run summary</h2>
    <div class="scroll">
      <table>
        <tr><th>Databases</th><td>{{ databases|map(attribute='name')|join(', ') }}</td></tr>
        <tr><th>Aligner(s)</th><td>{{ aligners|join(', ') or 'not recorded' }}</td></tr>
        <tr><th>Thresholds</th><td>identity &ge; {{ identity }}%, coverage &ge;
            {{ coverage }}%, e-value &le; {{ evalue }}</td></tr>
        <tr><th>Threads</th><td>{{ threads }}</td></tr>
        <tr><th>Figure format</th><td>{{ file_type|upper }}</td></tr>
        <tr><th>Genomes</th><td>{{ genomes }}</td></tr>
        <tr><th>Total time</th><td>{{ elapsed }}</td></tr>
      </table>
    </div>

    <h3>Per database</h3>
    <div class="scroll">
      <table>
        <thead><tr>
          <th>Database</th><th>Class</th><th>Genes</th><th>Core</th>
          <th>Accessory</th><th>Exclusive</th><th>Results folder</th>
        </tr></thead>
        <tbody>
        {% for database in databases %}
          <tr>
            <td><strong>{{ database.name }}</strong></td>
            <td><span class="tag {{ database.category }}">
                {{ database.category_label }}</span></td>
            <td>{{ database.genes }}</td>
            <td>{{ database.core }}</td>
            <td>{{ database.accessory }}</td>
            <td>{{ database.exclusive }}</td>
            <td>{% if database.results_dir %}
              <a href="{{ database.results_href }}">{{ database.results_dir }}</a>
              {% else %}&mdash;{% endif %}</td>
          </tr>
        {% endfor %}
        </tbody>
      </table>
    </div>

    <div class="note">
      Every file listed in this page still lives in its own
      <code>Results_&lt;database&gt;_&lt;timestamp&gt;</code> folder. This page only
      links to them; nothing was moved or replaced.
    </div>

    {% if notes %}
    <h3>Notes</h3>
    <ul>{% for note in notes %}<li>{{ note }}</li>{% endfor %}</ul>
    {% endif %}

    <h3>Genomes analysed</h3>
    <ul class="files">
      {% for strain in strain_names %}<li>{{ strain }}</li>{% endfor %}
    </ul>
  </section>

  {% for database in databases %}
  <section class="panel" id="db{{ loop.index }}">
    <h2>{{ database.name }}
      <span class="tag {{ database.category }}">{{ database.category_label }}</span></h2>
    <div class="sub">
      {{ database.genes }} genes detected in {{ database.strains }} genomes &middot;
      core {{ database.core }} / accessory {{ database.accessory }} /
      exclusive {{ database.exclusive }}
      {% if database.results_dir %} &middot;
      <a href="{{ database.results_href }}">open {{ database.results_dir }}</a>
      {% endif %}
    </div>

    {% if database.figures %}
    <div class="figs">
      {% for figure in database.figures %}
      <figure>
        {% if figure.kind == 'img' %}
          <a href="{{ figure.href }}"><img src="{{ figure.src }}" alt="{{ figure.title }}"></a>
        {% elif figure.kind == 'pdf' %}
          <object data="{{ figure.href }}" type="application/pdf">
            <iframe src="{{ figure.href }}" title="{{ figure.title }}"></iframe>
          </object>
        {% endif %}
        <figcaption><span>{{ figure.title }}</span>
          <a href="{{ figure.href }}">open</a></figcaption>
      </figure>
      {% endfor %}
    </div>
    {% endif %}

    {% for embed in database.interactive %}
    <h3>{{ embed.title }}</h3>
    <div class="embed">
      <iframe src="{{ embed.href }}" title="{{ embed.title }}" loading="lazy"></iframe>
    </div>
    {% endfor %}

    {% if database.data_files %}
    <h3>Tables</h3>
    <ul class="files">
      {% for file in database.data_files %}
      <li><a href="{{ file.href }}">{{ file.name }}</a></li>
      {% endfor %}
    </ul>
    {% endif %}

    {% if database.other_files %}
    <h3>Other files</h3>
    <ul class="files">
      {% for file in database.other_files %}
      <li><a href="{{ file.href }}">{{ file.name }}</a></li>
      {% endfor %}
    </ul>
    {% endif %}
  </section>
  {% endfor %}

  {% if comparative %}
  <section class="panel" id="comparative">
    <h2>Resistance &times; virulence</h2>
    <div class="sub">
      Resistance databases: {{ comparative.resistance_databases|join(', ') }} &middot;
      virulence databases: {{ comparative.virulence_databases|join(', ') }} &middot;
      <a href="{{ comparative.dir_href }}">open {{ comparative.output_dir }}</a>
    </div>

    {% if comparative.spearman %}
    <div class="note">
      Spearman correlation between resistance and virulence richness:
      <strong>&rho; = {{ comparative.spearman.rho }}</strong>
      (p = {{ comparative.spearman.pvalue }}, n = {{ comparative.spearman.n }}).
      {{ comparative.spearman.reading }}
    </div>
    {% else %}
    <div class="note">
      The correlation was not computed: it needs at least three genomes and a
      non-constant gene count on both axes.
    </div>
    {% endif %}

    {% if comparative.doubly_armed %}
    <h3>Doubly armed strains</h3>
    <div class="sub">Above the median on both axes.</div>
    <ul class="files">
      {% for strain in comparative.doubly_armed %}<li>{{ strain }}</li>{% endfor %}
    </ul>
    {% endif %}

    {% if comparative.interactive_href %}
    <h3>Interactive scatter</h3>
    <div class="embed">
      <iframe src="{{ comparative.interactive_href }}"
              title="Resistance versus virulence" loading="lazy"></iframe>
    </div>
    {% endif %}

    {% if comparative.figures %}
    <div class="figs">
      {% for figure in comparative.figures %}
      <figure>
        {% if figure.kind == 'img' %}
          <a href="{{ figure.href }}"><img src="{{ figure.src }}" alt="{{ figure.title }}"></a>
        {% elif figure.kind == 'pdf' %}
          <object data="{{ figure.href }}" type="application/pdf">
            <iframe src="{{ figure.href }}" title="{{ figure.title }}"></iframe>
          </object>
        {% endif %}
        <figcaption><span>{{ figure.title }}</span>
          <a href="{{ figure.href }}">open</a></figcaption>
      </figure>
      {% endfor %}
    </div>
    {% endif %}

    {% if comparative.overlap_rows %}
    <h3>Strain overlap</h3>
    <div class="scroll">
      <table>
        <thead><tr><th>Set</th><th>Strains</th></tr></thead>
        <tbody>
        {% for row in comparative.overlap_rows %}
          <tr><td>{{ row.label }}</td><td>{{ row.count }}</td></tr>
        {% endfor %}
        </tbody>
      </table>
    </div>
    {% endif %}

    {% if comparative.top_pairs %}
    <h3>Strongest resistance &times; virulence associations</h3>
    <div class="scroll">
      <table>
        <thead><tr>
          <th>Resistance gene</th><th>Virulence gene</th>
          <th>Strains with both</th><th>Jaccard</th>
        </tr></thead>
        <tbody>
        {% for pair in comparative.top_pairs %}
          <tr><td>{{ pair.resistance }}</td><td>{{ pair.virulence }}</td>
              <td>{{ pair.both }}</td><td>{{ pair.jaccard }}</td></tr>
        {% endfor %}
        </tbody>
      </table>
    </div>
    {% endif %}

    <h3>Files</h3>
    <ul class="files">
      {% for file in comparative.files %}
      <li><a href="{{ file.href }}">{{ file.name }}</a></li>
      {% endfor %}
    </ul>

    <div class="note">
      Scores count <strong>distinct gene names</strong> per class: a gene reported by
      two resistance databases counts once. Per database counts are available in
      <code>comparative_scores.csv</code>.
    </div>
  </section>
  {% endif %}

  {% if association %}
  <section class="panel" id="association">
    <h2>Genotype &times; phenotype</h2>
    <div class="sub">
      Metadata: {{ association.phenotypes|length }} phenotype(s) over
      {{ association.matched }} genome(s) &middot;
      two sided Fisher exact test per gene, Benjamini-Hochberg FDR &middot;
      <a href="{{ association.dir_href }}">open {{ association.output_dir }}</a>
    </div>

    <div class="cards">
      <div class="card"><div class="value">{{ association.n_tests }}</div>
        <div class="label">Tests</div></div>
      <div class="card"><div class="value">{{ association.n_significant }}</div>
        <div class="label">Significant (q &le; {{ association.alpha }})</div></div>
      <div class="card"><div class="value">{{ association.matched }}</div>
        <div class="label">Genomes with metadata</div></div>
    </div>

    {% if association.unmatched_genomes or association.unmatched_metadata %}
    <div class="note warn">
      {% if association.unmatched_genomes %}
      {{ association.unmatched_genomes|length }} analysed genome(s) had no
      metadata row and were left out:
      {{ association.unmatched_genomes[:8]|join(', ') }}.<br>
      {% endif %}
      {% if association.unmatched_metadata %}
      {{ association.unmatched_metadata|length }} metadata row(s) matched no
      genome: {{ association.unmatched_metadata[:8]|join(', ') }}.
      {% endif %}
      The genome column must hold the input file names without the extension.
    </div>
    {% endif %}

    {% if association.skipped %}
    <div class="note">
      Skipped: {% for item in association.skipped %}{{ item }}{% if not loop.last %};
      {% endif %}{% endfor %}.
    </div>
    {% endif %}

    {% if association.top_hits %}
    <h3>Strongest associations</h3>
    <div class="scroll">
      <table>
        <thead><tr>
          <th>Phenotype</th><th>Group</th><th>Gene</th><th>Database</th>
          <th>In group</th><th>In the rest</th><th>Odds ratio</th><th>q-value</th>
        </tr></thead>
        <tbody>
        {% for hit in association.top_hits %}
          <tr>
            <td>{{ hit.phenotype }}</td><td>{{ hit.group }}</td>
            <td><strong>{{ hit.gene }}</strong></td><td>{{ hit.database }}</td>
            <td>{{ hit.in_group }}</td><td>{{ hit.in_rest }}</td>
            <td>{{ hit.odds_ratio }}</td><td>{{ hit.qvalue }}</td>
          </tr>
        {% endfor %}
        </tbody>
      </table>
    </div>
    {% else %}
    <div class="note">
      No gene reached the significance threshold. With few genomes this is the
      expected outcome: the exact test cannot go below a p-value that depends on
      the group sizes.
    </div>
    {% endif %}

    {% if association.figures %}
    <div class="figs">
      {% for figure in association.figures %}
      <figure>
        {% if figure.kind == 'img' %}
          <a href="{{ figure.href }}"><img src="{{ figure.src }}" alt="{{ figure.title }}"></a>
        {% elif figure.kind == 'pdf' %}
          <object data="{{ figure.href }}" type="application/pdf">
            <iframe src="{{ figure.href }}" title="{{ figure.title }}"></iframe>
          </object>
        {% endif %}
        <figcaption><span>{{ figure.title }}</span>
          <a href="{{ figure.href }}">open</a></figcaption>
      </figure>
      {% endfor %}
    </div>
    {% endif %}

    <h3>Files</h3>
    <ul class="files">
      {% for file in association.files %}
      <li><a href="{{ file.href }}">{{ file.name }}</a></li>
      {% endfor %}
    </ul>

    <div class="note">
      An association is not a cause. Bacterial genomes are clonal, so every gene
      of a lineage tends to come out associated with whatever that lineage has in
      common (population structure). Read this as a ranked list of hypotheses.
    </div>
  </section>
  {% endif %}

  {% if errors %}
  <section class="panel" id="errors">
    <h2>Errors reported ({{ errors|length }})</h2>
    <div class="note warn">
      The run continued after each of these. The same list is written to the
      <code>panvita_error_&lt;timestamp&gt;.err</code> file.
    </div>
    {% for error in errors %}<pre>{{ error }}</pre>{% endfor %}
  </section>
  {% endif %}

</main>

<footer>
  {% if sqlite_href %}
  Consolidated SQLite database:
  <a href="{{ sqlite_href }}">{{ sqlite_name }}</a> &middot;
  {% endif %}
  If you use these results, please cite PanViTa:
  <a href="https://doi.org/10.3389/fbinf.2023.1070406">10.3389/fbinf.2023.1070406</a>
</footer>

<script>
  const buttons = document.querySelectorAll('.tabs button');
  const panels = document.querySelectorAll('.panel');
  buttons.forEach(button => button.addEventListener('click', () => {
    buttons.forEach(other => other.setAttribute('aria-selected', String(other === button)));
    panels.forEach(panel => panel.setAttribute(
      'data-active', String(panel.id === button.dataset.target)));
  }));
</script>
</body>
</html>
"""


def _href(path):
    """Relative URL for a path inside the run directory."""
    if not path:
        return None
    return str(path).replace(os.sep, "/").replace(" ", "%20")


def _read_figure(path, title):
    """Describe one figure for the template (embedded PNG or linked PDF)."""
    if not path or not os.path.exists(path):
        return None

    href = _href(path)
    lowered = path.lower()

    if lowered.endswith(".png"):
        size = os.path.getsize(path)
        if size <= MAX_EMBED_BYTES:
            with open(path, "rb") as handle:
                encoded = base64.b64encode(handle.read()).decode("ascii")
            return {
                "title": title, "kind": "img", "href": href,
                "src": f"data:image/png;base64,{encoded}",
            }
        return {"title": title, "kind": "img", "href": href, "src": href}

    if lowered.endswith(".pdf"):
        return {"title": title, "kind": "pdf", "href": href, "src": href}

    return {"title": title, "kind": "link", "href": href, "src": href}


def _read_correlation(stats):
    """Add a plain language reading of the Spearman result."""
    if not stats:
        return None
    rho = stats["rho"]
    pvalue = stats["pvalue"]

    if pvalue >= 0.05:
        reading = (
            "Not significant at 5%: with this sample there is no evidence that "
            "resistance and virulence richness vary together."
        )
    elif rho > 0:
        reading = (
            "Significant positive association: strains richer in resistance genes "
            "also tend to be richer in virulence genes."
        )
    else:
        reading = (
            "Significant negative association: strains richer in resistance genes "
            "tend to carry fewer virulence genes."
        )

    return {
        "rho": f"{rho:.3f}",
        "pvalue": f"{pvalue:.3g}",
        "n": stats["n"],
        "reading": reading,
    }


class OverviewReport:
    """Render panvita_overview.html for a finished run."""

    def __init__(self, results, options=None, comparative=None, association=None,
                 errors=None, started_at=None, aligners=None, strains=None,
                 sqlite_path=None):
        self.results = [r for r in results if r.matrix is not None and not r.matrix.empty]
        self.options = options or get_options()
        self.comparative = comparative
        self.association = association
        self.errors = list(errors or [])
        self.started_at = started_at
        self.aligners = list(aligners or [])
        self.strains = list(strains or [])
        self.sqlite_path = sqlite_path

    def _elapsed(self):
        if not self.started_at:
            return "not recorded"
        delta = datetime.now() - self.started_at
        minutes, seconds = divmod(int(delta.total_seconds()), 60)
        hours, minutes = divmod(minutes, 60)
        if hours:
            return f"{hours}h {minutes}m {seconds}s"
        if minutes:
            return f"{minutes}m {seconds}s"
        return f"{seconds}s"

    def _database_context(self, result):
        counts = result.pan_counts()
        figures = []
        for fragment, title in PREVIEW_FIGURES:
            name = result.find_output(
                fragment, extensions=(".png", ".pdf")
            )
            if not name:
                continue
            figure = _read_figure(result.output_path(name), title)
            if figure:
                figures.append(figure)

        interactive = []
        for name in result.outputs:
            if name.endswith(".html"):
                title = (
                    "3D strain similarity network"
                    if "strains" in name else "3D gene interaction network"
                )
                interactive.append({
                    "title": title, "href": _href(result.output_path(name)),
                })

        figure_names = {figure["href"] for figure in figures}
        data_files, other_files = [], []
        for name in sorted(result.outputs):
            entry = {"name": name, "href": _href(result.output_path(name))}
            if entry["href"] in figure_names or name.endswith(".html"):
                continue
            if name.endswith((".csv", ".xlsx", ".tsv")):
                data_files.append(entry)
            else:
                other_files.append(entry)

        return {
            "name": result.display_name,
            "flag": result.db_param,
            "category": result.category,
            "category_label": CATEGORY_LABELS.get(result.category, "Other"),
            "genes": len(result.genes),
            "strains": len(result.strains),
            "core": counts["Core"],
            "accessory": counts["Accessory"],
            "exclusive": counts["Exclusive"],
            "results_dir": result.results_dir,
            "results_href": _href(result.results_dir),
            "figures": figures,
            "interactive": interactive,
            "data_files": data_files,
            "other_files": other_files,
        }

    def _comparative_context(self):
        outcome = self.comparative
        if outcome is None:
            return None

        figures = []
        for name in outcome.files:
            if name.endswith((".png", ".pdf")):
                title = "Resistance versus virulence"
                if "cooccurrence" in name:
                    title = "Gene co-occurrence"
                elif "venn" in name:
                    title = "Strain overlap"
                figure = _read_figure(outcome.path(name), title)
                if figure:
                    figures.append(figure)

        overlap = outcome.core_overlap or {}
        overlap_rows = [
            ("Carrying both classes", len(overlap.get("with_both", []))),
            ("Resistance genes only", len(overlap.get("with_resistance_only", []))),
            ("Virulence genes only", len(overlap.get("with_virulence_only", []))),
            ("Neither class", len(overlap.get("with_neither", []))),
            ("Core resistance genes", len(overlap.get("resistance_core_genes", []))),
            ("Core virulence genes", len(overlap.get("virulence_core_genes", []))),
        ]

        doubly_armed = []
        if outcome.scores is not None and "Doubly_armed" in outcome.scores:
            doubly_armed = [
                str(strain)
                for strain in outcome.scores.index[outcome.scores["Doubly_armed"]]
            ]

        top_pairs = []
        if outcome.pairs is not None and not outcome.pairs.empty:
            for _, row in outcome.pairs.head(15).iterrows():
                top_pairs.append({
                    "resistance": row["Resistance_gene"],
                    "virulence": row["Virulence_gene"],
                    "both": int(row["Strains_with_both"]),
                    "jaccard": row["Jaccard"],
                })

        interactive = outcome.interactive_figure
        return {
            "output_dir": outcome.output_dir,
            "dir_href": _href(outcome.output_dir),
            "resistance_databases": outcome.resistance_databases,
            "virulence_databases": outcome.virulence_databases,
            "spearman": _read_correlation(outcome.spearman),
            "figures": figures,
            "interactive_href": _href(outcome.path(interactive)) if interactive else None,
            "overlap_rows": [{"label": label, "count": count}
                             for label, count in overlap_rows],
            "doubly_armed": doubly_armed,
            "top_pairs": top_pairs,
            "files": [
                {"name": name, "href": _href(outcome.path(name))}
                for name in sorted(outcome.files)
            ],
        }

    def _association_context(self):
        outcome = self.association
        if outcome is None or outcome.table is None or outcome.table.empty:
            return None

        figures = []
        for name in outcome.files:
            if name.endswith((".png", ".pdf")):
                figure = _read_figure(outcome.path(name), "Volcano plot")
                if figure:
                    figures.append(figure)

        top_hits = []
        source = outcome.significant
        if source is None or source.empty:
            source = outcome.table.head(0)
        for _, row in source.head(20).iterrows():
            top_hits.append({
                "phenotype": row["Phenotype"],
                "group": row["Group"],
                "gene": row["Gene"],
                "database": row["Database"],
                "in_group": f"{int(row['Present_in_group'])}/{int(row['Genomes_in_group'])}",
                "in_rest": f"{int(row['Present_in_rest'])}/{int(row['Genomes_compared'])}",
                "odds_ratio": (
                    "inf" if row["Odds_ratio"] == float("inf")
                    else f"{row['Odds_ratio']:.2f}"
                ),
                "qvalue": f"{row['Q_value']:.3g}",
            })

        return {
            "output_dir": outcome.output_dir,
            "dir_href": _href(outcome.output_dir),
            "phenotypes": outcome.phenotypes,
            "matched": len(outcome.matched_strains),
            "unmatched_genomes": outcome.unmatched_genomes,
            "unmatched_metadata": outcome.unmatched_metadata,
            "skipped": outcome.skipped,
            "alpha": outcome.alpha,
            "n_tests": len(outcome.table),
            "n_significant": outcome.n_significant,
            "top_hits": top_hits,
            "figures": figures,
            "files": [
                {"name": name, "href": _href(outcome.path(name))}
                for name in sorted(outcome.files)
            ],
        }

    def build_context(self):
        strains = self.strains or sorted(
            {strain for result in self.results for strain in result.strains}
        )
        notes = []
        if self.comparative is not None:
            notes.extend(self.comparative.truncated)

        return {
            "version": VERSION,
            "generated_at": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
            "elapsed": self._elapsed(),
            "genomes": len(strains),
            "strain_names": strains,
            "aligners": self.aligners,
            "identity": self.options.identity,
            "coverage": self.options.coverage,
            "evalue": self.options.evalue,
            "threads": self.options.threads,
            "file_type": self.options.file_type,
            "databases": [self._database_context(r) for r in self.results],
            "comparative": self._comparative_context(),
            "association": self._association_context(),
            "errors": [error.strip() for error in self.errors],
            "notes": notes,
            "sqlite_href": _href(self.sqlite_path),
            "sqlite_name": os.path.basename(self.sqlite_path) if self.sqlite_path else None,
        }

    def render(self, path=None):
        """Write the report and return its path (None when it was skipped)."""
        path = path or DEFAULT_FILENAME

        if not self.results:
            LOGGER.info("Overview report skipped: no database produced results.")
            return None
        if Environment is None:
            LOGGER.warning(
                "Overview report skipped: Jinja2 is not installed "
                "(pip install jinja2)."
            )
            return None

        LOGGER.info("\nBuilding the overview report...")
        try:
            environment = Environment(autoescape=True)
            template = environment.from_string(TEMPLATE)
            rendered = template.render(**self.build_context())
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(rendered)
        except OSError as exc:
            LOGGER.error("The overview report could not be written: %s", exc)
            return None
        except Exception as exc:  # noqa: BLE001 - never abort a finished run
            LOGGER.error("The overview report could not be rendered: %s", exc)
            return None

        LOGGER.info(
            "Overview report ready: %s (the per-database folders are untouched)",
            path,
        )
        return path


# Kept for symmetry with the rest of the code base: escaping helper used by the
# tests to check that gene names with "<" or "&" survive the template.
escape = html.escape
