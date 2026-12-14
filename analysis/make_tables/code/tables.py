# tables.py
import project_setup
from loguru import logger

snake = project_setup.file_setup(rulename='tables')

# get_config reads config.yaml directly. Fine for labels like this, but anything that
# changes results should go through params in the rule, so snakemake reruns the rule
config = project_setup.get_config()

# For simplicity, copy the estimates into a "final table" format
with open(snake.input.estimates, "r") as fin, open(snake.output.final_tables, "w") as fout:
    lines = fin.readlines()

    # Write a basic table header
    fout.write(f"=== MODEL SUMMARY TABLE ({config['analysis']['model'].upper()}) ===\n\n")

    # Write selected lines or all lines from model summary
    for line in lines[:20]:
        fout.write(line)

logger.success("Table written")
