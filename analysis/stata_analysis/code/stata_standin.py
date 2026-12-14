# Python stand-in for stata_analysis.do, used when config.yaml has use_stata: false
# (e.g. on a machine without a Stata license). Writes a summary statistics table
# in the same format as esttab, so the documents can still be compiled.
import pandas as pd
import project_setup
from loguru import logger

snake = project_setup.file_setup(rulename='stata_analysis')
logger.warning("use_stata is false: writing the Stata table with python instead")

df = pd.read_csv(snake.input.sim_data_shocked)

rows = [
    f"{var} & {len(df[var])} & {df[var].mean():.3f} & {df[var].std():.3f} "
    f"& {df[var].min():.3f} & {df[var].max():.3f} \\\\"
    for var in df.columns
]

table = "\n".join([
    r"\begin{table}[htbp]\centering",
    r"\caption{Summary Statistics}",
    r"\begin{tabular}{l*{5}{c}}",
    r"\toprule",
    r" & count & mean & sd & min & max \\",
    r"\midrule",
    *rows,
    r"\bottomrule",
    r"\multicolumn{6}{l}{\footnotesize Notes: This table shows descriptive statistics for all variables.}\\",
    r"\end{tabular}",
    r"\end{table}",
    "",
])

with open(snake.output.stata_results, "w") as f:
    f.write(table)
