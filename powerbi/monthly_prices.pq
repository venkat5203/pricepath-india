let
    Source = Csv.Document(File.Contents(ExportFolder & "/monthly_matched_prices.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"commodity", type text}, {"geography", type text}, {"source", type text}, {"market_level", type text}, {"base_unit", type text}, {"month", type text}, {"retail_price", type number}, {"wholesale_price", type number}, {"matched_days", Int64.Type}, {"retail_wholesale_gap", type number}, {"gap_pct_of_wholesale", type number}}, "en-US"),
    MonthDate = Table.AddColumn(Typed, "MonthDate", each Date.FromText([month] & "-01", [Format="yyyy-MM-dd", Culture="en-US"]), type date)
in
    MonthDate
