[project]
name = "${project_name}"
version = "0.1.0"
description = "Kaggle InClass competition workspace"
requires-python = ">=3.11"
dependencies = [
    "kaggle>=2.2.6",
    "numpy>=1.26",
    "pandas>=2.1",
    "pyarrow>=14",
    "PyYAML>=6.0",
    "scikit-learn>=1.3",
]

[tool.uv]
package = false
