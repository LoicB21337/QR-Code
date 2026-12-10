FROM mcr.microsoft.com/dotnet/sdk:8.0
WORKDIR /src
COPY data-access/DataAccess.csproj data-access/
COPY tests/DataAccess.Tests/DataAccess.Tests.csproj tests/DataAccess.Tests/
RUN dotnet restore tests/DataAccess.Tests/DataAccess.Tests.csproj
COPY data-access/ data-access/
COPY tests/DataAccess.Tests/ tests/DataAccess.Tests/
RUN dotnet test tests/DataAccess.Tests/DataAccess.Tests.csproj --no-restore
