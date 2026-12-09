# ♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥
# Author:       Victor Caricatte
# Description:  Interface for Panvita 2 (I haven't created an installer for the interface yet, but I'm on my way to doing so. Thank you for your understanding.)
# ♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥♥

import sys
import os
import io
import html
import json
import shutil
import csv
import contextlib
import importlib.util
import multiprocessing
import subprocess
import webbrowser
import sqlite3
from datetime import datetime

from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QGridLayout, QPushButton, QLabel, 
                             QCheckBox, QRadioButton, QSlider, QSpinBox, QDoubleSpinBox,
                             QFileDialog, QTextEdit, QStackedWidget, QFrame, 
                             QButtonGroup, QListWidget, QGraphicsDropShadowEffect,
                             QMessageBox, QColorDialog, QGroupBox, QTableWidget,
                             QTableWidgetItem, QHeaderView, QAbstractItemView,
                             QProgressBar, QListWidgetItem, QComboBox,
                             QSystemTrayIcon, QDialog, QLineEdit, QFormLayout, 
                             QDialogButtonBox, QTabWidget, QScrollArea, QTextBrowser,
                             QMenu, QSplitter)
from PyQt6.QtGui import (QPixmap, QFont, QTextCursor, QColor, QImageReader,
                         QIcon, QPdfWriter, QAction, QKeySequence, QShortcut,
                         QPageSize, QPageLayout, QDesktopServices, QTextDocument)
from PyQt6.QtCore import (Qt, QProcess, QProcessEnvironment, QPoint, QSize, 
                          QSettings, QThread, pyqtSignal, QTimer, QUrl, QMarginsF)

# Try to import WebEngine for Interactive HTML Graphs
try:
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    WEB_ENGINE_AVAILABLE = True
except ImportError:
    WEB_ENGINE_AVAILABLE = False

# Try to import psutil for Hardware Monitoring
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    PSUTIL_AVAILABLE = False


# CONNECTION WITH THE PANVITA CORE (package)
#
# The current PanViTa is a Python package (panvita.py uses relative imports such
# as "from . import db_sources"), so "python panvita.py" no longer works: the core
# must be started as "python -m <package>" with the package's parent folder on
# PYTHONPATH. This file lives inside the package folder, which is therefore the
# default location of the core.

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
GENBANK_EXTENSIONS = (".gbk", ".gbf", ".gbff")
DEFAULT_OUTPUT_DIR = os.path.join(os.path.expanduser("~"), "PanViTa_runs")


def is_panvita_package(path):
    """True when ``path`` is a PanViTa package folder that can run with -m."""
    return bool(path) and all(
        os.path.isfile(os.path.join(path, name))
        for name in ("__init__.py", "__main__.py", "cli.py", "panvita.py")
    ) and os.path.basename(os.path.normpath(path)).isidentifier()


def load_core_cli(package_dir):
    """Load the core's cli.py (standard library only) to validate arguments.

    It is loaded from its file instead of imported as part of the package, so
    the heavy analysis modules (pandas, matplotlib, ...) are not imported into
    the GUI process.
    """
    path = os.path.join(package_dir, "cli.py")
    if not os.path.isfile(path):
        return None
    try:
        spec = importlib.util.spec_from_file_location("_panvita_gui_cli", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001 - a broken core must not crash the GUI
        return None


def validate_core_args(cli_module, flags, lang="EN"):
    """Run the core's own argument parser. Returns an error message or None."""
    if cli_module is None:
        return None
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            cli_module.parse_args(list(flags))
    except SystemExit as exc:
        if exc.code in (0, None):
            return message(lang, "nothing_to_do")
        text = (err.getvalue() or out.getvalue()).strip()
        text = text.replace("Run 'python3 panvita.py -help' for usage.", "")
        return text.strip() or f"Invalid arguments (exit code {exc.code})."
    return None


def read_core_path_file(package_dir, name):
    """Folder recorded by the core in .panvita.db.paths / .panvita.dp.paths."""
    try:
        with open(os.path.join(package_dir, name), encoding="utf-8") as handle:
            return handle.readline().strip()
    except OSError:
        return ""


# I18N DICTIONARY (TRANSLATIONS)

LANGUAGES = {
    "EN": {
        "menu_home": "≡   Home", "menu_db": "  Inputs & Databases", "menu_align": "  Filters & Aligner",
        "menu_ncbi": "  NCBI Settings", "menu_term": "  Execution Terminal", "menu_res": "  Results Viewer",
        "menu_queue": "  Queue & History", "menu_help": "  Help & Documentation",
        "global_actions": "⚙ Global Actions", "desc_home": "Bioinformatics Software", "sys_check": "<b>System Check:</b>",
        "btn_color": " Accent Color", "btn_theme": " Light/Dark", "btn_save_p": " Save Preset",
        "btn_load_p": " Load Preset", "btn_update": " Update Dependencies", "btn_add_queue": " ADD TO QUEUE",
        "btn_run": "▶ START QUEUE", "btn_stop": " STOP / CANCEL", "lbl_status_idle": "Status: Idle", 
        "gb_files": "Input Files (Drag & Drop | Double-Click to Remove)",
        "btn_browse": "Browse Files", "btn_clear": "Clear List", "gb_db": "Target Databases", "cb_custom": "Custom DB (FASTA)",
        "gb_align": "Alignment Engine & CPUs", "rb_auto": "Automatic (Recommended)", "rb_diamond": "DIAMOND Only (-diamond)",
        "rb_blast": "BLAST Only (-blast)", "rb_both": "Both DIAMOND and BLAST (-both)", "cb_force_d": "Force Local DIAMOND (-d)",
        "lbl_threads": "CPU Threads:", "gb_thr": "Filtering Thresholds", "lbl_i": "Minimum Identity:", "lbl_c": "Minimum Coverage:",
        "gb_ncbi": "NCBI Integration & Modifiers", "btn_csv": "Import Table (CSV/TSV/TXT)", "cb_b": "Download GenBank (-b)",
        "cb_a": "Annotate via PROKKA (-a)", "cb_g": "Download FASTA (-g)", "cb_m": "Download Metadata (-m)",
        "cb_s": "Locus_Tag matches strain (-s)", "gb_out": "Outputs and Plotting", "rb_pdf": "Graphs in PDF",
        "rb_png": "Graphs in PNG", "cb_save": "Save found genes (.faa) (-save-genes)", "cb_keep": "Keep temporary files (-keep)",
        "btn_exp_log": " Export Log as .TXT", "btn_clear_term": " Clear Terminal", "btn_load_res": " Open CSV Result", 
        "btn_exp_pdf": " Export PDF Report", "btn_paths": " Configure Paths", "btn_load_graph": " Load PNG Graph", 
        "lbl_search": " Filter Results:", "btn_exp_filt": " Export Filtered CSV", "btn_load_html": " Load Interactive HTML Graph",
        "metrics_hits": "Total Hits: ", "metrics_id": "Avg Identity: ", "metrics_db": "Top DB: ", "q_title": "Task Queue", 
        "q_hist": "Run History", "q_clear": "Clear Queue", "h_clear": "Clear History",
        "gb_assoc": "Genotype-Phenotype Association (Fisher + FDR)",
        "btn_meta": "Select Phenotype Table (-metadata)", "lbl_meta_none": "No phenotype table (association disabled).",
        "lbl_fdr": "FDR threshold (q-value):",
        "lbl_outdir": "Output folder:", "btn_outdir": "Choose...",
        "gb_extra": "Consolidated Outputs & Logging",
        "cb_overview": "Overview report (panvita_overview.html)", "cb_comparative": "Resistance x virulence comparison",
        "cb_sqlite": "SQLite export (panvita_results.db)", "cb_logfile": "Save detailed log file in the output folder",
        "cb_verbose": "Verbose log (-verbose)", "cb_insecure": "Disable TLS verification (--insecure-ssl)",
        "tab_outputs": "Last Run Outputs", "btn_open_folder": " Open Output Folder",
        "btn_open_overview": " Open Overview Report", "lbl_no_run": "No run finished in this session yet."
    },
    "PT": {
        "menu_home": "≡   Início", "menu_db": "  Entradas e Bancos", "menu_align": "  Filtros e Alinhador",
        "menu_ncbi": "  Configurações NCBI", "menu_term": "  Terminal de Execução", "menu_res": "  Visualizar Resultados",
        "menu_queue": "  Fila e Histórico", "menu_help": "  Ajuda e Documentação",
        "global_actions": "⚙ Ações Globais", "desc_home": "Software de Bioinformática", "sys_check": "<b>Verificação do Sistema:</b>",
        "btn_color": " Cor de Destaque", "btn_theme": " Claro/Escuro", "btn_save_p": " Salvar Preset",
        "btn_load_p": " Carregar Preset", "btn_update": " Atualizar Dependências", "btn_add_queue": " ADICIONAR À FILA",
        "btn_run": "▶ INICIAR FILA", "btn_stop": " PARAR / CANCELAR", "lbl_status_idle": "Status: Ocioso", 
        "gb_files": "Arquivos de Entrada (Arraste aqui | Duplo-clique remove)",
        "btn_browse": "Procurar Arquivos", "btn_clear": "Limpar Lista", "gb_db": "Bancos de Dados Alvo", "cb_custom": "Banco Customizado (FASTA)",
        "gb_align": "Motor de Alinhamento e CPUs", "rb_auto": "Automático (Recomendado)", "rb_diamond": "Apenas DIAMOND (-diamond)",
        "rb_blast": "Apenas BLAST (-blast)", "rb_both": "Ambos (-both)", "cb_force_d": "Forçar DIAMOND local (-d)",
        "lbl_threads": "Threads de CPU:", "gb_thr": "Limiares de Filtragem", "lbl_i": "Identidade Mínima:", "lbl_c": "Cobertura Mínima:",
        "gb_ncbi": "Integração NCBI e Modificadores", "btn_csv": "Importar Tabela (CSV/TSV/TXT)", "cb_b": "Baixar GenBank (-b)",
        "cb_a": "Anotar via PROKKA (-a)", "cb_g": "Baixar FASTA (-g)", "cb_m": "Baixar Metadata (-m)",
        "cb_s": "Locus_Tag igual à cepa (-s)", "gb_out": "Saídas e Gráficos", "rb_pdf": "Gráficos em PDF",
        "rb_png": "Gráficos em PNG", "cb_save": "Salvar genes encontrados (.faa)", "cb_keep": "Manter arquivos temporários (-keep)",
        "btn_exp_log": " Exportar Log (.TXT)", "btn_clear_term": " Limpar Terminal", "btn_load_res": " Abrir Resultado CSV", 
        "btn_exp_pdf": " Exportar Relatório PDF", "btn_paths": " Configurar Caminhos", "btn_load_graph": " Carregar Gráfico PNG", 
        "lbl_search": " Filtrar Resultados:", "btn_exp_filt": " Exportar CSV Filtrado", "btn_load_html": " Carregar Gráfico Interativo HTML",
        "metrics_hits": "Total de Hits: ", "metrics_id": "Identidade Média: ", "metrics_db": "Banco Topo: ", "q_title": "Fila de Tarefas", 
        "q_hist": "Histórico de Execuções", "q_clear": "Limpar Fila", "h_clear": "Limpar Histórico",
        "gb_assoc": "Associação Genótipo-Fenótipo (Fisher + FDR)",
        "btn_meta": "Selecionar Tabela de Fenótipos (-metadata)", "lbl_meta_none": "Sem tabela de fenótipos (associação desativada).",
        "lbl_fdr": "Limiar de FDR (q-valor):",
        "lbl_outdir": "Pasta de saída:", "btn_outdir": "Escolher...",
        "gb_extra": "Saídas Consolidadas e Log",
        "cb_overview": "Relatório geral (panvita_overview.html)", "cb_comparative": "Comparação resistência x virulência",
        "cb_sqlite": "Exportar SQLite (panvita_results.db)", "cb_logfile": "Salvar log detalhado na pasta de saída",
        "cb_verbose": "Log detalhado (-verbose)", "cb_insecure": "Desativar verificação TLS (--insecure-ssl)",
        "tab_outputs": "Saídas da Última Execução", "btn_open_folder": " Abrir Pasta de Saída",
        "btn_open_overview": " Abrir Relatório Geral", "lbl_no_run": "Nenhuma execução concluída nesta sessão."
    }
}

# MESSAGES (dialogs, status bar, tray, report) - (English, Português)

MESSAGES = {
    # Generic titles
    "success_t": ("Success", "Sucesso"),
    "error_t": ("Error", "Erro"),
    "warning_t": ("Warning", "Aviso"),
    # Path configuration dialog
    "paths_title": ("Configure Paths", "Configurar Caminhos"),
    "paths_info": (
        "<b>Important:</b> select <b>DIRECTORIES (folders)</b>, except for the Python interpreter.<br>"
        "Leave a field empty to use the default: the PanViTa package is the folder that contains this "
        "interface, and the Python interpreter is the one running it. DIAMOND and BLAST+ are downloaded "
        "automatically by PanViTa when they are missing.",
        "<b>Importante:</b> selecione <b>DIRETÓRIOS (pastas)</b>, exceto para o interpretador Python.<br>"
        "Deixe um campo vazio para usar o padrão: o pacote PanViTa é a pasta que contém esta interface, "
        "e o interpretador é o mesmo que a está executando. O DIAMOND e o BLAST+ são baixados "
        "automaticamente pelo PanViTa quando estão ausentes."),
    "paths_pkg": ("PanViTa Package Folder:", "Pasta do Pacote PanViTa:"),
    "paths_python": ("Python Interpreter:", "Interpretador Python:"),
    "paths_diamond": ("DIAMOND Directory:", "Diretório do DIAMOND:"),
    "paths_blast": ("BLAST+ Directory (makeblastdb, blastp, tblastn):", "Diretório do BLAST+ (makeblastdb, blastp, tblastn):"),
    "paths_prokka": ("PROKKA Directory:", "Diretório do PROKKA:"),
    "pick_python": ("Select the Python Interpreter", "Selecione o Interpretador Python"),
    "pick_dir": ("Select Directory", "Selecione o Diretório"),
    "pkg_invalid_t": ("Invalid Package Folder", "Pasta de Pacote Inválida"),
    "pkg_invalid": (
        "This folder is not a PanViTa package (it needs __init__.py, __main__.py, cli.py and panvita.py, "
        "and its name must be a valid Python identifier).",
        "Esta pasta não é um pacote PanViTa (precisa de __init__.py, __main__.py, cli.py e panvita.py, "
        "e o nome dela deve ser um identificador Python válido)."),
    "py_invalid_t": ("Invalid Interpreter", "Interpretador Inválido"),
    "py_invalid": ("Python interpreter not found:\n{path}", "Interpretador Python não encontrado:\n{path}"),
    # Main window
    "home_desc": (
        "<b>Bioinformatics Software</b><br><br>"
        "PanViTa maps antimicrobial resistance genes, virulence factors and biocide/metal resistance "
        "genes across many genomes at once, without the command-line friction. Besides the presence "
        "matrices and figures of every database, it compares resistance against virulence, tests "
        "genotype-phenotype associations and consolidates everything in an overview report and a "
        "SQLite database.<br><br>"
        "Drag and drop your GenBank files, select the databases, and add the run to the queue or start it.",
        "<b>Software de Bioinformática</b><br><br>"
        "O PanViTa mapeia genes de resistência antimicrobiana, fatores de virulência e genes de "
        "resistência a biocidas e metais em vários genomas ao mesmo tempo, sem a fricção da linha de "
        "comando. Além das matrizes de presença e das figuras de cada banco, ele compara resistência e "
        "virulência, testa associações genótipo-fenótipo e consolida tudo em um relatório geral e em "
        "um banco SQLite.<br><br>"
        "Arraste seus arquivos GenBank, selecione os bancos e adicione a execução à fila ou inicie-a."),
    "running_t": ("PanViTa is running", "PanViTa em execução"),
    "running_q": ("An analysis is still running. Stop it and quit?", "Uma análise ainda está em execução. Parar e sair?"),
    "preset_saved": ("Preset saved successfully.", "Preset salvo com sucesso."),
    "preset_save_fail": ("Could not save preset:\n{err}", "Não foi possível salvar o preset:\n{err}"),
    "preset_loaded": ("Preset loaded successfully.", "Preset carregado com sucesso."),
    "preset_load_fail": ("Could not load preset:\n{err}", "Não foi possível carregar o preset:\n{err}"),
    "preset_missing": ("These files of the preset no longer exist and were ignored:\n{files}",
                       "Estes arquivos do preset não existem mais e foram ignorados:\n{files}"),
    "invalid_file_t": ("Invalid File", "Arquivo Inválido"),
    "invalid_file": (
        "PanViTa only accepts annotated GenBank files (.gbk, .gbf, .gbff starting with LOCUS).\n"
        "FASTA genomes must be annotated first (e.g. with Prokka, or via the NCBI option -a).\n\nIgnored:\n{files}",
        "O PanViTa só aceita arquivos GenBank anotados (.gbk, .gbf, .gbff começando com LOCUS).\n"
        "Genomas FASTA precisam ser anotados antes (por exemplo com o Prokka, ou pela opção NCBI -a).\n\nIgnorados:\n{files}"),
    "core_missing_t": ("Core Not Found", "Core Não Encontrado"),
    "core_missing": ("The PanViTa package was not found at:\n{path}\n\nPlease update the path in 'Configure Paths'.",
                     "O pacote PanViTa não foi encontrado em:\n{path}\n\nAtualize o caminho em 'Configurar Caminhos'."),
    "custom_missing": ("Custom DB is checked but no FASTA file was selected.",
                       "O banco customizado está marcado, mas nenhum FASTA foi selecionado."),
    "need_genomes": ("Please provide GenBank files, or an NCBI table with 'Download GenBank (-b)' or 'Annotate via PROKKA (-a)'.",
                     "Forneça arquivos GenBank, ou uma tabela do NCBI com 'Baixar GenBank (-b)' ou 'Anotar via PROKKA (-a)'."),
    "s_requires_b": ("'Locus_Tag matches strain (-s)' requires 'Download GenBank (-b)'.",
                     "'Locus_Tag igual à cepa (-s)' exige 'Baixar GenBank (-b)'."),
    "outdir_t": ("Output Folder", "Pasta de Saída"),
    "outdir_fail": ("Could not create the output folder:\n{err}", "Não foi possível criar a pasta de saída:\n{err}"),
    "invalid_opts_t": ("Invalid Options", "Opções Inválidas"),
    "nothing_to_do": ("Nothing to do: select at least one database, an NCBI action or the dependency update.",
                      "Nada a fazer: selecione ao menos um banco, uma ação do NCBI ou a atualização de dependências."),
    "queue_t": ("Queue", "Fila"),
    "queue_added": ("Task added to Queue.", "Tarefa adicionada à fila."),
    "queue_item": ("Task {n}: {files} file(s) against {dbs} → {dir}", "Tarefa {n}: {files} arquivo(s) contra {dbs} → {dir}"),
    "ncbi_download": ("NCBI download", "download do NCBI"),
    "busy_t": ("Busy", "Ocupado"),
    "busy": ("Wait for the current run to finish.", "Aguarde a execução atual terminar."),
    # Results viewer
    "tab_csv": ("CSV Data", "Dados CSV"),
    "tab_png": ("Static Graphs (PNG)", "Gráficos Estáticos (PNG)"),
    "tab_html": ("Interactive Graphs (HTML)", "Gráficos Interativos (HTML)"),
    "search_ph": ("Type a gene name, identity, etc...", "Digite um nome de gene, identidade, etc..."),
    "no_graph": ("No graph loaded.", "Nenhum gráfico carregado."),
    "rows": ("Rows: {v}/{t}", "Linhas: {v}/{t}"),
    "outputs_tip": ("Double-click: CSV opens in the table, PNG/HTML in the viewers, anything else in the system.",
                    "Duplo clique: CSV abre na tabela, PNG/HTML nos visualizadores, o resto no sistema."),
    "csv_err_t": ("Error Loading CSV", "Erro ao Carregar CSV"),
    "csv_invalid": ("Empty or invalid CSV file.", "Arquivo CSV vazio ou inválido."),
    "csv_exported": ("Filtered CSV exported successfully.", "CSV filtrado exportado com sucesso."),
    "csv_export_fail": ("Failed to export CSV:\n{err}", "Falha ao exportar o CSV:\n{err}"),
    "ctx_fasta": (" View FASTA Sequence", " Visualizar Sequência FASTA"),
    "ctx_copy": (" Copy Content", " Copiar Conteúdo"),
    "ctx_ncbi": (" Search on NCBI", " Pesquisar no NCBI"),
    "fasta_t": ("FASTA Viewer", "Visualizador FASTA"),
    "fasta_none": (
        "No sequence matching '{term}' was found.\n\nSequences are available when the run used "
        "'Save found genes (-save-genes)': PanViTa then writes Found_genes_<database>/*.faa in the output folder.",
        "Nenhuma sequência correspondente a '{term}' foi encontrada.\n\nAs sequências ficam disponíveis quando "
        "a execução usou 'Salvar genes encontrados': o PanViTa grava Found_genes_<banco>/*.faa na pasta de saída."),
    "fasta_found": ("<b>{n}</b> sequence(s) matching <i>{term}</i>", "<b>{n}</b> sequência(s) correspondente(s) a <i>{term}</i>"),
    "img_fail": ("Failed to load image.", "Falha ao carregar a imagem."),
    "overview_missing": ("No panvita_overview.html in the output folder yet.", "Ainda não há panvita_overview.html na pasta de saída."),
    "out_files": ("<b>{n}</b> file(s) in <i>{dir}</i>", "<b>{n}</b> arquivo(s) em <i>{dir}</i>"),
    "out_none": ("No new file was found in <i>{dir}</i>. Check the Execution Terminal.",
                 "Nenhum arquivo novo foi encontrado em <i>{dir}</i>. Verifique o Terminal de Execução."),
    "log_exported": ("Log exported successfully.", "Log exportado com sucesso."),
    "log_fail": ("Failed to save log:\n{err}", "Falha ao salvar o log:\n{err}"),
    "hist_headers": (["ID", "Date", "Files", "Duration", "Status", "Output Folder"],
                     ["ID", "Data", "Arquivos", "Duração", "Status", "Pasta de Saída"]),
    "hist_tip": ("Double-click a run to open its output folder.", "Duplo clique em uma execução abre a pasta de saída."),
    "meta_clear_tip": ("Remove the phenotype table", "Remover a tabela de fenótipos"),
    "assoc_help": (
        "CSV/TSV with one row per genome and one column per phenotype. Every gene is tested against every "
        "phenotype (two-sided Fisher exact test, Benjamini-Hochberg FDR).",
        "CSV/TSV com uma linha por genoma e uma coluna por fenótipo. Cada gene é testado contra cada "
        "fenótipo (teste exato de Fisher bicaudal, FDR de Benjamini-Hochberg)."),
    "auto_tip": (
        "PanViTa picks the aligner: DIAMOND when only protein databases are selected, BLAST when a "
        "nucleotide database (MEGARes, ResFinder, Victors Nucl) is selected.",
        "O PanViTa escolhe o alinhador: DIAMOND quando só há bancos de proteína, BLAST quando há um banco "
        "de nucleotídeos (MEGARes, ResFinder, Victors Nucl)."),
    "insecure_tip": (
        "NOT recommended. Only for networks with a broken certificate store: downloads are no longer authenticated.",
        "NÃO recomendado. Só para redes com o repositório de certificados quebrado: os downloads deixam de ser autenticados."),
    # Status bar
    "st_idle": ("Status: Idle", "Status: Ocioso"),
    "st_loading_csv": ("Status: Loading CSV data... ", "Status: Carregando CSV... "),
    "st_csv_loaded": ("Status: CSV Loaded ✅", "Status: CSV Carregado ✅"),
    "st_queue_done": ("Status: Queue Finished ✅", "Status: Fila Concluída ✅"),
    "st_starting": ("Status: Starting analysis... ", "Status: Iniciando análise... "),
    "st_failed_start": ("Status: Failed to start ❌", "Status: Falha ao iniciar ❌"),
    "st_stopping": ("Status: Stopping... ", "Status: Parando... "),
    "st_checking": ("Status: Checking dependencies and databases... ", "Status: Verificando dependências e bancos... "),
    "st_reading": ("Status: Reading GenBank files... ", "Status: Lendo arquivos GenBank... "),
    "st_aligning": ("Status: Aligning {what}...", "Status: Alinhando {what}..."),
    "st_processing": ("Status: Analysing {what}...", "Status: Analisando {what}..."),
    "st_consolidated": ("Status: Building consolidated outputs... ", "Status: Gerando saídas consolidadas... "),
    "st_warn": ("Status: Running with warnings/errors ⚠️", "Status: Executando com avisos/erros ⚠️"),
    "st_aborted": ("Status: Aborted 🛑", "Status: Interrompido 🛑"),
    "st_crashed": ("Status: Crashed ❌", "Status: Travou ❌"),
    "st_success": ("Status: Successfully Completed ✅", "Status: Concluído com Sucesso ✅"),
    "st_failed": ("Status: Failed or Terminated ❌", "Status: Falhou ou Foi Encerrado ❌"),
    "st_success_err": ("Status: Completed with reported errors ⚠️", "Status: Concluído com erros reportados ⚠️"),
    # Tray notifications
    "tray_queue_t": ("PanViTa Queue", "Fila PanViTa"),
    "tray_queue": ("All tasks completed.", "Todas as tarefas foram concluídas."),
    "tray_ok": ("Analysis has been completed successfully!", "Análise concluída com sucesso!"),
    "tray_fail": ("Analysis finished with errors or was aborted.", "A análise terminou com erros ou foi interrompida."),
    # PDF report
    "report_t": ("PDF Report", "Relatório PDF"),
    "report_none": (
        "No PanViTa result was found for the report.\n\nRun an analysis (with the SQLite export enabled) "
        "or load a CSV result first.",
        "Nenhum resultado do PanViTa foi encontrado para o relatório.\n\nExecute uma análise (com a "
        "exportação SQLite ativada) ou carregue um resultado CSV antes."),
    "report_ok": ("PDF Report exported successfully:\n{path}", "Relatório PDF exportado com sucesso:\n{path}"),
    "report_fail": ("Failed to generate PDF:\n{err}", "Falha ao gerar o PDF:\n{err}"),
    "r_title": ("PanViTa Analysis Report", "Relatório de Análise do PanViTa"),
    "r_generated": ("Generated on {date} from <i>{src}</i>", "Gerado em {date} a partir de <i>{src}</i>"),
    "r_run": ("Run", "Execução"),
    "r_version": ("PanViTa version", "Versão do PanViTa"),
    "r_started": ("Started", "Início"),
    "r_finished": ("Finished", "Fim"),
    "r_genomes": ("Genomes", "Genomas"),
    "r_databases": ("Databases", "Bancos"),
    "r_aligners": ("Aligners", "Alinhadores"),
    "r_thresholds": ("Identity / coverage / e-value", "Identidade / cobertura / e-value"),
    "r_threads": ("Threads", "Threads"),
    "r_errors": ("Errors reported", "Erros reportados"),
    "r_db_section": ("Results per database", "Resultados por banco"),
    "r_db": ("Database", "Banco"),
    "r_category": ("Category", "Categoria"),
    "r_aligner": ("Aligner", "Alinhador"),
    "r_genes": ("Genes detected", "Genes detectados"),
    "r_hits": ("Hits (genome x gene)", "Hits (genoma x gene)"),
    "r_mean_id": ("Mean identity", "Identidade média"),
    "r_strain_section": ("Profile per genome", "Perfil por genoma"),
    "r_strain": ("Genome", "Genoma"),
    "r_res": ("Resistance genes", "Genes de resistência"),
    "r_vir": ("Virulence genes", "Genes de virulência"),
    "r_total": ("Distinct genes", "Genes distintos"),
    "r_showing": ("Showing {n} of {t}.", "Mostrando {n} de {t}."),
    "r_gene_section": ("Most prevalent genes", "Genes mais prevalentes"),
    "r_gene": ("Gene", "Gene"),
    "r_pan": ("Pan class", "Classe pan"),
    "r_present": ("Genomes (%)", "Genomas (%)"),
    "r_assoc_section": ("Significant genotype-phenotype associations", "Associações genótipo-fenótipo significativas"),
    "r_pheno": ("Phenotype", "Fenótipo"),
    "r_group": ("Group", "Grupo"),
    "r_or": ("Odds ratio", "Odds ratio"),
    "r_q": ("q-value", "q-valor"),
    "r_assoc_none": ("No association reached the FDR threshold.", "Nenhuma associação atingiu o limiar de FDR."),
    "r_assoc_note": (
        "Bacterial genomes are clonal: genes of the same lineage come out associated together. "
        "Read these associations as hypotheses, not causal effects.",
        "Genomas bacterianos são clonais: genes da mesma linhagem saem associados juntos. "
        "Leia estas associações como hipóteses, não como efeitos causais."),
    "r_csv_section": ("Loaded table", "Tabela carregada"),
    "r_csv_note": (
        "No panvita_results.db was found next to this table, so the report summarises only the loaded CSV. "
        "Keep the SQLite export enabled to get the full report.",
        "Nenhum panvita_results.db foi encontrado junto desta tabela, então o relatório resume apenas o CSV "
        "carregado. Mantenha a exportação SQLite ativada para obter o relatório completo."),
    "r_file": ("File", "Arquivo"),
    "r_rows": ("Rows", "Linhas"),
    "r_cols": ("Columns", "Colunas"),
    "r_cite": (
        "If you use these results, please cite PanViTa (https://doi.org/10.3389/fbinf.2023.1070406) "
        "and every database used.",
        "Se usar estes resultados, cite o PanViTa (https://doi.org/10.3389/fbinf.2023.1070406) "
        "e todos os bancos utilizados."),
}


def message(lang, key, **values):
    """Translated message; falls back to English, then to the key itself."""
    entry = MESSAGES.get(key)
    if entry is None:
        return key
    text = entry[1] if lang == "PT" else entry[0]
    return text.format(**values) if values and isinstance(text, str) else text


# MULTITHREADING WORKER FOR CSV LOADING

class CSVLoaderThread(QThread):
    finished = pyqtSignal(list, list) # headers, data_rows
    error = pyqtSignal(str)
    EMPTY = "__empty__"

    def __init__(self, path):
        super().__init__()
        self.path = path

    def run(self):
        try:
            with open(self.path, newline='', encoding='utf-8-sig') as f:
                sample = f.read(4096)
                f.seek(0)
                # PanViTa writes both ";" and "," separated tables
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
                except csv.Error:
                    dialect = csv.excel
                data = list(csv.reader(f, dialect))
                if not data or len(data) < 2:
                    self.error.emit(self.EMPTY)
                    return
                # Values stay as text (so "1" is not displayed as "1.0");
                # NumericItem handles numeric sorting.
                self.finished.emit(data[0], data[1:])
        except Exception as e:
            self.error.emit(str(e))

# CUSTOM DIALOG FOR DEPENDENCY PATHS

class PathConfigDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.lang = getattr(parent, "lang", "EN")
        msg = lambda key, **kw: message(self.lang, key, **kw)  # noqa: E731
        self.msg = msg
        self.setWindowTitle(msg("paths_title"))
        self.setMinimumWidth(550)
        
        self.settings = QSettings("VictorCaricatte", "PanVita2")
        layout = QVBoxLayout(self)
        
        lbl_info = QLabel(msg("paths_info"))
        lbl_info.setWordWrap(True)
        lbl_info.setStyleSheet("color: #bd93f9; margin-bottom: 10px;")
        layout.addWidget(lbl_info)

        form_layout = QFormLayout()

        def create_path_row(label_text, setting_key, is_file=False, placeholder=""):
            hbox = QHBoxLayout()
            le = QLineEdit(self.settings.value(setting_key, "", type=str))
            le.setPlaceholderText(placeholder)
            btn = QPushButton("...")
            btn.setFixedWidth(30)
            if is_file:
                btn.clicked.connect(lambda: self.browse_file(le))
            else:
                btn.clicked.connect(lambda: self.browse_dir(le))
            hbox.addWidget(le)
            hbox.addWidget(btn)
            form_layout.addRow(label_text, hbox)
            return le

        self.le_package = create_path_row(msg("paths_pkg"), "dir_package", placeholder=PACKAGE_DIR)
        self.le_python = create_path_row(msg("paths_python"), "python_exe", is_file=True, placeholder=sys.executable)
        self.le_diamond = create_path_row(msg("paths_diamond"), "dir_diamond")
        self.le_blast = create_path_row(msg("paths_blast"), "dir_blast")
        self.le_prokka = create_path_row(msg("paths_prokka"), "dir_prokka")
        
        layout.addLayout(form_layout)
        
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def browse_file(self, line_edit):
        path, _ = QFileDialog.getOpenFileName(self, self.msg("pick_python"), "", "Python (python*.exe python python3*);;All Files (*)")
        if path: line_edit.setText(path)

    def browse_dir(self, line_edit):
        path = QFileDialog.getExistingDirectory(self, self.msg("pick_dir"))
        if path: line_edit.setText(path)

    def accept(self):
        package = self.le_package.text().strip()
        if package and not is_panvita_package(package):
            QMessageBox.warning(self, self.msg("pkg_invalid_t"), self.msg("pkg_invalid"))
            return
        python = self.le_python.text().strip()
        if python and not os.path.isfile(python) and not shutil.which(python):
            QMessageBox.warning(self, self.msg("py_invalid_t"), self.msg("py_invalid", path=python))
            return
        self.settings.setValue("dir_package", package)
        self.settings.setValue("python_exe", python)
        self.settings.setValue("dir_diamond", self.le_diamond.text())
        self.settings.setValue("dir_blast", self.le_blast.text())
        self.settings.setValue("dir_prokka", self.le_prokka.text())
        super().accept()

# CUSTOM WIDGETS (Drag & Drop Lists and Tables with Visual Feedback)

class DropListWidget(QListWidget):
    def __init__(self, add_file_callback, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.add_file_callback = add_file_callback
        self.default_style = ""

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls(): 
            event.accept()
            self.default_style = self.styleSheet()
            accent = QSettings("VictorCaricatte", "PanVita2").value("accent_color", "#bd93f9")
            self.setStyleSheet(f"border: 2px dashed {accent}; background-color: rgba(189, 147, 249, 0.1);")
        else: event.ignore()

    def dragLeaveEvent(self, event):
        self.setStyleSheet(self.default_style)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls(): event.accept()
        else: event.ignore()

    def dropEvent(self, event):
        self.setStyleSheet(self.default_style)
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        self.add_file_callback(files)

class DropTableWidget(QTableWidget):
    def __init__(self, load_csv_callback, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.load_csv_callback = load_csv_callback
        self.default_style = ""

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and event.mimeData().urls()[0].toLocalFile().lower().endswith('.csv'):
            event.accept()
            self.default_style = self.styleSheet()
            accent = QSettings("VictorCaricatte", "PanVita2").value("accent_color", "#bd93f9")
            self.setStyleSheet(f"border: 2px dashed {accent};")
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self.setStyleSheet(self.default_style)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls() and event.mimeData().urls()[0].toLocalFile().lower().endswith('.csv'):
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        self.setStyleSheet(self.default_style)
        file_path = event.mimeData().urls()[0].toLocalFile()
        self.load_csv_callback(file_path)


# NUMERIC TABLE WIDGET ITEM (For accurate sorting)
class NumericItem(QTableWidgetItem):
    def __init__(self, value):
        super().__init__(str(value))
        try:
            self.value = float(str(value).replace(",", "."))
        except ValueError:
            self.value = None

    def __lt__(self, other):
        other_value = getattr(other, "value", None)
        if self.value is not None and other_value is not None:
            return self.value < other_value
        return super().__lt__(other)

# DYNAMIC THEME GENERATOR

def get_stylesheet(is_dark_mode, accent_color):
    if is_dark_mode:
        bg_main = "#282c34"
        bg_menu = "#1b1b27"
        bg_box = "#21252d"
        text_main = "#f8f8f2"
        text_muted = "#8a95aa"
        border_color = "#44475a"
        hover_color = "#282a36"
        input_bg = "#1b1b27"
        header_bg = "#282a36"
    else:
        bg_main = "#f5f6fa"
        bg_menu = "#dcdde1"
        bg_box = "#e8e8e8"
        text_main = "#2f3640"
        text_muted = "#718093"
        border_color = "#bdc3c7"
        hover_color = "#ecf0f1"
        input_bg = "#ffffff"
        header_bg = "#bdc3c7"

    accent_encoded = accent_color.replace('#', '%23')
    svg_x = f"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='14' height='14' viewBox='0 0 24 24' fill='none' stroke='{accent_encoded}' stroke-width='4' stroke-linecap='round' stroke-linejoin='round'><line x1='18' y1='6' x2='6' y2='18'/><line x1='6' y1='6' x2='18' y2='18'/></svg>"

    return f"""
    /* ================== GENERAL ================== */
    QWidget {{
        color: {text_main};
        font-family: 'Segoe UI', sans-serif;
        font-size: 10pt;
    }}
    QToolTip {{
        background-color: {bg_menu};
        color: {text_main};
        border: 1px solid {border_color};
        padding: 4px;
        border-radius: 4px;
        font-size: 9pt;
    }}

    /* ================== SIDEBAR (LEFT MENU) ================== */
    #LeftMenuBg, #TopLogoInfo {{
        background-color: {bg_menu};
    }}
    #TitleLeftApp {{
        font-size: 13pt;
        font-weight: bold;
        color: {accent_color};
    }}
    #TitleLeftDescription {{
        font-size: 8pt;
        color: {text_muted};
    }}
    #MenuButton {{
        background-color: transparent;
        border: none;
        text-align: left;
        padding-left: 20px;
        color: {text_muted};
        font-weight: bold;
    }}
    #MenuButton:hover {{
        background-color: {hover_color};
        color: {text_main};
    }}
    #MenuButton:checked {{
        background-color: {hover_color};
        color: {text_main};
        border-left: 3px solid {accent_color};
    }}

    /* ================== LEFT BOX (SECONDARY PANEL) ================== */
    #LeftBoxBg {{
        background-color: {bg_main};
    }}
    #LeftBoxHeader {{
        background-color: {accent_color};
        border-top-left-radius: 0px;
    }}
    #LeftBoxHeaderLabel {{
        color: #ffffff;
        font-weight: bold;
        font-size: 11pt;
    }}
    #LeftBoxBody {{
        background-color: {bg_box};
    }}

    /* ================== MAIN CONTENT ================== */
    #MainBg {{
        background-color: {bg_main};
    }}
    #TopBar {{
        background-color: {bg_menu};
    }}
    #RightButtons QPushButton {{
        background-color: transparent;
        border: none;
        font-weight: bold;
        color: {text_muted};
    }}
    #RightButtons QPushButton:hover {{
        background-color: {hover_color};
        color: {text_main};
    }}
    #CloseButton:hover {{
        background-color: #ff5555;
    }}

    /* ================== INTERNAL COMPONENTS ================== */
    QGroupBox {{
        border: 1px solid {border_color};
        border-radius: 8px;
        margin-top: 20px;
        font-weight: bold;
        color: {accent_color};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 15px;
        padding: 0 5px;
    }}
    QPushButton {{
        background-color: {border_color};
        border: 1px solid {border_color};
        border-radius: 5px;
        padding: 8px 15px;
        font-weight: bold;
        color: {text_main};
    }}
    QPushButton:hover {{
        background-color: {accent_color};
        border: 1px solid {accent_color};
        color: #ffffff;
    }}
    
    /* Master Button */
    #RunMasterBtn {{
        background-color: #50fa7b;
        color: #282a36;
        font-size: 11pt;
        border: none;
    }}
    #RunMasterBtn:hover {{
        background-color: #40c863;
    }}
    #RunMasterBtn:disabled {{
        background-color: {border_color};
        color: {text_muted};
    }}
    
    #AddQueueBtn {{
        background-color: #f1fa8c;
        color: #282a36;
        font-size: 10pt;
        border: none;
    }}
    #AddQueueBtn:hover {{
        background-color: #d7e07b;
    }}

    /* Inputs, Lists, Tables and TextBrowser */
    QListWidget, QTextEdit, QTableWidget, QTabWidget::pane, QTextBrowser {{
        background-color: {input_bg};
        border: 1px solid {border_color};
        border-radius: 5px;
        padding: 5px;
        gridline-color: {border_color};
    }}
    QTextEdit {{
        color: {accent_color};
        font-family: Consolas, monospace;
    }}
    
    /* Help Documentation Link Colors */
    QTextBrowser a {{
        color: {accent_color};
    }}
    
    /* QTabWidget */
    QTabBar::tab {{
        background: {bg_box};
        border: 1px solid {border_color};
        padding: 8px 12px;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
        color: {text_muted};
    }}
    QTabBar::tab:selected {{
        background: {accent_color};
        color: #ffffff;
    }}

    /* Table Headers */
    QHeaderView::section {{
        background-color: {header_bg};
        color: {text_main};
        border: 1px solid {border_color};
        padding: 4px;
        font-weight: bold;
    }}
    QTableCornerButton::section {{
        background-color: {header_bg};
        border: 1px solid {border_color};
    }}
    
    /* Context Menu */
    QMenu {{
        background-color: {bg_menu};
        color: {text_main};
        border: 1px solid {border_color};
    }}
    QMenu::item:selected {{
        background-color: {accent_color};
        color: #ffffff;
    }}

    /* Checkboxes & Radio Buttons */
    QCheckBox::indicator, QRadioButton::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 2px solid {border_color};
        background-color: {input_bg};
    }}
    QRadioButton::indicator {{
        border-radius: 9px;
    }}
    
    QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
        background-color: transparent;
        border: 2px solid {accent_color};
        image: url("{svg_x}");
    }}

    /* Sliders */
    QSlider::groove:horizontal {{
        background: {input_bg};
        height: 8px;
        border-radius: 4px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent_color};
        border-radius: 4px;
    }}
    QSlider::handle:horizontal {{
        background: {text_main};
        width: 14px;
        margin: -3px 0;
        border-radius: 7px;
        border: 1px solid {border_color};
    }}

    /* SpinBoxes & ComboBoxes & LineEdits */
    QSpinBox, QDoubleSpinBox, QComboBox, QLineEdit {{
        background-color: {input_bg};
        border: 1px solid {border_color};
        padding: 4px;
        border-radius: 4px;
        color: {text_main};
    }}

    /* Progress Bar */
    QProgressBar {{
        background-color: {bg_box};
        border: 1px solid {border_color};
        border-radius: 4px;
        text-align: center;
        color: {text_main};
        font-weight: bold;
    }}
    QProgressBar::chunk {{
        background-color: {accent_color};
        border-radius: 3px;
    }}
    
    /* Hardware Bar Overrides */
    #HwBar {{
        font-size: 8pt;
        border: none;
        background-color: transparent;
        color: {text_muted};
    }}
    #HwBar::chunk {{
        background-color: {accent_color};
        border-radius: 2px;
    }}
    
    /* Metrics Dash */
    #MetricBox {{
        background-color: {bg_box};
        border-radius: 8px;
        padding: 10px;
        margin-bottom: 10px;
    }}
    #MetricVal {{
        font-size: 14pt;
        font-weight: bold;
        color: {accent_color};
    }}
    """

class PanVitaApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(1300, 800)

        # QSettings (Continuous Memory)
        self.settings = QSettings("VictorCaricatte", "PanVita2")
        self.is_dark_mode = self.settings.value("is_dark_mode", True, type=bool)
        self.accent_color = self.settings.value("accent_color", "#bd93f9", type=str)
        self.last_dir = self.settings.value("last_dir", "", type=str)
        self.lang = self.settings.value("lang", "EN", type=str)

        # State Variables
        self.dragPos = QPoint()
        self.input_files = []
        self.csv_file = ""
        self.custom_db_path = ""
        self.metadata_table_path = ""
        self.output_dir = self.settings.value("output_dir", DEFAULT_OUTPUT_DIR, type=str) or DEFAULT_OUTPUT_DIR
        self.process = None
        self.csv_thread = None
        self.current_run_results = None
        self.current_csv_path = ""
        self.core_cli = None

        # Execution state
        self._stdout_buffer = ""
        self._stop_requested = False
        self._tree_to_kill = []
        self.current_workdir = ""
        self.last_run_dir = ""
        self.last_run_outputs = []
        self._progress = {"steps": 1, "done": 0}

        # Queue System
        self.task_queue = []
        self.is_processing_queue = False
        self.current_task_start_time = None

        # System Tray Notification
        self.tray_icon = QSystemTrayIcon(self)
        pix_logo = self.load_logo_pixmap(64)
        if not pix_logo.isNull():
            self.tray_icon.setIcon(QIcon(pix_logo))
        self.tray_icon.show()
        
        # SQLite DB Initialization
        self.init_db()
        
        self.init_ui()
        self.apply_theme()
        self.apply_language()
        self.run_preflight_check()
        self.setup_shortcuts()
        self.load_history()
        
        # Hardware Monitor Setup
        if PSUTIL_AVAILABLE:
            self.hw_timer = QTimer(self)
            self.hw_timer.timeout.connect(self.update_hardware_monitor)
            self.hw_timer.start(2000) # Update every 2 seconds

    def init_db(self):
        db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panvita_history.db")
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.cursor.execute('''CREATE TABLE IF NOT EXISTS history 
                             (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                              date TEXT, 
                              files TEXT, 
                              dbs TEXT, 
                              duration TEXT,
                              status TEXT)''')
        # Databases created by the previous interface have no output column
        columns = {row[1] for row in self.cursor.execute("PRAGMA table_info(history)")}
        if "outdir" not in columns:
            self.cursor.execute("ALTER TABLE history ADD COLUMN outdir TEXT")
        self.conn.commit()

    def msg(self, key, **values):
        """Message in the interface language (see MESSAGES)."""
        return message(self.lang, key, **values)

    # CORE LOCATION HELPERS

    def package_dir(self):
        configured = self.settings.value("dir_package", "", type=str)
        return configured if configured and is_panvita_package(configured) else PACKAGE_DIR

    def python_executable(self):
        configured = self.settings.value("python_exe", "", type=str)
        if configured:
            return configured
        exe = sys.executable
        # pythonw.exe has no usable stdout for the progress log
        if os.path.basename(exe).lower() == "pythonw.exe":
            candidate = os.path.join(os.path.dirname(exe), "python.exe")
            if os.path.isfile(candidate):
                return candidate
        return exe

    def core_version(self):
        return getattr(self.core_cli, "VERSION", "?") if self.core_cli else "?"

    def load_logo_pixmap(self, size):
        for ext in ["png", "jpg", "jpeg"]:
            logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"logo.{ext}")
            if os.path.exists(logo_path):
                reader = QImageReader(logo_path)
                reader.setScaledSize(QSize(size, size))
                img = reader.read()
                if not img.isNull():
                    return QPixmap.fromImage(img)
        return QPixmap()

    def setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+R"), self).activated.connect(self.toggle_run_state)
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.close)
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.browse_files)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.save_preset)

    def apply_theme(self):
        stylesheet = get_stylesheet(self.is_dark_mode, self.accent_color)
        self.central_widget.setStyleSheet(stylesheet)
        self.populate_help_page() 

    def apply_language(self):
        t = LANGUAGES[self.lang]
        
        # Sidebar
        self.btn_home.setText(t["menu_home"])
        self.btn_db.setText(t["menu_db"])
        self.btn_align.setText(t["menu_align"])
        self.btn_ncbi.setText(t["menu_ncbi"])
        self.btn_term.setText(t["menu_term"])
        self.btn_res.setText(t["menu_res"])
        self.btn_queue.setText(t["menu_queue"])
        self.btn_help.setText(t["menu_help"])
        
        # Left Box
        self.lbl_box_title.setText(t["global_actions"])
        self.lbl_app_desc.setText(t["desc_home"])
        
        self.btn_color.setText(t["btn_color"])
        self.btn_theme.setText(t["btn_theme"])
        self.btn_save_p.setText(t["btn_save_p"])
        self.btn_load_p.setText(t["btn_load_p"])
        self.btn_update.setText(t["btn_update"])
        self.btn_config_paths.setText(t["btn_paths"])
        
        self.btn_add_to_queue.setText(t["btn_add_queue"])
        
        if self.process and self.process.state() == QProcess.ProcessState.Running:
            self.btn_run_master.setText(t["btn_stop"])
        else:
            self.btn_run_master.setText(t["btn_run"])
            
        # Databases Page
        self.gb_files.setTitle(t["gb_files"])
        self.btn_add.setText(t["btn_browse"])
        self.btn_clear.setText(t["btn_clear"])
        self.gb_db.setTitle(t["gb_db"])
        self.cb_custom.setText(t["cb_custom"])
        
        # Alignment Page
        self.gb_alg.setTitle(t["gb_align"])
        self.rb_auto.setText(t["rb_auto"])
        self.rb_diamond.setText(t["rb_diamond"])
        self.rb_blast.setText(t["rb_blast"])
        self.rb_both.setText(t["rb_both"])
        self.cb_force_d.setText(t["cb_force_d"])
        self.lbl_threads.setText(t["lbl_threads"])
        self.gb_thr.setTitle(t["gb_thr"])
        self.lbl_i.setText(t["lbl_i"])
        self.lbl_c.setText(t["lbl_c"])
        
        # NCBI Page
        self.gb_ncbi.setTitle(t["gb_ncbi"])
        self.btn_csv.setText(t["btn_csv"])
        self.ncbi_cbs["-b"].setText(t["cb_b"])
        self.ncbi_cbs["-a"].setText(t["cb_a"])
        self.ncbi_cbs["-g"].setText(t["cb_g"])
        self.ncbi_cbs["-m"].setText(t["cb_m"])
        self.ncbi_cbs["-s"].setText(t["cb_s"])
        
        self.gb_out.setTitle(t["gb_out"])
        self.rb_pdf.setText(t["rb_pdf"])
        self.rb_png.setText(t["rb_png"])
        self.cb_save.setText(t["cb_save"])
        self.cb_keep.setText(t["cb_keep"])
        self.lbl_outdir.setText(t["lbl_outdir"])
        self.btn_outdir.setText(t["btn_outdir"])
        self.gb_extra.setTitle(t["gb_extra"])
        self.cb_overview.setText(t["cb_overview"])
        self.cb_comparative.setText(t["cb_comparative"])
        self.cb_sqlite.setText(t["cb_sqlite"])
        self.cb_logfile.setText(t["cb_logfile"])
        self.cb_verbose.setText(t["cb_verbose"])
        self.cb_insecure.setText(t["cb_insecure"])

        # Association
        self.gb_assoc.setTitle(t["gb_assoc"])
        self.btn_meta.setText(t["btn_meta"])
        self.lbl_fdr.setText(t["lbl_fdr"])
        if not self.metadata_table_path:
            self.lbl_meta.setText(t["lbl_meta_none"])

        # Terminal & Results Pages
        self.btn_export_log.setText(t["btn_exp_log"])
        self.btn_clear_term.setText(t["btn_clear_term"])
        self.btn_load_res.setText(t["btn_load_res"])
        self.btn_export_pdf.setText(t["btn_exp_pdf"])
        self.btn_export_filtered.setText(t["btn_exp_filt"])
        self.btn_load_graph.setText(t["btn_load_graph"])
        if WEB_ENGINE_AVAILABLE:
            self.btn_load_html.setText(t["btn_load_html"])
        self.lbl_search_table.setText(t["lbl_search"])
        self.lbl_home_desc.setText(self.msg("home_desc"))
        self.tabs_res.setTabText(self.tabs_res.indexOf(self.tab_table), self.msg("tab_csv"))
        self.tabs_res.setTabText(self.tabs_res.indexOf(self.tab_graph_png), self.msg("tab_png"))
        if WEB_ENGINE_AVAILABLE:
            self.tabs_res.setTabText(self.tabs_res.indexOf(self.tab_graph_html), self.msg("tab_html"))
        self.le_search_table.setPlaceholderText(self.msg("search_ph"))
        if self.lbl_graph_view.pixmap() is None or self.lbl_graph_view.pixmap().isNull():
            self.lbl_graph_view.setText(self.msg("no_graph"))
        self.list_outputs.setToolTip(self.msg("outputs_tip"))
        self.table_history.setHorizontalHeaderLabels(self.msg("hist_headers"))
        self.table_history.setToolTip(self.msg("hist_tip"))
        self.btn_meta_clear.setToolTip(self.msg("meta_clear_tip"))
        self.lbl_assoc_help.setText(self.msg("assoc_help"))
        self.rb_auto.setToolTip(self.msg("auto_tip"))
        self.cb_insecure.setToolTip(self.msg("insecure_tip"))
        if not self.is_running() and self.lbl_status.text() in (MESSAGES["st_idle"][0], MESSAGES["st_idle"][1]):
            self.lbl_status.setText(self.msg("st_idle"))
        self.update_row_count()
        if self.last_run_dir:
            self.show_run_outputs(self.last_run_dir, self.last_run_outputs)
        self.tabs_res.setTabText(self.tabs_res.indexOf(self.tab_outputs), t["tab_outputs"])
        self.btn_open_folder.setText(t["btn_open_folder"])
        self.btn_open_overview.setText(t["btn_open_overview"])
        if not self.last_run_dir:
            self.lbl_last_run.setText(t["lbl_no_run"])

        # Queue Page
        self.gb_queue.setTitle(t["q_title"])
        self.gb_history.setTitle(t["q_hist"])
        self.btn_clear_queue.setText(t["q_clear"])
        self.btn_clear_history.setText(t["h_clear"])
        
        # Populate Help Data
        self.populate_help_page()

        # Update current top title
        current_idx = self.stacked_widget.currentIndex()
        for btn in self.nav_group.buttons():
            if self.nav_group.id(btn) == current_idx:
                self.set_page(current_idx, btn.text())
                break

    def change_accent_color(self):
        color = QColorDialog.getColor(QColor(self.accent_color), self, "Select Accent Color")
        if color.isValid():
            self.accent_color = color.name()
            self.apply_theme()

    def toggle_theme(self):
        self.is_dark_mode = not self.is_dark_mode
        self.apply_theme()

    def change_language(self, index):
        self.lang = "EN" if index == 0 else "PT"
        self.apply_language()
        self.run_preflight_check()

    def open_path_config(self):
        dlg = PathConfigDialog(self)
        if dlg.exec():
            self.run_preflight_check()

    def closeEvent(self, event):
        self.settings.setValue("is_dark_mode", self.is_dark_mode)
        self.settings.setValue("accent_color", self.accent_color)
        self.settings.setValue("last_dir", self.last_dir)
        self.settings.setValue("lang", self.lang)
        self.settings.setValue("output_dir", self.output_dir)

        if self.process and self.process.state() != QProcess.ProcessState.NotRunning:
            answer = QMessageBox.question(self, self.msg("running_t"), self.msg("running_q"))
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self.is_processing_queue = False
            self._stop_requested = True
            self.kill_process_tree(force=True)
            self.process.waitForFinished(3000)
        self.conn.close()
        event.accept()

    
    # PRE-FLIGHT CHECK
    
    def run_preflight_check(self):
        status_lines = [LANGUAGES[self.lang]["sys_check"]]
        ok, bad, warn = "#50fa7b", "#ff5555", "#f1fa8c"

        package_dir = self.package_dir()
        self.core_cli = load_core_cli(package_dir) if is_panvita_package(package_dir) else None
        if self.core_cli:
            status_lines.append(f"• PanViTa Core: <span style='color:{ok};'>✅ v{self.core_version()}</span>")
        else:
            status_lines.append(f"• PanViTa Core: <span style='color:{bad};'>❌ Missing</span>")
        if hasattr(self, "lbl_version"):
            self.lbl_version.setText(f"Core v{self.core_version()}")

        python = self.python_executable()
        if os.path.isfile(python) or shutil.which(python):
            status_lines.append(f"• Python: <span style='color:{ok};'>✅ {os.path.basename(python)}</span>")
        else:
            status_lines.append(f"• Python: <span style='color:{bad};'>❌ Missing</span>")

        # PanViTa downloads DIAMOND and BLAST+ into its own dependency folder,
        # so "not on the PATH" is not an error for them.
        bundled_dir = read_core_path_file(package_dir, ".panvita.dp.paths")
        tools = [("BLAST", "dir_blast", "blastp", True), ("DIAMOND", "dir_diamond", "diamond", True),
                 ("PROKKA", "dir_prokka", "prokka", False)]

        for name, setting_key, exe_name, auto_download in tools:
            exe_file = exe_name + (".exe" if os.name == "nt" and exe_name != "prokka" else "")
            directory = self.settings.value(setting_key, "", type=str)
            if directory and os.path.isdir(directory):
                if os.path.exists(os.path.join(directory, exe_file)):
                    status_lines.append(f"• {name}: <span style='color:{ok};'>✅ Custom</span>")
                else:
                    status_lines.append(f"• {name}: <span style='color:{bad};'>❌ Custom Fail</span>")
            elif bundled_dir and os.path.exists(os.path.join(bundled_dir, exe_file)):
                status_lines.append(f"• {name}: <span style='color:{ok};'>✅ PanViTa</span>")
            elif shutil.which(exe_name):
                status_lines.append(f"• {name}: <span style='color:{ok};'>✅ System PATH</span>")
            elif auto_download:
                status_lines.append(f"• {name}: <span style='color:{warn};'>⬇ Auto-download</span>")
            else:
                status_lines.append(f"• {name}: <span style='color:{warn};'>⚠️ Only for -a</span>")

        db_dir = read_core_path_file(package_dir, ".panvita.db.paths")
        if db_dir:
            status_lines.append(f"• DB: <span style='color:{ok};' title='{db_dir}'>✅ {os.path.basename(db_dir) or db_dir}</span>")
        else:
            status_lines.append(f"• DB: <span style='color:{warn};'>⬇ First run</span>")
        
        if PSUTIL_AVAILABLE:
            status_lines.append("• HW Monitor: <span style='color:#50fa7b;'>✅ Active</span>")
        else:
            status_lines.append("• HW Monitor: <span style='color:#f1fa8c;'>⚠️ pip install psutil</span>")
            
        self.lbl_sys_check.setText("<br>".join(status_lines))

    def validate_file(self, path):
        """The core only accepts annotated GenBank files (.gbk/.gbf/.gbff)."""
        if not path.lower().endswith(GENBANK_EXTENSIONS):
            return False
        try:
            with open(path, 'r', encoding='utf-8', errors='replace') as f:
                for _ in range(5):
                    line = f.readline()
                    if not line: break
                    if line.startswith("LOCUS"): return True
            return False
        except OSError:
            return False

    def save_preset(self):
        preset = {
            "identity": self.spn_i.value(), "coverage": self.spn_c.value(),
            "threads": self.spn_threads.value(),
            "databases": {k: v.isChecked() for k, v in self.db_checkboxes.items()},
            "ncbi": {k: v.isChecked() for k, v in self.ncbi_cbs.items()},
            "aligner": { "-diamond": self.rb_diamond.isChecked(), "-blast": self.rb_blast.isChecked(), "-both": self.rb_both.isChecked() },
            "force_d": self.cb_force_d.isChecked(),
            "outputs": { "pdf": self.rb_pdf.isChecked(), "png": self.rb_png.isChecked(), "save_genes": self.cb_save.isChecked(), "keep_temp": self.cb_keep.isChecked() },
            "fdr": self.spn_fdr.value(),
            "output_dir": self.le_outdir.text().strip(),
            "metadata_table": self.metadata_table_path,
            "custom_db": self.custom_db_path if self.cb_custom.isChecked() else "",
            "ncbi_table": self.csv_file,
            "consolidated": {"overview": self.cb_overview.isChecked(), "comparative": self.cb_comparative.isChecked(),
                             "sqlite": self.cb_sqlite.isChecked()},
            "logging": {"log_file": self.cb_logfile.isChecked(), "verbose": self.cb_verbose.isChecked()}
        }
        path, _ = QFileDialog.getSaveFileName(self, "Save Preset", self.last_dir, "JSON Files (*.json)")
        if path:
            self.last_dir = os.path.dirname(path)
            try:
                with open(path, 'w', encoding='utf-8') as f: json.dump(preset, f, indent=4)
                QMessageBox.information(self, self.msg("success_t"), self.msg("preset_saved"))
            except Exception as e:
                QMessageBox.critical(self, self.msg("error_t"), self.msg("preset_save_fail", err=str(e)))

    def load_preset(self):
        path, _ = QFileDialog.getOpenFileName(self, "Load Preset", self.last_dir, "JSON Files (*.json)")
        if path:
            self.last_dir = os.path.dirname(path)
            try:
                with open(path, 'r', encoding='utf-8') as f: preset = json.load(f)
                self.spn_i.setValue(preset.get("identity", 70))
                self.spn_c.setValue(preset.get("coverage", 70))
                self.spn_threads.setValue(preset.get("threads", multiprocessing.cpu_count()))
                
                for k, v in preset.get("databases", {}).items():
                    if k in self.db_checkboxes: self.db_checkboxes[k].setChecked(v)
                for k, v in preset.get("ncbi", {}).items():
                    if k in self.ncbi_cbs: self.ncbi_cbs[k].setChecked(v)
                
                aligners = preset.get("aligner", {})
                if aligners.get("-diamond"): self.rb_diamond.setChecked(True)
                elif aligners.get("-blast"): self.rb_blast.setChecked(True)
                elif aligners.get("-both"): self.rb_both.setChecked(True)
                else: self.rb_auto.setChecked(True)
                
                self.cb_force_d.setChecked(preset.get("force_d", False))
                outputs = preset.get("outputs", {})
                if outputs.get("pdf"): self.rb_pdf.setChecked(True)
                if outputs.get("png"): self.rb_png.setChecked(True)
                self.cb_save.setChecked(outputs.get("save_genes", False))
                self.cb_keep.setChecked(outputs.get("keep_temp", False))
                self.spn_fdr.setValue(preset.get("fdr", 0.05))
                consolidated = preset.get("consolidated", {})
                self.cb_overview.setChecked(consolidated.get("overview", True))
                self.cb_comparative.setChecked(consolidated.get("comparative", True))
                self.cb_sqlite.setChecked(consolidated.get("sqlite", True))
                logging_cfg = preset.get("logging", {})
                self.cb_logfile.setChecked(logging_cfg.get("log_file", True))
                self.cb_verbose.setChecked(logging_cfg.get("verbose", False))

                # Paths: only restored when they still exist on this machine
                missing = []
                if preset.get("output_dir"):
                    self.output_dir = preset["output_dir"]
                    self.le_outdir.setText(self.output_dir)
                for key, apply in (("metadata_table", self._apply_metadata_table),
                                   ("custom_db", self._apply_custom_db),
                                   ("ncbi_table", self._apply_ncbi_table)):
                    value = preset.get(key, "")
                    if value and os.path.isfile(value):
                        apply(value)
                    elif value:
                        missing.append(value)
                if missing:
                    QMessageBox.warning(self, self.msg("warning_t"), self.msg("preset_missing", files="\n".join(missing)))
                QMessageBox.information(self, self.msg("success_t"), self.msg("preset_loaded"))
            except Exception as e:
                QMessageBox.critical(self, self.msg("error_t"), self.msg("preset_load_fail", err=str(e)))

    
    # NITIALIZATION
    
    def init_ui(self):
        self.central_widget = QWidget()
        self.central_widget.setObjectName("CentralWidget")
        
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setXOffset(0)
        shadow.setYOffset(0)
        shadow.setColor(QColor(0, 0, 0, 160))
        self.central_widget.setGraphicsEffect(shadow)

        self.setCentralWidget(self.central_widget)
        main_layout = QHBoxLayout(self.central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(0)

        #  LEFT MENU 
        self.left_menu = QFrame()
        self.left_menu.setObjectName("LeftMenuBg")
        self.left_menu.setFixedWidth(240)
        left_menu_layout = QVBoxLayout(self.left_menu)
        left_menu_layout.setContentsMargins(0, 0, 0, 0)
        left_menu_layout.setSpacing(0)

        top_logo_info = QFrame()
        top_logo_info.setObjectName("TopLogoInfo")
        top_logo_info.setMinimumHeight(80)
        top_logo_layout = QHBoxLayout(top_logo_info)
        top_logo_layout.setContentsMargins(15, 10, 15, 10)
        
        lbl_logo = QLabel()
        pix = self.load_logo_pixmap(40)
        if not pix.isNull(): lbl_logo.setPixmap(pix)
        top_logo_layout.addWidget(lbl_logo)

        title_frame = QFrame()
        title_layout = QVBoxLayout(title_frame)
        title_layout.setContentsMargins(10, 0, 0, 0)
        lbl_title = QLabel("PanVita 2")
        lbl_title.setObjectName("TitleLeftApp")
        
        self.lbl_app_desc = QLabel("Bioinformatics Software")
        self.lbl_app_desc.setObjectName("TitleLeftDescription")
        
        title_layout.addWidget(lbl_title)
        title_layout.addWidget(self.lbl_app_desc)
        top_logo_layout.addWidget(title_frame)
        
        left_menu_layout.addWidget(top_logo_info)

        self.nav_group = QButtonGroup(self)
        self.btn_home = self.create_menu_button("≡   Home", 0)
        self.btn_db = self.create_menu_button("🗄  Inputs & Databases", 1)
        self.btn_align = self.create_menu_button("  Filters & Aligner", 2)
        self.btn_ncbi = self.create_menu_button("  NCBI Settings", 3)
        self.btn_term = self.create_menu_button("  Execution Terminal", 4)
        self.btn_res = self.create_menu_button("  Results Viewer", 5)
        self.btn_queue = self.create_menu_button("  Queue & History", 6)
        self.btn_help = self.create_menu_button("  Help & Documentation", 7)

        for btn in [self.btn_home, self.btn_db, self.btn_align, self.btn_ncbi, self.btn_term, self.btn_res, self.btn_queue, self.btn_help]:
            left_menu_layout.addWidget(btn)
        left_menu_layout.addStretch()

        main_layout.addWidget(self.left_menu)

        #  LEFT BOX 
        self.left_box = QFrame()
        self.left_box.setObjectName("LeftBoxBg")
        self.left_box.setFixedWidth(240)
        left_box_layout = QVBoxLayout(self.left_box)
        left_box_layout.setContentsMargins(0, 0, 0, 0)
        left_box_layout.setSpacing(0)

        box_header = QFrame()
        box_header.setObjectName("LeftBoxHeader")
        box_header.setFixedHeight(45)
        header_layout = QHBoxLayout(box_header)
        header_layout.setContentsMargins(15, 0, 15, 0)
        
        self.lbl_box_title = QLabel("⚙ Global Actions")
        self.lbl_box_title.setObjectName("LeftBoxHeaderLabel")
        
        header_layout.addWidget(self.lbl_box_title)
        left_box_layout.addWidget(box_header)

        box_body = QFrame()
        box_body.setObjectName("LeftBoxBody")
        body_layout = QVBoxLayout(box_body)
        body_layout.setContentsMargins(20, 20, 20, 20)
        body_layout.setSpacing(10)

        lbl_info = QLabel("<b>PanVita 2</b><br>Author: Victor Caricatte")
        lbl_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_info.setObjectName("TitleLeftDescription")
        
        self.lbl_sys_check = QLabel("<b>System Check:</b>")
        self.lbl_sys_check.setObjectName("TitleLeftDescription")
        self.lbl_sys_check.setWordWrap(True)

        self.cmb_lang = QComboBox()
        self.cmb_lang.addItems(["English", "Português"])
        self.cmb_lang.setCurrentIndex(0 if self.lang == "EN" else 1)
        self.cmb_lang.currentIndexChanged.connect(self.change_language)

        self.btn_color = QPushButton(" Accent Color")
        self.btn_color.clicked.connect(self.change_accent_color)
        
        self.btn_theme = QPushButton(" Light/Dark")
        self.btn_theme.clicked.connect(self.toggle_theme)

        self.btn_config_paths = QPushButton("⚙ Configure Paths")
        self.btn_config_paths.clicked.connect(self.open_path_config)
        
        self.btn_save_p = QPushButton(" Save Preset")
        self.btn_save_p.clicked.connect(self.save_preset)
        
        self.btn_load_p = QPushButton(" Load Preset")
        self.btn_load_p.clicked.connect(self.load_preset)

        self.btn_update = QPushButton(" Update Dependencies")
        self.btn_update.clicked.connect(self.run_update)

        self.btn_add_to_queue = QPushButton(" ADD TO QUEUE")
        self.btn_add_to_queue.setObjectName("AddQueueBtn")
        self.btn_add_to_queue.clicked.connect(self.add_to_queue)
        self.btn_add_to_queue.setFixedHeight(35)

        self.btn_run_master = QPushButton("▶ START QUEUE")
        self.btn_run_master.setObjectName("RunMasterBtn")
        self.btn_run_master.clicked.connect(self.toggle_run_state)
        self.btn_run_master.setFixedHeight(45)

        for w in [lbl_info, self.cmb_lang, self.lbl_sys_check, self.btn_config_paths, self.btn_color, self.btn_theme, self.btn_save_p, self.btn_load_p, self.btn_update]:
            body_layout.addWidget(w)
            
        body_layout.addStretch()
        body_layout.addWidget(self.btn_add_to_queue)
        body_layout.addWidget(self.btn_run_master)

        left_box_layout.addWidget(box_body)
        main_layout.addWidget(self.left_box)

        #  RIGHT BOX (MAIN) 
        self.right_box = QFrame()
        self.right_box.setObjectName("MainBg")
        right_box_layout = QVBoxLayout(self.right_box)
        right_box_layout.setContentsMargins(0, 0, 0, 0)
        right_box_layout.setSpacing(0)

        top_bar = QFrame()
        top_bar.setObjectName("TopBar")
        top_bar.setFixedHeight(45)
        top_bar_layout = QHBoxLayout(top_bar)
        top_bar_layout.setContentsMargins(10, 0, 10, 0)

        top_bar.mousePressEvent = self.mousePressEvent
        top_bar.mouseMoveEvent = self.mouseMoveEvent

        self.lbl_top_title = QLabel("PanVita 2 - Home")
        self.lbl_top_title.setObjectName("TitleLeftDescription")
        self.lbl_top_title.setStyleSheet("font-weight: bold;")
        top_bar_layout.addWidget(self.lbl_top_title)
        top_bar_layout.addStretch()

        right_buttons = QFrame()
        right_buttons.setObjectName("RightButtons")
        rb_layout = QHBoxLayout(right_buttons)
        rb_layout.setContentsMargins(0, 0, 0, 0)
        rb_layout.setSpacing(0)
        
        btn_min = QPushButton("🗕")
        btn_min.setFixedSize(40, 45)
        btn_min.clicked.connect(self.showMinimized)
        
        btn_max = QPushButton("🗖")
        btn_max.setFixedSize(40, 45)
        btn_max.clicked.connect(self.toggle_maximize)
        
        btn_close = QPushButton("✕")
        btn_close.setObjectName("CloseButton")
        btn_close.setFixedSize(40, 45)
        btn_close.clicked.connect(self.close)

        for b in [btn_min, btn_max, btn_close]: rb_layout.addWidget(b)
        top_bar_layout.addWidget(right_buttons)

        right_box_layout.addWidget(top_bar)

        self.stacked_widget = QStackedWidget()
        right_box_layout.addWidget(self.stacked_widget)

        self.build_page_home()
        self.build_page_db()
        self.build_page_align()
        self.build_page_ncbi()
        self.build_page_terminal()
        self.build_page_results()
        self.build_page_queue_history()
        self.build_page_help()

        # BOTTOM BAR WITH PROGRESS AND HW MONITORS
        bottom_bar = QFrame()
        bottom_bar.setFixedHeight(30)
        bottom_bar.setObjectName("TopBar")
        bb_layout = QHBoxLayout(bottom_bar)
        bb_layout.setContentsMargins(10, 0, 10, 0)
        
        lbl_bb_left = QLabel("By: Victor Caricatte")
        lbl_bb_left.setObjectName("TitleLeftDescription")
        
        # Hardware bars (if psutil)
        self.cpu_bar = QProgressBar()
        self.cpu_bar.setObjectName("HwBar")
        self.cpu_bar.setRange(0, 100)
        self.cpu_bar.setFormat("CPU: %p%")
        self.cpu_bar.setFixedWidth(100)
        
        self.ram_bar = QProgressBar()
        self.ram_bar.setObjectName("HwBar")
        self.ram_bar.setRange(0, 100)
        self.ram_bar.setFormat("RAM: %p%")
        self.ram_bar.setFixedWidth(100)
        
        self.lbl_status = QLabel("Status: Idle")
        self.lbl_status.setObjectName("TitleLeftDescription")
        self.lbl_status.setFixedWidth(200)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFixedHeight(12)
        
        lbl_bb_right = QLabel("Core v?")
        lbl_bb_right.setObjectName("TitleLeftDescription")
        self.lbl_version = lbl_bb_right
        
        bb_layout.addWidget(lbl_bb_left)
        bb_layout.addSpacing(20)
        bb_layout.addWidget(self.cpu_bar)
        bb_layout.addWidget(self.ram_bar)
        bb_layout.addStretch()
        bb_layout.addWidget(self.lbl_status)
        bb_layout.addWidget(self.progress_bar)
        bb_layout.addStretch()
        bb_layout.addWidget(lbl_bb_right)

        right_box_layout.addWidget(bottom_bar)
        main_layout.addWidget(self.right_box)

        self.btn_home.setChecked(True)

    def update_hardware_monitor(self):
        if PSUTIL_AVAILABLE:
            self.cpu_bar.setValue(int(psutil.cpu_percent()))
            self.ram_bar.setValue(int(psutil.virtual_memory().percent))

    # FRAMELESS WINDOW EVENTS

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton: 
            self.dragPos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            self.move(self.pos() + event.globalPosition().toPoint() - self.dragPos)
            self.dragPos = event.globalPosition().toPoint()
            event.accept()

    def toggle_maximize(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def create_menu_button(self, text, index):
        btn = QPushButton(text)
        btn.setObjectName("MenuButton")
        btn.setCheckable(True)
        btn.setFixedHeight(45)
        self.nav_group.addButton(btn, index)
        btn.clicked.connect(lambda: self.set_page(index, btn.text()))
        return btn

    def set_page(self, index, title):
        self.stacked_widget.setCurrentIndex(index)
        clean_title = title.replace('  ', '').replace('≡', '').replace('🗄', '').replace('🧬', '').replace('🌐', '').replace('💻', '').replace('📊', '').replace('📝', '').replace('📖', '').strip()
        self.lbl_top_title.setText(f"PanVita 2 - {clean_title}")


    # PAGE CONSTRUCTION

    def build_page_home(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(50, 50, 50, 50)
        
        lbl_big_logo = QLabel()
        pix = self.load_logo_pixmap(250)
        if not pix.isNull(): lbl_big_logo.setPixmap(pix)
        lbl_big_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        lbl_title = QLabel("PanVita 2")
        lbl_title.setStyleSheet("font-size: 36pt; font-weight: bold;")
        lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_description = QLabel(MESSAGES["home_desc"][0])
        self.lbl_home_desc = lbl_description
        lbl_description.setObjectName("TitleLeftDescription")
        lbl_description.setStyleSheet("font-size: 11pt; line-height: 1.5;")
        lbl_description.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_description.setWordWrap(True)

        layout.addStretch()
        layout.addWidget(lbl_big_logo)
        layout.addSpacing(20)
        layout.addWidget(lbl_title)
        layout.addSpacing(20)
        layout.addWidget(lbl_description)
        layout.addStretch()
        self.stacked_widget.addWidget(page)

    def build_page_db(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 30, 30, 30)

        self.gb_files = QGroupBox("Input Files")
        l_files = QVBoxLayout(self.gb_files)
        
        h_btn = QHBoxLayout()
        self.btn_add = QPushButton("Browse Files")
        self.btn_add.clicked.connect(self.browse_files)
        
        self.btn_clear = QPushButton("Clear List")
        self.btn_clear.clicked.connect(self.clear_files)
        
        h_btn.addWidget(self.btn_add)
        h_btn.addWidget(self.btn_clear)
        h_btn.addStretch()

        self.list_files = DropListWidget(self.add_file_paths)
        self.list_files.setFixedHeight(120)
        self.list_files.itemDoubleClicked.connect(self.remove_selected_file)

        l_files.addLayout(h_btn)
        l_files.addWidget(self.list_files)
        layout.addWidget(self.gb_files)

        self.gb_db = QGroupBox("Target Databases")
        l_db = QGridLayout(self.gb_db)

        self.db_checkboxes = {
            "-card": QCheckBox("CARD"), "-bacmet": QCheckBox("BacMet"),
            "-vfdb": QCheckBox("VFDB"), "-megares": QCheckBox("MEGARes"),
            "-resfinder": QCheckBox("ResFinder"), "-argannot": QCheckBox("ARG-ANNOT"),
            "-victors": QCheckBox("Victors (Prot)"), "-victors-nucl": QCheckBox("Victors (Nucl)")
        }

        r, c = 0, 0
        for flag, cb in self.db_checkboxes.items():
            l_db.addWidget(cb, r, c)
            c += 1
            if c > 3: c = 0; r += 1

        self.cb_custom = QCheckBox("Custom DB (FASTA)")
        self.cb_custom.toggled.connect(lambda checked: self.btn_custom.setEnabled(checked))
        self.btn_custom = QPushButton("Browse Fasta...")
        self.btn_custom.setEnabled(False)
        self.btn_custom.clicked.connect(self.select_custom_db)
        self.lbl_custom = QLabel("No custom DB selected.")
        
        l_db.addWidget(self.cb_custom, r+1, 0)
        l_db.addWidget(self.btn_custom, r+1, 1)
        l_db.addWidget(self.lbl_custom, r+1, 2, 1, 2)
        
        layout.addWidget(self.gb_db)
        layout.addStretch()
        self.stacked_widget.addWidget(page)

    def build_page_align(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 30, 30, 30)

        self.gb_alg = QGroupBox("Alignment Engine")
        l_alg = QGridLayout(self.gb_alg)
        
        self.rb_auto = QRadioButton("Automatic (Recommended)")
        self.rb_auto.setChecked(True)
        self.rb_auto.setToolTip("PanViTa picks the aligner: DIAMOND when only protein databases are selected, "
                                "BLAST when a nucleotide database (MEGARes, ResFinder, Victors Nucl) is selected.")
        self.rb_diamond = QRadioButton("DIAMOND Only (-diamond)")
        self.rb_blast = QRadioButton("BLAST Only (-blast)")
        self.rb_both = QRadioButton("Both DIAMOND and BLAST (-both)")
        self.cb_force_d = QCheckBox("Force Local DIAMOND (-d)")
        
        self.lbl_threads = QLabel("CPU Threads:")
        self.spn_threads = QSpinBox()
        self.spn_threads.setRange(1, multiprocessing.cpu_count())
        self.spn_threads.setValue(multiprocessing.cpu_count())

        l_alg.addWidget(self.rb_auto, 0, 0)
        l_alg.addWidget(self.rb_diamond, 0, 1)
        l_alg.addWidget(self.rb_blast, 1, 0)
        l_alg.addWidget(self.rb_both, 1, 1)
        l_alg.addWidget(self.cb_force_d, 2, 0, 1, 2)
        
        h_thr = QHBoxLayout()
        h_thr.addWidget(self.lbl_threads)
        h_thr.addWidget(self.spn_threads)
        h_thr.addStretch()
        l_alg.addLayout(h_thr, 3, 0, 1, 2)
        
        layout.addWidget(self.gb_alg)

        self.gb_thr = QGroupBox("Filtering Thresholds")
        l_thr = QGridLayout(self.gb_thr)
        
        self.lbl_i = QLabel("Minimum Identity:")
        self.sld_i = QSlider(Qt.Orientation.Horizontal)
        self.sld_i.setRange(0, 100); self.sld_i.setValue(70)
        self.spn_i = QSpinBox()
        self.spn_i.setRange(0, 100); self.spn_i.setValue(70); self.spn_i.setSuffix("%")
        self.sld_i.valueChanged.connect(self.spn_i.setValue)
        self.spn_i.valueChanged.connect(self.sld_i.setValue)

        self.lbl_c = QLabel("Minimum Coverage:")
        self.sld_c = QSlider(Qt.Orientation.Horizontal)
        self.sld_c.setRange(0, 100); self.sld_c.setValue(70)
        self.spn_c = QSpinBox()
        self.spn_c.setRange(0, 100); self.spn_c.setValue(70); self.spn_c.setSuffix("%")
        self.sld_c.valueChanged.connect(self.spn_c.setValue)
        self.spn_c.valueChanged.connect(self.sld_c.setValue)

        l_thr.addWidget(self.lbl_i, 0, 0); l_thr.addWidget(self.sld_i, 0, 1); l_thr.addWidget(self.spn_i, 0, 2)
        l_thr.addWidget(self.lbl_c, 1, 0); l_thr.addWidget(self.sld_c, 1, 1); l_thr.addWidget(self.spn_c, 1, 2)

        layout.addWidget(self.gb_thr)

        # Genotype-phenotype association (-metadata / -fdr)
        self.gb_assoc = QGroupBox("Genotype-Phenotype Association")
        l_assoc = QGridLayout(self.gb_assoc)
        self.btn_meta = QPushButton("Select Phenotype Table")
        self.btn_meta.clicked.connect(self.select_metadata_table)
        self.btn_meta_clear = QPushButton("✕")
        self.btn_meta_clear.setFixedWidth(35)
        self.btn_meta_clear.setToolTip("Remove the phenotype table")
        self.btn_meta_clear.clicked.connect(self.clear_metadata_table)
        self.lbl_meta = QLabel("No phenotype table.")
        self.lbl_meta.setWordWrap(True)
        self.lbl_fdr = QLabel("FDR threshold (q-value):")
        self.spn_fdr = QDoubleSpinBox()
        self.spn_fdr.setDecimals(3)
        self.spn_fdr.setRange(0.001, 1.0)
        self.spn_fdr.setSingleStep(0.01)
        self.spn_fdr.setValue(0.05)
        lbl_assoc_help = QLabel(MESSAGES["assoc_help"][0])
        lbl_assoc_help.setObjectName("TitleLeftDescription")
        lbl_assoc_help.setWordWrap(True)
        self.lbl_assoc_help = lbl_assoc_help
        l_assoc.addWidget(self.btn_meta, 0, 0)
        l_assoc.addWidget(self.btn_meta_clear, 0, 1)
        l_assoc.addWidget(self.lbl_meta, 0, 2)
        l_assoc.addWidget(self.lbl_fdr, 1, 0)
        l_assoc.addWidget(self.spn_fdr, 1, 1, 1, 2, alignment=Qt.AlignmentFlag.AlignLeft)
        l_assoc.addWidget(lbl_assoc_help, 2, 0, 1, 3)
        l_assoc.setColumnStretch(2, 1)
        layout.addWidget(self.gb_assoc)

        layout.addStretch()
        self.stacked_widget.addWidget(page)

    def build_page_ncbi(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(30, 30, 30, 30)

        self.gb_ncbi = QGroupBox("NCBI Integration & Modifiers")
        l_ncbi = QVBoxLayout(self.gb_ncbi)

        h_csv = QHBoxLayout()
        self.btn_csv = QPushButton("Import Table (CSV/TSV/TXT)")
        self.btn_csv.clicked.connect(self.select_csv)
        self.lbl_csv = QLabel("No file imported.")
        h_csv.addWidget(self.btn_csv)
        h_csv.addWidget(self.lbl_csv)
        h_csv.addStretch()
        l_ncbi.addLayout(h_csv)

        self.ncbi_cbs = {
            "-b": QCheckBox("Download GenBank (-b)"), 
            "-a": QCheckBox("Annotate via PROKKA (-a)"),
            "-g": QCheckBox("Download FASTA (-g)"), 
            "-m": QCheckBox("Download Metadata (-m)"),
            "-s": QCheckBox("Locus_Tag matches strain (-s)")
        }

        for cb in self.ncbi_cbs.values(): 
            l_ncbi.addWidget(cb)
            
        layout.addWidget(self.gb_ncbi)

        self.gb_out = QGroupBox("Outputs and Plotting")
        l_out = QVBoxLayout(self.gb_out)
        self.rb_pdf = QRadioButton("Graphs in PDF"); self.rb_pdf.setChecked(True)
        self.rb_png = QRadioButton("Graphs in PNG")
        self.cb_save = QCheckBox("Save found genes (.faa) (-save-genes)")
        self.cb_keep = QCheckBox("Keep temporary files (-keep)")
        
        # Every output of the core is written to its working directory
        h_out = QHBoxLayout()
        self.lbl_outdir = QLabel("Output folder:")
        self.le_outdir = QLineEdit(self.output_dir)
        self.le_outdir.editingFinished.connect(lambda: setattr(self, "output_dir", self.le_outdir.text().strip()))
        self.btn_outdir = QPushButton("Choose...")
        self.btn_outdir.clicked.connect(self.select_output_dir)
        h_out.addWidget(self.lbl_outdir)
        h_out.addWidget(self.le_outdir)
        h_out.addWidget(self.btn_outdir)
        l_out.addLayout(h_out)

        for w in [self.rb_pdf, self.rb_png, self.cb_save, self.cb_keep]:
            l_out.addWidget(w)

        layout.addWidget(self.gb_out)

        self.gb_extra = QGroupBox("Consolidated Outputs & Logging")
        l_extra = QVBoxLayout(self.gb_extra)
        self.cb_overview = QCheckBox("Overview report"); self.cb_overview.setChecked(True)
        self.cb_comparative = QCheckBox("Resistance x virulence comparison"); self.cb_comparative.setChecked(True)
        self.cb_sqlite = QCheckBox("SQLite export"); self.cb_sqlite.setChecked(True)
        self.cb_logfile = QCheckBox("Save detailed log file"); self.cb_logfile.setChecked(True)
        self.cb_verbose = QCheckBox("Verbose log")
        self.cb_insecure = QCheckBox("Disable TLS verification")
        self.cb_insecure.setToolTip("NOT recommended. Only for networks with a broken certificate store: downloads are no longer authenticated.")
        self.cb_insecure.setStyleSheet("color: #ff5555;")
        for w in [self.cb_overview, self.cb_comparative, self.cb_sqlite, self.cb_logfile, self.cb_verbose, self.cb_insecure]:
            l_extra.addWidget(w)
        layout.addWidget(self.gb_extra)
        layout.addStretch()
        # This page grew with the new options: keep it usable on small screens
        self.le_outdir.setMinimumWidth(120)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; } QScrollArea > QWidget > QWidget { background: transparent; }")
        scroll.setWidget(page)
        self.stacked_widget.addWidget(scroll)

    def build_page_terminal(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        
        h_btn = QHBoxLayout()
        self.btn_clear_term = QPushButton(" Clear Terminal")
        self.btn_clear_term.clicked.connect(lambda: self.terminal.clear())
        self.btn_export_log = QPushButton(" Export Log as .TXT")
        self.btn_export_log.clicked.connect(self.export_log)
        
        h_btn.addStretch()
        h_btn.addWidget(self.btn_clear_term)
        h_btn.addWidget(self.btn_export_log)
        layout.addLayout(h_btn)

        self.terminal = QTextEdit()
        self.terminal.setReadOnly(True)
        self.terminal.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        layout.addWidget(self.terminal)
        self.stacked_widget.addWidget(page)

    def build_page_results(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        
        h_btn = QHBoxLayout()
        self.btn_load_res = QPushButton(" Open CSV Result")
        self.btn_load_res.clicked.connect(self.prompt_load_results_csv)
        self.btn_export_pdf = QPushButton(" Export PDF Report")
        self.btn_export_pdf.clicked.connect(self.export_pdf_report)
        self.btn_export_filtered = QPushButton(" Export Filtered CSV")
        self.btn_export_filtered.clicked.connect(self.export_filtered_csv)
        
        h_btn.addWidget(self.btn_load_res)
        h_btn.addWidget(self.btn_export_pdf)
        h_btn.addWidget(self.btn_export_filtered)
        h_btn.addStretch()
        layout.addLayout(h_btn)

        # Tab Widget for Table vs Graph
        self.tabs_res = QTabWidget()

        # TAB 0: Files produced by the last run
        self.tab_outputs = QWidget()
        layout_outputs = QVBoxLayout(self.tab_outputs)
        h_out_btns = QHBoxLayout()
        self.btn_open_folder = QPushButton(" Open Output Folder")
        self.btn_open_folder.clicked.connect(self.open_last_run_folder)
        self.btn_open_overview = QPushButton(" Open Overview Report")
        self.btn_open_overview.clicked.connect(self.open_overview_report)
        h_out_btns.addWidget(self.btn_open_folder)
        h_out_btns.addWidget(self.btn_open_overview)
        h_out_btns.addStretch()
        layout_outputs.addLayout(h_out_btns)
        self.lbl_last_run = QLabel("No run finished in this session yet.")
        self.lbl_last_run.setObjectName("TitleLeftDescription")
        self.lbl_last_run.setWordWrap(True)
        layout_outputs.addWidget(self.lbl_last_run)
        self.list_outputs = QListWidget()
        self.list_outputs.setToolTip("Double-click: CSV opens in the table, PNG/HTML in the viewers, anything else in the system.")
        self.list_outputs.itemDoubleClicked.connect(self.open_output_item)
        layout_outputs.addWidget(self.list_outputs)
        self.tabs_res.addTab(self.tab_outputs, "Last Run Outputs")

        # TAB 1: CSV Table
        self.tab_table = QWidget()
        layout_table = QVBoxLayout(self.tab_table)
        layout_table.setContentsMargins(0, 0, 0, 0)
        
        # METRICS DASHBOARD
        self.metrics_dash = QFrame()
        self.metrics_dash.setObjectName("MetricBox")
        h_metrics = QHBoxLayout(self.metrics_dash)
        
        self.lbl_m_hits = QLabel("Total Hits: <span id='MetricVal'>0</span>")
        self.lbl_m_id = QLabel("Avg Identity: <span id='MetricVal'>0%</span>")
        self.lbl_m_db = QLabel("Top DB: <span id='MetricVal'>None</span>")
        
        for m in [self.lbl_m_hits, self.lbl_m_id, self.lbl_m_db]:
            m.setAlignment(Qt.AlignmentFlag.AlignCenter)
            h_metrics.addWidget(m)
            
        layout_table.addWidget(self.metrics_dash)
        
        # Search Filter Header
        h_search = QHBoxLayout()
        self.lbl_search_table = QLabel("🔍 Filter Results:")
        self.le_search_table = QLineEdit()
        self.le_search_table.setPlaceholderText("Type a gene name, identity, etc...")
        self.le_search_table.textChanged.connect(self.filter_results_table)
        
        self.lbl_row_count = QLabel("Rows: 0/0")
        self.lbl_row_count.setObjectName("TitleLeftDescription")
        
        h_search.addWidget(self.lbl_search_table)
        h_search.addWidget(self.le_search_table)
        h_search.addWidget(self.lbl_row_count)
        layout_table.addLayout(h_search)
        
        self.res_table = DropTableWidget(self.execute_load_csv)
        self.res_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.res_table.setAlternatingRowColors(True)
        self.res_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.res_table.horizontalHeader().setStretchLastSection(True)
        self.res_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.res_table.customContextMenuRequested.connect(self.show_table_context_menu)
        
        layout_table.addWidget(self.res_table)
        
        # TAB 2: Static Image Viewer (PNG)
        self.tab_graph_png = QWidget()
        layout_graph_png = QVBoxLayout(self.tab_graph_png)
        self.btn_load_graph = QPushButton("🖼 Load PNG Graph")
        self.btn_load_graph.clicked.connect(self.load_graph_png)
        self.lbl_graph_view = QLabel("No graph loaded.")
        self.lbl_graph_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        scroll_graph = QScrollArea()
        scroll_graph.setWidgetResizable(True)
        scroll_graph.setWidget(self.lbl_graph_view)
        layout_graph_png.addWidget(self.btn_load_graph, alignment=Qt.AlignmentFlag.AlignLeft)
        layout_graph_png.addWidget(scroll_graph)
        
        self.tabs_res.addTab(self.tab_table, "CSV Data")
        self.tabs_res.addTab(self.tab_graph_png, "Static Graphs (PNG)")
        
        # TAB 3: Interactive Web Engine (HTML)
        if WEB_ENGINE_AVAILABLE:
            self.tab_graph_html = QWidget()
            layout_graph_html = QVBoxLayout(self.tab_graph_html)
            self.btn_load_html = QPushButton("🌐 Load Interactive HTML Graph")
            self.btn_load_html.clicked.connect(self.load_graph_html)
            self.web_view = QWebEngineView()
            self.web_view.setHtml("<div style='display:flex; justify-content:center; align-items:center; height:100%; color:gray; font-family:sans-serif;'>No interactive HTML graph loaded.</div>")
            layout_graph_html.addWidget(self.btn_load_html, alignment=Qt.AlignmentFlag.AlignLeft)
            layout_graph_html.addWidget(self.web_view)
            self.tabs_res.addTab(self.tab_graph_html, "Interactive Graphs (HTML)")
        
        layout.addWidget(self.tabs_res)
        self.stacked_widget.addWidget(page)

    def build_page_queue_history(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        
        splitter = QSplitter(Qt.Orientation.Vertical)
        
        # Queue Section
        self.gb_queue = QGroupBox("Task Queue")
        l_queue = QVBoxLayout(self.gb_queue)
        
        self.list_queue = QListWidget()
        l_queue.addWidget(self.list_queue)
        
        h_q_btns = QHBoxLayout()
        self.btn_clear_queue = QPushButton("Clear Queue")
        self.btn_clear_queue.clicked.connect(self.clear_queue)
        h_q_btns.addStretch()
        h_q_btns.addWidget(self.btn_clear_queue)
        l_queue.addLayout(h_q_btns)
        
        # History Section
        self.gb_history = QGroupBox("Run History")
        l_history = QVBoxLayout(self.gb_history)
        
        self.table_history = QTableWidget()
        self.table_history.setColumnCount(6)
        self.table_history.setHorizontalHeaderLabels(["ID", "Date", "Files", "Duration", "Status", "Output Folder"])
        self.table_history.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_history.setToolTip("Double-click a run to open its output folder.")
        self.table_history.cellDoubleClicked.connect(self.open_history_folder)
        self.table_history.horizontalHeader().setStretchLastSection(True)
        l_history.addWidget(self.table_history)
        
        h_h_btns = QHBoxLayout()
        self.btn_clear_history = QPushButton("Clear History")
        self.btn_clear_history.clicked.connect(self.clear_history)
        h_h_btns.addStretch()
        h_h_btns.addWidget(self.btn_clear_history)
        l_history.addLayout(h_h_btns)
        
        splitter.addWidget(self.gb_queue)
        splitter.addWidget(self.gb_history)
        layout.addWidget(splitter)
        
        self.stacked_widget.addWidget(page)

    def build_page_help(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(20, 20, 20, 20)
        self.text_browser_help = QTextBrowser()
        self.text_browser_help.setOpenExternalLinks(True)
        layout.addWidget(self.text_browser_help)
        self.stacked_widget.addWidget(page)

    def populate_help_page(self):
        color = self.accent_color
        
        html_pt = f"""
        <h1 style="color: {color};">PanViTa 2 - Documentação</h1>
        <p>O <b>PanViTa</b> é um software avançado de bioinformática desenvolvido para identificação de genes de resistência, fatores de virulência e tolerância a metais pesados a partir de genomas completos ou rascunhos anotados no formato GenBank (.gbk/.gbf/.gbff).</p>
        
        <hr>

        <h2 style="color: {color};"> Atalhos de Teclado (Shortcuts)</h2>
        <ul>
            <li><b>Ctrl + R:</b> Executar / Parar Análise</li>
            <li><b>Ctrl + O:</b> Abrir Arquivos de Entrada</li>
            <li><b>Ctrl + S:</b> Salvar Preset</li>
            <li><b>Ctrl + Q:</b> Fechar o Programa</li>
        </ul>

        <hr>
        
        <h2 style="color: {color};"> Motores de Alinhamento</h2>
        <p>O PanViTa utiliza dois alinhadores consagrados:</p>
        <ul>
            <li><b>BLAST+:</b> O PanViTa usa o <i>makeblastdb</i> para indexar os bancos, o <i>blastp</i> para os bancos de proteína e o <i>tblastn</i> para os bancos de nucleotídeos (MEGARes, ResFinder e Victors Nucl), comparando as proteínas dos genomas com as sequências traduzidas do banco. Mais sensível, porém mais lento.</li>
            <li><b>DIAMOND:</b> Alternativa muito mais rápida ao BLASTP, só para bancos de <b>proteína</b>. Bancos de nucleotídeos exigem o BLAST: com "Apenas DIAMOND" eles são ignorados.</li>
            <li><b>Automático:</b> usa o DIAMOND quando só há bancos de proteína e o BLAST quando algum banco de nucleotídeos foi selecionado.</li>
        </ul>
        
        <hr>

        <h2 style="color: {color};"> Bancos de Dados Suportados</h2>
        <ul>
            <li><b>CARD (Comprehensive Antibiotic Resistance Database):</b> Banco curado da base molecular da resistência antimicrobiana. O PanViTa usa o <i>protein homolog model</i> (genes adquiridos); os modelos de variantes (mutações pontuais) não são avaliados.</li>
            <li><b>BacMet:</b> Especializado em genes de resistência a biocidas antibacterianos e metais pesados. Fundamental para estudos de biorremediação e toxicidade ambiental.</li>
            <li><b>VFDB (Virulence Factor Database):</b> Focado em fatores de virulência patogênicos. Mapeia toxinas, sistemas de secreção, fímbrias e outros mecanismos de ataque/defesa da bactéria.</li>
            <li><b>MEGARes:</b> Banco consolidado de resistência antimicrobiana com hierarquia de classe, mecanismo e grupo, projetado para análises de alto rendimento. Banco de nucleotídeos (requer BLAST).</li>
            <li><b>ResFinder:</b> Genes de resistência antimicrobiana <i>adquiridos</i> (frequentemente associados a plasmídeos e transposons), curados pelo Center for Genomic Epidemiology. Banco de nucleotídeos (requer BLAST).</li>
            <li><b>ARG-ANNOT:</b> (Antibiotic Resistance Gene-ANNOTation) Genes de resistência a antibióticos curados da literatura (versão de proteínas, V6). O PanViTa detecta a presença dos genes; mutações pontuais não são avaliadas.</li>
            <li><b>Victors:</b> Fatores de virulência de patógenos humanos, animais e de plantas. Disponível em proteínas (<i>Victors</i>) e nucleotídeos (<i>Victors Nucl</i>, requer BLAST).</li>
            <li><b>Banco customizado:</b> Qualquer FASTA de proteínas fornecido por você. É relatado separadamente e não entra na comparação resistência x virulência.</li>
        </ul>
        
        <hr>

        <h2 style="color: {color};"> Resultados Gerados</h2>
        <p>Após a conclusão, o software produzirá uma pasta contendo:</p>
        <ol>
            <li><b>Arquivos CSV:</b> Tabelas padronizadas contendo as identificações (ID), o nome do gene mapeado, a % de Identidade e a % de Cobertura do alinhamento.</li>
            <li><b>Gráficos Interativos (HTML) ou Estáticos (PDF/PNG):</b> Representações visuais tipo <i>heatmap</i> ou gráficos de dispersão mostrando o perfil de resistência e virulência das cepas.</li>
            <li><b>Logs e Metadados:</b> Se as opções NCBI foram ativadas, o software fará o download da árvore de metadados das amostras para enriquecer as tabelas.</li>
            <li><b>panvita_overview.html:</b> Painel único que resume a execução, mostra as figuras e leva às pastas <i>Results_*</i>.</li>
            <li><b>Comparação resistência x virulência:</b> Escore por cepa, correlação de Spearman, co-ocorrência e sobreposição entre os dois grupos de bancos.</li>
            <li><b>panvita_results.db:</b> Todos os resultados consolidados em SQLite, prontos para consultas SQL.</li>
        </ol>

        <hr>

        <h2 style="color: {color};"> Associação Genótipo-Fenótipo</h2>
        <p>Em <i>Filtros e Alinhador</i>, selecione uma tabela de fenótipos (uma linha por genoma, uma coluna por fenótipo). Cada gene é testado contra cada fenótipo com o teste exato de Fisher bicaudal, e os p-valores são corrigidos por Benjamini-Hochberg (FDR). Genomas bacterianos são clonais: genes da mesma linhagem tendem a sair associados juntos, então trate o resultado como uma lista de hipóteses.</p>

        <h2 style="color: {color};"> Onde ficam os resultados</h2>
        <p>Tudo é gravado na <b>pasta de saída</b> (página <i>Configurações NCBI → Saídas e Gráficos</i>). Ao final, a aba <i>Saídas da Última Execução</i> lista os arquivos gerados. Na primeira execução, o PanViTa cria as pastas <i>DB</i> e <i>Dependences</i> dentro da pasta de saída e passa a reutilizá-las nas próximas execuções.</p>
        """

        html_en = f"""
        <h1 style="color: {color};">PanViTa 2 - Documentation</h1>
        <p><b>PanViTa</b> is an advanced bioinformatics software designed to identify resistance genes, virulence factors, and heavy metal tolerance from complete or draft genomes annotated in GenBank format (.gbk/.gbf/.gbff).</p>
        
        <hr>

        <h2 style="color: {color};">⌨️ Keyboard Shortcuts</h2>
        <ul>
            <li><b>Ctrl + R:</b> Run / Stop Analysis</li>
            <li><b>Ctrl + O:</b> Open Input Files</li>
            <li><b>Ctrl + S:</b> Save Preset</li>
            <li><b>Ctrl + Q:</b> Quit Software</li>
        </ul>

        <hr>
        
        <h2 style="color: {color};"> Alignment Engines</h2>
        <p>PanViTa uses two established aligners:</p>
        <ul>
            <li><b>BLAST+:</b> PanViTa uses <i>makeblastdb</i> to index the databases, <i>blastp</i> for protein databases and <i>tblastn</i> for nucleotide databases (MEGARes, ResFinder and Victors Nucl), comparing the genome proteins with the translated database sequences. More sensitive, but slower.</li>
            <li><b>DIAMOND:</b> A much faster alternative to BLASTP, for <b>protein</b> databases only. Nucleotide databases require BLAST: with "DIAMOND Only" they are skipped.</li>
            <li><b>Automatic:</b> uses DIAMOND when only protein databases are selected and BLAST when a nucleotide database is selected.</li>
        </ul>
        
        <hr>

        <h2 style="color: {color};"> Supported Databases</h2>
        <ul>
            <li><b>CARD (Comprehensive Antibiotic Resistance Database):</b> Curated database of the molecular basis of antimicrobial resistance. PanViTa uses the <i>protein homolog model</i> (acquired genes); the variant models (point mutations) are not evaluated.</li>
            <li><b>BacMet:</b> Specialized in antibacterial biocide and heavy metal resistance genes. Fundamental for bioremediation and environmental toxicity studies.</li>
            <li><b>VFDB (Virulence Factor Database):</b> Focused on pathogenic virulence factors. Maps toxins, secretion systems, fimbriae, and other bacterial attack/defense mechanisms.</li>
            <li><b>MEGARes:</b> Consolidated antimicrobial resistance database with a class / mechanism / group hierarchy, designed for high-throughput analysis. Nucleotide database (requires BLAST).</li>
            <li><b>ResFinder:</b> <i>Acquired</i> antimicrobial resistance genes (often carried by plasmids and transposons), curated by the Center for Genomic Epidemiology. Nucleotide database (requires BLAST).</li>
            <li><b>ARG-ANNOT:</b> (Antibiotic Resistance Gene-ANNOTation) Antibiotic resistance genes curated from the literature (protein version, V6). PanViTa detects gene presence; point mutations are not evaluated.</li>
            <li><b>Victors:</b> Virulence factors of human, animal and plant pathogens. Available as proteins (<i>Victors</i>) and nucleotides (<i>Victors Nucl</i>, requires BLAST).</li>
            <li><b>Custom database:</b> Any protein FASTA you provide. It is reported separately and is not mixed into the resistance x virulence comparison.</li>
        </ul>
        
        <hr>

        <h2 style="color: {color};"> Generated Results</h2>
        <p>Upon completion, the software will produce a folder containing:</p>
        <ol>
            <li><b>CSV Files:</b> Standardized tables containing the sequence IDs, the mapped gene name, % Identity, and % Coverage of the alignment.</li>
            <li><b>Interactive HTML or Static PDF/PNG Graphs:</b> Visual representations such as heatmaps or scatter plots showing the resistance and virulence profile of the strains.</li>
            <li><b>Logs and Metadata:</b> If NCBI options were activated, the software will download the metadata tree of the samples to enrich the final tables.</li>
            <li><b>panvita_overview.html:</b> A single page that summarises the run, previews the figures and links into the <i>Results_*</i> folders.</li>
            <li><b>Resistance x virulence comparison:</b> Per-strain scores, Spearman correlation, co-occurrence and overlap between both groups of databases.</li>
            <li><b>panvita_results.db:</b> Every result consolidated in SQLite, ready for SQL queries.</li>
        </ol>

        <hr>

        <h2 style="color: {color};"> Genotype-Phenotype Association</h2>
        <p>In <i>Filters &amp; Aligner</i>, select a phenotype table (one row per genome, one column per phenotype). Every gene is tested against every phenotype with a two-sided Fisher exact test and the p-values are corrected with Benjamini-Hochberg (FDR). Bacterial genomes are clonal: genes of the same lineage tend to come out associated together, so read the output as a ranked list of hypotheses.</p>

        <h2 style="color: {color};"> Where the results go</h2>
        <p>Everything is written to the <b>output folder</b> (<i>NCBI Settings → Outputs and Plotting</i>). When a run finishes, the <i>Last Run Outputs</i> tab lists the files it produced. On the first run PanViTa creates the <i>DB</i> and <i>Dependences</i> folders inside the output folder and keeps reusing them afterwards.</p>
        """

        if hasattr(self, 'text_browser_help'):
            self.text_browser_help.setHtml(html_en if self.lang == "EN" else html_pt)

    # DATA HANDLING LOGIC

    def browse_files(self):
        self.btn_db.setChecked(True)
        self.set_page(1, self.btn_db.text())
        files, _ = QFileDialog.getOpenFileNames(self, "Select GenBank Files", self.last_dir, "GenBank Files (*.gbk *.gbf *.gbff);;All (*.*)")
        if files:
            self.last_dir = os.path.dirname(files[0])
            self.add_file_paths(files)

    def add_file_paths(self, files):
        rejected = []
        for f in files:
            if os.path.isdir(f):
                # A dropped folder: take every GenBank file inside it
                self.add_file_paths([os.path.join(f, n) for n in sorted(os.listdir(f))
                                     if n.lower().endswith(GENBANK_EXTENSIONS)])
                continue
            if not self.validate_file(f):
                rejected.append(os.path.basename(f))
                continue
            if f not in self.input_files:
                self.input_files.append(f)
                item = QListWidgetItem(os.path.basename(f))
                item.setData(Qt.ItemDataRole.UserRole, f)
                item.setToolTip(f)
                self.list_files.addItem(item)
        if rejected:
            QMessageBox.warning(
                self, self.msg("invalid_file_t"),
                self.msg("invalid_file", files="\n".join(rejected[:20]) + ("\n..." if len(rejected) > 20 else "")))

    def remove_selected_file(self, item):
        f_path = item.data(Qt.ItemDataRole.UserRole)
        if f_path in self.input_files: self.input_files.remove(f_path)
        self.list_files.takeItem(self.list_files.row(item))

    def clear_files(self):
        self.input_files.clear()
        self.list_files.clear()

    def select_custom_db(self):
        f, _ = QFileDialog.getOpenFileName(self, "Select Custom DB", self.last_dir, "FASTA (*.fasta *.fas *.fna *.faa)")
        if f:
            self.last_dir = os.path.dirname(f)
            self._apply_custom_db(f)

    def _apply_custom_db(self, f):
        self.custom_db_path = f
        self.cb_custom.setChecked(True)
        self.lbl_custom.setText(os.path.basename(f))
        self.lbl_custom.setToolTip(f)

    def select_csv(self):
        f, _ = QFileDialog.getOpenFileName(self, "NCBI Table Import", self.last_dir, "Tables (*.csv *.tsv *.txt)")
        if f:
            self.last_dir = os.path.dirname(f)
            self._apply_ncbi_table(f)

    def _apply_ncbi_table(self, f):
        self.csv_file = f
        self.lbl_csv.setText(os.path.basename(f))
        self.lbl_csv.setToolTip(f)

    def select_metadata_table(self):
        f, _ = QFileDialog.getOpenFileName(self, "Phenotype Table", self.last_dir, "Tables (*.csv *.tsv *.txt)")
        if f:
            self.last_dir = os.path.dirname(f)
            self._apply_metadata_table(f)

    def _apply_metadata_table(self, f):
        self.metadata_table_path = f
        self.lbl_meta.setText(os.path.basename(f))
        self.lbl_meta.setToolTip(f)

    def clear_metadata_table(self):
        self.metadata_table_path = ""
        self.lbl_meta.setText(LANGUAGES[self.lang]["lbl_meta_none"])
        self.lbl_meta.setToolTip("")

    def select_output_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Output Folder", self.output_dir or self.last_dir)
        if d:
            self.output_dir = d
            self.le_outdir.setText(d)
            self.settings.setValue("output_dir", d)

    # QUEUE AND HISTORY MANAGEMENT

    def prepare_task(self):
        """Build and validate one run. Returns the task dict or None (after warning the user)."""
        self.output_dir = self.le_outdir.text().strip() or DEFAULT_OUTPUT_DIR
        self.le_outdir.setText(self.output_dir)

        if not self.core_cli:
            QMessageBox.critical(self, self.msg("core_missing_t"), self.msg("core_missing", path=self.package_dir()))
            return None

        if self.cb_custom.isChecked() and not self.custom_db_path:
            QMessageBox.warning(self, self.msg("warning_t"), self.msg("custom_missing"))
            return None

        has_db = any(cb.isChecked() for cb in self.db_checkboxes.values()) or (self.cb_custom.isChecked() and self.custom_db_path)
        brings_genomes = self.ncbi_cbs["-a"].isChecked() or self.ncbi_cbs["-b"].isChecked()
        if has_db and not self.input_files and not (brings_genomes and self.csv_file):
            QMessageBox.warning(self, self.msg("warning_t"), self.msg("need_genomes"))
            return None
        if self.ncbi_cbs["-s"].isChecked() and not self.ncbi_cbs["-b"].isChecked():
            QMessageBox.warning(self, self.msg("warning_t"), self.msg("s_requires_b"))
            return None

        try:
            os.makedirs(self.output_dir, exist_ok=True)
        except OSError as e:
            QMessageBox.critical(self, self.msg("outdir_t"), self.msg("outdir_fail", err=e))
            return None

        flags = self.build_args()
        # The core validates its own arguments: same rules as the command line
        error = validate_core_args(self.core_cli, flags, self.lang)
        if error:
            QMessageBox.warning(self, self.msg("invalid_opts_t"), error)
            return None

        return {
            "args": flags,
            "workdir": self.output_dir,
            "files": [os.path.basename(f) for f in self.input_files],
            "dbs": [flag for flag, cb in self.db_checkboxes.items() if cb.isChecked()]
                   + (["-custom"] if self.cb_custom.isChecked() and self.custom_db_path else []),
        }

    def add_to_queue(self):
        task_info = self.prepare_task()
        if task_info is None:
            return
        self.task_queue.append(task_info)

        dbs = ', '.join(task_info['dbs']) or self.msg("ncbi_download")
        display_text = self.msg("queue_item", n=len(self.task_queue), files=len(task_info['files']),
                                dbs=dbs, dir=task_info['workdir'])
        self.list_queue.addItem(display_text)
        QMessageBox.information(self, self.msg("queue_t"), self.msg("queue_added"))

    def clear_queue(self):
        self.task_queue.clear()
        self.list_queue.clear()
        
    def load_history(self):
        self.cursor.execute("SELECT id, date, files, duration, status, outdir FROM history ORDER BY id DESC")
        rows = self.cursor.fetchall()
        self.table_history.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                self.table_history.setItem(r_idx, c_idx, QTableWidgetItem("" if val is None else str(val)))
        self.table_history.resizeColumnsToContents()

    def add_history_entry(self, task_info, duration, status):
        date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        files_str = f"{len(task_info.get('files', []))} files"
        dbs_str = ", ".join(task_info.get('dbs', []))

        self.cursor.execute("INSERT INTO history (date, files, dbs, duration, status, outdir) VALUES (?, ?, ?, ?, ?, ?)",
                            (date_str, files_str, dbs_str, duration, status, task_info.get("workdir", "")))
        self.conn.commit()
        self.load_history()

    def open_history_folder(self, row, _column):
        item = self.table_history.item(row, 5)
        if item and item.text() and os.path.isdir(item.text()):
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.text()))

    def clear_history(self):
        self.cursor.execute("DELETE FROM history")
        self.conn.commit()
        self.load_history()

    # MULTITHREADED CSV LOADER & TABLE LOGIC

    def prompt_load_results_csv(self):
        path, _ = QFileDialog.getOpenFileName(self, "Open PanVita CSV Result", self.last_dir, "CSV Files (*.csv)")
        if path:
            self.last_dir = os.path.dirname(path)
            self.execute_load_csv(path)

    def execute_load_csv(self, path):
        self.lbl_status.setText(self.msg("st_loading_csv"))
        self.res_table.clear()
        self.le_search_table.clear()
        self.current_csv_path = path
        self.tabs_res.setCurrentWidget(self.tab_table)
        self.csv_thread = CSVLoaderThread(path)
        self.csv_thread.finished.connect(self.on_csv_loaded)
        self.csv_thread.error.connect(self.on_csv_error)
        self.csv_thread.start()

    def on_csv_loaded(self, headers, data):
        self.res_table.setSortingEnabled(False)
        self.res_table.setRowCount(len(data))
        self.res_table.setColumnCount(len(headers))
        self.res_table.setHorizontalHeaderLabels(headers)
        
        for row_idx, row in enumerate(data):
            for col_idx, val in enumerate(row):
                self.res_table.setItem(row_idx, col_idx, NumericItem(val))
                
        self.res_table.resizeColumnsToContents()
        self.lbl_status.setText(self.msg("st_csv_loaded"))
        self.current_run_results = (headers, data)
        self.update_row_count()
        self.update_metrics_dash(headers, data)
        self.res_table.setSortingEnabled(True)

    def on_csv_error(self, error):
        self.lbl_status.setText(self.msg("st_idle"))
        text = self.msg("csv_invalid") if error == CSVLoaderThread.EMPTY else error
        QMessageBox.critical(self, self.msg("csv_err_t"), text)

    def update_metrics_dash(self, headers, data):
        t = LANGUAGES[self.lang]
        total_hits = len(data)
        self.lbl_m_hits.setText(f"{t['metrics_hits']}<span id='MetricVal'>{total_hits}</span>")
        
        # Calculate Average Identity
        id_col = None
        for i, h in enumerate(headers):
            if "ident" in h.lower() or "pident" in h.lower():
                id_col = i; break
                
        identities = []
        if id_col is not None:
            for row in data:
                if id_col < len(row):
                    try:
                        identities.append(float(str(row[id_col]).replace(",", ".")))
                    except ValueError:
                        pass
        if identities:
            avg_id = sum(identities) / len(identities)
            self.lbl_m_id.setText(f"{t['metrics_id']}<span id='MetricVal'>{avg_id:.1f}%</span>")
        else:
            self.lbl_m_id.setText(f"{t['metrics_id']}<span id='MetricVal'>N/A</span>")

        # Determine Top Database (exact column names, so "dbxref" does not match)
        db_col = None
        for i, h in enumerate(headers):
            if h.strip().lower() in ("database", "database_name", "database_flag", "db", "banco"):
                db_col = i; break
                
        db_counts = {}
        if db_col is not None:
            for row in data:
                if db_col >= len(row):
                    continue
                db_name = str(row[db_col])
                db_counts[db_name] = db_counts.get(db_name, 0) + 1
        if db_counts:
            top_db = max(db_counts, key=db_counts.get)
            self.lbl_m_db.setText(f"{t['metrics_db']}<span id='MetricVal'>{top_db}</span>")
        else:
            self.lbl_m_db.setText(f"{t['metrics_db']}<span id='MetricVal'>N/A</span>")

    def filter_results_table(self, text):
        text_lower = text.lower()
        for row in range(self.res_table.rowCount()):
            match = False
            for col in range(self.res_table.columnCount()):
                item = self.res_table.item(row, col)
                if item and text_lower in item.text().lower():
                    match = True
                    break
            self.res_table.setRowHidden(row, not match)
        self.update_row_count()

    def update_row_count(self):
        total = self.res_table.rowCount()
        visible = sum(1 for row in range(total) if not self.res_table.isRowHidden(row))
        self.lbl_row_count.setText(self.msg("rows", v=visible, t=total))

    def export_filtered_csv(self):
        if not self.current_run_results: return
        path, _ = QFileDialog.getSaveFileName(self, "Export Filtered CSV", self.last_dir, "CSV Files (*.csv)")
        if not path: return
        self.last_dir = os.path.dirname(path)
        try:
            with open(path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                headers = [self.res_table.horizontalHeaderItem(i).text() for i in range(self.res_table.columnCount())]
                writer.writerow(headers)
                for row in range(self.res_table.rowCount()):
                    if not self.res_table.isRowHidden(row):
                        row_data = [self.res_table.item(row, col).text() for col in range(self.res_table.columnCount())]
                        writer.writerow(row_data)
            QMessageBox.information(self, self.msg("success_t"), self.msg("csv_exported"))
        except Exception as e:
            QMessageBox.critical(self, self.msg("error_t"), self.msg("csv_export_fail", err=str(e)))

    def show_table_context_menu(self, pos):
        item = self.res_table.itemAt(pos)
        if not item: return
        menu = QMenu(self)
        
        view_fasta_action = QAction(self.msg("ctx_fasta"), self)
        copy_action = QAction(self.msg("ctx_copy"), self)
        search_ncbi_action = QAction(self.msg("ctx_ncbi"), self)
        
        view_fasta_action.triggered.connect(lambda: self.view_fasta_sequence(item.text()))
        copy_action.triggered.connect(lambda: QApplication.clipboard().setText(item.text()))
        search_ncbi_action.triggered.connect(lambda: webbrowser.open(
            "https://www.ncbi.nlm.nih.gov/search/all/?term=" + QUrl.toPercentEncoding(item.text()).data().decode()))
        
        menu.addAction(view_fasta_action)
        menu.addSeparator()
        menu.addAction(copy_action)
        menu.addAction(search_ncbi_action)
        menu.exec(self.res_table.mapToGlobal(pos))
        
    def find_fasta_records(self, term, max_records=50):
        """Search the .faa files written by -save-genes (Found_genes_*) for ``term``."""
        roots = []
        for candidate in (self.last_run_dir, os.path.dirname(self.current_csv_path) if self.current_csv_path else "",
                          os.path.dirname(os.path.dirname(self.current_csv_path)) if self.current_csv_path else "",
                          self.output_dir):
            if candidate and os.path.isdir(candidate) and candidate not in roots:
                roots.append(candidate)

        term_lower = term.lower()
        records, seen_files = [], set()
        for root in roots:
            for dirpath, dirnames, filenames in os.walk(root):
                # Do not descend into the reference databases or dependencies
                dirnames[:] = [d for d in dirnames if d not in ("DB", "Dependences")]
                if dirpath[len(root):].count(os.sep) > 2:
                    dirnames[:] = []
                for name in filenames:
                    path = os.path.join(dirpath, name)
                    if not name.lower().endswith((".faa", ".fasta")) or path in seen_files:
                        continue
                    seen_files.add(path)
                    try:
                        with open(path, encoding="utf-8", errors="replace") as handle:
                            header, seq = None, []
                            for line in handle:
                                if line.startswith(">"):
                                    if header and term_lower in header.lower():
                                        records.append((path, header, "".join(seq)))
                                        if len(records) >= max_records:
                                            return records
                                    header, seq = line.strip(), []
                                elif header:
                                    seq.append(line.strip())
                            if header and term_lower in header.lower():
                                records.append((path, header, "".join(seq)))
                    except OSError:
                        continue
                    if len(records) >= max_records:
                        return records
        return records

    def view_fasta_sequence(self, gene_name):
        records = self.find_fasta_records(gene_name.strip()) if gene_name.strip() else []
        if not records:
            QMessageBox.information(self, self.msg("fasta_t"), self.msg("fasta_none", term=gene_name))
            return

        dlg = QDialog(self)
        dlg.setWindowTitle(f"{self.msg('fasta_t')} - {gene_name}")
        dlg.setMinimumSize(700, 450)
        layout = QVBoxLayout(dlg)

        info = QLabel(self.msg("fasta_found", n=len(records), term=html.escape(gene_name)))
        layout.addWidget(info)

        te = QTextEdit()
        te.setReadOnly(True)
        te.setStyleSheet(f"font-family: Consolas, monospace; color: {self.accent_color};")
        blocks = []
        for path, header, seq in records:
            wrapped = "\n".join(seq[i:i + 60] for i in range(0, len(seq), 60))
            blocks.append(f"{header}\n{wrapped}")
        te.setPlainText("\n".join(blocks))
        te.setToolTip("\n".join(sorted({p for p, _, _ in records})))

        layout.addWidget(te)
        dlg.exec()

    # GRAPH VIEWERS

    def load_graph_png(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Open Graph Image", self.last_dir, "Images (*.png *.jpg *.jpeg)")
        if path:
            self.last_dir = os.path.dirname(path)
            pixmap = QPixmap(path)
            if not pixmap.isNull():
                self.lbl_graph_view.setPixmap(pixmap)
                self.lbl_graph_view.setScaledContents(True)
                self.lbl_graph_view.setMaximumSize(pixmap.size())
                self.tabs_res.setCurrentWidget(self.tab_graph_png)
            else:
                QMessageBox.warning(self, self.msg("error_t"), self.msg("img_fail"))

    def load_graph_html(self, path=None):
        if not path:
            if not WEB_ENGINE_AVAILABLE: return
            path, _ = QFileDialog.getOpenFileName(self, "Open Interactive Graph", self.last_dir, "HTML Files (*.html *.htm)")
        if path:
            self.last_dir = os.path.dirname(path)
            local_url = QUrl.fromLocalFile(os.path.abspath(path))
            if WEB_ENGINE_AVAILABLE:
                self.web_view.load(local_url)
                self.tabs_res.setCurrentWidget(self.tab_graph_html)
            else:
                # Without PyQt6-WebEngine the system browser shows the graph
                QDesktopServices.openUrl(local_url)

    # LAST RUN OUTPUTS

    def collect_run_outputs(self, workdir, started_at):
        """Files and folders created in ``workdir`` by the run that started at ``started_at``."""
        produced = []
        threshold = started_at.timestamp() - 2 if started_at else 0
        ignored = {"DB", "Dependences", "faa", "Positions_1"}
        try:
            entries = sorted(os.scandir(workdir), key=lambda e: e.name.lower())
        except OSError:
            return produced
        for entry in entries:
            if entry.name in ignored or entry.name.startswith("."):
                continue
            try:
                if entry.stat().st_mtime < threshold:
                    continue
            except OSError:
                continue
            if entry.is_dir():
                for dirpath, _dirs, files in os.walk(entry.path):
                    for name in sorted(files):
                        produced.append(os.path.join(dirpath, name))
            else:
                produced.append(entry.path)
        return produced

    def show_run_outputs(self, workdir, outputs):
        t = LANGUAGES[self.lang]
        self.last_run_dir = workdir
        self.last_run_outputs = outputs
        self.list_outputs.clear()

        overview = os.path.join(workdir, "panvita_overview.html")
        self.btn_open_overview.setEnabled(os.path.isfile(overview))

        icons = {".csv": "📄", ".tsv": "📄", ".xlsx": "📊", ".png": "🖼", ".pdf": "📕",
                 ".html": "🌐", ".db": "🗃", ".err": "⚠️", ".log": "📝", ".faa": "🧬"}
        # Most useful first: overview, errors, consolidated, then everything else
        priority = {"panvita_overview.html": 0, "panvita_results.db": 2}

        def sort_key(path):
            name = os.path.basename(path)
            if name.endswith(".err"):
                return (1, path.lower())
            return (priority.get(name, 3), path.lower())

        for path in sorted(outputs, key=sort_key):
            rel = os.path.relpath(path, workdir)
            ext = os.path.splitext(path)[1].lower()
            item = QListWidgetItem(f"{icons.get(ext, '•')}  {rel}")
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.list_outputs.addItem(item)

        if outputs:
            self.lbl_last_run.setText(self.msg("out_files", n=len(outputs), dir=html.escape(workdir)))
        elif workdir:
            self.lbl_last_run.setText(self.msg("out_none", dir=html.escape(workdir)))
        else:
            self.lbl_last_run.setText(t["lbl_no_run"])

    def open_output_item(self, item):
        path = item.data(Qt.ItemDataRole.UserRole)
        if not path or not os.path.exists(path):
            return
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            self.execute_load_csv(path)
        elif ext in (".png", ".jpg", ".jpeg"):
            self.load_graph_png(path)
        elif ext in (".html", ".htm"):
            self.load_graph_html(path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_last_run_folder(self):
        folder = self.last_run_dir or self.output_dir
        if folder and os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def open_overview_report(self):
        overview = os.path.join(self.last_run_dir or self.output_dir, "panvita_overview.html")
        if os.path.isfile(overview):
            # The report embeds its own CSS/JS and links into Results_*: the system browser handles it best
            QDesktopServices.openUrl(QUrl.fromLocalFile(overview))
        else:
            QMessageBox.information(self, "Overview", self.msg("overview_missing"))

    # REPORTS EXPORT

    def export_log(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save Log", self.last_dir, "Text Files (*.txt)")
        if path:
            self.last_dir = os.path.dirname(path)
            try:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(self.terminal.toPlainText())
                QMessageBox.information(self, self.msg("success_t"), self.msg("log_exported"))
            except Exception as e:
                QMessageBox.critical(self, self.msg("error_t"), self.msg("log_fail", err=str(e)))

    def export_pdf_report(self):
        """PDF built from the run's panvita_results.db (falls back to the loaded CSV)."""
        db_path = self.find_results_db()
        if not db_path and not self.current_run_results:
            QMessageBox.warning(self, self.msg("report_t"), self.msg("report_none"))
            return

        default_name = os.path.join(self.last_run_dir or self.last_dir or "", "panvita_report.pdf")
        path, _ = QFileDialog.getSaveFileName(self, self.msg("report_t"), default_name, "PDF Files (*.pdf)")
        if not path: return
        self.last_dir = os.path.dirname(path)

        try:
            html_report = self.build_report_html(db_path)
            writer = QPdfWriter(path)
            # PyQt6 has no QPdfWriter.PageSize enum (that was Qt5)
            writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
            writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
            writer.setResolution(300)
            writer.setTitle(self.msg("r_title"))
            writer.setCreator("PanViTa")

            document = QTextDocument()
            document.setDefaultFont(QFont("Arial", 9))
            document.setHtml(html_report)
            document.print(writer)
            QMessageBox.information(self, self.msg("success_t"), self.msg("report_ok", path=path))
        except Exception as e:
            QMessageBox.critical(self, self.msg("error_t"), self.msg("report_fail", err=str(e)))

    def find_results_db(self):
        """panvita_results.db of the loaded CSV's run, of the last run, or of the output folder."""
        candidates = []
        if self.current_csv_path:
            folder = os.path.dirname(os.path.abspath(self.current_csv_path))
            for _ in range(3):
                candidates.append(folder)
                folder = os.path.dirname(folder)
        candidates += [self.last_run_dir, self.output_dir]
        for folder in candidates:
            if folder:
                db_path = os.path.join(folder, "panvita_results.db")
                if os.path.isfile(db_path):
                    return db_path
        return None

    def _report_run_id(self, connection):
        """The run that produced the loaded CSV when it can be told, else the latest run."""
        if self.current_csv_path:
            folder = os.path.dirname(os.path.abspath(self.current_csv_path))
            for _ in range(3):
                name = os.path.basename(folder)
                row = connection.execute(
                    "SELECT run_id FROM databases WHERE results_dir = ? OR results_dir LIKE ? "
                    "ORDER BY run_id DESC LIMIT 1", (name, "%" + name)).fetchone()
                if row:
                    return row[0]
                folder = os.path.dirname(folder)
        row = connection.execute("SELECT MAX(id) FROM run").fetchone()
        return row[0] if row else None

    def build_report_html(self, db_path):
        esc = html.escape
        accent = "#6c4ab6"
        css = (f"<style>h1{{color:{accent};font-size:18pt;}} h2{{color:{accent};font-size:12pt;margin-top:14px;}}"
               "table{border-collapse:collapse;} th{background:#e9e4f5;text-align:left;} "
               "td,th{padding:3px 6px;border:1px solid #bbbbbb;} .note{color:#555555;font-size:8pt;}</style>")

        def table(headers, rows):
            out = ["<table width='100%' cellspacing='0'><tr>"]
            out += [f"<th>{esc(str(h))}</th>" for h in headers]
            out.append("</tr>")
            for row in rows:
                out.append("<tr>" + "".join(f"<td>{esc('' if v is None else str(v))}</td>" for v in row) + "</tr>")
            out.append("</table>")
            return "".join(out)

        def kv(rows):
            return ("<table cellspacing='0'>" + "".join(
                f"<tr><th>{esc(str(k))}</th><td>{esc('' if v is None else str(v))}</td></tr>" for k, v in rows)
                + "</table>")

        def fmt(value, digits=1):
            return "" if value is None else f"{value:.{digits}f}"

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        parts = [css, f"<h1>{esc(self.msg('r_title'))}</h1>"]

        if not db_path:
            headers, data = self.current_run_results
            parts.append(f"<p class='note'>{self.msg('r_generated', date=now, src=esc(self.current_csv_path))}</p>")
            parts.append(f"<h2>{esc(self.msg('r_csv_section'))}</h2>")
            parts.append(kv([
                (self.msg("r_file"), self.current_csv_path),
                (self.msg("r_rows"), len(data)),
                (self.msg("r_cols"), len(headers)),
            ]))
            # Same summary as the metrics dashboard
            for label in (self.lbl_m_id, self.lbl_m_db):
                parts.append(f"<p>{label.text()}</p>")
            parts.append(f"<p class='note'>{esc(self.msg('r_csv_note'))}</p>")
            parts.append(f"<p class='note'>{esc(self.msg('r_cite'))}</p>")
            return "".join(parts)

        connection = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        try:
            run_id = self._report_run_id(connection)
            run = connection.execute(
                "SELECT panvita_version, started_at, finished_at, genomes, databases, aligners, "
                "identity, coverage, evalue, threads, errors FROM run WHERE id = ?", (run_id,)).fetchone()
            if run is None:
                raise RuntimeError(self.msg("report_none"))
            parts.append(f"<p class='note'>{self.msg('r_generated', date=now, src=esc(db_path))}</p>")

            parts.append(f"<h2>{esc(self.msg('r_run'))}</h2>")
            parts.append(kv([
                (self.msg("r_version"), run[0]),
                (self.msg("r_started"), run[1]),
                (self.msg("r_finished"), run[2]),
                (self.msg("r_genomes"), run[3]),
                (self.msg("r_databases"), run[4]),
                (self.msg("r_aligners"), run[5]),
                (self.msg("r_thresholds"), f"{fmt(run[6])}% / {fmt(run[7])}% / {run[8]:g}" if run[8] is not None else ""),
                (self.msg("r_threads"), run[9]),
                (self.msg("r_errors"), run[10]),
            ]))

            db_rows = connection.execute(
                """
                SELECT d.name, d.category, COALESCE(d.aligner, ''),
                       (SELECT COUNT(*) FROM genes g WHERE g.database_id = d.id AND g.strains_present > 0),
                       (SELECT COUNT(*) FROM presence p WHERE p.database_id = d.id),
                       (SELECT AVG(p.identity) FROM presence p WHERE p.database_id = d.id)
                FROM databases d WHERE d.run_id = ? ORDER BY d.category, d.name, d.aligner
                """, (run_id,)).fetchall()
            parts.append(f"<h2>{esc(self.msg('r_db_section'))}</h2>")
            parts.append(table(
                [self.msg("r_db"), self.msg("r_category"), self.msg("r_aligner"), self.msg("r_genes"),
                 self.msg("r_hits"), self.msg("r_mean_id")],
                [(n, c, a, g, h, f"{fmt(i)}%" if i is not None else "") for n, c, a, g, h, i in db_rows]))

            # Distinct gene NAMES per category, the same counting rule as comparative.py
            strain_rows = connection.execute(
                """
                SELECT strain,
                       COUNT(DISTINCT CASE WHEN category = 'resistance' THEN gene END),
                       COUNT(DISTINCT CASE WHEN category = 'virulence' THEN gene END),
                       COUNT(DISTINCT gene)
                FROM presence_long WHERE run_id = ?
                GROUP BY strain ORDER BY 4 DESC, strain
                """, (run_id,)).fetchall()
            limit = 40
            parts.append(f"<h2>{esc(self.msg('r_strain_section'))}</h2>")
            parts.append(table([self.msg("r_strain"), self.msg("r_res"), self.msg("r_vir"), self.msg("r_total")],
                               strain_rows[:limit]))
            if len(strain_rows) > limit:
                parts.append(f"<p class='note'>{esc(self.msg('r_showing', n=limit, t=len(strain_rows)))}</p>")

            genomes = run[3] or 0
            gene_rows = connection.execute(
                """
                SELECT gene, database_name, MAX(pan_class), COUNT(DISTINCT strain), AVG(identity)
                FROM presence_long WHERE run_id = ?
                GROUP BY gene, database_name ORDER BY 4 DESC, gene LIMIT 25
                """, (run_id,)).fetchall()
            parts.append(f"<h2>{esc(self.msg('r_gene_section'))}</h2>")
            parts.append(table(
                [self.msg("r_gene"), self.msg("r_db"), self.msg("r_pan"), self.msg("r_present"), self.msg("r_mean_id")],
                [(g, d, p, f"{n} ({100.0 * n / genomes:.0f}%)" if genomes else n, f"{fmt(i)}%" if i is not None else "")
                 for g, d, p, n, i in gene_rows]))

            tested = connection.execute("SELECT COUNT(*) FROM associations WHERE run_id = ?", (run_id,)).fetchone()[0]
            if tested:
                assoc_rows = connection.execute(
                    """
                    SELECT phenotype, grp, gene, database_name, odds_ratio, q_value
                    FROM associations WHERE run_id = ? AND significant = 1
                    ORDER BY q_value, p_value LIMIT 25
                    """, (run_id,)).fetchall()
                parts.append(f"<h2>{esc(self.msg('r_assoc_section'))}</h2>")
                if assoc_rows:
                    parts.append(table(
                        [self.msg("r_pheno"), self.msg("r_group"), self.msg("r_gene"), self.msg("r_db"),
                         self.msg("r_or"), self.msg("r_q")],
                        [(ph, gr, ge, db, "inf" if o is not None and o == float("inf") else fmt(o, 2),
                          f"{q:.2e}" if q is not None else "") for ph, gr, ge, db, o, q in assoc_rows]))
                else:
                    parts.append(f"<p>{esc(self.msg('r_assoc_none'))}</p>")
                parts.append(f"<p class='note'>{esc(self.msg('r_assoc_note'))}</p>")
        finally:
            connection.close()

        parts.append(f"<p class='note'>{esc(self.msg('r_cite'))}</p>")
        return "".join(parts)

    # EXECUTION LOGIC (CORE RUN AS "python -m <package>", QUEUE SUPPORT)

    def log(self, text, is_error=False):
        """Append to the terminal. Colours follow the core's log prefixes."""
        self.terminal.moveCursor(QTextCursor.MoveOperation.End)
        color = QColor(self.central_widget.palette().text().color())
        stripped = text.lstrip()
        lower_text = stripped.lower()
        # logger.py prefixes WARNING/ERROR/CRITICAL records; plain lines are INFO.
        # Matching on prefixes avoids painting "No error reported!" red.
        if is_error or stripped.startswith(("ERROR:", "CRITICAL:", "Traceback")) or "aborted" in lower_text:
            color = QColor("#ff5555")
        elif stripped.startswith("WARNING:"):
            color = QColor("#f1fa8c")
        elif stripped.startswith("DEBUG:"):
            color = QColor("#8a95aa")
        elif (lower_text.startswith(("no error reported", "that's all, folks", "overview report ready"))
              or " ready: " in lower_text or "complete." in lower_text):
            color = QColor("#50fa7b")

        self.terminal.setTextColor(color)
        self.terminal.insertPlainText(text)
        self.terminal.moveCursor(QTextCursor.MoveOperation.End)

    def build_args(self):
        """Command line flags for the core (without the interpreter / -m)."""
        args = ["-t", str(self.spn_threads.value())]

        # PROKKA path (only used by -a)
        prokka_dir = self.settings.value("dir_prokka", "", type=str)
        if prokka_dir and os.path.isdir(prokka_dir):
            args.extend(["--prokka", os.path.join(prokka_dir, "prokka")])

        for flag, cb in self.db_checkboxes.items():
            if cb.isChecked(): args.append(flag)
        if self.cb_custom.isChecked() and self.custom_db_path: args.extend(["-custom", self.custom_db_path])

        if self.rb_diamond.isChecked(): args.append("-diamond")
        elif self.rb_blast.isChecked(): args.append("-blast")
        elif self.rb_both.isChecked(): args.append("-both")
        if self.cb_force_d.isChecked(): args.append("-d")

        args.extend(["-i", str(self.spn_i.value())])
        args.extend(["-c", str(self.spn_c.value())])

        for flag, cb in self.ncbi_cbs.items():
            if cb.isChecked(): args.append(flag)
        if self.csv_file: args.append(self.csv_file)

        if self.rb_png.isChecked(): args.append("-png")
        if self.cb_save.isChecked(): args.append("-save-genes")
        if self.cb_keep.isChecked(): args.append("-keep")

        # Genotype-phenotype association
        if self.metadata_table_path:
            args.extend(["-metadata", self.metadata_table_path, "-fdr", f"{self.spn_fdr.value():g}"])

        # Consolidated outputs are on by default in the core
        if not self.cb_overview.isChecked(): args.append("-no-overview")
        if not self.cb_comparative.isChecked(): args.append("-no-comparative")
        if not self.cb_sqlite.isChecked(): args.append("-no-sqlite")

        if self.cb_verbose.isChecked(): args.append("-verbose")
        if self.cb_insecure.isChecked(): args.append("--insecure-ssl")
        if self.cb_logfile.isChecked():
            log_name = "panvita_" + datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + ".log"
            args.extend(["-log-file", os.path.join(self.output_dir or DEFAULT_OUTPUT_DIR, log_name)])

        args.extend(self.input_files)
        return args

    def is_running(self):
        return bool(self.process) and self.process.state() != QProcess.ProcessState.NotRunning

    def run_update(self):
        if self.is_running():
            QMessageBox.information(self, self.msg("busy_t"), self.msg("busy"))
            return
        if not self.core_cli:
            QMessageBox.critical(self, self.msg("core_missing_t"), self.msg("core_missing", path=self.package_dir()))
            return
        self.output_dir = self.le_outdir.text().strip() or DEFAULT_OUTPUT_DIR
        try:
            os.makedirs(self.output_dir, exist_ok=True)
        except OSError as e:
            QMessageBox.critical(self, self.msg("outdir_t"), self.msg("outdir_fail", err=e))
            return
        # Downloads/checks DIAMOND, BLAST+ and every reference database
        flags = ["-update"]
        if self.cb_insecure.isChecked(): flags.append("--insecure-ssl")
        self.current_task_info = {"files": [], "dbs": ["-update"], "workdir": self.output_dir}
        self.btn_term.setChecked(True)
        self.set_page(4, self.btn_term.text())
        self.current_task_start_time = datetime.now()
        self.execute_script(flags, self.output_dir)

    def toggle_run_state(self):
        if self.is_running():
            self.stop_process()
        else:
            if self.task_queue:
                self.is_processing_queue = True
                self.process_next_in_queue()
            else:
                task = self.prepare_task()
                if task is not None:
                    self.start_analysis(task)

    def process_next_in_queue(self):
        if not self.task_queue:
            self.is_processing_queue = False
            self.lbl_status.setText(self.msg("st_queue_done"))
            self.tray_icon.showMessage(self.msg("tray_queue_t"), self.msg("tray_queue"), QSystemTrayIcon.MessageIcon.Information, 5000)
            return

        task = self.task_queue.pop(0)
        self.list_queue.takeItem(0)
        self.start_analysis(task)

    def start_analysis(self, task):
        self.current_task_info = task
        self.btn_term.setChecked(True)
        self.set_page(4, self.btn_term.text())
        self.lbl_status.setText(self.msg("st_starting"))
        self.progress_bar.setValue(0)
        self.current_task_start_time = datetime.now()

        # Progress model: one step per (database x aligner) for the alignments
        # and one more for its analysis, plus setup and the final reports.
        args = task["args"]
        n_dbs = max(1, len(task.get("dbs", [])))
        n_aligners = 2 if "-both" in args else 1
        self._progress = {"steps": 2 * n_dbs * n_aligners, "done": 0}
        self.execute_script(args, task["workdir"])

    def execute_script(self, flags, workdir):
        package_dir = self.package_dir()
        package_name = os.path.basename(os.path.normpath(package_dir))
        python = self.python_executable()

        self.terminal.clear()
        self._stdout_buffer = ""
        self._stop_requested = False
        self._tree_to_kill = []
        self.current_workdir = workdir
        shown = " ".join(f'"{a}"' if " " in a else a for a in flags)
        self.log(f"$ cd \"{workdir}\"\n$ {os.path.basename(python)} -m {package_name} {shown}\n{'='*70}\n\n")

        t = LANGUAGES[self.lang]
        self.btn_run_master.setText(t["btn_stop"])
        self.btn_run_master.setStyleSheet("background-color: #ff5555; color: #ffffff;")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(2)

        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.handle_stdout)
        self.process.readyReadStandardError.connect(self.handle_stderr)
        self.process.finished.connect(self.process_finished)
        self.process.errorOccurred.connect(self.handle_process_error)
        # Every output of the core (Results_*, panvita_overview.html, ...) goes to its working directory
        self.process.setWorkingDirectory(workdir)

        env = QProcessEnvironment.systemEnvironment()
        separator = os.pathsep
        path_list = []
        for p in ["dir_blast", "dir_diamond", "dir_prokka"]:
            val = self.settings.value(p, "", type=str)
            if val and os.path.isdir(val): path_list.append(val)
        if path_list:
            env.insert("PATH", separator.join(path_list) + separator + env.value("PATH"))

        # "python -m <package>" needs the package's parent folder on the import path
        parent = os.path.dirname(os.path.normpath(package_dir))
        existing = env.value("PYTHONPATH")
        env.insert("PYTHONPATH", parent + (separator + existing if existing else ""))
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUNBUFFERED", "1")  # live log lines
        env.insert("MPLBACKEND", "Agg")      # figures are files, never windows
        self.process.setProcessEnvironment(env)

        self.process.start(python, ["-m", package_name] + list(flags))
        # Closing stdin makes any interactive prompt of the core (e.g. the aligner
        # choice when both DIAMOND and BLAST exist) take its default immediately
        # instead of hanging forever.
        self.process.closeWriteChannel()

    def handle_process_error(self, error):
        if error == QProcess.ProcessError.FailedToStart:
            self.log(f"\nERROR: could not start the Python interpreter:\n{self.python_executable()}\n"
                     "Check 'Configure Paths'.\n", is_error=True)
            self.lbl_status.setText(self.msg("st_failed_start"))
            self.reset_run_button()
            self.progress_bar.setValue(0)
            if hasattr(self, "current_task_info"):
                self.add_history_entry(self.current_task_info, "0m 0s", "Failed to start")
            self.is_processing_queue = False

    def reset_run_button(self):
        t = LANGUAGES[self.lang]
        self.btn_run_master.setText(t["btn_run"])
        self.btn_run_master.setStyleSheet("")
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)

    # STOP / CANCEL

    def stop_process(self):
        self.log(f"\n{'='*70}\n[!] STOP REQUESTED: ABORTING THE RUN...\n{'='*70}\n", is_error=True)
        self.is_processing_queue = False  # Stop queue sequence
        self._stop_requested = True
        self.lbl_status.setText(self.msg("st_stopping"))
        self.kill_process_tree(force=False)
        QTimer.singleShot(3000, self.force_kill_process)

    def kill_process_tree(self, force=False):
        """Stop the core AND the tools it launched (DIAMOND, BLAST, worker processes)."""
        if not self.process:
            return
        pid = int(self.process.processId() or 0)
        if PSUTIL_AVAILABLE and pid:
            try:
                parent = psutil.Process(pid)
                self._tree_to_kill = parent.children(recursive=True) + [parent]
            except psutil.Error:
                self._tree_to_kill = []
            for proc in self._tree_to_kill:
                try:
                    proc.kill() if force else proc.terminate()
                except psutil.Error:
                    pass
        elif os.name == "nt" and pid:
            # /T takes the children too; console programs ignore QProcess.terminate()
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        else:
            self.process.kill() if force else self.process.terminate()

    def force_kill_process(self):
        # Only act when something is still alive: the normal path is process_finished()
        if PSUTIL_AVAILABLE:
            for proc in self._tree_to_kill:
                try:
                    if proc.is_running():
                        proc.kill()
                except psutil.Error:
                    pass
        if self.is_running():
            self.process.kill()
            self.log("\n[!] PROCESS FORCEFULLY KILLED.\n", is_error=True)

    # OUTPUT PARSING

    def handle_stdout(self):
        data = self.process.readAllStandardOutput()
        self._stdout_buffer += bytes(data).decode("utf8", errors="replace").replace("\r\n", "\n")
        # Only complete lines are processed; a partial line waits for its end
        *lines, self._stdout_buffer = self._stdout_buffer.split("\n")
        for line in lines:
            self.log(line + "\n")
            self.update_progress_from_line(line)

    def update_progress_from_line(self, line):
        low = line.strip().lower()
        if not low:
            return
        prog = self._progress
        steps = max(1, prog["steps"])

        def span(lo, hi, fraction):
            value = int(lo + (hi - lo) * min(1.0, max(0.0, fraction)))
            if value > self.progress_bar.value():
                self.progress_bar.setValue(value)

        # Messages written by the current core (panvita.py, bank.py, ...)
        if low.startswith("checking your databases") or low.startswith("downloading"):
            self.lbl_status.setText(self.msg("st_checking"))
            span(3, 10, 1)
        elif low.startswith("extracting cds positions"):
            self.lbl_status.setText(self.msg("st_reading"))
            span(10, 15, 1)
        elif low.startswith("extracting protein sequences"):
            span(15, 18, 1)
        elif low.startswith("starting parallel"):
            # "Starting PARALLEL DIAMOND alignments for CARD..."
            words = line.strip().rstrip(".").split()
            what = f"{words[-1]} ({words[2]})" if len(words) >= 6 else line.strip().rstrip(".")
            self.lbl_status.setText(self.msg("st_aligning", what=what))
            span(18, 60, prog["done"] / steps)
        elif low.startswith("(") and ") - " in low:
            # "(i/n) - <strain>" while aligning one database
            try:
                i, n = low[1:low.index(")")].split("/")
                span(18, 60, (prog["done"] + int(i) / max(1, int(n))) / steps)
            except ValueError:
                pass
        elif low.startswith("mining"):
            prog["done"] += 1
            span(18, 60, prog["done"] / steps)
        elif low.startswith("processing analysis for"):
            self.lbl_status.setText(self.msg("st_processing", what=line.strip()[len("processing analysis for "):].rstrip(".")))
            prog["done"] += 1
            span(60, 90, prog["done"] / steps)
        elif low.startswith("grouping the results"):
            span(60, 90, prog["done"] / steps)
        elif "overview report" in low or "sqlite" in low or "comparative" in low or "association" in low:
            self.lbl_status.setText(self.msg("st_consolidated"))
            span(90, 97, 1)
        elif low.startswith("that's all, folks") or low.startswith("no error reported"):
            span(97, 99, 1)

    def handle_stderr(self):
        data = self.process.readAllStandardError()
        text = bytes(data).decode("utf8", errors="replace")
        # The core logs to STDOUT; STDERR means a Python warning or a traceback
        self.log(text, is_error=True)
        self.lbl_status.setText(self.msg("st_warn"))

    def process_finished(self, exit_code, exit_status):
        if self._stdout_buffer:
            self.log(self._stdout_buffer + "\n")
            self._stdout_buffer = ""
        self.reset_run_button()

        end_time = datetime.now()
        duration_str = "Unknown"
        if self.current_task_start_time:
            dur = end_time - self.current_task_start_time
            m, s = divmod(dur.total_seconds(), 60)
            duration_str = f"{int(m)}m {int(s)}s"

        if self._stop_requested:
            status_text = "Aborted"
            self.lbl_status.setText(self.msg("st_aborted"))
            self.progress_bar.setValue(0)
        elif exit_status == QProcess.ExitStatus.CrashExit:
            status_text = "Crashed"
            self.lbl_status.setText(self.msg("st_crashed"))
            self.progress_bar.setValue(0)
        else:
            self.log(f"\n{'='*70}\nProcess completed. Exit code: {exit_code}\n")
            if exit_code == 0:
                self.lbl_status.setText(self.msg("st_success"))
                status_text = "Success"
            else:
                self.lbl_status.setText(self.msg("st_failed"))
                self.progress_bar.setValue(0)
                status_text = "Failed"

        # The core reports non-fatal errors in panvita_error_*.err while still exiting with 0
        outputs = self.collect_run_outputs(self.current_workdir, self.current_task_start_time)
        if status_text == "Success" and any(p.endswith(".err") for p in outputs):
            status_text = "Success (with errors)"
            self.lbl_status.setText(self.msg("st_success_err"))
        self.show_run_outputs(self.current_workdir, outputs)
        self.run_preflight_check()  # DB / dependency folders may exist now

        # Log to DB History
        if hasattr(self, 'current_task_info'):
            self.add_history_entry(self.current_task_info, duration_str, status_text)

        # Check Queue Sequence
        if self.is_processing_queue:
            self.process_next_in_queue()
        elif status_text.startswith("Success"):
            self.tray_icon.showMessage("PanViTa 2", self.msg("tray_ok"), QSystemTrayIcon.MessageIcon.Information, 5000)
        else:
            self.tray_icon.showMessage("PanViTa 2", self.msg("tray_fail"), QSystemTrayIcon.MessageIcon.Warning, 5000)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    window = PanVitaApp()
    window.show()
    sys.exit(app.exec())
