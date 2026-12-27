# Zippto Night Owl
India AI Open — Data Analyst (Gen AI), Build Round. Analysis of the eight-week late-night delivery rollout.

## Reproduce locally
1. Obtain the official challenge dataset through your authorized participant portal. Unzip into `data/` (the script also recognizes orders(1).csv).
2. Create a Python environment and run `pip install -r requirements.txt`.
3. Run `python analyze.py --data data --out local_output`.
4. Open `answers.ipynb` for the answer table and producing expressions.
5. To build the aggregate-only Power BI model, run `python export_powerbi.py --data data --out local_output/powerbi_cube.csv`. Follow `PUBLISHING.md`.

## Contents
- analyze.py: validated cleaning, unit economics, experiment readout and 12 answers.
- answers.ipynb: executable answer expressions.
- export_powerbi.py: privacy-conscious aggregate cube (no customer/order/rider IDs).
- Zippto_Night_Owl_Report.pdf: draft aggregate results, CFO memo and limitations — review before publishing.
- PUBLISHING.md: safe model and link verification guide.

## Key definitions
Night is 00:00–03:59 IST; launch is 28 September 2026; end is 23 November exclusive. Delivered order records are deduplicated after timezone and city normalization. Refund records use the -R suffix and are linked to original orders using the parent ID. Revenue follows the supplied cost sheet; refunds are tracked separately in net GMV. Day store operating costs are not supplied and not assumed to be zero overall; the modeled incremental night store cost is zero for day. Experiment comparisons include assigned users with no night orders.

## Data and privacy
Raw data, cleaned row-level data, personal paths, credentials, and Power BI files with embedded detailed models are deliberately excluded. Review all aggregate results and the challenge data-sharing terms before publication. No dashboard URL is claimed until an anonymous access test succeeds.
