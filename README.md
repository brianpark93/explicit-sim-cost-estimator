# Explicit simulation cost estimator (prototype)

Live page: https://brianpark93.github.io/explicit-sim-cost-estimator/

Static web page: open `index.html` in a browser (no server). `data.js` is generated from the review dataset by `python build_data.py`; rerun it after the dataset changes.

Method: resources = grind time x model size x time steps; time steps = simulated time / (Courant factor x smallest size / wave speed). Grind-time distributions per method and device come from the per-study medians in `06_analysis/derived/grind_points.csv`; memory per entity from records that state memory use. The published runs listed on the page are the complete simulations with a measured run time in `03_data/runtime_records_v1.csv`; benchmarks, scaling tests and extrapolated run times are left out. Model size, method, device and complete runs are defined as in the paper (`06_analysis/make_figures.py`).

Accuracy (leave-one-study-out, 40 studies): typical error factor about 3, 80th percentile about 17. The page states this.

Not yet done: Zenodo DOI, YAML export of the reporting table, Korean UI, mass-scaling option.
