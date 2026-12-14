from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import project_setup
from loguru import logger

# file_setup also creates (or empties) the output folder, since the rule's output is named output_folder
snake = project_setup.file_setup(rulename='figures')

# Options shared across scripts (the plot styles are already set when project_setup is imported)
options = project_setup.create_common_options()

# Helper functions shared across projects scripts live in utils/py_files/helpfuncs
plot_funcs = project_setup._import(snake.input.plot_funcs)

df = pd.read_csv(snake.input.sim_data_shocked)
output_folder = Path(snake.output.output_folder)

# Everything saved in the output folder is output of the rule
fig, ax = plt.subplots()
plot_funcs.scatter_with_fit(ax, df, x="x", y="y")
fig.savefig(output_folder / "scatter.png", **options.save_fig_options)

fig, ax = plt.subplots()
ax.hist(df["y"], bins=30)
ax.set_xlabel("y")
ax.set_ylabel("Count")
fig.savefig(output_folder / "hist_y.png", **options.save_fig_options)

logger.success(f"Figures saved in {output_folder}")
