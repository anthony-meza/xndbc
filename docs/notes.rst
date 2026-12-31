Development notes
=================

Run ``pytest -q`` for local tests and ``pytest -q -m integration`` to check
downloads against NOAA.

The :doc:`examples` pages come from the notebooks in ``examples/``. Add new
notebooks to ``docs/examples.rst`` so they appear in the PyData sidebar.
Sphinx builds the :doc:`api` from Python docstrings.

To preview the site from the repository root with the :doc:`installation`
environment active, run the following command.

.. code-block:: bash

   sphinx-build -E -W -b html . docs/_build/html

Open ``docs/_build/html/index.html`` in a browser. A fresh build executes
each notebook against NOAA in a temporary directory. To preview the saved
outputs offline, add ``-D nb_execution_mode=off`` to the command.
