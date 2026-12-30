using Microsoft.AnalysisServices;
using Microsoft.AnalysisServices.Tabular;

if (args.Length != 1)
{
    Console.Error.WriteLine("Usage: TomValidator <model.bim>");
    return 1;
}
var database = Microsoft.AnalysisServices.Tabular.JsonSerializer.DeserializeDatabase(
    File.ReadAllText(args[0]), default, CompatibilityMode.PowerBI);
var model = database.Model;
if (model is null || model.Tables.Count != 8)
    throw new InvalidDataException("Expected eight imported snapshot tables");
foreach (var table in model.Tables)
{
    if (table.Partitions.Count != 1 || table.Partitions[0].Source is not MPartitionSource)
        throw new InvalidDataException("Expected one M partition: " + table.Name);
    Console.WriteLine($"{table.Name}: {table.Columns.Count} columns, {table.Measures.Count} measures");
}
Console.WriteLine($"TMSL parsed by Microsoft TOM: {model.Tables.Count} tables. Native refresh, DAX execution, report rendering not tested.");
return 0;
