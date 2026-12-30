# Power BI model build (observed research)

The recovered database exports contain observed data only. These scripts define the Power BI import, measure and visual specification, not a verified PBIX. Power BI Desktop is installed on the workstation, but its automation session could not initialize.

## Import
1. In Power BI Desktop, create a text parameter `ExportFolder` containing the absolute path of the project exports folder (no trailing separator).
2. Create a blank Power Query named `MonthlyPrices` and paste the contents of `monthly_prices.pq` in Advanced Editor.
3. Create a blank query named `WeatherContext` and paste `weather_context.pq`.
4. Select Close & Apply. Create the `Calendar` calculated table and measures in `measures.dax`. Relate Calendar[Date] (1) to MonthlyPrices[MonthDate] (*) and WeatherContext[MonthDate] (*), single direction.
5. Select date range Jan 2015 to Mar 2023 for the continuous NARDL sample. For the descriptive full sample show Apr–Jul 2023 as blank, not zero.

## Build visuals
- Header: Telangana onion, observed state averages; Rs/kg, historical unit convention provisional.
- KPI cards: matched days, observed months, average monthly retail, average monthly wholesale. These are unweighted monthly means, not household cost.
- Trend: Calendar[Date] at month granularity, average monthly retail and wholesale, not sums; disable interpolation over missing periods if supported.
- Difference: average monthly retail-minus-wholesale gap by month. A price gap is not retailer profit.
- Coverage: matched days by month; use calendar dates and no zero replacement. Data-gap note Apr–Jul 2023.
- Research note: NARDL continuous window, 99 months (96 model observations), rises 0.8383, falls 0.8368, p=0.6832; no statistically significant asymmetry detected. Sensitivity p-values 0.4306–0.7705. Reference docs/TELANGANA_ONION_CASE_STUDY.md.
- Weather separate visual: Hyderabad reference-point monthly rain and temperature, not Telangana statewide climate or causal evidence.
- Source/methodology page: IDP/DoCA historical price field metadata, unit caveat, NASA POWER point/grid context, exact dates, no simulated rows.

## Validation targets
MonthlyPrices: 103 rows overall, 99 continuous-window rows, 2,689 matched days in continuous window, 2,769 overall. WeatherContext: 108 complete months. Do not create a many-to-many relationship or blend geographic grains.

Microsoft official CSV connector: https://learn.microsoft.com/en-us/power-query/connectors/textcsv
Microsoft DAX guide: https://learn.microsoft.com/en-us/power-bi/transform-model/desktop-quickstart-learn-dax-basics

## Generated native-project format
The expanded exports can generate a complete PBIP source folder under local ignored exports using `python powerbi/generate_pbip.py --exports exports --output exports/pbip-new`. Run `python powerbi/validate_pbip.py exports/pbip-new` for report/project schemas, and `dotnet run --project powerbi/tom-validator/TomValidator.csproj -- exports/pbip-new/PRICEPATH.SemanticModel/model.bim` to parse the TMSL model with Microsoft TOM. The existing generated model passed all 29 JSON schemas and TOM loaded eight tables. These are not native Power BI refresh, DAX execution, or visual-rendering checks. Open PRICEPATH.pbip in Desktop, refresh data and save as PBIX. See docs/RELEASE_HANDOFF.md.
