import pandas as pd
import statsmodels.api as sm
import project_setup
from loguru import logger

snake = project_setup.file_setup(rulename='estimate')

if snake.params.model != "ols":
    raise ValueError(f"Model {snake.params.model} is not implemented")  # logged by the excepthook

df = pd.read_csv(snake.input.sim_data_shocked)
X = sm.add_constant(df["x"])
y = df["y"]
model = sm.OLS(y, X).fit()

logger.info(f"Estimated {snake.params.model} on {int(model.nobs)} observations")

with open(snake.output.estimates, "w") as f:
    f.write(model.summary().as_text())
