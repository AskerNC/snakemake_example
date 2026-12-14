local log_file "C:\Users\hms467\Dropbox\github\snakemake_example\analysis\stata_analysis\logs\stata_analysis_locals.log"
capture set scheme plotplain
global bgcolor = "250 250 250"
local sim_data_shocked "C:/Users/hms467/Dropbox/github/snakemake_example/data/dgp/add_shocks/sim_data_shocked.csv"
local stata_analysis_code "C:/Users/hms467/Dropbox/github/snakemake_example/analysis/stata_analysis/code/stata_analysis.do"
local ado_example "C:/Users/hms467/Dropbox/github/snakemake_example/utils/ado_files/ado_example.ado"
local stata_results "C:/Users/hms467/Dropbox/github/snakemake_example/analysis/stata_analysis/output/stata_results.tex"
local sub "0"
adopath ++ "C:\Users\hms467\Dropbox\github\snakemake_example\utils\ado_files"
if "`1'" != "" {
    include "C:\Users\hms467\Dropbox\github\snakemake_example\analysis\stata_analysis\code\stata_analysis.do"
    display "run_stata: do-file finished"
}
