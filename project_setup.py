import inspect
import os
import sys
import re
import shutil
import logging
import threading
import atexit
import subprocess
import importlib
from types import SimpleNamespace, FrameType, ModuleType
from pathlib import Path

import yaml
import pandas as pd
import matplotlib.pyplot as plt
from loguru import logger
from IPython import get_ipython

from snakemake.rules import Rule
from snakemake.api import (
    SnakemakeApi, OutputSettings, ResourceSettings, StorageSettings
)
from snakemake.io import _IOFile


############## project root ##############

class ProjectRootNotFoundError(FileNotFoundError):
    def __init__(self) -> None:
        super().__init__("Project root not found. No markers found in any parent directories.")


def find_project_root(start_path: str | Path, markers: list[str] | None = None) -> Path:
    """
    Find the project root by searching upwards from start_path for a marker file or folder
    (.git, pyproject.toml, setup.py, .project_root).
    """
    if markers is None:
        markers = [".git", "pyproject.toml", "setup.py", ".project_root"]

    current_dir = Path(start_path).resolve(strict=True)
    if current_dir.is_file():
        current_dir = current_dir.parent

    while True:
        if any((current_dir / marker).exists() for marker in markers):
            return current_dir
        if current_dir.parent == current_dir:
            raise ProjectRootNotFoundError()
        current_dir = current_dir.parent


# The root is found from this file's location, so the example runs wherever it is cloned.
# On the DST server the project sits on a network drive, where resolving __file__ gives
# odd results, so there the root is simply hard-coded instead:
#   root = Path(r"\\server\path\to\project")
root = find_project_root(__file__)


############## project-wide settings ##############
# These run whenever project_setup is imported, so every script gets the same look.

# Plot options
plt.style.use([
    root / "utils" / "styles" / "paper.mplstyle",
    root / "utils" / "styles" / "ggplot2.mplstyle",
])

pd.options.display.float_format = '{:,.2f}'.format


def create_common_options() -> SimpleNamespace:
    '''
    Options shared across scripts, e.g. how figures are saved
    '''
    options = SimpleNamespace()
    options.save_fig_options = {'bbox_inches': 'tight', 'dpi': 300, 'transparent': True}

    return options


def get_config() -> dict:
    '''
    Load config.yaml directly (handy when working interactively).
    Note: values a rule depends on should be passed through `params:` in the rule instead,
    so snakemake reruns the rule when they change.
    '''
    paths = find_paths()
    with open(paths.root / 'config.yaml') as f:
        return yaml.safe_load(f)


############## paths and files ##############

def create_paths_and_files(sub: int | bool = 0) -> tuple[SimpleNamespace, SimpleNamespace]:
    '''
    Create SimpleNamespace objects containing all the paths and files used in the project.
    Every file used as input or output in a rule is defined here, so they're only defined once.

    sub: if true, data and output files get a 'sub_' prefix, so a run on the subsample
         never overwrites the full-sample results (run with: snakemake -c4 --config sub=1)
    '''
    if sub:
        print('Running on subsample')

    paths = find_paths()

    files = SimpleNamespace()

    # setup files
    files.config = paths.root / "config.yaml"
    files.dgp_smk = paths.rules / "dgp.smk"
    files.analysis_smk = paths.rules / "analysis.smk"
    files.helprules_smk = paths.rules / "helprules.smk"

    # util files
    files.ado_example = paths.ado_files / "ado_example.ado"
    files.plot_funcs = paths.helpfuncs / "plot_funcs.py"

    # Dgp files (intermediate datasets go in the data folder, not the output folder)
    files.sim_data = check_sub(paths.simulate_baseline_data / "sim_data.csv", sub)
    add_pyfile(files, 'simulate', 'simulate_baseline')

    files.sim_data_shocked = check_sub(paths.add_shocks_data / "sim_data_shocked.csv", sub)
    add_pyfile(files, 'add_shocks', 'add_shocks')
    add_pyfile(files, 'shocks_funcs', 'add_shocks')

    # Analysis files
    files.estimates = check_sub(paths.estimate_model / "estimates.txt", sub)
    add_pyfile(files, 'estimate', 'estimate_model')

    files.final_tables = check_sub(paths.make_tables / "final_tables.txt", sub)
    add_pyfile(files, 'tables', 'make_tables')

    # an output folder: everything the script writes into it is tracked as output
    files.figures = check_sub(paths.make_figures / "figures", sub)
    add_pyfile(files, 'make_figures', 'make_figures')

    files.stata_analysis = paths.stata_analysis_code / "stata_analysis.do"
    files.stata_analysis_log = find_log_file(files.stata_analysis, name_suf='_locals')
    files.stata_results = check_sub(paths.stata_analysis / "stata_results.tex", sub)
    # python stand-in for stata_analysis.do, used when config.yaml has use_stata: false
    add_pyfile(files, 'stata_standin', 'stata_analysis')
    add_mdfile(files, 'stata_results_md', 'stata_analysis')
    add_texfile(files, 'stata_results_tex', 'stata_analysis')

    return paths, files


def check_sub(file_path: Path | str | _IOFile, sub: int | bool) -> Path:
    '''
    If sub is true, the path is changed to the subsample alternative (sub_<name>)
    '''
    file_path = Path(file_path)
    if sub:
        return file_path.parent / f'sub_{file_path.name}'
    return file_path


def add_mdfile(files: SimpleNamespace, name: str, foldername: str, namespacename: str = '') -> None:
    """
    Adds a Markdown file and the corresponding pdf to the files namespace
    (as <namespacename>_md and <namespacename>_pdf).
    The document lives next to the output folder of foldername, which is why we need .parent
    """
    paths = find_paths()
    if namespacename == '':
        namespacename = name

    for ext in ['md', 'pdf']:
        setattr(files, f'{namespacename}_{ext}', getattr(paths, foldername).parent / f'{name}.{ext}')


def add_texfile(files: SimpleNamespace, name: str, foldername: str, namespacename: str = '') -> None:
    """
    Adds a TeX file and the corresponding pdf to the files namespace
    (as <namespacename>_tex and <namespacename>_pdf).
    """
    paths = find_paths()
    if namespacename == '':
        namespacename = name

    for ext in ['tex', 'pdf']:
        setattr(files, f'{namespacename}_{ext}', getattr(paths, foldername).parent / f'{name}.{ext}')


def add_pyfile(files: SimpleNamespace, name: str, foldername: str, namespacename: str = '') -> None:
    """
    Adds a Python file (files.<namespacename>) and its log file (files.<namespacename>_log)
    to the files namespace. The log file is used in the rule's `log:` directive;
    setup_logging turns it into a timestamped file per run.
    """
    paths = find_paths()
    if namespacename == '':
        namespacename = name

    setattr(files, namespacename, getattr(paths, f'{foldername}_code') / f'{name}.py')
    setattr(files, f'{namespacename}_log', getattr(paths, f'{foldername}_logs') / f'{name}.log')


def create_paths() -> SimpleNamespace:
    '''
    Define and return a namespace containing the paths of the project.

    For every folder in a theme folder (analysis, dgp) that contains a code folder:
        paths.<name>          -> <name>/output     (results)
        paths.<name>_code     -> <name>/code
        paths.<name>_logs     -> <name>/logs
        paths.<name>_data     -> data/<theme>/<name>   (intermediate datasets)
    '''
    paths = SimpleNamespace()

    paths.root = Path(root)
    paths.data = paths.root / 'data'

    # add theme folders
    for themename in ['analysis', 'dgp']:
        themefolder = paths.root / themename
        setattr(paths, themename, themefolder)

        subfolders = find_all_folders(themefolder)
        i = 0
        while i < len(subfolders):
            subfolder = subfolders[i]

            sub_subfolders = find_all_folders(subfolder)
            if 'code' in [sub_subfolder.name for sub_subfolder in sub_subfolders]:
                setattr(paths, subfolder.name, subfolder / 'output')
                setattr(paths, subfolder.name + '_code', subfolder / "code")
                setattr(paths, subfolder.name + '_logs', subfolder / "logs")

                # The data folder mirrors the code structure
                rel_path = subfolder.relative_to(paths.root)
                setattr(paths, subfolder.name + '_data', paths.data / rel_path)

            else:
                # If there is no code folder, assume that each further subfolder has its own output, code and logs
                setattr(paths, subfolder.name, subfolder)
                subfolders.extend(sub_subfolders)
            i += 1

    # add other folders and all their subfolders
    for folder in ['rules', 'utils', 'documentation']:
        folder_path = paths.root / folder
        setattr(paths, folder, folder_path)
        for subfolder in find_all_folders(folder_path):
            setattr(paths, subfolder.name, subfolder)

    # files to be sent home (exported) from the server
    paths.sendhome = paths.root / 'sendhome'

    # helpfuncs: python modules shared across scripts
    paths.helpfuncs = paths.root / 'utils' / 'py_files' / 'helpfuncs'

    return paths


def find_paths() -> SimpleNamespace:
    '''
    Check if paths is already stored in globals, otherwise create it
    '''
    if "paths" in globals():
        return paths  # type: ignore  # noqa: F821
    return create_paths()


def find_all_folders(path: str | Path) -> list[Path]:
    '''
    Find all folders in the path (skipping caches like __pycache__)
    '''
    return [folder for folder in Path(path).iterdir()
            if folder.is_dir() and not folder.name.startswith(('__', '.'))]


def find_all_files(path: str | Path) -> list[Path]:
    '''
    Find all files in the path
    '''
    return [file for file in Path(path).iterdir() if file.is_file()]


def get_all_files_in_output(wildcards) -> list[str]:
    '''
    For use in snakemake: all files in the output folder next to a document,
    so the document is recompiled when any of them change.
    Includes the files defined in create_paths_and_files that belong in that folder,
    so they're dependencies even before they've been created.
    '''
    output_path = Path(wildcards.folder) / "output"

    found = set(find_all_files(output_path)) if output_path.exists() else set()

    _, files = create_paths_and_files()
    found |= {Path(f) for f in vars(files).values() if Path(f).parent == output_path}

    # Convert path objects to strings with forward slashes for snakemake
    return sorted(str(file).replace("\\", "/") for file in found)


############## snakemake integration ##############

def file_setup(rulename: str = '', log: bool = True) -> Rule:
    '''
    Set up a script for the given rule name:
    - finds the snakemake object (injected by snakemake, or loaded from the Snakefile when interactive)
    - activates autoreload if running in an IPython / interactive window
    - sets up logging (to the terminal and to the rule's log file)
    - creates or empties the output folder, if the rule has one named output_folder
    '''

    try_inter()

    # find the snakemake object for the given rule name
    caller_frame = inspect.currentframe().f_back
    snakemake = find_snakemake(rulename, caller_frame=caller_frame)

    if log:
        setup_logging(snakemake, level="INFO")

        # log rule info
        logger.info(
            "Logging configured for rule '{}' | input={} | output={} | params={}",
            _rule_name(snakemake),
            _as_loggable(snakemake.input),
            _as_loggable(snakemake.output),
            _as_loggable(snakemake.params),
        )

    if 'output_folder' in snakemake.output.keys():
        # If output is a folder the script needs to create that folder
        # (everything inside the folder will be tracked as output from the script)
        remake_output_folder(snakemake.output.output_folder)

    return snakemake


def remake_output_folder(output_folder: Path | str | _IOFile) -> None:
    '''
    Empties or makes a new output folder
    '''
    output_folder = Path(output_folder)
    if not output_folder.exists():
        output_folder.mkdir(parents=True)
    else:
        # empty the folder of everything except snakemake's timestamp file
        empty_folder(output_folder, keep_names=['.snakemake_timestamp'])


def empty_folder(folder: Path, keep_names: list[str] | None = None) -> None:
    if keep_names is None:
        keep_names = []

    for item in folder.iterdir():
        if item.name in keep_names:
            continue
        if item.is_file() or item.is_symlink():
            item.unlink()
        elif item.is_dir():
            shutil.rmtree(item)


def try_inter() -> None:
    '''
    Runs the autoreload magic when possible
    '''
    ip = get_ipython()
    if ip is not None:
        ip.run_line_magic('load_ext', 'autoreload')
        ip.run_line_magic('autoreload', "2")


def _import(module_path: str | Path | _IOFile) -> ModuleType:
    '''
    Import a module from a given file path.
    Works like import <module_name> but with a file path, so the file can be
    an input of the rule (and snakemake reruns the rule when it changes)
    '''
    path_obj = Path(module_path)
    if str(path_obj.parent) not in sys.path:
        sys.path.append(str(path_obj.parent))

    return importlib.import_module(path_obj.stem)


def load_rule(rulename: str, snakefile: Path | str = Path('Snakefile')) -> Rule:
    '''
    Load a snakemake rule from the snakefile (using the snakemake api)
    '''
    with SnakemakeApi(OutputSettings(verbose=False)) as smk_api:
        wf_api = smk_api.workflow(
            resource_settings=ResourceSettings(cores=1),
            storage_settings=StorageSettings(),
            snakefile=Path(snakefile),
        )
        # Get the workflow object
        wf = wf_api._workflow

    for rule in wf.rules:
        if rule.name == rulename:
            return rule

    raise ValueError(f"Rule '{rulename}' not found in the snakefile at {snakefile} ")


def find_snakemake(rulename: str = '', caller_frame: None | FrameType = None) -> Rule:
    '''
    Find snakemake rule configuration. If not run through snakemake,
    (so for example running this script directly in interactive mode),
    it will load the configuration from the snakefile in the root folder
    '''
    if caller_frame is None:
        # get the caller's frame (the frame where this function is called)
        caller_frame = inspect.currentframe().f_back
    caller_globals = caller_frame.f_globals

    # when snakemake runs a script, it injects the snakemake object directly into the script's globals
    try:
        snakemake_obj = caller_globals['snakemake']
        print('Snakemake object found in globals')
    # if snakemake is not found, it is loaded from the snakefile (this happens when not running through snakemake)
    except KeyError:
        if rulename == '':
            # rulename is derived from the caller's filename if missing
            # (this doesn't work if for example running through interactive mode)
            caller_file = caller_frame.f_code.co_filename
            rulename = Path(caller_file).stem
            print(f'Derived rulename from file: {rulename}')

        paths = find_paths()

        # find snakemake configuration
        snakemake_obj = load_rule(rulename, snakefile=paths.root / "Snakefile")
        print(f'Loaded rule {rulename} from snakefile')

    return snakemake_obj


############## stata ##############

def find_log_file(file_path: str | Path | _IOFile,
                  name_suf: str = '',
                  suffix: str = '.log') -> Path:
    '''
    For a given script file in a code folder, find the log file in the corresponding logs folder
    '''
    file_path = Path(file_path)
    return file_path.parent.parent / 'logs' / f'{file_path.stem}{name_suf}{suffix}'


def find_stata_exe() -> str:
    '''
    The Stata executable: the folder is taken from the STATAPATH environment variable
    (set on the DST server) or else from config.yaml, the executable name from config.yaml
    '''
    stata_config = get_config().get('stata', {})
    stata_dir = os.environ.get('STATAPATH') or stata_config.get('path', '')
    return str(Path(stata_dir) / stata_config.get('exe', 'StataMP-64'))


def run_stata(dofile: str | Path | _IOFile,
              args: dict | None = None,
              ado_files: None | list | str = None,
              snakeobjects: list | None = None,
              name_suf: str = '') -> None:
    '''
    Run a Stata do-file in batch mode.

    Writes a locals file (<dofile>_locals.do) next to the do-file. It defines
    - `log_file', the path of the log file
    - every entry of args and of the snakeobjects (e.g. [input, output, params]) as a local
    - the adopath of the ado_files
    and, when called with an argument, includes the do-file itself.

    Stata is then run in batch mode on the locals file (with the argument 1) from the logs folder,
    so Stata's batch log is the log file. Because batch mode doesn't report errors,
    the log is checked for error codes afterwards.

    The do-file includes the locals file when run directly in Stata (no argument), so it
    can be run and debugged in Stata with the paths of the last snakemake run.

    name_suf is for running the same do-file with different arguments: they then get
    different locals and log files.
    '''
    dofile = Path(dofile)
    args = dict(args) if args else {}

    if name_suf == '':
        # Need some name suffix to distinguish from the main file
        name_suf = '_locals'

    log_file = find_log_file(dofile, name_suf=name_suf)
    log_file.parent.mkdir(parents=True, exist_ok=True)

    for snakeobject in snakeobjects or []:
        args.update(snakeobject.items())

    # write locals file (also used when running stata directly)
    locals_file = dofile.parent / f'{log_file.stem}.do'

    with open(locals_file, 'w') as f:
        f.write(f'local log_file "{log_file}"\n')

        general_stata_options(f)

        for key, value in args.items():
            f.write(f'local {key} "{value}"\n')

        if ado_files:
            if isinstance(ado_files, (str, Path)):
                ado_files = [ado_files]

            # Note: this adds the folder of the ado files, so any ado file in that folder can be used
            dirs = {str(Path(ado_file).parent) for ado_file in ado_files}
            for ado_dir in sorted(dirs):
                f.write(f'adopath ++ "{ado_dir}"\n')  # project ado wins over SSC

        f.write('if "`1\'" != "" {\n')
        f.write(f'    include "{dofile}"\n')
        f.write(f'    display "{_STATA_DONE}"\n')
        f.write('}\n')

    if 'output_folder' in args:
        # If output is a folder, it's created (and emptied) before stata runs
        remake_output_folder(args['output_folder'])

    # Remove an old log, so a stata run that never starts isn't mistaken for a successful one
    log_file.unlink(missing_ok=True)

    # /e: batch mode, which writes <locals_file stem>.log in the working directory (= log_file)
    subprocess.run([find_stata_exe(), '/e', 'do', str(locals_file), '1'],
                   cwd=log_file.parent, check=True)

    # make sure stata ran correctly
    if not log_file.exists():
        raise RuntimeError(f'STATA did not write a log file ({log_file}). Check that Stata starts.')

    log_text = log_file.read_text(errors='ignore')
    error_pattern = re.compile(r'r\(\d+\)')
    if error_pattern.search(log_text):
        raise RuntimeError(f'STATA reported an error. See log: {log_file}')

    # Stata can also quit without running anything (e.g. an expired license), which leaves no error code
    if _STATA_DONE not in log_text:
        raise RuntimeError(f'STATA stopped before the end of the do-file. See log: {log_file}')


# printed by the locals file after the do-file has run, so run_stata can check that Stata got to the end
_STATA_DONE = 'run_stata: do-file finished'


def general_stata_options(f) -> None:
    '''
    Stata options written into every locals file (the Stata equivalent of the plot styles above)
    '''
    stata_globals = ['bgcolor = "250 250 250"']

    # plotplain is from the blindschemes package (ssc install blindschemes)
    write_list = ['capture set scheme plotplain'] + [f'global {g}' for g in stata_globals]
    for write in write_list:
        f.write(write + '\n')


############## logging ##############

_HUMAN_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "{message}"
)


def _rule_name(smk) -> str:
    """Get rule name.

    The snakemake object differs depending on whether running through snakemake or IPython.
    This function retrieves the rule name in both cases.
    """
    candidate = getattr(smk, 'rule', None)
    if isinstance(candidate, str):  # Snakemake's injected object: .rule is the name string
        return candidate
    if candidate is not None and hasattr(candidate, "name"):  # .rule is a Rule object
        return candidate.name
    return getattr(smk, "name", "unknown")


def _as_loggable(named):
    """Render a Snakemake Namedlist (input / output / params) for a log line.

    Returns a dict when every entry is named (typical for ``params``), otherwise
    the list of values (typical for ``input`` / ``output``).
    """
    try:
        named_items = dict(named.items())
    except Exception:
        named_items = None
    values = list(named)
    if named_items and len(named_items) == len(values):
        return named_items
    return values


class _InterceptHandler(logging.Handler):
    """Forward stdlib ``logging`` records (and captured warnings) into loguru"""

    def emit(self, record: logging.LogRecord) -> None:
        # Map the stdlib level name to a loguru level, falling back to the number.
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Walk back from this frame past the logging module's own frames to the frame
        # that issued the log call, so loguru reports the right source location
        frame, depth = inspect.currentframe(), 0
        while frame and (depth == 0 or frame.f_code.co_filename == logging.__file__):
            frame, depth = frame.f_back, depth + 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def _install_excepthooks() -> None:
    """Log any uncaught exception via loguru (main thread + worker threads)."""

    def handle(exc_type, exc_value, exc_tb):
        # Let Ctrl-C behave normally rather than logging it as an error.
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.opt(exception=(exc_type, exc_value, exc_tb)).error("Uncaught exception")

    sys.excepthook = handle
    # threading.excepthook receives a single namedtuple-like argument.
    threading.excepthook = lambda args: handle(
        args.exc_type, args.exc_value, args.exc_traceback
    )


def _per_run_path(log_path, suffix: str | None = None) -> str:
    """Turn the rule's fixed log path into a per-run, timestamped one.

    ``logs/transform.log`` -> ``logs/transform_{time:YYYY-MM-DD-HH-mm-ss}.log``

    Pass ``suffix`` to override the extension (e.g. ".jsonl" for the machine log).
    The ``{time}`` placeholder is filled by loguru when the sink is
    created, so each run writes its own file; ``retention`` then prunes old
    files matching the pattern.
    """
    p = Path(log_path)
    ext = suffix if suffix is not None else p.suffix
    return str(p.with_name(f"{p.stem}_{{time:YYYY-MM-DD-HH-mm-ss}}{ext}"))


def _try_install_ipython_hook() -> None:
    """Log uncaught cell exceptions in an IPython session, then show them as usual"""

    def handler(shell, etype, evalue, tb, tb_offset=None):
        logger.opt(exception=(etype, evalue, tb)).error("Uncaught exception")
        return shell.showtraceback((etype, evalue, tb), tb_offset=tb_offset)

    ip = get_ipython()
    if ip is not None:
        ip.set_custom_exc((Exception,), handler)


def setup_logging(
    snakemake=None,
    *,
    level: str = "INFO",
    json_log: bool = False,
    capture_warnings: bool = True,
    catch_uncaught: bool = True,
    retention: int | str = 10,
    **extra_context,
):
    """Configure loguru for the current process.

    Parameters
    ----------
    snakemake:
        The object Snakemake injects into ``script:`` scripts (or the rule loaded
        from the Snakefile). When provided, the log file is taken from
        ``snakemake.log[0]`` and the rule name is added to the logging context.
        When ``None`` (or the rule has no ``log:``), logs to stderr only.
    level:
        Minimum level for all sinks.
    json_log:
        Also write a machine-readable JSON-lines (.jsonl) file alongside the
        human log.
    capture_warnings:
        Route Python warnings and stdlib ``logging`` records into loguru.
    catch_uncaught:
        Install excepthooks so uncaught exceptions are logged with a traceback
        before the process exits.
    retention:
        How many per-run log files to keep (int) or how long to keep them
        (e.g. "30 days"). Older files are pruned automatically.
    **extra_context:
        Extra fields stamped onto every record; they appear in the JSON output
        and can be referenced as ``{extra[...]}`` in a format string.

    Returns
    -------
    The configured loguru ``logger`` (the same global object).
    """
    log_path = None
    context: dict = {}
    if snakemake is not None:
        log_path = snakemake.log[0] if snakemake.log else None
        context["rule"] = _rule_name(snakemake)
    context.update(extra_context)

    handlers = [
        # terminal
        {
            "sink": sys.stderr,
            "level": level,
            "colorize": True,
            "format": _HUMAN_FORMAT,
            "backtrace": True,
            # `diagnose` adds variable values to tracebacks: handy locally, but
            # could contain sensitive data.
            "diagnose": True,
        }
    ]
    if log_path is not None:
        # log file
        handlers.append(
            {
                "sink": _per_run_path(log_path),
                "level": level,
                "colorize": False,
                "format": _HUMAN_FORMAT,
                "backtrace": True,
                "diagnose": True,
                "enqueue": True,            # safe across threads / subprocesses
                "retention": retention,     # prune old per-run files automatically
            }
        )
        # machine-friendly log
        if json_log:
            handlers.append(
                {
                    "sink": _per_run_path(log_path, ".jsonl"),
                    "level": level,
                    "serialize": True,          # one JSON object per line
                    "backtrace": True,
                    "diagnose": False,          # keep data values out of the persisted log
                    "enqueue": True,
                    "retention": retention,
                }
            )

    # configure() replaces all handlers, so this is safe to call repeatedly and
    # drops loguru's default sink.
    logger.configure(handlers=handlers, extra=context)

    if capture_warnings:
        logging.captureWarnings(True)
        logging.basicConfig(handlers=[_InterceptHandler()], level=0, force=True)

    if catch_uncaught:
        # Log errors. Note that snakemake and IPython handle error logging differently
        _install_excepthooks()          # snakemake / plain python
        _try_install_ipython_hook()     # IPython

    # Flush enqueued file sinks at normal interpreter exit, so the last records
    # (e.g. an error logged just before exit) reliably reach disk. Unregister
    # first so repeated setup_logging calls keep exactly one handler
    atexit.unregister(logger.complete)
    atexit.register(logger.complete)

    return logger
