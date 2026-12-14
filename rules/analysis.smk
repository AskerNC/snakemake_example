# paths, files and config come from the Snakefile, which includes this file


rule estimate:
    input:
        sim_data_shocked = files.sim_data_shocked
    output:
        estimates = files.estimates
    params:
        model = config["analysis"]["model"]
    log:
        files.estimate_log
    script:
        files.estimate


rule tables:
    input:
        estimates = files.estimates
    output:
        final_tables = files.final_tables
    log:
        files.tables_log
    script:
        files.tables


rule figures:
    input:
        sim_data_shocked = files.sim_data_shocked,
        plot_funcs = files.plot_funcs
    output:
        # An output folder must be named output_folder: file_setup then creates (or empties) it,
        # and everything the script writes into it is output of the rule
        output_folder = directory(files.figures)
    log:
        files.make_figures_log
    script:
        files.make_figures


if config["use_stata"]:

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
            # Stata's batch log (written by Stata, see project_setup.run_stata)
            files.stata_analysis_log
        run:
            # input, output and params all become locals in the do-file
            project_setup.run_stata(input.stata_analysis_code,
                                    snakeobjects=[input, output, params],
                                    ado_files=[input.ado_example],
                                    )

else:

    # Stand-in for machines without a Stata license: writes the same table with python
    rule stata_analysis:
        input:
            sim_data_shocked = files.sim_data_shocked
        output:
            stata_results = files.stata_results
        log:
            files.stata_standin_log
        script:
            files.stata_standin
