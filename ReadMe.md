# Intro

This repository is an example of a workflow using snakemake ([Link](https://snakemake.readthedocs.io/en/stable/index.html)) for doing an applied economics research project. Snakemake allows for defining input and outputs for each script, defining the DAG, or order in which scripts are supposed to be run. This eases reproducibility, because snakemake can check the workflow for changes further up the stream and whether scripts need to be rerun to ensure consistent output. It also forces you to define your intended input datasets of whatever work you're doing.
I've tried to set the structure up in a way that allows for diverging paths to be created, so if you want to do a subanalysis that may or may not end up in the main project, you can easily add a folder with this without messing up or having to redefine the entire pipeline.

This example incorporates Python and Stata scripts in a compatible way (so snakemake can call both programs and you don't for example have to redefine paths for both programs). Since snakemake can make calls to the command line, you could also run different programs (although the path and input/output integration might require some extra work).

The setup is the one I use on the Statistics Denmark (DST) server, with small changes so it also runs on a normal computer (see [Differences on the DST server](#differences-on-the-dst-server)).

# Snakemake

Every time you run snakemake, an overall log file with error messages is created in the .snakemake/log folder.

# Setup

## Environment

You need a conda environment with snakemake installed. The environment used here is in `envs/a313_snake.yaml`. Create it with:

`conda env create -f envs/a313_snake.yaml`

On the DST server this is less of a problem, since we can all access the same environment, and this can just be exported at the end.

For whatever environment is used, you need to install the project_setup file as a package using:

`pip install -e .`

in the terminal after activating the environment and setting the working directory to the project folder (snakemake_example).

Then you can import project_setup from whatever directory (because it is referenced in pyproject.toml which installs it).

## Stata

Stata is run in batch mode. The folder with the Stata executable is taken from the environment variable `STATAPATH` (set on the DST server) or else from `stata: path` in `config.yaml`. If you don't have Stata (or a working license), set `use_stata: false` in `config.yaml` or run with `--config use_stata=False`: a python script then writes the Stata table instead, so the rest of the pipeline still runs.

The do-file uses `esttab` (`ssc install estout`) and the general options use the `plotplain` scheme (`ssc install blindschemes`, skipped if missing).

# Guide

DISCLAIMER: parts of the guide were written by an LLM, but I checked it for errors.

## Project Structure

```
analysis/, dgp/            theme folders with all the code
    <step>/code            scripts
    <step>/logs            log files
    <step>/output          results (tables, figures, ...)
data/<theme>/<step>/       intermediate datasets (not in git)
rules/                     snakemake rule files
utils/
    ado_files/             project ado files for Stata
    py_files/helpfuncs/    python modules shared across scripts
    styles/                matplotlib styles
documentation/             project documentation
sendhome/                  results to be exported from the server
config.yaml                parameters and options
project_setup.py           paths, files, logging, snakemake and Stata integration
Snakefile                  main snakefile
```

The main folders are dgp (data generating process) and analysis, which together contain all the code for the project. Each step is a subfolder with a code folder, a logs folder and an output folder (a step can also be nested deeper: a folder without a code folder is assumed to contain steps). For the example there is only one script in each code folder, but you can define multiple if you want to.

Datasets are kept apart from results: intermediate datasets go in `data/`, which mirrors the code structure (`data/dgp/simulate_baseline/` for the `dgp/simulate_baseline` step), while the output folders only hold results like tables and figures. On the server, the data stays on the server, and only what's put in `sendhome/` is exported.

## Snakemake Files and Structure

The snakemake workflow is defined across four files:

### Main Snakefile

The root `Snakefile` loads `config.yaml`, imports `project_setup` to create consistent file paths, includes the rule files from the `rules/` folder, and defines the `all` rule that specifies the final outputs (and makes a report of the run).

The config is loaded first, because the file names depend on whether we're running on the subsample. The `config.yaml` file also lets you set parameters/options that are passed to the scripts.

### Rule Files (rules/*.smk)

- `dgp.smk`: rules for data generation (simulate, shocks)
- `analysis.smk`: rules for analysis tasks (estimate, tables, figures, stata_analysis)
- `helprules.smk`: the DAG and the general wildcard rules that compile documents

The rule files are included in the Snakefile and share its namespace, so `paths`, `files` and `config` are available in them.

Every rule has a `log:` file, which the scripts log to (see [Logging](#logging)).

## Project Setup Module (project_setup.py)

The `project_setup.py` module is the backbone of the project. Importing it also sets project-wide options: the matplotlib styles in `utils/styles` and the pandas float format, so every script gets the same look.

### Path Management

- `create_paths_and_files(sub=0)`: creates the `paths` and `files` namespaces for all project components
- `create_paths()` automatically discovers the project structure. For each step `<name>` it creates
  - `paths.<name>`: the output folder
  - `paths.<name>_code` and `paths.<name>_logs`
  - `paths.<name>_data`: the step's data folder
  - and also `paths.rules`, `paths.utils`, `paths.documentation` (and their subfolders), `paths.sendhome` and `paths.helpfuncs`
- Specific files you want to use for input and output need to be defined manually in `create_paths_and_files`. Helpers: `add_pyfile` adds a script and its log file (`files.<name>` and `files.<name>_log`), and `add_texfile`/`add_mdfile` add a document and its pdf.

### Subsample

Running on a subsample is useful for testing a pipeline quickly. Run with:

`snakemake -c4 --config sub=1`

Then `create_paths_and_files(sub=1)` puts a `sub_` prefix on the data and output files (using `check_sub`), so a subsample run never overwrites the full-sample results. Rules can use `config["sub"]` too; here `simulate` draws fewer observations.

### Snakemake Integration with `file_setup()`

`file_setup()` is the main function called by Python scripts. It:

- finds the snakemake object with `find_snakemake()`, which detects whether the script is running through snakemake or interactively.
  - When run through snakemake: uses the injected snakemake object.
  - When run interactively: loads the rule from the Snakefile.
  - This allows seamless switching between running scripts through snakemake and interactive testing, with the same file paths and configuration in both modes.
- enables IPython's autoreload magic (`try_inter()`) when running in an interactive window.
- sets up logging (`setup_logging()`) and logs the rule's input, output and params.
- creates or empties the output folder, if the rule's output is a folder named `output_folder` (see [Output folders](#output-folders)).

## Python Script Integration

Python scripts follow a consistent pattern:

```python
import project_setup
from loguru import logger

# Find the snakemake object and set up logging
snake = project_setup.file_setup(rulename='rulename')

# Access parameters and file paths through the snake object
data = pd.read_csv(snake.input.input_file)
logger.info("Some useful information")
# ... processing ...
output.to_csv(snake.output.output_file)
```

Other helpers:

- `project_setup.create_common_options()`: options shared across scripts, e.g. `fig.savefig(path, **options.save_fig_options)`
- `project_setup.get_config()`: reads `config.yaml` directly. Handy interactively, but values a rule depends on should be passed through `params:` in the rule, so snakemake reruns the rule when they change.

### Custom Package Imports

The project uses the `_import()` function to import custom modules while ensuring input dependencies are correctly tracked:

```python
# Import custom functions while maintaining snakemake dependency tracking
shocks_funcs = project_setup._import(snake.input.shocks_funcs)
plot_funcs = project_setup._import(snake.input.plot_funcs)   # from utils/py_files/helpfuncs
```

Because the module is an input of the rule, snakemake reruns the rule when it changes. Modules used by a single step live in its code folder; modules shared across steps live in `utils/py_files/helpfuncs`.

### Logging

Logging uses loguru and is set up by `setup_logging()` (called by `file_setup`):

- Logs go both to the terminal and to the rule's `log:` file. Each run gets its own timestamped file: `log: logs/estimate.log` becomes `logs/estimate_2026-12-14-11-26-03.log`. Only the 10 newest runs are kept (`retention`). (Snakemake leaves an empty file at the `log:` path itself.)
- Python warnings and stdlib `logging` records (e.g. from packages) are routed into the log.
- Uncaught exceptions are logged with a full traceback, both when running through snakemake and in IPython, so the log file shows why a run failed.
- `setup_logging(snakemake, json_log=True)` also writes a machine-readable `.jsonl` log.

### Output folders

If a script writes many files (e.g. figures), the output can be a whole folder. Name it `output_folder` in the rule:

```snakemake
rule figures:
    input:
        sim_data_shocked = files.sim_data_shocked,
        plot_funcs = files.plot_funcs
    output:
        output_folder = directory(files.figures)
    log:
        files.make_figures_log
    script:
        files.make_figures
```

`file_setup` then creates the folder, or empties it from an earlier run, and everything the script saves in it is output of the rule. `run_stata` does the same for Stata rules.

## Stata Integration

Stata scripts are run through the `run_stata()` function in `project_setup.py`, which is called in a snakemake rule:

```snakemake
rule stata_analysis:
    input:
        sim_data_shocked = files.sim_data_shocked,
        stata_analysis_code = files.stata_analysis,
        ado_example = files.ado_example
    output:
        stata_results = files.stata_results
    params:
        sub = config["sub"]
    log:
        files.stata_analysis_log
    run:
        project_setup.run_stata(input.stata_analysis_code,
                                snakeobjects=[input, output, params],
                                ado_files=[input.ado_example])
```

### How it Works

1. **Locals file**: `run_stata` writes a locals file (`stata_analysis_locals.do`) next to the do-file. It defines every input, output and param as a local, plus the log file path and general Stata options (scheme, globals), and adds the folders of the ado files to the adopath. At the end it includes the do-file itself, but only when it's called with an argument.
2. **Batch mode**: Stata is run in batch mode on the locals file with the argument `1`, from the logs folder. So Stata's batch log is the log file (`logs/stata_analysis_locals.log`).
3. **Error check**: batch mode doesn't report errors to snakemake, so `run_stata` reads the log afterwards. It raises an error if the log contains an error code (`r(…)`) or if Stata never got to the end of the do-file.

Example locals file:

```stata
local log_file "C:\...\analysis\stata_analysis\logs\stata_analysis_locals.log"
capture set scheme plotplain
global bgcolor = "250 250 250"
local sim_data_shocked "C:/.../data/dgp/add_shocks/sim_data_shocked.csv"
local stata_results "C:/.../analysis/stata_analysis/output/stata_results.tex"
local sub "0"
adopath ++ "C:\...\utils\ado_files"
if "`1'" != "" {
    include "C:\...\analysis\stata_analysis\code\stata_analysis.do"
    display "run_stata: do-file finished"
}
```

### Stata Script Pattern

```stata
if "`1'" == "" {
    include "stata_analysis_locals.do"
    cap log close
    log using "`log_file'", replace text
}

* Your Stata code here using local macros like `sim_data_shocked' and `stata_results'
```

Through snakemake the do-file is included by the locals file, so the locals are already defined and Stata's batch log is the log. Run directly in Stata (no argument), the do-file loads the locals of the last snakemake run itself and opens the log. For that the working directory must be the code folder (e.g. open the do-file by double-clicking it).

Use `name_suf` in `run_stata` to run the same do-file with different arguments: each gets its own locals and log file.

## Wildcard Rules for Document Generation

`helprules.smk` includes wildcard rules for automatically generating PDF files from LaTeX and Markdown sources:

```snakemake
rule compile_tex:
    input:
        project_setup.get_all_files_in_output,
        tex_file = "{folder}/{filename}.tex"
    output:
        pdf_file = "{folder}/{filename}.pdf"
```

**How it works:**

- **Automatic Discovery**: when snakemake needs a `.pdf` file, it looks for a `.tex` (or `.md`) file with the same name
- **Flexible Paths**: uses the wildcards `{folder}` and `{filename}` to work with any step (constrained to folders in analysis or dgp)
- **Dependency Tracking**: `get_all_files_in_output()` makes every file in the output folder next to the document an input, both the files there now and the ones defined in `create_paths_and_files` for that folder (so a fresh run builds them before the document)
- **Compilation**: `pdflatex` for LaTeX, `pandoc` for Markdown, run from the document's folder so relative paths like `\input{output/stata_results.tex}` work

**Example Usage:** if the `all` rule requests `analysis/stata_analysis/stata_results_tex.pdf`, snakemake finds `analysis/stata_analysis/stata_results_tex.tex` and compiles it.

## Workflow Execution

The entire system is designed to work seamlessly whether you're:

1. **Running the full pipeline**: `snakemake -c4`
2. **Testing individual components**: running Python scripts interactively in VS Code/Jupyter
3. **Debugging Stata code**: running .do files directly in Stata

## Differences on the DST server

- The project lives on a network drive, where finding the root from `__file__` gives odd results, so there `root` is hard-coded at the top of `project_setup.py`.
- `STATAPATH` is set, so the `stata: path` in `config.yaml` isn't used.

# Common runs

Activating the a313_snake environment (or whatever the conda environment where snakemake is installed is called):

`conda activate a313_snake`

Running the `all` rule (the default target):

`snakemake -c4`

On the subsample, or without Stata:

`snakemake -c4 --config sub=1`

`snakemake -c4 --config use_stata=False`

If you want to run a specific target rule, you can specify it like this:

`snakemake <target_rule> -c4`

Use option `-f` to force the rule to run and `-F` to force all the rule's dependencies to also run. Add `-n` for a dry run that shows what would be run.

To make a report of the project structure (including DAG and runtime for each script) run:

`snakemake --report report.html`

This is also done automatically in the all rule.

To just make the DAG, run:

`snakemake --forceall --dag | dot -Tpdf > dag.pdf`
