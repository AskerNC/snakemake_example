# paths, files and config come from the Snakefile, which includes this file


rule simulate:
    output:
        sim_data = files.sim_data
    params:
        n_obs = config["dgp"]["n_obs_sub"] if config["sub"] else config["dgp"]["n_obs"],
        seed = config["dgp"]["seed"]
    log:
        files.simulate_log
    script:
        files.simulate


rule shocks:
    input:
        sim_data = files.sim_data,
        shocks_funcs = files.shocks_funcs
    params:
        constant = config["dgp"]["constant"]
    output:
        sim_data_shocked = files.sim_data_shocked
    log:
        files.add_shocks_log
    script:
        files.add_shocks
