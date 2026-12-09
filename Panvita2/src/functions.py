# File: functions.py
# Description: Core processing logic (GBK parsing, Alignment, Data mining, Metadata Extraction)

import os
import re

import pandas as pd  # Required for reading tsv/csv metadata files

from .cli import NUCLEOTIDE_DATABASES, get_options
from .config import PanViTaConfig
from .logger import get_logger
from .runner import ToolExecutionError, run_command

try:  # Biopython does the heavy lifting of GenBank parsing
    from Bio import SeqIO
    from Bio.Seq import Seq
except ImportError:  # pragma: no cover - exercised only without Biopython
    SeqIO = None
    Seq = None

LOGGER = get_logger("core")

#: Tabular columns requested from both aligners, in this order.
OUTPUT_FIELDS = [
    "qseqid", "sseqid", "pident", "qcovhsp", "mismatch", "gapopen",
    "qstart", "qend", "sstart", "send", "evalue", "bitscore",
]

#: Line length used when writing the extracted protein FASTA files.
FASTA_LINE_WIDTH = 60


class GBKProcessor:
    """GenBank reading built on Bio.SeqIO.

    The previous implementation rebuilt CDS records by counting quotes and
    slicing raw lines. It broke silently on perfectly valid files: features
    without /locus_tag, joins spanning several exons, multi-record (multi-contig)
    files and anything not produced by NCBI or Prokka. Biopython handles all of
    that, so parsing is both shorter and correct.
    """

    @staticmethod
    def _records(gbk_file):
        """Yield the GenBank records of a file."""
        return SeqIO.parse(gbk_file, "genbank")

    @staticmethod
    def _locus_tag(feature, record, index):
        """Stable identifier for a CDS.

        /locus_tag is preferred because the rest of the pipeline joins the
        protein FASTA with the positions table through it. When the annotation
        has none, a deterministic fallback keeps the two files consistent.
        """
        for qualifier in ("locus_tag", "protein_id", "gene"):
            values = feature.qualifiers.get(qualifier)
            if values and str(values[0]).strip():
                return str(values[0]).strip().replace(" ", "_")
        return f"{record.id}_cds_{index}"

    @staticmethod
    def _product(feature):
        product = feature.qualifiers.get("product", [""])[0]
        return " ".join(str(product).split())

    @staticmethod
    def _translation(feature, record):
        """Return the protein sequence of a CDS, translating it if needed."""
        translation = feature.qualifiers.get("translation")
        if translation and str(translation[0]).strip():
            return str(translation[0]).strip().replace(" ", "")

        # Files annotated without /translation (some GFF-to-GenBank converters)
        # can still be used when the nucleotide sequence is present.
        try:
            nucleotides = feature.extract(record.seq)
            if not len(nucleotides):
                return ""
            table = feature.qualifiers.get("transl_table", ["11"])[0]
            protein = Seq(str(nucleotides)).translate(table=int(table), to_stop=True)
            return str(protein)
        except Exception as exc:  # noqa: BLE001 - Biopython raises several types
            LOGGER.debug("Could not translate a CDS of %s: %s", record.id, exc)
            return ""

    @staticmethod
    def extract_faa(gbk_file):
        """Extract protein sequences from a GenBank file.

        Returns a list of FASTA lines (each ending with a newline), which is what
        the caller writes straight to disk.
        """
        if SeqIO is None:
            LOGGER.warning(
                "Biopython is not installed; falling back to the legacy GenBank "
                "reader. Install it with 'pip install biopython'."
            )
            return GBKProcessor._extract_faa_legacy(gbk_file)

        lines = []
        skipped = 0

        for record in GBKProcessor._records(gbk_file):
            for index, feature in enumerate(record.features, start=1):
                if feature.type != "CDS":
                    continue

                sequence = GBKProcessor._translation(feature, record)
                if not sequence:
                    skipped += 1
                    continue

                locus_tag = GBKProcessor._locus_tag(feature, record, index)
                product = GBKProcessor._product(feature)
                lines.append(f">{locus_tag} {product}\n")
                for start in range(0, len(sequence), FASTA_LINE_WIDTH):
                    lines.append(sequence[start:start + FASTA_LINE_WIDTH] + "\n")

        if skipped:
            LOGGER.debug(
                "%s: %s CDS without usable translation were skipped",
                os.path.basename(gbk_file),
                skipped,
            )
        return lines

    @staticmethod
    def extract_positions(gbk_file):
        """Extract CDS coordinates from a GenBank file.

        Returns ``{locus_tag: "start\\tend"}`` with 1-based inclusive
        coordinates. For multi-record files the coordinates are made cumulative
        (as the previous implementation intended with the CONTIG lines) so the
        positions of a draft genome can be drawn on a single axis.
        """
        if SeqIO is None:
            LOGGER.warning(
                "Biopython is not installed; falling back to the legacy GenBank "
                "reader. Install it with 'pip install biopython'."
            )
            return GBKProcessor._extract_positions_legacy(gbk_file)

        positions = {}
        offset = 0

        for record in GBKProcessor._records(gbk_file):
            record_end = 0
            for index, feature in enumerate(record.features, start=1):
                if feature.type != "CDS" or feature.location is None:
                    continue

                start = int(feature.location.start) + 1 + offset
                end = int(feature.location.end) + offset
                record_end = max(record_end, int(feature.location.end))

                locus_tag = GBKProcessor._locus_tag(feature, record, index)
                positions[locus_tag] = f"{start}\t{end}"

            try:
                offset += len(record.seq)
            except (TypeError, ValueError):  # sequence not available in the file
                offset += record_end

        return positions

    # Legacy readers, only used when Biopython is unavailable

    @staticmethod
    def _extract_faa_legacy(gbk_file):
        with open(gbk_file) as gbk:
            cds = gbk.readlines()

        final = []
        for i in range(0, len(cds)):
            if "   CDS   " not in cds[i]:
                continue
            locus_tag = ""
            product = ""
            sequence = []

            for j in range(i, len(cds)):
                if ("/locus_tag=" in cds[j]) and (cds[j].count('"') == 2):
                    locus_tag = cds[j].replace("/locus_tag=", "").strip()
                    locus_tag = locus_tag.replace('"', "").replace("\n", "")
                elif "/product=" in cds[j]:
                    product = cds[j].replace("/product=", "").strip()
                    product = product.replace('"', "").replace("\n", "")
                elif "/translation=" in cds[j]:
                    seq = cds[j].replace("/translation=", "").replace('"', "").strip()
                    sequence.append(seq + "\n")
                    if cds[j].count('"') != 2:
                        k = j + 1
                        while k < len(cds):
                            piece = cds[k].replace(" ", "")
                            closed = '"' in piece
                            sequence.append(piece.replace('"', ""))
                            k += 1
                            if closed:
                                break
                    final.append(f">{locus_tag} {product}\n")
                    final.extend(sequence)
                    break
        return final

    @staticmethod
    def _extract_positions_legacy(gbk_file):
        with open(gbk_file) as gbk:
            cds = gbk.readlines()

        positions = {}
        offset = 0
        location = None

        for line in cds:
            stripped = line.strip()
            if line.startswith("     CDS "):
                numbers = re.findall(r"\d+", stripped)
                location = (
                    (int(numbers[0]) + offset, int(numbers[-1]) + offset)
                    if len(numbers) >= 2
                    else None
                )
            elif "/locus_tag=" in line and location:
                locus_tag = stripped.replace("/locus_tag=", "").replace('"', "")
                positions[locus_tag] = f"{location[0]}\t{location[1]}"
                location = None
            elif stripped.startswith("CONTIG"):
                numbers = re.findall(r"\d+", stripped)
                if numbers:
                    offset += int(numbers[-1])
        return positions


class Aligner:
    def __init__(self, dppath):
        self.dppath = dppath
        self.diamond_exe = os.path.join(dppath, "diamond.exe" if PanViTaConfig.is_windows() else "diamond")
        self.blastp_exe = os.path.join(dppath, "blastp.exe" if PanViTaConfig.is_windows() else "blastp")
        self.tblastn_exe = os.path.join(dppath, "tblastn.exe" if PanViTaConfig.is_windows() else "tblastn")

    def choose_aligner(self, options=None):
        """Determine which aligner(s) to use based on availability and user choice"""
        options = options or get_options()
        diamond_available = os.path.exists(self.diamond_exe)
        blast_available = os.path.exists(self.blastp_exe)

        if not diamond_available and not blast_available:
            LOGGER.error("Neither DIAMOND nor BLAST were found!")
            return None, None, None

        nucl_db_used = any(db in NUCLEOTIDE_DATABASES for db in options.databases)

        if not diamond_available:
            LOGGER.info("DIAMOND not found. Using BLAST only.")
            return ["blast"], [self.blastp_exe], ["BLAST"]

        if not blast_available:
            if nucl_db_used:
                LOGGER.warning(
                    "Nucleotide database analysis requires BLAST (tblastn), but "
                    "BLAST was not found!\nNucleotide databases will be skipped. "
                    "Using DIAMOND for other databases."
                )
            else:
                LOGGER.info("BLAST not found. Using DIAMOND only.")
            return ["diamond"], [self.diamond_exe], ["DIAMOND"]

        # Both are available, ask user
        LOGGER.info("\nBoth DIAMOND and BLAST are available.")
        if nucl_db_used:
            LOGGER.info("Note: Nucleotide database analysis will use BLAST (tblastn).")
        LOGGER.info(
            "Which aligner would you like to use?\n"
            "1. DIAMOND only (faster)%s\n"
            "2. BLAST only (more sensitive)\n"
            "3. Both DIAMOND and BLAST",
            " - Note: Nucleotide DBs will be skipped with DIAMOND" if nucl_db_used else "",
        )

        while True:
            try:
                choice = input("Enter your choice (1, 2, or 3): ").strip()
                if choice == "1":
                    if nucl_db_used:
                        LOGGER.warning(
                            "DIAMOND cannot analyze nucleotide databases. "
                            "They will be skipped."
                        )
                    return ["diamond"], [self.diamond_exe], ["DIAMOND"]
                elif choice == "2":
                    return ["blast"], [self.blastp_exe], ["BLAST"]
                elif choice == "3":
                    return ["diamond", "blast"], [self.diamond_exe, self.blastp_exe], ["DIAMOND", "BLAST"]
                else:
                    LOGGER.info("Invalid choice. Please enter 1, 2, or 3.")
            except (EOFError, KeyboardInterrupt):
                LOGGER.info(
                    "\nUsing BLAST by default (required for Nucleotide DBs)."
                    if nucl_db_used
                    else "\nUsing DIAMOND by default."
                )
                return (
                    (["blast"], [self.blastp_exe], ["BLAST"])
                    if nucl_db_used
                    else (["diamond"], [self.diamond_exe], ["DIAMOND"])
                )

    def build_command(self, input_file, db_path, output_file, aligner_type, db_type, threads, evalue):
        """Build the argument list for the requested aligner."""
        if aligner_type == "diamond":
            return [
                self.diamond_exe, "blastp",
                "--threads", str(threads),
                "-q", input_file,
                "-d", f"{db_path}.dmnd",
                "-o", output_file,
                "--quiet",
                "-k", "1",
                "-e", str(evalue),
                "-f", "6", *OUTPUT_FIELDS,
            ]

        executable = self.tblastn_exe if db_type == "nucleotide" else self.blastp_exe
        return [
            executable,
            "-num_threads", str(threads),
            "-query", input_file,
            "-db", db_path,
            "-out", output_file,
            "-max_target_seqs", "1",
            "-evalue", str(evalue),
            "-outfmt", "6 " + " ".join(OUTPUT_FIELDS),
        ]

    def align(self, input_file, db_path, output_file, aligner_type="diamond",
              db_type="protein", threads=1, evalue=5e-06):
        """Run one alignment.

        Uses subprocess with an argument list, so paths containing spaces work
        and a failure of the external tool is reported instead of leaving an
        empty output file behind.
        """
        name = os.path.basename(input_file)

        if aligner_type == "diamond" and db_type == "nucleotide":
            LOGGER.warning(
                "DIAMOND cannot be used with nucleotide databases. "
                "Skipping alignment for %s...", name
            )
            open(output_file, 'w').close()
            return f"Skipped {name} for DIAMOND (nucleotide db)"

        command = self.build_command(
            input_file, db_path, output_file, aligner_type, db_type, threads, evalue
        )

        try:
            run_command(command, description=f"{aligner_type} ({name})", check=True)
        except ToolExecutionError as exc:
            if not os.path.exists(output_file):
                open(output_file, 'w').close()
            return f"FAILED {name}: {exc}"

        return f"Aligned {name}"

class DataProcessor:
    @staticmethod
    def extract_short_gene_name(product_desc, raw_id):
        """
        Generates or extracts a very readable short gene name from the product description.
        """
        # Take the final part of the ID to ensure uniqueness in case we need a fallback (e.g., NP_269682).
        if '|' in raw_id:
            parts = [p for p in raw_id.split('|') if p]
            short_id = parts[-1] if parts else raw_id
        else:
            short_id = raw_id.split()[0]

        short_id = short_id.split('.')[0]

        desc = product_desc.strip()
        stopwords = {'putative', 'probable', 'hypothetical', 'protein', 'precursor', 'type', 'the', 'a', 'an', 'family', 'domain', 'containing'}
        tokens = [t for t in desc.split() if t.lower() not in stopwords]

        if not tokens:
            return short_id

        for token in reversed(tokens):
            clean_token = re.sub(r'[^\w\s-]', '', token)
            if re.match(r'^[A-Za-z][a-zA-Z0-9_-]{1,7}$', clean_token):
                if any(c.isupper() for c in clean_token) or any(c.isdigit() for c in clean_token):
                    if len(clean_token) > 1 and clean_token.lower() not in ["atp", "abc", "dna", "rna"]:
                        return clean_token

        short_name = ""
        for w in tokens[:2]:
            clean_w = re.sub(r'[^\w\s]', '', w)
            if len(clean_w) > 4:
                short_name += clean_w[:4].capitalize()
            else:
                short_name += clean_w.capitalize()

        if short_name:
            id_suffix = short_id.split('_')[-1] if '_' in short_id else short_id[-4:]
            return f"{short_name}_{id_suffix}"

        return short_id

    @staticmethod
    def blastmining_specific(input_file, input_dir, output_dir, options=None):
        """Filter alignment results based on thresholds"""
        options = options or get_options()
        _in = os.path.join(input_dir, input_file)
        _out = os.path.join(output_dir, input_file)

        evalue = options.evalue
        identidade = options.identity
        cobertura = options.coverage

        try:
            with open(_in) as source:
                lines = source.readlines()
        except OSError as exc:
            LOGGER.warning("Mining file could not be read - %s (%s)", _in, exc)
            return

        kept = 0
        with open(_out, 'w') as saida:
            for line in lines:
                columns = line.split('\t')
                if len(columns) < 12:
                    continue
                try:
                    # Columns are always numeric here; a malformed line means the
                    # aligner was interrupted and must not silently pass through.
                    if (
                        float(columns[10]) <= evalue
                        and float(columns[2]) >= identidade
                        and float(columns[3]) >= cobertura
                    ):
                        saida.write(line)
                        kept += 1
                except ValueError:
                    LOGGER.debug("Ignoring malformed alignment line in %s", _in)

        LOGGER.debug("%s: %s hits kept after filtering", input_file, kept)

    @staticmethod
    def classify_virulence_factor(product_name):
        """
        Library for Victors categorization.
        Infers Virulence Category based on keywords in the product description.
        Refinado sem substrings curtas que causam overlaps.
        """
        prod_lower = product_name.lower()

        categories = {
            # Adherence
            "adhesin": "Adherence",
            "adhesion": "Adherence",
            "pili": "Adherence",
            "pilus": "Adherence",
            "fimbria": "Adherence",
            "agglutinin": "Adherence",
            "attachment": "Adherence",
            "intimin": "Adherence",
            "fibronectin": "Adherence",
            "collagen": "Adherence",
            "biofilm": "Biofilm Formation",
            "exopolysaccharide": "Biofilm Formation",

            # Invasion
            "invasin": "Invasion",
            "invasion": "Invasion",
            "internalin": "Invasion",
            "penetration": "Invasion",

            # Toxins
            "toxin": "Toxin",
            "hemolysin": "Toxin",
            "cytolysin": "Toxin",
            "exotoxin": "Toxin",
            "enterotoxin": "Toxin",
            "shiga": "Toxin",
            "cholera": "Toxin",
            "pertussis": "Toxin",
            "tetanus": "Toxin",
            "botulinum": "Toxin",
            "anthrax": "Toxin",
            "streptolysin": "Toxin",
            "leukocidin": "Toxin",
            "superantigen": "Toxin",
            "aerolysin": "Toxin",

            # Enzymes / Hydrolytic
            "protease": "Enzyme",
            "peptidase": "Enzyme",
            "lipase": "Enzyme",
            "phospholipase": "Enzyme",
            "urease": "Enzyme",
            "coagulase": "Enzyme",
            "kinase": "Enzyme",
            "hyaluronidase": "Enzyme",
            "nuclease": "Enzyme",
            "elastase": "Enzyme",
            "collagenase": "Enzyme",
            "neuraminidase": "Enzyme",
            "transferase": "Enzyme",
            "synthetase": "Enzyme",
            "synthase": "Enzyme",
            "lysozyme": "Enzyme",
            "isomerase": "Enzyme",
            "reductase": "Enzyme",
            "ligase": "Enzyme",
            "helicase": "Enzyme",
            "mutase": "Enzyme",
            "oxidase": "Enzyme",

            # Iron / Nutrient Uptake
            "siderophore": "Iron Uptake",
            "iron": "Iron Uptake",
            "heme": "Iron Uptake",
            "ferric": "Iron Uptake",
            "ferrous": "Iron Uptake",
            "transferrin": "Iron Uptake",
            "lactoferrin": "Iron Uptake",
            "enterobactin": "Iron Uptake",
            "aerobactin": "Iron Uptake",
            "zinc": "Nutrient Uptake",
            "manganese": "Nutrient Uptake",
            "magnesium": "Nutrient Uptake",

            # Immune Evasion
            "capsul": "Immune Evasion",
            "alginate": "Immune Evasion",
            "lipopolysaccharide": "Immune Evasion",
            "surface protein": "Immune Evasion",
            "complement": "Immune Evasion",
            "macrophage": "Immune Evasion",
            "phagocytosis": "Immune Evasion",
            "evasion": "Immune Evasion",
            "serum resistance": "Immune Evasion",
            "o-antigen": "Immune Evasion",
            "k-antigen": "Immune Evasion",

            # Secretion System
            "secretion system": "Secretion System",
            "t1ss": "Secretion System",
            "t2ss": "Secretion System",
            "t3ss": "Secretion System",
            "t4ss": "Secretion System",
            "t5ss": "Secretion System",
            "t6ss": "Secretion System",
            "t7ss": "Secretion System",
            "effector": "Secretion System",
            "translocator": "Secretion System",
            "export": "Secretion System",
            "needle": "Secretion System",
            "chaperone": "Secretion System",

            # Motility
            "flagell": "Motility",
            "chemotaxis": "Motility",
            "motility": "Motility",
            "motor": "Motility",
            "swarming": "Motility",
            "swimming": "Motility",

            # Regulation
            "regulator": "Regulation",
            "sensor": "Regulation",
            "quorum": "Regulation",
            "transcription factor": "Regulation",
            "activator": "Regulation",
            "repressor": "Regulation",
            "two-component": "Regulation",
            "sigma factor": "Regulation",

            # Outer Membrane / Surface
            "porin": "Outer Membrane",
            "outer membrane": "Outer Membrane",
            "surface antigen": "Outer Membrane",
            "lipoprotein": "Outer Membrane",
            "peptidoglycan": "Outer Membrane",
            "teichoic": "Outer Membrane",

            # Efflux / Resistance
            "efflux": "Efflux Pump / Resistance",
            "pump": "Efflux Pump / Resistance",
            "resistance": "Efflux Pump / Resistance",
            "multidrug": "Efflux Pump / Resistance",
            "transporter": "Efflux Pump / Resistance",
            "abc transporter": "Efflux Pump / Resistance",

            # Stress Survival
            "stress": "Stress Survival",
            "survival": "Stress Survival",
            "heat shock": "Stress Survival",
            "cold shock": "Stress Survival",
            "detoxification": "Stress Survival",
            "catalase": "Stress Survival",
            "superoxide": "Stress Survival",

            # Mobile Elements
            "plasmid": "Mobile Element",
            "transposon": "Mobile Element",
            "integrase": "Mobile Element",
            "phage": "Mobile Element",
            "prophage": "Mobile Element",
            "island": "Mobile Element"
        }

        for key, category in categories.items():
            if key in prod_lower:
                return category

        return "Other Virulence Factor"

    @staticmethod
    def extract_keys(db_param, dbpath):
        """
        Extract gene keys and annotations from database files.
        Returns 3 dictionaries to support comprehensive reporting for all databases.
        """
        comp = {}
        meta1 = {}
        meta2 = {}

        LOGGER.info(f"Extracting gene keys and metadata for {db_param}...")

        def load_metadata_csv(csv_path):
            if os.path.exists(csv_path):
                LOGGER.info(f"  - Loading existing metadata library: {os.path.basename(csv_path)}")
                try:
                    df = pd.read_csv(csv_path)
                    for _, row in df.iterrows():
                        ident = str(row['ID'])
                        gene = str(row['Gene'])
                        c1 = str(row['Category1'])
                        c2 = str(row['Category2'])

                        comp[ident] = gene
                        meta1[gene] = c1
                        meta2[gene] = c2
                    return True
                except Exception as e:
                    LOGGER.warning(f"  - Could not load the metadata CSV: {e}. Rebuilding...")
            return False

        if "-bacmet" == db_param:
            try:
                with open(os.path.join(dbpath, 'bacmet_2.fasta')) as bacmetFile:
                    bacmet = bacmetFile.readlines()

                for i in bacmet:
                    if '>' in i:
                        parts = i.split('|')
                        if len(parts) >= 2:
                            ident = parts[0][1:]
                            gene = parts[1]
                            comp[str(ident)] = str(gene)

                bacmet_txt = os.path.join(dbpath, 'bacmet_2.txt')

                if os.path.exists(bacmet_txt):
                    try:
                        df = pd.read_csv(bacmet_txt, sep='\t', encoding='latin-1', on_bad_lines='skip')
                        df.columns = [c.strip() for c in df.columns]

                        for _, row in df.iterrows():
                            gene_name = str(row.get('Gene_name', 'Unknown')).strip()
                            compound = str(row.get('Compound', 'Unknown')).strip()
                            description = str(row.get('Description', 'Biocide/Metal Resistance')).strip()

                            meta1[gene_name] = compound
                            meta2[gene_name] = description
                    except Exception as e:
                         LOGGER.warning(f"Failed to parse BacMet annotation file structure: {e}")

                LOGGER.info(f"  - BacMet: {len(comp)} gene mappings extracted")

            except Exception as e:
                LOGGER.warning(f"Error reading BacMet database: {e}")

        elif "-card" == db_param:
            try:
                with open(os.path.join(dbpath, 'card_protein_homolog_model.fasta')) as cardFile:
                    card = cardFile.readlines()

                for i in card:
                    if '>' in i:
                        parts = i.split("|")
                        if len(parts) >= 4:
                            ident = parts[1]
                            gene = parts[3].split()[0]
                            comp[str(ident)] = str(gene)

                aro_path = os.path.join(dbpath, 'aro_index.tsv')
                if os.path.exists(aro_path):
                    try:
                        df_aro = pd.read_csv(aro_path, sep='\t')
                        df_aro['Resistance Mechanism'] = df_aro['Resistance Mechanism'].fillna('Unknown')
                        df_aro['Drug Class'] = df_aro['Drug Class'].fillna('Unknown')

                        for _, row in df_aro.iterrows():
                            gene_key = str(row['ARO Name'])
                            meta1[gene_key] = str(row['Drug Class'])
                            meta2[gene_key] = str(row['Resistance Mechanism'])

                    except Exception as e:
                        LOGGER.warning(f"Failed to parse CARD annotation file: {e}")

                LOGGER.info(f"  - CARD: {len(comp)} gene mappings extracted")

            except Exception as e:
                LOGGER.warning(f"Error reading CARD database: {e}")

        elif "-vfdb" == db_param:
            try:
                with open(os.path.join(dbpath, 'vfdb_core.fasta')) as vfdbFile:
                    vfdb = vfdbFile.readlines()

                for i in vfdb:
                    if '>' in i:
                        mech = "Unknown"
                        category = "Unknown"

                        bracket_content = re.findall(r"\[(.*?)\]", i)
                        for content in bracket_content:
                            if " - " in content and "VF" in content:
                                parts = content.split(" - ")
                                if len(parts) == 2:
                                    mech = parts[0].split(' (')[0]
                                    category = parts[1].split(' (')[0]

                        if '(' in i and ')' in i:
                            start = i.find('(') + 1
                            end = i.find(')', start)
                            if start < end:
                                gene_part = i[start:end]
                                if '|' in gene_part:
                                    parts = gene_part.split('|')
                                    ident = parts[-1]
                                else:
                                    ident = gene_part
                            else:
                                continue

                            second_paren = i.find('(', end)
                            if second_paren != -1:
                                gene_end = i.find(')', second_paren)
                                if gene_end != -1:
                                    gene = i[second_paren + 1:gene_end]
                                else:
                                    gene = ident
                            else:
                                gene = ident

                            comp[str(ident)] = str(gene)
                            meta1[str(gene)] = str(mech)
                            meta2[str(gene)] = str(category)

                LOGGER.info(f"  - VFDB: {len(comp)} gene mappings extracted")

            except Exception as e:
                LOGGER.warning(f"Error reading VFDB database: {e}")

        elif "-megares" == db_param:
            try:
                with open(os.path.join(dbpath, 'megares_v3.fasta')) as megaresFile:
                    megares = megaresFile.readlines()

                for i in megares:
                    if '>' in i:
                        parts = i.split('|')
                        if len(parts) >= 5:
                            ident = parts[0][1:]
                            drug_class = parts[2]
                            mechanism = parts[3]
                            gene = parts[4]

                            gene_clean = str(gene).strip()
                            comp[str(ident)] = gene_clean
                            meta1[gene_clean] = str(drug_class).strip()
                            meta2[gene_clean] = str(mechanism).strip()

                LOGGER.info(f"  - MEGARes: {len(comp)} gene mappings extracted")

            except Exception as e:
                LOGGER.warning(f"Error reading MEGARes database: {e}")

        elif "-resfinder" == db_param:
            csv_path = os.path.join(dbpath, "resfinder_metadata_library_.csv")
            if not load_metadata_csv(csv_path):
                try:
                    library_data = []
                    with open(os.path.join(dbpath, 'resfinder.fasta')) as f:
                        for i in f:
                            if '>' in i:
                                # Captura a linha completa
                                full_header = i.strip().replace('>', '')
                                # Divide pelo primeiro termo caso tenha espaços e depois por '_'
                                parts = full_header.split()[0].split('_')
                                gene = parts[0]

                                rest_of_header = parts[1:] if len(parts) > 1 else []

                                variant_acc = "Unknown"
                                resistance = "Unknown"

                                # Extrai Variante, Accession e Resistência/Fenótipo
                                if len(rest_of_header) >= 2:
                                    variant_acc = f"{rest_of_header[0]} {rest_of_header[1]}"
                                    if len(rest_of_header) > 2:
                                        resistance = " ".join(rest_of_header[2:])
                                elif len(rest_of_header) == 1:
                                    variant_acc = rest_of_header[0]

                                # Fallback: se a resistência não foi encontrada separada por '_', busca no restante da string
                                full_line_parts = i.strip().replace('>', '').split()
                                if resistance == "Unknown" and len(full_line_parts) > 1:
                                    resistance = " ".join(full_line_parts[1:])

                                if resistance == "Unknown":
                                    resistance = "Unspecified Resistance"

                                comp[full_header.split()[0]] = gene
                                meta1[gene] = resistance
                                meta2[gene] = variant_acc

                                library_data.append({"ID": full_header.split()[0], "Gene": gene, "Category1": resistance, "Category2": variant_acc})

                    if library_data: pd.DataFrame(library_data).to_csv(csv_path, index=False)
                except Exception as e: print(f"Error ResFinder: {e}")

        elif "-argannot" == db_param:
            csv_path = os.path.join(dbpath, "argannot_metadata_library_.csv")
            if not load_metadata_csv(csv_path):
                try:
                    library_data = []
                    with open(os.path.join(dbpath, 'argannot.fasta')) as f:
                        for i in f:
                            if '>' in i:
                                full_id = i.strip().split()[0].replace('>', '')

                                match = re.match(r"\((.*?)\)(.*)", full_id)
                                if match:
                                    ab_class = match.group(1)
                                    rest = match.group(2)
                                    gene = rest.split(':')[0]
                                else:
                                    gene = full_id.split(':')[0]
                                    ab_class = "Unknown"

                                comp[full_id] = gene

                                meta1[gene] = ab_class
                                map_mech = {'Bla': 'Beta-Lactam', 'Tet': 'Tetracycline', 'AGly': 'Aminoglycoside',
                                            'MLS': 'Macrolide', 'Phe': 'Phenicol', 'Sul': 'Sulfonamide',
                                            'Dfr': 'Trimethoprim', 'Qui': 'Quinolone', 'Gly': 'Glycopeptide'}
                                meta2[gene] = map_mech.get(ab_class, f"{ab_class} Resistance")

                                library_data.append({"ID": full_id, "Gene": gene, "Category1": ab_class, "Category2": meta2[gene]})

                    if library_data: pd.DataFrame(library_data).to_csv(csv_path, index=False)
                except Exception as e: print(f"Error ARG-ANNOT: {e}")

        elif db_param in ["-victors", "-victors-nucl"]:
            csv_name = "victors_metadata_library_.csv" if db_param == "-victors" else "victors_nucl_metadata_library_.csv"
            csv_path = os.path.join(dbpath, csv_name)
            target_fasta = 'victorsprotein.fasta' if db_param == "-victors" else 'victorsgene.fasta'

            if not load_metadata_csv(csv_path):
                try:
                    library_data = []
                    with open(os.path.join(dbpath, target_fasta), encoding='utf-8', errors='replace') as f:
                        for i in f:
                            if '>' in i:
                                full_id = i.strip().split()[0].replace('>', '')
                                parts = i.replace('>','').split('|')

                                ids_to_map = [full_id]
                                if len(parts) > 1:
                                    ids_to_map.append(parts[1])
                                    if len(parts) > 3: ids_to_map.append(parts[3])

                                # 1. Extração do Produto Real
                                product = "Unknown"
                                prod_match = re.search(r'\[protein=(.*?)\]', i) or re.search(r'\[product=(.*?)\]', i)
                                if prod_match:
                                    product = prod_match.group(1).strip()
                                elif 'product=' in i:
                                    product = i.split('product=')[1].split(']')[0]
                                elif len(parts) >= 5:
                                    desc = parts[4].strip()
                                    product = desc.rsplit('[', 1)[0].strip() if '[' in desc else desc
                                elif len(parts) >= 3:
                                    product = parts[-1].strip()

                                product_clean = product.replace('putative ', '').replace('probable ', '').strip()

                                # 2. Extração de um nome de Gene Curto, Legível e Eficiente para gráficos
                                gene_name = "Unknown"
                                gene_match = re.search(r'\[gene=(.*?)\]', i)
                                if gene_match:
                                    gene_name = gene_match.group(1).strip()
                                else:
                                    # Fallback inovador: Chama a nova função que cria nomes limpos!
                                    gene_name = DataProcessor.extract_short_gene_name(product_clean, full_id)

                                cat = DataProcessor.classify_virulence_factor(product_clean)

                                for ident in ids_to_map:
                                    comp[ident] = gene_name

                                meta1[gene_name] = product_clean
                                meta2[gene_name] = cat

                                library_data.append({"ID": full_id, "Gene": gene_name, "Category1": product_clean, "Category2": cat})

                    if library_data: pd.DataFrame(library_data).to_csv(csv_path, index=False)
                except Exception as e: print(f"Error Victors: {e}")

        elif "-custom" == db_param:
            try:
                with open(os.path.join(dbpath, 'custom.fasta')) as customFile:
                    lines = customFile.readlines()

                for i in lines:
                    if '>' in i:
                        header = i.strip().replace('>', '')
                        ident = header.split()[0]
                        gene = ident
                        comp[ident] = gene
                        meta1[gene] = "Custom Database"
                        meta2[gene] = "Custom Mechanism"

                LOGGER.info(f"  - Custom DB: {len(comp)} gene mappings extracted")
            except Exception as e:
                LOGGER.warning(f"Error reading Custom database: {e}")

        if len(comp) == 0:
            LOGGER.warning(f"No gene mappings found for {db_param}! This may cause issues with analysis.")

        return comp, meta1, meta2

    @staticmethod
    def process_tabular_output(tabular_dir, comp, meta1, meta2, outputs, db_param, strains):
        """Process BLAST/DIAMOND output into tabular reports (CSV/Excel)"""

        if db_param == "-bacmet":
            label_1 = "Compound"
            label_2 = "Description"
        elif db_param == "-megares":
            label_1 = "Drug_Class"
            label_2 = "Mechanism"
        elif db_param in ["-victors", "-victors-nucl"]:
            label_1 = "Product"
            label_2 = "Function_Category"
        elif db_param == "-argannot":
            label_1 = "Antibiotic_Class"
            label_2 = "Mechanism"
        elif db_param == "-resfinder":
            label_1 = "Resistance_Type"
            label_2 = "Phenotype_Mechanism"
        else:
            label_1 = "Product"
            label_2 = "Category"

        LOGGER.info(f"Processing tabular outputs for {db_param}...")

        if not comp:
            LOGGER.info("  Skipping detailed report generation due to missing gene mappings.")
            return

        all_results = []

        if not os.path.exists(tabular_dir):
            LOGGER.warning(f"Tabular directory {tabular_dir} not found.")
            return

        files = [f for f in os.listdir(tabular_dir) if f.endswith(".txt") or f.endswith(".tsv")]

        for file in files:
            strain = file.replace(".txt", "").replace(".tsv", "")
            filepath = os.path.join(tabular_dir, file)

            if os.stat(filepath).st_size == 0:
                continue

            try:
                df = pd.read_csv(filepath, sep='\t', header=None)

                for _, row in df.iterrows():
                    sseqid = str(row[1])
                    pident = row[2]

                    gene_key = sseqid
                    if gene_key not in comp:
                        if "|" in gene_key:
                             parts = gene_key.split("|")
                             if len(parts) > 1 and parts[1] in comp:
                                 gene_key = parts[1]
                             elif parts[0] in comp:
                                 gene_key = parts[0]

                    gene_name = comp.get(gene_key, sseqid)

                    val_meta1 = meta1.get(gene_name, "Unknown")
                    val_meta2 = meta2.get(gene_name, "Unknown")

                    all_results.append({
                        'Genome': strain,
                        'Gene': gene_name,
                        'Identity': pident,
                        label_1: val_meta1,
                        label_2: val_meta2,
                    })

            except Exception as e:
                LOGGER.warning(f"  Could not process the file {file}: {e}")

        if all_results:
            result_df = pd.DataFrame(all_results)

            cols = ['Genome', 'Gene', 'Identity', label_1, label_2]
            existing_cols = [c for c in cols if c in result_df.columns]
            result_df = result_df[existing_cols]

            output_csv = f"{db_param.replace('-', '')}_detailed_report.csv"
            output_xlsx = f"{db_param.replace('-', '')}_detailed_report.xlsx"

            result_df.to_csv(output_csv, index=False)
            outputs.append(output_csv)

            try:
                result_df.to_excel(output_xlsx, index=False)
                outputs.append(output_xlsx)
            except (ImportError, OSError, ValueError) as exc:
                LOGGER.warning("The Excel copy of %s was not written: %s", output_csv, exc)

            LOGGER.info(f"  Detailed report generated: {output_csv}")
