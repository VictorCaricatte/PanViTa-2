# PanViTa 2 — Pan Virulence and resisTance Analysis

[![Python Version](https://img.shields.io/badge/python-3.8%2B-blue.svg)](https://python.org)
[![Version](https://img.shields.io/badge/Version-2.0.4-red.svg)]()
[![Platform](https://img.shields.io/badge/Platform-Linux%20%7C%20Windows-lightgrey.svg)]()
[![DOI](https://img.shields.io/badge/DOI-10.3389%2Ffbinf.2023.1070406-blue.svg)](https://doi.org/10.3389/fbinf.2023.1070406)

##  About PanViTa 2

**PanViTa 2** (Pan Virulence and resisTance Analysis) is a bioinformatics software for large-scale comparative genomics of prokaryotes. It automatically screens multiple annotated genomes against curated databases of antimicrobial resistance genes and virulence factors, classifies genes into Core, Accessory, and Exclusive categories, and produces publication-ready visualizations and tabular reports — all from a single command.

PanViTa 2 is a complete rewrite of the original PanViTa ([Rodrigues *et al.*, 2023](https://doi.org/10.3389/fbinf.2023.1070406)), featuring a fully modular architecture, parallel alignment execution, seven supported databases, advanced visualizations (UpSet plots, PCoA, interactive 3D networks), cross-database resistance × virulence comparison, genotype–phenotype association testing, a consolidated SQLite export, an HTML overview report, and cross-platform support.

##  What is it for?

- **Resistance Analysis**: Identification of resistance genes to antibiotics, heavy metals, and biocides
- **Virulence Factors**: Detection of pathogenicity and virulence-related genes
- **Comparative Genomics**: Simultaneous comparison of any number of genomes
- **Molecular Epidemiology**: Studies of resistance and virulence dissemination across strains
- **Genomic Surveillance**: Monitoring of pathogen resistance profiles at the population level
- **Pan-genome Studies**: Classification of the resistome/virulome into core, accessory, and strain-exclusive components
- **Genotype–Phenotype Association**: Ranking genes associated with a phenotype (e.g. clinical origin, resistant phenotype)

---

##  Main Features

###  Supported Databases

| Flag | Database | Sequence type | Focus |
|------|----------|---------------|-------|
| `-card` | **CARD** — Comprehensive Antibiotic Resistance Database (protein homolog model) | Protein | Antibiotic resistance |
| `-bacmet` | **BacMet** — Antibacterial Biocide and Metal Resistance Genes (Experimentally Confirmed) | Protein | Metal and biocide resistance |
| `-megares` | **MEGARes v3** — MEGARes Antimicrobial Resistance Database | Nucleotide | Antimicrobial resistance |
| `-vfdb` | **VFDB** — Virulence Factor Database (core set A) | Protein | Virulence factors |
| `-resfinder` | **ResFinder** — Resistance gene identification | Nucleotide | Antibiotic resistance |
| `-argannot` | **ARG-ANNOT** — Antibiotic Resistance Gene Annotation v6 | Protein | Antibiotic resistance |
| `-victors` | **Victors** — Victors Virulence Factors Database (proteins) | Protein | Virulence factors |
| `-victors-nucl` | **Victors** — Victors Virulence Factors Database (genes) | Nucleotide | Virulence factors |
| `-custom [path]` | **Custom** — User-provided protein FASTA database | Protein | Any |

All databases are **downloaded and indexed automatically** on first use. Files are fetched from a curated mirror ([DataBase-for-Bioinformatics](https://github.com/VictorCaricatte/DataBase-for-Bioinformatics)), with the original upstream URL as a fallback when one is available. Every download is validated (minimum size and FASTA format) before indexing.

> **Nucleotide databases** (MEGARes, ResFinder, Victors-nucl) are searched with **BLAST `tblastn`**. DIAMOND cannot search them, so with `-diamond` they are skipped; use `-blast` or `-both` to include them.

###  Alignment Tools

| Tool | Flag | Description |
|------|------|-------------|
| **DIAMOND** | `-diamond` | Fast protein aligner — recommended for large datasets |
| **BLAST** | `-blast` | Traditional high-precision protein alignment (`blastp`, and `tblastn` for nucleotide databases) |
| **Both** | `-both` | Runs DIAMOND and BLAST independently, generating separate result sets for cross-validation |

Both tools are downloaded and managed automatically (DIAMOND v2.2.2 and BLAST+ 2.17.0). BLAST+ (~250 MB) is only downloaded when it can be used: it is skipped when `-diamond` is given and no nucleotide database is selected.

> If no aligner flag is given, PanViTa 2 **asks interactively** which aligner to use. Always pass `-diamond`, `-blast` or `-both` in scripts, pipelines and HPC jobs.

###  Generated Visualizations

| Output | Description |
|--------|-------------|
| **Heatmap / Clustermap** | Presence/absence matrix coloured by identity (%); the clustermap is hierarchically clustered |
| **Scatter heatmap and joint distribution** | Alternative views of the identity values across genes and strains |
| **Pan-genome Rarefaction Curves** | Permutation-based pan-genome and core-genome curves as genomes accumulate, with a Heaps' law fit (open/closed pan-genome) |
| **UpSet Plot** | Intersection structure of gene sets across all genomes |
| **PCoA** | Principal Coordinates Analysis (Jaccard distance) projecting genomes by gene content, with K-means groups and confidence ellipses |
| **Interactive 3D Networks** | Gene co-occurrence network and strain similarity network (Jaccard similarity > 0.75), as interactive HTML |
| **Radar Plot** | Gene-content profile of every strain |
| **Distribution Bar Charts** | Core/Accessory/Exclusive breakdown per drug class, resistance mechanism, compound, or virulence category |
| **Detailed Reports** | Long-format CSV and Excel reports per genome per gene with metadata |

###  Consolidated Outputs (whole run)

These outputs are complementary: every per-database `Results_*` folder is still produced exactly as before.

| Output | Description | Disable with |
|--------|-------------|--------------|
| **Overview report** (`panvita_overview.html`) | Single self-contained page that summarises the run, previews the figures and links into every `Results_*` folder | `-no-overview` |
| **Resistance × virulence comparison** (`Comparative_*`) | Combined strain × gene table, resistance vs. virulence score per strain, Spearman correlation, cross co-occurrence and core overlap. Runs when at least one resistance and one virulence database are selected | `-no-comparative` |
| **SQLite export** (`panvita_results.db`) | Every result in normalised SQL tables; successive runs accumulate in the same file | `-no-sqlite` |
| **Genotype–phenotype association** (`Association_*`) | Fisher's exact test of every gene against every phenotype, with Benjamini–Hochberg FDR correction | only runs with `-metadata` |

###  Advanced Features

- **Automatic download** of genomes from NCBI (GenBank and FASTA formats)
- **Automatic genome annotation** via PROKKA integration
- **Parallel alignment execution** — genomes are aligned concurrently, with the available threads split between jobs (`-t`)
- **Gene classification** into Core / Accessory / Exclusive categories
- **Save-genes mode** — exports found gene sequences in `.faa` files per genome
- **Genotype–phenotype association** with FDR control (`-metadata`, `-fdr`)
- **Cross-platform support** (Windows and Linux)
- **Customizable thresholds** for identity and coverage
- **Safe downloads** — TLS certificates are verified by default
- **Logging** — `-quiet`, `-verbose` and `-log-file`, plus timestamped `.err` files summarising every error of the run

---

##  Installation

### Clone the Repository

```bash
git clone https://github.com/VictorCaricatte/PanViTa-2.git
cd PanViTa-2
```

PanViTa 2 is a **Python package**: the folder that contains `panvita.py`, `cli.py`, `__init__.py` and `__main__.py`. It can be run as a script (`python3 panvita.py`) or as a package (`python3 -m <package_folder>`) — see [How to Use](#how-to-use).

> The package folder name must be a valid Python identifier (letters, digits and `_` only), e.g. `panvita` or `Panvita2` — **not** `PanViTa-2`. Rename the folder if needed.

### Python Dependencies

```bash
pip install pandas numpy matplotlib seaborn networkx scikit-learn scipy upsetplot plotly jinja2 biopython openpyxl adjustText wget
```

| Package | Used for | Required |
|---------|----------|----------|
| `pandas`, `numpy`, `matplotlib`, `seaborn`, `scipy`, `scikit-learn`, `upsetplot` | Analysis and figures | Yes |
| `biopython` | GenBank parsing | Yes |
| `plotly`, `networkx` | Interactive 3D networks and interactive comparative plot | Yes |
| `jinja2` | `panvita_overview.html` report | Yes |
| `openpyxl` | Excel (`.xlsx`) copies of the reports (CSV is always written) | Recommended |
| `adjustText` | Non-overlapping labels in the PCoA | Optional |
| `wget` | Download progress bar | Optional |

For the graphical interface:

```bash
pip install PyQt6 PyQt6-WebEngine psutil
```

(`PyQt6-WebEngine` shows the interactive HTML graphs inside the interface and `psutil` the hardware monitor; both are optional.)

### System Dependencies

#### Linux (Ubuntu / Debian)
```bash
sudo apt update
sudo apt install build-essential libstdc++6 libgomp1
```

#### Linux (CentOS / RHEL)
```bash
sudo yum groupinstall 'Development Tools'
sudo yum install libstdc++-devel libgomp
```

#### Windows
Install the **Microsoft Visual C++ Redistributable** before running PanViTa 2:
- [Download x64](https://aka.ms/vs/17/release/vc_redist.x64.exe)
- [Download x86](https://aka.ms/vs/17/release/vc_redist.x86.exe)

PanViTa 2 checks these libraries at start-up and stops with instructions if any of them is missing.

### System Libraries Reference

| Function | Windows | Linux |
|----------|---------|-------|
| C++ standard library | `msvcp140.dll` | `libstdc++.so.6` |
| Compiler runtime | `vcruntime140.dll` | `libgcc_s.so.1` |
| Standard C library | `msvcrt.dll` | `libc.so.6` |
| OpenMP support | `vcomp140.dll` | `libgomp.so.1` |

### Optional Tools

The following tools must be installed separately by the user if needed:

| Tool | Purpose | Installation |
|------|---------|-------------|
| [PROKKA](https://github.com/tseemann/prokka) | Prokaryotic genome annotation (`-a`) | `conda install -c bioconda prokka` |
| [mlst](https://github.com/tseemann/mlst) | Multi-locus sequence typing | `conda install -c bioconda mlst` |

If PROKKA is not on your `PATH`, give its location with `--prokka /path/to/prokka`.

> **Note:** If using conda, you may need to deactivate it before running PanViTa 2 to avoid conflicts with auto-downloaded executables: `conda deactivate`

---

##  Supported Input Formats

- **GBK / GBF**: GenBank files from PROKKA annotation or NCBI
- **GBFF**: GenBank files downloaded from NCBI (**must** have `.gbf` or `.gbff` extension)
- **CSV / TSV / TXT**: NCBI Assembly metadata tables (`prokaryotes.csv` style) for the download modes (`-g`, `-a`, `-b`, `-m`). The table must contain the columns `#Organism Name`, `Strain`, `BioSample`, `Size(Mb)`, `GC%`, `RefSeq FTP`, `GenBank FTP` and `Release Date`.
- **Phenotype table (CSV/TSV)** for `-metadata`: one row per genome and one column per phenotype (see [Genotype–Phenotype Association](#genotypephenotype-association))

> Input files can be given by relative or absolute path. GenBank files must contain `CDS` feature blocks with `/locus_tag` and `/translation` qualifiers. Any other positional argument is rejected with an error.

---

##  How to Use

###  Running PanViTa 2

There are **two ways** to run PanViTa 2:

---

#### 1.  Graphical Interface (Recommended for new users)

PanViTa 2 includes a graphical user interface (GUI) built with **PyQt6**. To launch it, run from inside the package folder:

```bash
python3 Interface.py
```

The interface allows you to configure databases, alignment tools, thresholds, and input files through a user-friendly window — no need to memorize command-line flags. It runs the core as `python -m <package>` in the background, supports a queue of analyses and a run history, previews figures and interactive HTML graphs, and is available in English and Portuguese. By default, results are written to `~/PanViTa_runs`.

> ⚠️ **Note:** The graphical interface is currently under active development. Some features may not yet be available. Feedback and bug reports are welcome via [GitHub Issues](https://github.com/VictorCaricatte/PanViTa-2/issues).

---

#### 2.  Command Line (Recommended for advanced users and pipelines)

For scripting, automation, or HPC environments, PanViTa 2 can be run directly from the terminal, from inside the package folder:

```bash
python3 panvita.py [DATABASES] [PARAMETERS] file1.gbk file2.gbk ...
```

Results are written to the **current working directory**. To run it from your data folder instead, give the full path of `panvita.py`:

```bash
cd /path/to/my_genomes
python3 /path/to/panvita/panvita.py -diamond -card *.gbk
```

It can also be run as a package, from the **parent directory** of the package folder (replace `panvita` with the name of your folder):

```bash
python3 -m panvita [DATABASES] [PARAMETERS] file1.gbk file2.gbk ...
```

> With `-m`, use the module name **without** `.py`: `python3 -m panvita.py` fails. On Windows, `python` or `py` can be used instead of `python3`.

---

#### 3.  Standalone Executable (Coming Soon)

A standalone executable version of PanViTa 2 is currently **in development**. It will allow users to run the tool without installing Python or any dependencies. Stay tuned for updates on the [GitHub repository](https://github.com/VictorCaricatte/PanViTa-2).

---

### Basic Syntax

```bash
python3 panvita.py [DATABASES] [PARAMETERS] file1.gbk file2.gbk ...
```

Flags and input files can be given in any order. Every single-dash flag also accepts a double-dash spelling (e.g. `-save-genes` / `--save-genes`).

### Usage Examples

```bash
# Screen genomes against CARD and VFDB
python3 panvita.py -diamond -card -vfdb strain1.gbk strain2.gbk strain3.gbk

# Use all databases at once (BLAST is needed for the nucleotide databases)
python3 panvita.py -both -card -vfdb -bacmet -megares -resfinder -argannot -victors -victors-nucl *.gbk

# Use DIAMOND only with custom thresholds and 16 threads
python3 panvita.py -diamond -card -i 80 -c 80 -t 16 *.gbk

# Use BLAST only
python3 panvita.py -blast -vfdb *.gbk

# Run both aligners and generate independent result sets
python3 panvita.py -both -card -vfdb *.gbk

# Use a custom protein FASTA database
python3 panvita.py -diamond -custom /path/to/mydb.fasta *.gbk

# Keep intermediate files, save found gene sequences and write PNG figures
python3 panvita.py -diamond -card -keep -save-genes -png *.gbk

# Test genes against phenotypes (Fisher's exact test + FDR)
python3 panvita.py -diamond -card -vfdb -metadata phenotypes.csv -fdr 0.05 *.gbk

# Download missing databases and tools
python3 panvita.py -update
```

### Main Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-i [value]` | Minimum identity (%) to consider a gene present | `70` |
| `-c [value]` | Minimum coverage (%) to consider a gene present | `70` |
| `-t [value]` | Number of threads | all available CPUs |
| `-diamond` | Use DIAMOND only | — |
| `-blast` | Use BLAST only | — |
| `-both` | Run both aligners independently | — |
| `-d` | Use the DIAMOND installed on the system (`PATH`) instead of the bundled one | — |
| `-keep` / `-k` | Keep intermediate protein (`faa/`) and position (`Positions_1/`) files | `False` |
| `-pdf` | Save figures as PDF | default |
| `-png` | Save figures as PNG (high memory) — cannot be combined with `-pdf` | `False` |
| `-save-genes` | Save found gene sequences per genome (`.faa`) | `False` |
| `-metadata [path]` | Phenotype table for the genotype–phenotype association | — |
| `-fdr [value]` | Significance threshold on the q-value (FDR) | `0.05` |
| `-no-overview` | Do not build `panvita_overview.html` | — |
| `-no-comparative` | Do not run the resistance × virulence comparison | — |
| `-no-sqlite` | Do not write `panvita_results.db` | — |
| `-update` / `-u` | Check databases and tools, downloading whatever is missing | — |
| `-quiet` | Only print warnings and errors | — |
| `-verbose` | Print debug information (external command lines, stack traces) | — |
| `-log-file [path]` | Also write a detailed log to this file | — |
| `--insecure-ssl` | Disable TLS certificate verification for downloads (**not recommended**) | — |
| `-h` / `-help` | Print help and exit | — |
| `-v` / `-version` | Print version and exit | — |

An e-value cut-off of `5e-06` is always applied to the alignments.

### NCBI Download and Annotation Modes

>  **These features are currently in testing.**

```bash
# Download FASTA genome assemblies from NCBI (also writes PROKKA.sh)
python3 panvita.py -g ncbi_assembly_table.csv

# Download and annotate genomes with PROKKA
python3 panvita.py -a ncbi_assembly_table.csv

# Download GenBank (.gbff) files
python3 panvita.py -b ncbi_assembly_table.csv

# Extract BioSample metadata (includes MLST)
python3 panvita.py -m ncbi_assembly_table.csv

# Use strain name as locus_tag prefix / file name (with -b, -g or -a)
python3 panvita.py -b -s ncbi_assembly_table.csv

# Download and analyse in one step
python3 panvita.py -diamond -b -card -vfdb ncbi_assembly_table.csv
```

When no database is selected, the downloaded GenBank files are moved to a `GenBank_[DD-MM-YYYY_HH-MM-SS]/` folder. With a database flag, the downloaded (or PROKKA-annotated) genomes are analysed directly.

> **Note:** `-m` is accepted but the BioSample/MLST extraction is not producing output in the current version.

### Genotype–Phenotype Association

With `-metadata phenotypes.csv`, every gene found in every database is tested against every phenotype with a two-sided **Fisher's exact test** on the 2×2 presence/absence table; p-values are corrected with **Benjamini–Hochberg** and the q-value decides significance (`-fdr`, default `0.05`).

- The table needs one row per genome and one column per phenotype. The genome identifier column may be named `strain`, `genome`, `sample`, `isolate`, `id`, `assembly` or `file` (singular or plural), and its values must match the input file names without extension.
- A phenotype with two groups compares them directly; with more groups (up to 10), each group is compared against all the others.
- Each compared group needs at least 2 genomes.

> Bacterial genomes are clonal, so genes that travel together in a lineage will be associated together. The output is a ranked list of hypotheses, not causal evidence.

---

##  Workflow Description

```
Input GBK/GBF files
        │
        ▼
┌───────────────────────────────┐
│  1. Dependency Check          │  System libraries checked; DIAMOND and BLAST downloaded if missing
│  2. Database Check            │  Databases downloaded (in parallel) and indexed
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│  3. GBK Parsing               │  CDS features extracted (Biopython) → protein FASTA per genome
│  4. Position Extraction       │  Genomic coordinates stored for each CDS
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│  5. Parallel Alignment        │  Each genome aligned concurrently against each database
│     (DIAMOND / BLAST / Both)  │  blastp / tblastn for nucleotide databases
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│  6. Result Mining             │  Hits filtered by identity (-i), coverage (-c) and e-value
│                               │  Best-hit selection per query–subject pair
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│  7. Presence/Absence Matrix   │  Genes × Strains matrix with identity values
│  8. Gene Classification       │  Core / Accessory / Exclusive
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│  9. Visualizations            │  Heatmaps, Rarefaction, UpSet, PCoA, 3D Networks, Radar, Barplots
│ 10. Tabular Reports           │  CSV and Excel detailed reports
└───────────────────────────────┘
        │
        ▼
   Results_[DB]_[DD-MM-YYYY_HH-MM-SS]/
        │
        ▼
┌───────────────────────────────┐
│ 11. Consolidated Outputs      │  Resistance × virulence comparison, genotype–phenotype
│                               │  association, SQLite export, overview report
└───────────────────────────────┘
```

### Gene Classification Criteria

| Class | Criterion |
|-------|-----------|
| **Core** | Present in **all** analysed genomes |
| **Accessory** | Present in **more than one** but **not all** genomes |
| **Exclusive** | Present in **exactly one** genome |

---

##  File Structure

```
panvita/                    # Package folder (must be a valid Python identifier)
├── __init__.py             # Package marker and version
├── __main__.py             # Entry point for "python -m panvita"
├── panvita.py              # Main execution orchestrator
├── cli.py                  # Command-line parsing and validated options
├── config.py               # System checks, SSL configuration, platform detection
├── logger.py               # Logging setup (-quiet, -verbose, -log-file)
├── runner.py               # Safe execution of external tools (DIAMOND, BLAST+, PROKKA)
├── dependences.py          # DIAMOND and BLAST download and management
├── db_sources.py           # Registry of database URLs, mirrors, and index names
├── bank.py                 # Database download, validation, and indexing
├── ncbi.py                 # NCBI FTP downloads; PROKKA integration
├── functions.py            # GBK parsing, protein extraction, alignment, result mining
├── visualization.py        # Figure generation and per-database reports
├── results.py              # In-memory record of every database analysis
├── comparative.py          # Resistance × virulence comparison
├── association.py          # Genotype–phenotype association (Fisher + FDR)
├── database_export.py      # Consolidated SQLite export
├── report.py               # panvita_overview.html report
├── utils.py                # File download, extraction, and cleanup utilities
├── Interface.py            # PyQt6 graphical interface
└── README.md               # This file

Created on the first run:
├── DB/                     # Databases
│   ├── bacmet_2.*
│   ├── card_protein_homolog_model.*
│   ├── aro_index.tsv
│   ├── megares_v3.*
│   ├── vfdb_core.*
│   ├── resfinder.*
│   ├── argannot.*
│   ├── victors*.*
│   └── latlon.csv
└── Dependences/            # DIAMOND and BLAST executables
```

`DB/` and `Dependences/` are created in the working directory of the **first** run. Their locations are then stored in `.panvita.db.paths` and `.panvita.dp.paths` inside the package folder and reused by every later run, from any directory. Delete or edit those two files to move them.

---

##  Output Formats

| Format | Description |
|--------|-------------|
| **CSV** | Presence/absence matrices, gene tables, detailed reports |
| **XLSX** | Detailed reports in Excel format |
| **PDF / PNG** | All static visualizations and figures |
| **HTML** | Interactive 3D networks, interactive comparative plot, overview report |
| **SQLite** | Consolidated results of every run (`panvita_results.db`) |
| **FASTA** | Protein sequences of found genes (optional, `-save-genes`) |
| **TAB** | Raw and filtered alignment tabular outputs |

### Output Files Reference

Files inside each `Results_[db]_[timestamp]/` folder (`[ext]` is `pdf` or `png`). With `-both`, the folder and file names also carry the aligner (`_diamond` / `_blast`).

| File / Directory | Description |
|-----------------|-------------|
| `matriz_[db].csv` | Presence/absence matrix with identity values (genes × strains) |
| `[db]_gene_count.csv` | Number of genomes carrying each gene, and which ones |
| `[db]_strain_count.csv` | Number of genes per genome, and which ones |
| `[db]_pan.csv` / `[db]_pan.[ext]` | Cumulative pan and core counts and their line plot |
| `[db]_curve_*_rarefaction.[ext]` | Permutation-based pan-genome and core-genome rarefaction curves |
| `heatmap_[db].[ext]` | Identity heatmap |
| `clustermap_[db].[ext]` | Hierarchically clustered heatmap |
| `scatter_heatmap_[db].[ext]` | Scatter-style heatmap |
| `joint_hexbin_[db].[ext]` | Joint and marginal distributions |
| `upsetplot_[db].[ext]` | UpSet plot of shared gene sets across strains |
| `pcoa_jaccard_[db].[ext]` | PCoA of genomes by gene content (Jaccard) |
| `network_3d_[db].html` | Interactive gene co-occurrence network |
| `network_3d_strains_[db].html` | Interactive strain similarity network |
| `radar_plot_[db].[ext]` / `radar_plot_legend_[db].[ext]` | Radar plot of the strains and its legend |
| `card_mechanisms*`, `card_drug_classes*` | CARD breakdown by resistance mechanism and drug class (CSV + bar chart) |
| `megares_mechanisms*`, `megares_drug_classes*` | MEGARes breakdown by resistance mechanism and drug class (CSV + bar chart) |
| `vfdb_mechanisms*` | VFDB breakdown by virulence mechanism (CSV + bar chart) |
| `bacmet_heavy_metals*`, `bacmet_all_compounds.csv` | BacMet breakdown by compound (CSV + heavy metals bar chart) |
| `[db]_detailed_report.csv` | Long-format report: genome × gene × identity × metadata |
| `[db]_detailed_report.xlsx` | Same as above in Excel format |
| `Tabular_1_[db]/` | Raw alignment output files per genome |
| `Tabular_2_[db]/` | Filtered alignment results per genome |

Files in the working directory:

| File / Directory | Description |
|-----------------|-------------|
| `panvita_overview.html` | Overview report of the run |
| `panvita_results.db` | Consolidated SQLite database (accumulates every run) |
| `Comparative_[timestamp]/` | Resistance × virulence comparison (scores, correlation, co-occurrence, core overlap) |
| `Association_[timestamp]/` | Association tests (`association_all_tests.csv`, `association_significant.csv`, one CSV and volcano plot per phenotype) |
| `Found_genes_[db]/` | Found gene sequences per genome (`-save-genes`) |
| `Positions/` | Coordinates and colour of the genes found, per genome |
| `faa/`, `Positions_1/` | Intermediate files (kept only with `-keep`) |
| `panvita_error_[timestamp].err` | Error log (only generated when errors occur) |
| `PROKKA.sh` | Shell script with all PROKKA commands (generated with `-g` or `-a`) |

---

##  Common Troubleshooting

### `No module named ...` / `Error while finding module specification`
- With `-m`, drop the `.py`: use `python3 -m panvita`, not `python3 -m panvita.py`. Or simply run `python3 panvita.py` (see [Command Line](#2--command-line-recommended-for-advanced-users-and-pipelines)).
- Check that the package folder name is a valid Python identifier (e.g. `Panvita2`, not `PanViTa-2`).

### DIAMOND or BLAST won't run
1. Verify system dependencies are installed
2. Delete the `Dependences/` folder and run `python3 panvita.py -update` to download the tools again
3. On Windows, install [Visual C++ Redistributable](https://aka.ms/vs/17/release/vc_redist.x64.exe)

### Error: `mdb_env_open` (BLAST LMDB)
```bash
# Set the environment variable before running
export BLASTDB_LMDB_MAP_SIZE=1000000

# Or re-download databases and tools entirely
rm -rf DB/ Dependences/
python3 panvita.py -update
```

### Updating the databases
`-update` downloads only what is **missing**. To get a fresh copy of a database, delete its files from `DB/` (or the whole folder) and run `python3 panvita.py -update`.

### SSL / Download Failures
Downloads verify TLS certificates by default. On corporate networks with a broken certificate store, prefer fixing the local certificate store; as a last resort, `--insecure-ssl` disables the verification for that run (the downloaded databases can then no longer be trusted to come from the real source). Also check your network connection and proxy settings.

### No genes found in output
- Check the `.err` log file for errors (run with `-verbose -log-file run.log` for details)
- Identity/coverage thresholds may be too stringent — try lowering with `-i 60 -c 60`
- Ensure input GenBank files contain `/translation` qualifiers (use PROKKA-annotated files)
- Nucleotide databases (MEGARes, ResFinder, Victors-nucl) are skipped with `-diamond`; use `-blast` or `-both`
- Re-download the databases (see [Updating the databases](#updating-the-databases))

### The run stops waiting for input
No aligner flag was given, so PanViTa 2 is asking which aligner to use. Add `-diamond`, `-blast` or `-both`.

### Conda conflicts
```bash
conda deactivate
python3 panvita.py -diamond -card *.gbk
```

---

##  References and Citations

If you use PanViTa 2 in your research, **please cite all relevant tools and databases**. PanViTa 2 automatically prints the relevant citations at the end of each run.

### PanViTa

> Rodrigues DN, Oliveira V *et al.* **PanViTa: Pan Virulence and resisTance Analysis.** *Frontiers in Bioinformatics*, 2023.  
> 🔗 https://doi.org/10.3389/fbinf.2023.1070406

### Databases

| Database | Reference | DOI |
|----------|-----------|-----|
| **CARD** | Alcock BP *et al.* CARD 2020: antibiotic resistome surveillance with the comprehensive antibiotic resistance database. *Nucleic Acids Research*, 2020. | https://doi.org/10.1093/nar/gkz935 |
| **BacMet** | Pal C *et al.* BacMet: antibacterial biocide and metal resistance genes database. *Nucleic Acids Research*, 2014. | https://doi.org/10.1093/nar/gkt1252 |
| **VFDB** | Liu B *et al.* VFDB 2019: a comparative pathogenomic platform with an interactive web interface. *Nucleic Acids Research*, 2019. | https://doi.org/10.1093/nar/gky1080 |
| **MEGARes v3** | Bonin N *et al.* MEGARes and AMR++, v3.0: an updated comprehensive database of antimicrobial resistance determinants and an improved software pipeline for classification using high-throughput sequencing. *Nucleic Acids Research*, 2023. | https://doi.org/10.1093/nar/gkac1047 |
| **ResFinder** | Zankari E *et al.* Identification of acquired antimicrobial resistance genes. *Journal of Antimicrobial Chemotherapy*, 2012. | https://doi.org/10.1093/jac/dks261 |
| **ARG-ANNOT** | Gupta SK *et al.* ARG-ANNOT: a new bioinformatic tool to discover antibiotic resistance genes in bacterial genomes. *Antimicrobial Agents and Chemotherapy*, 2014. | https://doi.org/10.1128/AAC.01310-13 |
| **Victors** | Sayers S *et al.* Victors: a web-based knowledge base of virulence factors in human and animal pathogens. *Nucleic Acids Research*, 2019. | https://doi.org/10.1093/nar/gky999 |

### Alignment Tools

| Tool | Reference | DOI |
|------|-----------|-----|
| **DIAMOND** | Buchfink B, Xie C, Huson DH. Fast and sensitive protein alignment using DIAMOND. *Nature Methods*, 2015. | https://doi.org/10.1038/nmeth.3176 |
| **BLAST** | Altschul SF *et al.* Basic local alignment search tool. *Journal of Molecular Biology*, 1990. | https://doi.org/10.1016/S0022-2836(05)80360-2 |

### Optional Tools (cite if used)

| Tool | Reference | DOI |
|------|-----------|-----|
| **PROKKA** | Seemann T. Prokka: rapid prokaryotic genome annotation. *Bioinformatics*, 2014. | https://doi.org/10.1093/bioinformatics/btu153 |
| **mlst** | Jolley KA, Maiden MCJ. BIGSdb: Scalable analysis of bacterial genome variation at the population level. *BMC Bioinformatics*, 2010. | https://doi.org/10.1186/1471-2105-11-595 |

---

##  Contact and Support

- **Email**: victorsc@ufmg.br | dlnrodrigues@ufmg.br | vinicius.oliveira.1444802@sga.pucminas.br
- **Institution**: Universidade Federal de Minas Gerais (UFMG) / PUC Minas
- **GitHub Issues**: [Report a bug or request a feature](https://github.com/VictorCaricatte/PanViTa-2/issues)

##  License

This project is licensed under the GPL-3.0 License and has a Brazilian registration — see the [LICENSE](LICENSE) file for details.


##  Citing

If you have found our tool useful, please don't forget to cite us in your publications.

Rodrigues, D. L. N. et al. PanViTa: Pan Virulence and resisTance analysis. Frontiers in Bioinformatics 3, (2023). 
https://doi.org/10.3389/fbinf.2023.1070406


**Version**: 2.0.4 | **Last updated**: December 2026
