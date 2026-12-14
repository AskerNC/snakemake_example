"""Plot helpers shared across scripts. Import with project_setup._import(snake.input.plot_funcs)."""
import numpy as np
import pandas as pd


def scatter_with_fit(ax, df: pd.DataFrame, x: str, y: str) -> None:
    """Scatter plot of y against x with an OLS fit line."""
    ax.scatter(df[x], df[y], s=8, alpha=0.6)

    slope, intercept = np.polyfit(df[x], df[y], 1)
    grid = np.linspace(df[x].min(), df[x].max(), 100)
    ax.plot(grid, intercept + slope * grid, color="C1", label=f"Fit: {intercept:.2f} + {slope:.2f}x")

    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.legend()
