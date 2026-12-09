# File: database_export.py
# Description: Consolidated SQLite export of a whole PanViTa run
#
# The per-database CSV and XLSX files are kept exactly as they were: they are the
# raw material for reanalysis. What was missing was a way to ask questions that
# cross databases without opening and joining several CSVs by hand.
#
# This module writes a single panvita_results.db (SQLite, standard library only)
# with normalised tables. Every export appends a new row to "run", so several
# executions accumulate in the same file instead of overwriting each other, and
# the whole history stays queryable:
#
#     SELECT s.name, COUNT(*) AS genes
#     FROM presence p
#     JOIN strains s ON s.id = p.strain_id
#     JOIN databases d ON d.id = p.database_id
#     WHERE d.category = 'resistance' AND p.run_id = (SELECT MAX(id) FROM run)
#     GROUP BY s.name ORDER BY genes DESC;
#
# The "presence_long" view flattens everything for the impatient.

import os
import sqlite3
from datetime import datetime

from .cli import VERSION, get_options
from .logger import get_logger

LOGGER = get_logger("sqlite")

DEFAULT_FILENAME = "panvita_results.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS run (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    panvita_version   TEXT,
    started_at        TEXT,
    finished_at       TEXT,
    databases         TEXT,
    aligners          TEXT,
    identity          REAL,
    coverage          REAL,
    evalue            REAL,
    threads           INTEGER,
    figure_format     TEXT,
    genomes           INTEGER,
    errors            INTEGER
);

CREATE TABLE IF NOT EXISTS strains (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id    INTEGER NOT NULL REFERENCES run(id),
    name      TEXT NOT NULL,
    UNIQUE (run_id, name)
);

CREATE TABLE IF NOT EXISTS databases (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id       INTEGER NOT NULL REFERENCES run(id),
    flag         TEXT NOT NULL,
    name         TEXT,
    category     TEXT,
    aligner      TEXT,
    results_dir  TEXT,
    label_1      TEXT,
    label_2      TEXT,
    UNIQUE (run_id, flag, aligner)
);

CREATE TABLE IF NOT EXISTS genes (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id            INTEGER NOT NULL REFERENCES run(id),
    database_id       INTEGER NOT NULL REFERENCES databases(id),
    name              TEXT NOT NULL,
    classification_1  TEXT,
    classification_2  TEXT,
    pan_class         TEXT,
    strains_present   INTEGER,
    UNIQUE (database_id, name)
);

CREATE TABLE IF NOT EXISTS presence (
    run_id       INTEGER NOT NULL REFERENCES run(id),
    database_id  INTEGER NOT NULL REFERENCES databases(id),
    strain_id    INTEGER NOT NULL REFERENCES strains(id),
    gene_id      INTEGER NOT NULL REFERENCES genes(id),
    identity     REAL,
    PRIMARY KEY (database_id, strain_id, gene_id)
);

CREATE TABLE IF NOT EXISTS comparative_scores (
    run_id               INTEGER NOT NULL REFERENCES run(id),
    strain_id            INTEGER NOT NULL REFERENCES strains(id),
    resistance_genes     INTEGER,
    virulence_genes      INTEGER,
    resistance_fraction  REAL,
    virulence_fraction   REAL,
    doubly_armed         INTEGER,
    PRIMARY KEY (run_id, strain_id)
);

CREATE TABLE IF NOT EXISTS comparative_cooccurrence (
    run_id                        INTEGER NOT NULL REFERENCES run(id),
    resistance_gene               TEXT,
    virulence_gene                TEXT,
    strains_with_both             INTEGER,
    strains_with_resistance_gene  INTEGER,
    strains_with_virulence_gene   INTEGER,
    jaccard                       REAL
);

CREATE TABLE IF NOT EXISTS associations (
    run_id             INTEGER NOT NULL REFERENCES run(id),
    phenotype          TEXT,
    grp                TEXT,
    compared_with      TEXT,
    gene               TEXT,
    database_name      TEXT,
    class              TEXT,
    present_in_group   INTEGER,
    absent_in_group    INTEGER,
    present_in_rest    INTEGER,
    absent_in_rest     INTEGER,
    odds_ratio         REAL,
    log2_odds_ratio    REAL,
    p_value            REAL,
    q_value            REAL,
    significant        INTEGER
);

CREATE INDEX IF NOT EXISTS idx_associations_gene ON associations(gene);
CREATE INDEX IF NOT EXISTS idx_presence_strain ON presence(strain_id);
CREATE INDEX IF NOT EXISTS idx_presence_gene ON presence(gene_id);
CREATE INDEX IF NOT EXISTS idx_genes_name ON genes(name);

CREATE VIEW IF NOT EXISTS presence_long AS
SELECT
    p.run_id            AS run_id,
    s.name              AS strain,
    d.flag              AS database_flag,
    d.name              AS database_name,
    d.category          AS category,
    d.aligner           AS aligner,
    g.name              AS gene,
    p.identity          AS identity,
    g.pan_class         AS pan_class,
    g.classification_1  AS classification_1,
    g.classification_2  AS classification_2
FROM presence p
JOIN strains s   ON s.id = p.strain_id
JOIN databases d ON d.id = p.database_id
JOIN genes g     ON g.id = p.gene_id;
"""


class SQLiteExporter:
    """Write one PanViTa run into a consolidated SQLite database."""

    def __init__(self, path=None, options=None):
        self.options = options or get_options()
        self.path = path or DEFAULT_FILENAME

    def _resolve_path(self):
        """Never overwrite a file that is not a PanViTa database."""
        if not os.path.exists(self.path):
            return self.path
        try:
            with sqlite3.connect(self.path) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
            if "run" in tables:
                return self.path
        except sqlite3.DatabaseError:
            pass

        stamp = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
        base, extension = os.path.splitext(self.path)
        alternative = f"{base}_{stamp}{extension}"
        LOGGER.warning(
            "%s is not a PanViTa database; writing to %s instead.",
            self.path, alternative,
        )
        return alternative

    def export(self, results, comparative=None, association=None, strains=None,
               started_at=None, aligners=None, errors=0):
        """Export the run and return the path of the database (or None)."""
        results = [r for r in results if r.matrix is not None and not r.matrix.empty]
        if not results:
            LOGGER.info("Nothing to export to SQLite (no database produced results).")
            return None

        path = self._resolve_path()
        LOGGER.info("\nExporting the consolidated results to %s...", path)

        try:
            with sqlite3.connect(path) as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                connection.executescript(SCHEMA)

                run_id = self._insert_run(
                    connection, results, strains, started_at, aligners, errors
                )
                strain_ids = self._insert_strains(connection, run_id, results, strains)
                self._insert_databases_and_genes(connection, run_id, results, strain_ids)
                if comparative is not None:
                    self._insert_comparative(connection, run_id, comparative, strain_ids)
                if association is not None:
                    self._insert_associations(connection, run_id, association)
                connection.commit()
        except sqlite3.Error as exc:
            LOGGER.error("The SQLite export failed: %s", exc)
            return None

        LOGGER.info(
            "SQLite export complete: %s (query the 'presence_long' view for a "
            "flat table).", path
        )
        return path

    def _insert_run(self, connection, results, strains, started_at, aligners, errors):
        genomes = len(strains) if strains else len(
            {strain for result in results for strain in result.strains}
        )
        cursor = connection.execute(
            """
            INSERT INTO run (
                panvita_version, started_at, finished_at, databases, aligners,
                identity, coverage, evalue, threads, figure_format, genomes, errors
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                VERSION,
                (started_at or datetime.now()).isoformat(timespec="seconds"),
                datetime.now().isoformat(timespec="seconds"),
                ", ".join(self.options.databases),
                ", ".join(aligners or []),
                self.options.identity,
                self.options.coverage,
                self.options.evalue,
                self.options.threads,
                self.options.file_type,
                genomes,
                int(errors),
            ),
        )
        return cursor.lastrowid

    def _insert_strains(self, connection, run_id, results, strains):
        names = list(strains) if strains else []
        for result in results:
            names.extend(result.strains)

        strain_ids = {}
        for name in dict.fromkeys(str(name) for name in names):
            cursor = connection.execute(
                "INSERT OR IGNORE INTO strains (run_id, name) VALUES (?, ?)",
                (run_id, name),
            )
            if cursor.lastrowid:
                strain_ids[name] = cursor.lastrowid
            else:
                strain_ids[name] = connection.execute(
                    "SELECT id FROM strains WHERE run_id = ? AND name = ?",
                    (run_id, name),
                ).fetchone()[0]
        return strain_ids

    def _insert_databases_and_genes(self, connection, run_id, results, strain_ids):
        for result in results:
            cursor = connection.execute(
                """
                INSERT INTO databases (
                    run_id, flag, name, category, aligner, results_dir, label_1, label_2
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    result.db_param,
                    result.display_name,
                    result.category,
                    result.aligner_suffix or None,
                    result.results_dir,
                    result.label_1,
                    result.label_2,
                ),
            )
            database_id = cursor.lastrowid

            pan_classes = result.pan_classes
            presence_counts = (result.matrix > 0).sum(axis=0)

            gene_rows = []
            for gene in result.matrix.columns:
                name = str(gene).strip()
                gene_rows.append((
                    run_id, database_id, name,
                    str(result.meta1.get(name, "Unknown")),
                    str(result.meta2.get(name, "Unknown")),
                    pan_classes.get(name, "Absent"),
                    int(presence_counts.get(gene, 0)),
                ))
            connection.executemany(
                """
                INSERT OR IGNORE INTO genes (
                    run_id, database_id, name, classification_1, classification_2,
                    pan_class, strains_present
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                gene_rows,
            )

            gene_ids = {
                row[0]: row[1]
                for row in connection.execute(
                    "SELECT name, id FROM genes WHERE database_id = ?", (database_id,)
                )
            }

            presence_rows = []
            for strain in result.matrix.index:
                strain_id = strain_ids.get(str(strain))
                if strain_id is None:
                    continue
                row = result.matrix.loc[strain]
                for gene, identity in row.items():
                    try:
                        value = float(identity)
                    except (TypeError, ValueError):
                        continue
                    if value <= 0:
                        continue
                    gene_id = gene_ids.get(str(gene).strip())
                    if gene_id is None:
                        continue
                    presence_rows.append(
                        (run_id, database_id, strain_id, gene_id, value)
                    )

            connection.executemany(
                """
                INSERT OR REPLACE INTO presence (
                    run_id, database_id, strain_id, gene_id, identity
                ) VALUES (?, ?, ?, ?, ?)
                """,
                presence_rows,
            )
            LOGGER.debug(
                "  - %s: %s genes, %s presence records",
                result.display_name, len(gene_rows), len(presence_rows),
            )

    def _insert_comparative(self, connection, run_id, comparative, strain_ids):
        scores = getattr(comparative, "scores", None)
        if scores is not None and not scores.empty:
            rows = []
            for strain, row in scores.iterrows():
                strain_id = strain_ids.get(str(strain))
                if strain_id is None:
                    continue
                rows.append((
                    run_id, strain_id,
                    int(row.get("Resistance_genes", 0)),
                    int(row.get("Virulence_genes", 0)),
                    float(row.get("Resistance_fraction", 0.0)),
                    float(row.get("Virulence_fraction", 0.0)),
                    int(bool(row.get("Doubly_armed", False))),
                ))
            connection.executemany(
                """
                INSERT OR REPLACE INTO comparative_scores (
                    run_id, strain_id, resistance_genes, virulence_genes,
                    resistance_fraction, virulence_fraction, doubly_armed
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        pairs = getattr(comparative, "pairs", None)
        if pairs is not None and not pairs.empty:
            connection.executemany(
                """
                INSERT INTO comparative_cooccurrence (
                    run_id, resistance_gene, virulence_gene, strains_with_both,
                    strains_with_resistance_gene, strains_with_virulence_gene, jaccard
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        run_id,
                        str(row["Resistance_gene"]),
                        str(row["Virulence_gene"]),
                        int(row["Strains_with_both"]),
                        int(row["Strains_with_resistance_gene"]),
                        int(row["Strains_with_virulence_gene"]),
                        float(row["Jaccard"]),
                    )
                    for _, row in pairs.iterrows()
                ],
            )

    def _insert_associations(self, connection, run_id, association):
        """Store every genotype-phenotype test, significant or not."""
        table = getattr(association, "table", None)
        if table is None or table.empty:
            return

        connection.executemany(
            """
            INSERT INTO associations (
                run_id, phenotype, grp, compared_with, gene, database_name, class,
                present_in_group, absent_in_group, present_in_rest, absent_in_rest,
                odds_ratio, log2_odds_ratio, p_value, q_value, significant
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    run_id,
                    str(row["Phenotype"]),
                    str(row["Group"]),
                    str(row["Compared_with"]),
                    str(row["Gene"]),
                    str(row["Database"]),
                    str(row["Class"]),
                    int(row["Present_in_group"]),
                    int(row["Absent_in_group"]),
                    int(row["Present_in_rest"]),
                    int(row["Absent_in_rest"]),
                    float(row["Odds_ratio"]),
                    float(row["Log2_odds_ratio"]),
                    float(row["P_value"]),
                    float(row["Q_value"]),
                    int(bool(row["Significant"])),
                )
                for _, row in table.iterrows()
            ],
        )
