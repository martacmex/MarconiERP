# API REST — MEX Budget Control

Il contratto API di Fase 2 è pianificato in
[docs/architecture/system-design.md](../architecture/system-design.md) §3.

Regole generali:

- Prefisso `/api/v1`; payload JSON; importi come **stringhe decimali** per
  preservare la precisione (`"1234.56"`), mai float JSON.
- Autenticazione con token firmato; autorizzazione per ruolo
  (`ADMIN`, `CONTROLLER`, `VIEWER`).
- Paginazione ed errori strutturati su tutti gli elenchi.
- Ogni mutazione economica genera `AUDIT_LOG`.

I file OpenAPI dettagliati (`openapi.yaml`) saranno prodotti con
l'implementazione del backend in Fase 2.
