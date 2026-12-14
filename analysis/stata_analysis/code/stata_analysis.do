* Simple Stata script to load CSV and export summary stats to TeX
* Uses the estout package (ssc install estout)
*
* Through snakemake: project_setup.run_stata writes stata_analysis_locals.do (all input,
*   output and params as locals) and runs it in batch mode with the argument 1, which makes it
*   include this file. Stata's batch log is the log file, so no log is opened here.
* Directly in Stata: with no argument, this file loads the locals of the last snakemake run.
*   Run it with the code folder as working directory (e.g. open the do-file by double-clicking it).

if "`1'" == "" {
    include "stata_analysis_locals.do"
    cap log close
    log using "`log_file'", replace text
}

clear all
set more off

* Load CSV data
import delimited "`sim_data_shocked'", clear

* Basic descriptives
describe
summarize

* ado example (from utils/ado_files, added to the adopath in the locals file)
ado_example

* Create summary statistics table using estpost
estpost summarize
esttab using "`stata_results'", replace ///
    cells("count(fmt(0)) mean(fmt(3)) sd(fmt(3)) min(fmt(3)) max(fmt(3))") ///
    label title("Summary Statistics") ///
    addnotes("Notes: This table shows descriptive statistics for all variables.") ///
    booktabs

display "Summary statistics exported to: `stata_results'"

if "`1'" == "" cap log close
