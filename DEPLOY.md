# Deploy (local Docker)

## 1) Create env
Copy `.env.example` to `.env`.

Windows PowerShell:

```powershell
cp .env.example .env
```

## 2) Build (Linux container build = source of truth)

```powershell
docker compose --env-file .\.env -f compose.yaml build --no-cache
```

## 3) Run

```powershell
docker compose --env-file .\.env -f compose.yaml up -d
```

## 4) Open
- UI: http://localhost:8080
- API health: http://localhost:8082/api/healthz
- Engine readiness: http://localhost:8082/api/readyz

## 5) Logs

```powershell
docker compose --env-file .\.env -f compose.yaml logs -f engine
```

## 6) Stop

```powershell
docker compose --env-file .\.env -f compose.yaml down
```

## 7) Full reset (wipe DB)

```powershell
docker compose --env-file .\.env -f compose.yaml down -v
```
