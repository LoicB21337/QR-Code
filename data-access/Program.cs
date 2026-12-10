using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Npgsql;
using StackExchange.Redis;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddEndpointsApiExplorer();
builder.Services.AddSwaggerGen();

var dbUser = Environment.GetEnvironmentVariable("DA_DB_USER") ?? "qrcode_app";
var dbPassword = Environment.GetEnvironmentVariable("DA_DB_PASSWORD")
    ?? throw new InvalidOperationException("DA_DB_PASSWORD is required");
var dbHost = Environment.GetEnvironmentVariable("POSTGRES_HOST") ?? "postgres";
var dbName = Environment.GetEnvironmentVariable("POSTGRES_DB") ?? "qrcodes";
var redisUrl = Environment.GetEnvironmentVariable("REDIS_URL") ?? "cache:6379";
var cacheTtl = int.Parse(Environment.GetEnvironmentVariable("CACHE_TTL_SECONDS") ?? "300");

var connectionString = $"Host={dbHost};Database={dbName};Username={dbUser};Password={dbPassword};SslMode=Disable";
var redis = await ConnectionMultiplexer.ConnectAsync(redisUrl);
var database = redis.GetDatabase();

builder.Services.AddSingleton(connectionString);
builder.Services.AddSingleton(database);

var app = builder.Build();
app.UseSwagger();
app.UseSwaggerUI(options =>
{
    options.RoutePrefix = "swagger";
});

app.MapGet("/health", () => Results.Ok(new { status = "ok" }))
    .WithName("Health");

app.MapPost("/codes", async (CodeInput input) =>
{
    if (input.Type is not ("QR code" or "Code-barres"))
        return Results.BadRequest(new { code = "INVALID_REQUEST", message = "Type de code invalide" });
    if (string.IsNullOrWhiteSpace(input.Value) || input.Value.Length > 2000)
        return Results.BadRequest(new { code = "INVALID_REQUEST", message = "Valeur invalide" });

    if (input.Type == "QR code")
    {
        try { _ = Encoding.UTF8.GetBytes(input.Value); }
        catch { return Results.BadRequest(new { code = "INVALID_REQUEST", message = "QR code invalide" }); }
    }
    else if (!CodeValidation.IsValidEan13(input.Value))
    {
        return Results.BadRequest(new { code = "INVALID_EAN13", message = "Le code-barres EAN13 est invalide" });
    }

    var uniqueKey = $"{input.Type}:{input.Value}";
    await using var connection = new NpgsqlConnection(connectionString);
    await connection.OpenAsync();
    await using var command = new NpgsqlCommand("""
        INSERT INTO codes (id, code_type, code_value, unique_key, read_count, created_at, updated_at)
        VALUES (@id, @type, @value, @key, 1, @now, @now)
        ON CONFLICT (unique_key) DO UPDATE
        SET read_count = codes.read_count + 1, updated_at = EXCLUDED.updated_at
        RETURNING id, read_count, (xmax = 0) AS created
        """, connection);
    var now = DateTimeOffset.UtcNow;
    command.Parameters.AddWithValue("id", Guid.NewGuid());
    command.Parameters.AddWithValue("type", input.Type);
    command.Parameters.AddWithValue("value", input.Value);
    command.Parameters.AddWithValue("key", uniqueKey);
    command.Parameters.AddWithValue("now", now);

    await using var reader = await command.ExecuteReaderAsync();
    await reader.ReadAsync();
    var id = reader.GetGuid(0);
    var count = reader.GetInt32(1);
    var created = reader.GetBoolean(2);

    await InvalidateCacheAsync(redis, database, uniqueKey);
    var result = new
    {
        id,
        type = input.Type,
        valeur = input.Value,
        cle = uniqueKey,
        compteurLectures = count,
        statut = created ? "creé" : "déjà connu",
        dateUtc = now
    };
    await database.StringSetAsync($"code:{uniqueKey}", JsonSerializer.Serialize(result), TimeSpan.FromSeconds(cacheTtl));
    return created
        ? Results.Json(result, statusCode: 201)
        : Results.Ok(result);
}).WithName("CreateOrUpdateCode");

app.MapGet("/codes", async (
    string? valeur,
    string? type,
    DateTimeOffset? du,
    DateTimeOffset? au,
    int page = 1,
    int taillePage = 20) =>
{
    if (valeur?.Length > 2000)
        return Results.BadRequest(new { code = "SEARCH_VALUE_TOO_LONG", message = "Le critère dépasse 2000 caractères" });
    if (page < 1 || taillePage < 1 || taillePage > 100)
        return Results.BadRequest(new { code = "INVALID_REQUEST", message = "Pagination invalide" });
    if (type is not null && type is not ("QR code" or "Code-barres"))
        return Results.BadRequest(new { code = "INVALID_REQUEST", message = "Type de code invalide" });
    if (du.HasValue && au.HasValue && du > au)
        return Results.BadRequest(new { code = "INVALID_REQUEST", message = "Période invalide" });

    var cacheKey = "search:" + Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(
        $"{valeur}|{type}|{du:o}|{au:o}|{page}|{taillePage}")));
    var cached = await database.StringGetAsync(cacheKey);
    if (cached.HasValue)
        return Results.Content(cached.ToString(), "application/json");

    var conditions = new List<string>();
    var parameters = new List<NpgsqlParameter>();
    if (!string.IsNullOrWhiteSpace(valeur))
    {
        conditions.Add("code_value ILIKE @valeur");
        parameters.Add(new NpgsqlParameter("valeur", $"%{valeur}%"));
    }
    if (type is not null)
    {
        conditions.Add("code_type = @type");
        parameters.Add(new NpgsqlParameter("type", type));
    }
    if (du.HasValue)
    {
        conditions.Add("updated_at >= @du");
        parameters.Add(new NpgsqlParameter("du", du.Value));
    }
    if (au.HasValue)
    {
        conditions.Add("updated_at <= @au");
        parameters.Add(new NpgsqlParameter("au", au.Value));
    }
    var where = conditions.Count == 0 ? "" : "WHERE " + string.Join(" AND ", conditions);
    var offset = (page - 1) * taillePage;

    await using var connection = new NpgsqlConnection(connectionString);
    await connection.OpenAsync();
    await using var countCommand = new NpgsqlCommand($"SELECT COUNT(*) FROM codes {where}", connection);
    foreach (var parameter in parameters) countCommand.Parameters.Add(parameter);
    var total = Convert.ToInt64(await countCommand.ExecuteScalarAsync());

    await using var command = new NpgsqlCommand($"""
        SELECT id, code_type, code_value, read_count, created_at, updated_at
        FROM codes {where}
        ORDER BY updated_at DESC
        LIMIT @limit OFFSET @offset
        """, connection);
    foreach (var parameter in parameters)
        command.Parameters.Add(new NpgsqlParameter(parameter.ParameterName, parameter.Value));
    command.Parameters.AddWithValue("limit", taillePage);
    command.Parameters.AddWithValue("offset", offset);

    var items = new List<object>();
    await using var reader = await command.ExecuteReaderAsync();
    while (await reader.ReadAsync())
    {
        items.Add(new
        {
            id = reader.GetGuid(0),
            type = reader.GetString(1),
            valeur = reader.GetString(2),
            compteurLectures = reader.GetInt32(3),
            createdAt = reader.GetDateTime(4),
            dateUtc = reader.GetDateTime(5)
        });
    }
    var result = new
    {
        items,
        page,
        taillePage,
        total,
        totalPages = (int)Math.Ceiling(total / (double)taillePage)
    };
    var json = JsonSerializer.Serialize(result);
    await database.StringSetAsync(cacheKey, json, TimeSpan.FromSeconds(cacheTtl));
    return Results.Content(json, "application/json");
}).WithName("SearchCodes");

app.MapGet("/codes/{id:guid}", async (Guid id) =>
{
    await using var connection = new NpgsqlConnection(connectionString);
    await connection.OpenAsync();
    await using var command = new NpgsqlCommand("""
        SELECT id, code_type, code_value, read_count, created_at, updated_at
        FROM codes WHERE id = @id
        """, connection);
    command.Parameters.AddWithValue("id", id);
    await using var reader = await command.ExecuteReaderAsync();
    if (!await reader.ReadAsync())
        return Results.NotFound(new { code = "NOT_FOUND", message = "Code introuvable" });
    return Results.Ok(new
    {
        id = reader.GetGuid(0),
        type = reader.GetString(1),
        valeur = reader.GetString(2),
        compteurLectures = reader.GetInt32(3),
        createdAt = reader.GetDateTime(4),
        dateUtc = reader.GetDateTime(5)
    });
}).WithName("GetCode");

app.Run();

static async Task InvalidateCacheAsync(ConnectionMultiplexer redis, IDatabase database, string uniqueKey)
{
    await database.KeyDeleteAsync($"code:{uniqueKey}");
    foreach (var endpoint in redis.GetEndPoints())
    {
        var server = redis.GetServer(endpoint);
        var keys = server.Keys(pattern: "search:*").ToArray();
        if (keys.Length > 0)
            await database.KeyDeleteAsync(keys);
    }
}

public sealed record CodeInput(string Type, string Value);

public static class CodeValidation
{
    public static bool IsValidEan13(string value)
    {
        if (value.Length != 13 || !value.All(char.IsAsciiDigit))
            return false;
        var digits = value.Select(character => character - '0').ToArray();
        var sum = Enumerable.Range(0, 12).Sum(index => digits[index] * (index % 2 == 0 ? 1 : 3));
        return (10 - sum % 10) % 10 == digits[12];
    }
}
