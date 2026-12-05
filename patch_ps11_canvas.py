"""Align PS 11 artifacts to exact Canvas checklist paths, Page 1 URLs & PDF export."""
import base64, io, json, shutil, textwrap
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib.backends.backend_pdf import PdfPages

mp10 = json.load(open("results.json"))
cohorts = mp10["silver_cohort_stratified_advisory"]
coh_line = ", ".join(
    f"`{d}` Macro-F1={v['macro_f1']:.4f} (ECE10={v['ece_10']:.4f})"
    for d, v in cohorts.items()
)

old_memo = open("ethics_memo.md").read()
hdr = (
    "# PS 11: Ethics, Data Storytelling, & Dashboards\n"
    "- **GitHub Repository:** https://github.com/boredoom/cis531-731-2026_fall\n"
    "- **Submission Tag (`ps11-submission`):** https://github.com/boredoom/cis531-731-2026_fall/releases/tag/ps11-submission\n"
)
body = old_memo.split("\n", 2)[2]
body = body.replace(
    "native RRF boost).",
    f"native RRF boost). Across MP 10 temporal cohorts, slice Macro-F1/ECE10 vary across eras ({coh_line}), motivating per-cohort uncertainty tracking.",
)
new_memo = hdr + "\n" + body
for fn in ("ethics_memo.md", "report.md"):
    open(fn, "w").write(new_memo)

lines = []
for raw in new_memo.splitlines():
    lines.extend(textwrap.wrap(raw, 102) if raw.strip() else [""])
pages = [lines[i : i + 76] for i in range(0, len(lines), 76)]
assert len(pages) <= 4
for out_p in ("ethics_memo.pdf", "report.pdf"):
    with PdfPages(out_p) as pdf:
        for idx, pl in enumerate(pages):
            fig = plt.figure(figsize=(8.5, 11))
            ax = fig.add_axes([0.05, 0.04, 0.90, 0.91])
            ax.axis("off")
            ax.text(0, 0.99, f"PS 11 Ethics, Storytelling & Dashboard Memo ({idx+1}/{len(pages)})", fontsize=9.5, fontweight="bold", family="monospace", va="top", parse_math=False)
            ax.text(0, 0.955, "\n".join(pl), fontsize=7.1, family="monospace", va="top", linespacing=1.16, parse_math=False)
            pdf.savefig(fig)
            plt.close(fig)

html = open("ps11_dashboard.html").read()
shutil.copyfile("ps11_dashboard.html", "dashboard_export.html")
shutil.copyfile("ps11_dashboard.ipynb", "notebooks/ps11_dashboard.ipynb")

imgs = []
for chunk in html.split("data:image/png;base64,")[1:]:
    b64 = chunk.split("'")[0].split('"')[0]
    imgs.append(mpimg.imread(io.BytesIO(base64.b64decode(b64)), format="png"))

with PdfPages("dashboard_export.pdf") as pdf:
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.5))
    fig.suptitle("PS 11 Regional Hip-Hop Curation Dashboard (Views 1-4 | Zero Lyrics)", fontsize=12, fontweight="bold")
    for ax, im in zip(axes.ravel(), imgs[:4]):
        ax.imshow(im)
        ax.axis("off")
    plt.tight_layout()
    pdf.savefig(fig)
    plt.close(fig)

    fig2 = plt.figure(figsize=(11, 8.5))
    ax_top = fig2.add_axes([0.15, 0.38, 0.70, 0.55])
    ax_top.imshow(imgs[4])
    ax_top.axis("off")
    ax_bot = fig2.add_axes([0.06, 0.05, 0.88, 0.28])
    ax_bot.axis("off")
    lim_txt = (
        "PROVENANCE, BIAS & LIMITATIONS PANEL (Last Refresh: 2026-12-05 UTC)\n"
        "- Sources & Licenses: MusicBrainz/Wikidata (public_domain CC0); RYM, Slang Lexicon, ephemeral 30s DSP\n"
        "  scalars & 768-d vectors (instructor_provided non-consumptive metadata; zero copyrighted lyrics displayed).\n"
        "- Uncertainty: Gold RAG(k=5) Macro-F1 = 0.5974, Post-Cal 10-bin ECE = 0.0566; n=50 CI half-width = +/-0.112.\n"
        "- Known Biases: Ecological fallacy (release cohorts != listener demographics); 1.37% missing CDN previews\n"
        "  imputed via Hierarchical Median Imputation (dsp_imputed=True); AAE dialect OOV mitigated via slang RRF."
    )
    ax_bot.text(0, 0.95, lim_txt, fontsize=9.5, family="monospace", va="top", bbox=dict(boxstyle="round", facecolor="#fef3c7", edgecolor="#D55E00"))
    pdf.savefig(fig2)
    plt.close(fig2)

for f in ("ethics_memo.pdf", "dashboard_export.pdf", "dashboard_export.html", "GenAI.pdf"):
    shutil.copyfile(f, f"/workspaces/canvas_uploads/ps11/{f}")
print("[OK] PS 11 Canvas files ready -> /workspaces/canvas_uploads/ps11/")
