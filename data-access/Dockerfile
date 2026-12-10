FROM mcr.microsoft.com/dotnet/sdk:8.0 AS build
WORKDIR /src
COPY data-access/DataAccess.csproj .
RUN dotnet restore
COPY data-access/ .
RUN dotnet publish -c Release -o /app/publish --no-restore

FROM mcr.microsoft.com/dotnet/aspnet:8.0
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --uid 10003 appuser
WORKDIR /app
COPY --from=build /app/publish .
USER appuser
EXPOSE 8083
ENTRYPOINT ["dotnet", "DataAccess.dll"]
