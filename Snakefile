# Snakefile for the data generation and analysis pipeline
import project_setup

# The config is loaded first, since the file names depend on whether we run on the subsample
configfile: "config.yaml"

paths, files = project_setup.create_paths_and_files(sub=config["sub"])

# Include the rule files (they share this namespace, so paths, files and config are available there)
include: files.dgp_smk
include: files.analysis_smk
include: files.helprules_smk


# The final output of the project (redefine as needed)
all_targets = {
    "final_tables": files.final_tables,
    "figures": files.figures,
    "stata_results": files.stata_results,
    "dag": "dag.pdf",
}
if not config["sub"]:
    # The documents \input the full-sample results, so they're only built on the full sample
    all_targets["stata_results_md"] = files.stata_results_md_pdf
    all_targets["stata_results_tex"] = files.stata_results_tex_pdf


# Run all rules to get the final output: snakemake -c4
rule all:
    default_target: True
    input:
        **all_targets,
    output:
        report = "report.html",
    shell:
        """
        snakemake --report {output.report} --config sub={config[sub]} use_stata={config[use_stata]}
        """
