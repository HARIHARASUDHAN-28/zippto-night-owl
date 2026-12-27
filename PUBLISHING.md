# Power BI publishing and access verification

1. Save your original .pbix unchanged. Create a separate public-safe report in Power BI Desktop, importing only local_output/powerbi_cube.csv produced by export_powerbi.py. Never publish the original detailed semantic model if the data is confidential.
2. The cube has one row per explicit filter combination including "All" values. Add slicers for city, band, week, experiment_group and store. Enable single select for each, default to the literal All value (not a cleared filter). Use SELECTEDVALUE or MAX only on a single cube row for KPI cards; do not sum across All and detail rows.
3. Example DAX: Orders = IF(COUNTROWS(powerbi_cube)=1, MAX(powerbi_cube[orders]), BLANK()). Use the same pattern for gmv, aov, cm_per_order, repeat_rate, on_time_pct. Format last two as percent; money as INR. Slice night or day, city, week and group, and use store slicer for drill-down. Small slices (fewer than 10 distinct customers) are suppressed and show blank.
4. For charts showing city or week, use separate chart visuals filtered to detail values (exclude "All") for the chart's dimension, and keep other dimensions at a single selected value. Disable interaction from that dimension's slicer on the chart. Verify each plotted data point represents a single cube row. Use aggregate data only for public sharing.
5. Desktop: Save As a new public-safe .pbix. Publish to your workspace using your authorized work/school account.
6. Open https://app.powerbi.com/ in the browser, find the report in the workspace and open it. File > Embed report > Publish to web (public). If the option is unavailable, ask your tenant administrator; do not alter institution policy or circumvent it.
7. Review the warning: anyone on the internet can view the report and potentially access underlying model data. Only continue for approved public-safe aggregate data. Create embed code and copy the public link (usually https://app.powerbi.com/view?r=...).
8. Open an incognito/private window, signed out. Paste the public link; verify visuals and all slicers load without login. Standard workspace or Share links are not anonymous.
9. Save the verified report URL in the GitHub README and the submission form. Do not submit until all three links work.

Official Microsoft guidance: https://learn.microsoft.com/en-us/power-bi/collaborate-share/service-publish-to-web
