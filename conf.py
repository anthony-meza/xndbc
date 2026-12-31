import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))


project = "xndbc"
author = "Anthony Meza"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx_design",
    "myst_nb",
]
# Notebook pages are rendered directly alongside the reStructuredText guides.
source_suffix = {".rst": "restructuredtext", ".ipynb": "myst-nb"}
nb_execution_mode = "force"
nb_execution_in_temp = True
nb_execution_timeout = 300
nb_execution_allow_errors = False
nb_execution_raise_on_error = True
nb_kernel_rgx_aliases = {".*": "python3"}

root_doc = "index"
exclude_patterns = ["*.md", "**/*.md", "docs/_build", "_build", "_readthedocs", ".git", ".pytest_cache", "**/__pycache__", "**/.ipynb_checkpoints", "build"]
html_theme = "pydata_sphinx_theme"
html_title = "xndbc"
html_theme_options = {"github_url": "https://github.com/anthony-meza/xndbc"}
html_copy_source = False
html_show_sourcelink = False

autodoc_member_order = "bysource"

napoleon_google_docstring = False
napoleon_numpy_docstring = True
