let
    Source = Csv.Document(File.Contents(ExportFolder & "/weather_context.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true]),
    Typed = Table.TransformColumnTypes(Headers, {{"month", type text}, {"context_location", type text}, {"context_grain", type text}, {"source", type text}, {"latitude", type number}, {"longitude", type number}, {"temperature_c", type number}, {"precipitation_mm_per_day", type number}, {"precipitation_monthly_mm", type number}, {"status", type text}}, "en-US"),
    MonthDate = Table.AddColumn(Typed, "MonthDate", each Date.FromText([month] & "-01", [Format="yyyy-MM-dd", Culture="en-US"]), type date)
in
    MonthDate
